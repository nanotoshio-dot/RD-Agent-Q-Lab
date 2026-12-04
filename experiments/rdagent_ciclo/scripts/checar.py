# Checagem antes de rodar o ciclo. Não chama modelo de linguagem e não gasta nada.
#
#   python checar.py              # tudo (alguns minutos: roda o gerador de dados e o modelo de base)
#   python checar.py --rapido     # sem o gerador e sem o modelo de base
#
# Com --testar-chave, faz também uma consulta gratuita à lista de modelos do provedor (OpenAI ou Groq).
# Sai com 0 quando tudo passa, 2 quando só falta a chave e 1 quando outra coisa falha.
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb  # noqa: E402
import embeddings_locais as emb  # noqa: E402
import provedor as pv  # noqa: E402

RESULTADOS = []


def anotar(nome, ok, detalhe=""):
    RESULTADOS.append((nome, ok))
    print(f"[{'OK' if ok else 'FALHOU'}] {nome}" + (f": {detalhe}" if detalhe else ""), flush=True)
    return ok


def ambiente_da_rodada(valores, provedor, raiz):
    """O mesmo ambiente que o lançador dá ao ciclo (mercado, períodos, custos), sem criar pasta nenhuma."""
    import lancador_spy  # noqa: F401 - troca a referência para SPY

    from rdagent.app import market_launcher as ml

    contexto = ml.build_market_context(
        market_id=valores["RDCICLO_MERCADO"],
        provider_uri=Path(provedor),
        train_start=date.fromisoformat(valores["RDCICLO_TREINO_INICIO"]),
        train_end=date.fromisoformat(valores["RDCICLO_TREINO_FIM"]),
        valid_start=date.fromisoformat(valores["RDCICLO_VALIDACAO_INICIO"]),
        valid_end=date.fromisoformat(valores["RDCICLO_VALIDACAO_FIM"]),
        test_start=date.fromisoformat(valores["RDCICLO_TESTE_INICIO"]),
        test_end=date.fromisoformat(valores["RDCICLO_TESTE_FIM"]),
        root=Path(raiz),
    )
    ml.validate_research_dates(contexto)
    return contexto, ml.build_child_environment(
        contexto, base_env=dict(os.environ), model_env_type=valores["RDCICLO_AMBIENTE"]
    )


def rodar(cmd, pasta, env, limite=1800):
    env = dict(env, PATH=f"{Path(sys.executable).parent}:{env.get('PATH', '')}")
    r = subprocess.run(cmd, cwd=pasta, env=env, capture_output=True, text=True, timeout=limite, check=False)
    return r.returncode, (r.stdout + r.stderr)


def checar_gerador(env, pasta):
    """Roda o generate.py do RD-Agent no provedor cortado e confere os dois arquivos que ele escreve."""
    import pandas as pd

    from rdagent.app import market_launcher as ml

    gerador = Path(ml.__file__).parents[1] / "scenarios/qlib/experiment/factor_data_template/generate.py"
    codigo, saida = rodar([sys.executable, str(gerador)], pasta, env)
    if codigo != 0:
        return False, "o gerador terminou com erro: " + saida.strip().split("\n")[-1][:300]
    partes = []
    for nome in ("daily_pv_all.h5", "daily_pv_debug.h5"):
        if not (Path(pasta) / nome).is_file():
            return False, f"o gerador não escreveu {nome}"
        df = pd.read_hdf(Path(pasta) / nome, key="data")
        dias = df.index.get_level_values("datetime")
        if dias.max().date() > pv.CORTE:
            return False, f"{nome} tem dados até {dias.max().date()}, depois do corte"
        if set(df.index.get_level_values("instrument")) & set(pv.NOVE):
            return False, f"{nome} tem uma das nove séries alheias"
        partes.append(
            f"{nome}: {len(df)} linhas, {df.index.get_level_values('instrument').nunique()} ações, "
            f"{dias.min().date()} a {dias.max().date()}"
        )
    return True, "; ".join(partes)


def checar_base(env, valores, pasta):
    """Roda o fluxo de base do modelo de fatores (Alpha20 + LightGBM) e lê o IC do período de teste."""
    import pandas as pd

    from rdagent.app import market_launcher as ml
    from rdagent.utils.qlib import ALPHA20

    modelo = Path(ml.__file__).parents[1] / "scenarios/qlib/experiment/factor_template"
    for arquivo in modelo.iterdir():
        if arquivo.is_file():
            shutil.copy(arquivo, pasta)
    env = dict(
        env,
        PYTHONPATH="./",
        train_start=valores["RDCICLO_TREINO_INICIO"],
        train_end=valores["RDCICLO_TREINO_FIM"],
        valid_start=valores["RDCICLO_VALIDACAO_INICIO"],
        valid_end=valores["RDCICLO_VALIDACAO_FIM"],
        test_start=valores["RDCICLO_TESTE_INICIO"],
        test_end=valores["RDCICLO_TESTE_FIM"],
        feature_names=str(list(ALPHA20.keys())),
        feature_expressions=str(list(ALPHA20.values())),
    )
    codigo, saida = rodar(["qrun", "conf_baseline.yaml"], pasta, env, limite=3600)
    if codigo != 0:
        return False, "o qrun terminou com erro: " + saida.strip().split("\n")[-1][:300]
    codigo, saida = rodar([sys.executable, "read_exp_res.py"], pasta, env)
    resultado = Path(pasta) / "qlib_res.csv"
    if codigo != 0 or not resultado.is_file():
        return False, "não consegui ler o resultado: " + saida.strip().split("\n")[-1][:300]
    m = pd.read_csv(resultado, index_col=0).iloc[:, 0]
    com_custo = m.get("1day.excess_return_with_cost.annualized_return", float("nan"))
    return True, (
        f"IC no teste ({valores['RDCICLO_TESTE_INICIO']} a {valores['RDCICLO_TESTE_FIM']}) = {m['IC']:.4f}; "
        f"Rank IC = {m['Rank IC']:.4f}; retorno acima da SPY com custo = {com_custo:+.1%} ao ano"
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="Checagem antes do ciclo de fatores. Não chama modelo de linguagem.")
    ap.add_argument(
        "--env", default=None, help="arquivo de configuração (padrão: config/.env, senão config/env.exemplo)"
    )
    ap.add_argument("--provedor", default=None)
    ap.add_argument("--rapido", action="store_true", help="pula o gerador de dados e o modelo de base")
    ap.add_argument(
        "--testar-chave",
        action="store_true",
        help="confere a chave com uma consulta gratuita à lista de modelos (não chama modelo)",
    )
    a = ap.parse_args(argv)
    valores, arquivo = amb.carregar(a.env)
    provedor = pv.caminho_do_provedor(a.provedor or valores.get("RDCICLO_PROVEDOR"))
    print(f"Configuração: {arquivo}\nProvedor: {provedor}\n")

    # 1. programas
    try:
        import qlib

        import rdagent  # noqa: F401
        from rdagent.app import market_launcher  # noqa: F401

        importa = anotar(
            "1. rdagent e qlib importam", True, f"qlib {qlib.__version__}, Python {sys.version.split()[0]}"
        )
    except Exception as erro:  # noqa: BLE001
        importa = anotar("1. rdagent e qlib importam", False, f"{type(erro).__name__}: {erro}")

    # 2. provedor e corte
    if not provedor.is_dir():
        dados = anotar(
            "2. o provedor existe e não tem data depois de 2019-12-31",
            False,
            "a pasta não existe; rode scripts/montar_dados.py",
        )
    else:
        problemas = pv.problemas_de_corte(provedor)
        r = pv.resumo(provedor) if not problemas else {}
        dados = anotar(
            "2. o provedor existe e não tem data depois de 2019-12-31",
            not problemas,
            "; ".join(problemas) or f"calendário de {r['primeiro_dia']} a {r['ultimo_dia']}, {r['pregoes']} pregões",
        )
    # 3. membros
    if dados:
        problemas = pv.problemas_de_spans(provedor)
        anotar(
            "3a. o arquivo de membros tem passagens válidas",
            not problemas,
            "; ".join(problemas[:5]) or f"{r['passagens']} passagens de {r['codigos_membros']} ações",
        )
        problemas = pv.problemas_de_alheias(provedor)
        dados = (
            anotar(
                "3b. nenhuma das nove séries alheias aparece na passagem antiga",
                not problemas,
                "; ".join(problemas[:5]),
            )
            and dados
        )
    else:
        anotar("3a. o arquivo de membros tem passagens válidas", False, "sem provedor")
        anotar("3b. nenhuma das nove séries alheias aparece na passagem antiga", False, "sem provedor")

    # 6. variáveis (antes das partes demoradas, que dependem delas)
    faltam = amb.variaveis_que_faltam(valores)
    variaveis = not faltam

    # 4 e 5. gerador e modelo de base
    if a.rapido:
        print("[--] 4. o gerador de dados de fatores roda no provedor cortado: pulado (--rapido)")
        print("[--] 5. o modelo de base roda e dá o IC do teste: pulado (--rapido)")
    elif not (importa and dados and variaveis):
        anotar("4. o gerador de dados de fatores roda no provedor cortado", False, "depende dos itens anteriores")
        anotar("5. o modelo de base roda e dá o IC do teste", False, "depende dos itens anteriores")
    else:
        with tempfile.TemporaryDirectory(prefix="rdciclo_checar_") as tmp:
            try:
                _, env = ambiente_da_rodada(valores, provedor, Path(tmp) / "raiz")
            except (ValueError, SystemExit) as erro:
                env = None
                anotar(
                    "4. o gerador de dados de fatores roda no provedor cortado",
                    False,
                    f"o lançador recusa a configuração: {erro}",
                )
                anotar("5. o modelo de base roda e dá o IC do teste", False, "depende do item 4")
            if env is not None:
                for nome, funcao, args in (
                    ("4. o gerador de dados de fatores roda no provedor cortado", checar_gerador, (env,)),
                    ("5. o modelo de base roda e dá o IC do teste", checar_base, (env, valores)),
                ):
                    pasta = Path(tmp) / nome[:1]
                    pasta.mkdir()
                    try:
                        anotar(nome, *funcao(*args, pasta))
                    except Exception as erro:  # noqa: BLE001
                        anotar(nome, False, f"{type(erro).__name__}: {erro}")

    anotar(
        "6. as variáveis de ambiente estão definidas",
        variaveis,
        (
            ("faltam: " + ", ".join(faltam))
            if faltam
            else f"{len(amb.OBRIGATORIAS)} variáveis; modelo {valores.get('CHAT_MODEL')}"
        ),
    )

    # 6b. embeddings locais (só quando a configuração os usa)
    if valores.get("EMBEDDING_MODEL") == emb.MODELO:
        servidor, base = emb.iniciar()
        try:
            anotar("6b. o servidor local de embeddings responde", *emb.conferir(base))
        finally:
            emb.parar(servidor)

    elif emb.modelo_da_nvidia(valores.get("EMBEDDING_MODEL")):
        print("[--] 6b. embeddings pela NVIDIA: conferidos pelo lançador no começo da rodada, com um pedido de teste")

    # 7. chave
    tem_chave, frase = amb.estado_da_chave(valores)
    if tem_chave and a.testar_chave and valores.get("RDCICLO_PULAR_TESTE_DA_CHAVE", "").lower() != "sim":
        tem_chave, frase = amb.lista_de_modelos_responde(valores)
    outras = all(ok for _, ok in RESULTADOS)
    anotar("7. a chave do modelo de linguagem está presente", tem_chave, frase)

    print()
    if outras and tem_chave:
        print("Tudo certo. Pode rodar: scripts/rodar_ciclo.sh --ciclos 2")
        return 0
    if outras:
        print("Só falta a chave. Veja em config/env.exemplo os dois jeitos de dar a chave.")
        return 2
    print("Há itens que falharam. Corrija antes de rodar.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
