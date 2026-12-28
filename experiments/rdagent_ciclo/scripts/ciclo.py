# Lança o ciclo de fatores do RD-Agent no S&P 500 cortado em 2019-12-31. Chamado por rodar_ciclo.sh.
#
#   python ciclo.py --ciclos 2             # ensaio
#   python ciclo.py --ciclos 30            # o plano
#   python ciclo.py --ciclos 30 --simular  # só mostra o que rodaria
#
# Recusa: número de ciclos fora do plano (sem --forcar), falta de chave, provedor com dados depois do corte.
# Com o Groq (EMENDA_GROQ.md): liga o servidor local de embeddings durante a rodada, espera nos limites do
# plano (HTTP 429) e encerra a rodada quando um pedido passa do limite por minuto (HTTP 413).
import argparse
import csv
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb  # noqa: E402
import embeddings_locais as emb  # noqa: E402
import provedor as pv  # noqa: E402
from ritmo import Limitador  # noqa: E402

SAIDA_NUMERO = 2  # número de ciclos recusado
SAIDA_CHAVE = 3  # falta a chave
SAIDA_PROVEDOR = 4  # provedor ruim
SAIDA_CONFIG = 5  # configuração incompleta ou fora do plano
SAIDA_CHECAGEM = 6  # a checagem falhou
SAIDA_TETO = 7  # custo ou tempo acima do teto
SAIDA_413 = 8  # um pedido maior que o limite de tokens por minuto do provedor
SAIDA_EMBEDDINGS = 9  # o servidor local de embeddings não respondeu
MARCA_413 = "RDCICLO_PARADA_413"  # a mesma de backend_groq.py, que não é importado aqui (ele carrega o RD-Agent)
SAIDA_TPD = 10  # o limite de tokens por dia foi atingido e a espera pedida é longa
MARCA_TPD = "RDCICLO_PARADA_DIARIA"
SAIDA_AUTORIZACAO = 11  # chave recusada ou crédito esgotado (HTTP 401, 402 ou 403)
MARCA_AUTORIZACAO = "RDCICLO_PARADA_AUTORIZACAO"
ARQUIVO_AUTORIZACAO = "parada_autorizacao.json"
ARQUIVO_CSV = "chamadas.csv"
# Variáveis que desviariam os embeddings ou a conversa do caminho descrito na emenda; não seguem para o ciclo.
NAO_PASSAM = ("USE_LITELLM_PROXY", "LITELLM_EMBEDDING_MODEL", "USE_EMBEDDING_CACHE", "DUMP_EMBEDDING_CACHE")
# Native thread caps for the child: the WSL VM is small, so default to 2 threads.
THREAD_VARS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
)
CUSTO = re.compile(r"Accumulated Cost: \$([0-9.]+)")
# Variáveis da configuração que seguem para o RD-Agent. As RDCICLO_* viram argumentos do lançador.
PASSAM = (
    "BACKEND",
    "CHAT_MODEL",
    "EMBEDDING_MODEL",
    *amb.OPCIONAIS,
    "MAX_RETRY",
    "RETRY_WAIT_SECONDS",
    "FACTOR_CoSTEER_FILE_BASED_EXECUTION_TIMEOUT",
    "QLIB_QUANT_ACTION_SELECTION",
    *amb.CHAVE_POR_PREFIXO.values(),
)


def argumentos_do_lancador(valores, ciclos, provedor, raiz):
    return [
        "--market",
        valores["RDCICLO_MERCADO"],
        "--provider-uri",
        str(provedor),
        "--train-start",
        valores["RDCICLO_TREINO_INICIO"],
        "--train-end",
        valores["RDCICLO_TREINO_FIM"],
        "--valid-start",
        valores["RDCICLO_VALIDACAO_INICIO"],
        "--valid-end",
        valores["RDCICLO_VALIDACAO_FIM"],
        "--test-start",
        valores["RDCICLO_TESTE_INICIO"],
        "--test-end",
        valores["RDCICLO_TESTE_FIM"],
        "--root",
        str(raiz / "mercados"),
        "--loop-n",
        str(ciclos),
        "--model-env",
        valores["RDCICLO_AMBIENTE"],
        "--execute",
    ]


def comando(valores, ciclos, provedor, raiz, python=sys.executable):
    return [python, str(AQUI / "lancador_spy.py"), *argumentos_do_lancador(valores, ciclos, provedor, raiz)]


def ambiente_do_filho(valores, base=None):
    env = dict(os.environ if base is None else base)
    for nome in PASSAM:
        if valores.get(nome):
            env[nome] = valores[nome]
    env["QLIB_QUANT_ACTION_SELECTION"] = "factor"  # só fatores, sempre
    return env


def usa_embeddings_locais(valores):
    return valores.get("EMBEDDING_MODEL") == emb.MODELO


def _parametro(valores, nome, padrao):
    """Parâmetro de embeddings; 'nenhum' quer dizer que o modelo não o aceita e ele não é enviado."""
    valor = (valores.get(nome) or padrao).strip()
    return "" if valor.lower() == "nenhum" else valor


def encaminhador_da_nvidia(valores, raiz, pasta, ao_parar=None):
    """O encaminhador de embeddings quando EMBEDDING_MODEL pede um modelo da NVIDIA; senão None.

    O cache fica na pasta das rodadas, um arquivo por modelo, e vale de uma rodada para a outra.
    """
    modelo = emb.modelo_da_nvidia(valores.get("EMBEDDING_MODEL"))
    if modelo is None:
        return None
    return emb.Encaminhador(
        modelo,
        valores.get("NVIDIA_NIM_API_KEY", ""),
        base=valores.get("NVIDIA_NIM_API_BASE") or emb.BASE_NVIDIA,
        input_type=_parametro(valores, "RDCICLO_EMB_INPUT_TYPE", "passage"),
        truncate=_parametro(valores, "RDCICLO_EMB_TRUNCATE", "END"),
        cache=Path(raiz) / "cache_embeddings" / (modelo.replace("/", "__") + ".sqlite"),
        registro=Path(pasta) / "embeddings.csv",
        limitador=Limitador(int(valores.get("RDCICLO_TETO_EMBEDDINGS_MINUTO") or 15)),
        ao_parar=ao_parar,
    )


def acrescimos_da_rodada(env, pasta, base_dos_embeddings=None):
    """O que só a rodada de verdade põe no ambiente do ciclo: a pasta do registro de chamadas, o caminho do
    backend deste diretório, os tetos de threads e, com embeddings locais, o endereço do servidor (fora de
    qualquer proxy)."""
    env = dict(env)
    env["RDCICLO_PASTA_DA_RODADA"] = str(pasta)
    env["PYTHONPATH"] = os.pathsep.join(x for x in (str(AQUI), env.get("PYTHONPATH", "")) if x)
    threads = str(env.get("RD_MARKET_THREADS") or "2").strip()
    if not threads.isdigit() or int(threads) < 1:
        threads = "2"
    env["RD_MARKET_THREADS"] = threads
    for nome in THREAD_VARS:
        env[nome] = threads
    if base_dos_embeddings:
        env["LITELLM_PROXY_API_BASE"] = base_dos_embeddings
        env["LITELLM_PROXY_API_KEY"] = emb.CHAVE_LOCAL
        for nome in ("NO_PROXY", "no_proxy"):
            env[nome] = ",".join(x for x in (env.get(nome, ""), "127.0.0.1,localhost") if x)
        for nome in NAO_PASSAM:
            env.pop(nome, None)
    return env


def resumo_das_chamadas(arquivo):
    """Totais de chamadas.csv (escrito por backend_groq.py): pedidos, tokens, maior pedido e esperas."""
    r = {
        "pedidos_ok": 0,
        "tokens_entrada": 0,
        "tokens_saida": 0,
        "maior_pedido_tokens": 0,
        "esperas_429": 0,
        "segundos_esperando": 0.0,
        "paradas_413": 0,
        "erros": 0,
        "limites_recusados": [],
        "limite_tokens_minuto": None,
        "limite_pedidos_dia": None,
        "segundos_de_ritmo": 0.0,
    }
    if not Path(arquivo).is_file():
        return None
    with open(arquivo, newline="") as f:
        for linha in csv.DictReader(f):
            entrada = int(float(linha["tokens_entrada"] or 0))
            r["segundos_de_ritmo"] += float(linha.get("ritmo_s") or 0)
            r["maior_pedido_tokens"] = max(r["maior_pedido_tokens"], entrada)
            if linha["situacao"] == "ok":
                r["pedidos_ok"] += 1
                r["tokens_entrada"] += entrada
                r["tokens_saida"] += int(float(linha["tokens_saida"] or 0))
                for coluna in ("limite_tokens_minuto", "limite_pedidos_dia"):
                    if linha[coluna]:
                        r[coluna] = int(float(linha[coluna]))
            elif linha["situacao"] == "espera_429":
                r["esperas_429"] += 1
                r["segundos_esperando"] += float(linha["espera_s"] or 0)
            elif linha["situacao"] == "grande_demais_413":
                r["paradas_413"] += 1
            else:
                r["erros"] += 1
            if linha["limite_recusado"] and linha["limite_recusado"] not in r["limites_recusados"]:
                r["limites_recusados"].append(linha["limite_recusado"])
    return r


def fora_do_plano(valores):
    """Diferenças entre a configuração e o plano.json; vazia quando batem."""
    plano = amb.plano()
    diferencas = []
    if amb.periodos(valores) != {k: v for k, v in plano["ciclo"]["periodos_de_fato"].items() if k != "motivo"}:
        diferencas.append("os períodos não são os do plano")
    if valores["RDCICLO_MERCADO"] != plano["mercado"]["id"]:
        diferencas.append(f"o mercado não é {plano['mercado']['id']}")
    if valores.get("QLIB_QUANT_ACTION_SELECTION") != "factor":
        diferencas.append("QLIB_QUANT_ACTION_SELECTION não é 'factor'")
    return diferencas


INTERVALO_MEMORIA = 5.0


def acompanhar(processo, registro, teto_usd, tempo_maximo_s, eco=sys.stdout, memoria=None):
    """Copia a saída para a tela e para o registro; encerra o processo se o custo ou o tempo passarem do teto.

    memoria: função opcional que devolve None ou o motivo para encerrar (a falta de memória, por exemplo);
    é consultada antes de começar e a cada INTERVALO_MEMORIA segundos, mesmo sem saída no processo.
    Devolve (código de saída, último custo acumulado visto, motivo do encerramento ou None).
    """
    inicio, custo, motivo = time.time(), 0.0, None
    parar_vigia = threading.Event()

    def encerrar(texto):
        nonlocal motivo
        if motivo is None:
            motivo = texto
        try:
            os.killpg(processo.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            processo.terminate()

    def vigiar():
        while not parar_vigia.wait(INTERVALO_MEMORIA):
            if processo.poll() is not None:
                break
            try:
                problema = memoria()
            except Exception:  # noqa: BLE001 - a guarda nunca pode derrubar a rodada
                problema = None
            if problema:
                encerrar(problema)
                break

    if memoria is not None:
        try:
            problema = memoria()
        except Exception:  # noqa: BLE001
            problema = None
        if problema:
            encerrar(problema)
        else:
            threading.Thread(target=vigiar, daemon=True).start()
    try:
        with open(registro, "a", buffering=1) as arquivo:
            if motivo is None:
                for linha in processo.stdout:
                    eco.write(linha)
                    arquivo.write(linha)
                    achado = CUSTO.search(linha)
                    if achado:
                        custo = float(achado.group(1))
                    if MARCA_413 in linha:
                        motivo = (
                            linha.split(MARCA_413 + ":", 1)[-1].strip()
                            or "um pedido passou do limite de tokens por minuto"
                        )
                    elif MARCA_TPD in linha:
                        motivo = (
                            linha.split(MARCA_TPD + ":", 1)[-1].strip() or "o limite de tokens por dia foi atingido"
                        )
                    elif MARCA_AUTORIZACAO in linha:
                        motivo = (
                            linha.split(MARCA_AUTORIZACAO + ":", 1)[-1].strip() or "o fornecedor recusou a chave"
                        )
                    elif custo > teto_usd:
                        motivo = f"o custo acumulado (US$ {custo:.2f}) passou do teto de US$ {teto_usd:.2f}"
                    elif time.time() - inicio > tempo_maximo_s:
                        motivo = f"a rodada passou do tempo máximo de {tempo_maximo_s} segundos"
                    if motivo:
                        encerrar(motivo)
                        break
            else:
                # já encerrado antes de ler a saída (guarda de memória): fecha o cano para o filho não travar
                if processo.stdout is not None:
                    processo.stdout.close()
    finally:
        parar_vigia.set()
    return processo.wait(), custo, motivo


def main(argv=None):
    ap = argparse.ArgumentParser(description="Roda o ciclo de fatores do RD-Agent no S&P 500 (dados até 2019-12-31).")
    ap.add_argument("--ciclos", type=int, required=True, help="2 (ensaio) ou 30 (o plano)")
    ap.add_argument("--forcar", action="store_true", help="aceita outro número de ciclos ou outra configuração")
    ap.add_argument("--simular", action="store_true", help="só mostra o que rodaria")
    ap.add_argument(
        "--env", default=None, help="arquivo de configuração (padrão: config/.env, senão config/env.exemplo)"
    )
    ap.add_argument("--provedor", default=None, help="pasta do provedor Qlib")
    ap.add_argument("--raiz", default=None, help="pasta das rodadas")
    a = ap.parse_args(argv)

    plano = amb.plano()
    permitidos = (plano["ciclo"]["ciclos_de_ensaio"], plano["ciclo"]["ciclos"])
    if a.ciclos < 1 or (a.ciclos not in permitidos and not a.forcar):
        print(
            f"RECUSADO: --ciclos {a.ciclos}. O plano só tem {permitidos[0]} (ensaio) e {permitidos[1]} (rodada). "
            "Para outro número, acrescente --forcar."
        )
        return SAIDA_NUMERO

    valores, arquivo = amb.carregar(a.env)
    faltam = amb.variaveis_que_faltam(valores)
    if faltam:
        print(f"RECUSADO: faltam variáveis em {arquivo}: {', '.join(faltam)}")
        return SAIDA_CONFIG
    diferencas = fora_do_plano(valores)
    if diferencas and not a.forcar:
        print(
            "RECUSADO: a configuração difere do plano: "
            + "; ".join(diferencas)
            + ". Para rodar assim mesmo, acrescente --forcar."
        )
        return SAIDA_CONFIG

    provedor = pv.caminho_do_provedor(a.provedor or valores["RDCICLO_PROVEDOR"])
    if not provedor.is_dir():
        print(f"RECUSADO: o provedor {provedor} não existe. Monte os dados com scripts/montar_dados.py.")
        return SAIDA_PROVEDOR
    problemas = pv.problemas_de_corte(provedor) + pv.problemas_de_spans(provedor) + pv.problemas_de_alheias(provedor)
    if problemas:
        print(f"RECUSADO: o provedor {provedor} não serve:\n- " + "\n- ".join(problemas))
        return SAIDA_PROVEDOR

    tem_chave, frase = amb.estado_da_chave(valores)
    raiz = Path(a.raiz or valores["RDCICLO_RAIZ"]).expanduser().absolute()
    pasta = raiz / "execucoes" / f"{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}_{a.ciclos}ciclos"
    cmd = comando(valores, a.ciclos, provedor, raiz)
    checagem = [sys.executable, str(AQUI / "checar.py"), "--provedor", str(provedor), "--testar-chave"] + (
        ["--env", str(arquivo)] if a.env else []
    )
    teto, tempo = float(valores["RDCICLO_TETO_USD"]), int(valores["RDCICLO_TEMPO_MAXIMO_S"])

    if a.simular:
        print("SIMULAÇÃO: nada foi iniciado e nenhum modelo foi chamado.")
        print(f"Configuração: {arquivo}")
        print(f"Chave: {frase}" + ("" if tem_chave else " (a rodada de verdade seria recusada)"))
        print(f"Provedor: {provedor} (conferido: nada depois de {pv.CORTE})")
        print(f"Provedor do modelo: {amb.provedor_da_conversa(valores)}")
        print(f"Modelo: {valores['CHAT_MODEL']}; embeddings: {valores['EMBEDDING_MODEL']}")
        print(f"Rota dos embeddings: {amb.rota_dos_embeddings(valores)}")
        print(f"Ciclos: {a.ciclos}; teto de custo: US$ {teto:.2f}; tempo máximo: {tempo} s")
        print(f"Pasta da rodada: {pasta}")
        print("1) Checagem: " + shlex.join(checagem))
        print("2) Ciclo (só fatores, QLIB_QUANT_ACTION_SELECTION=factor): " + shlex.join(cmd))
        print(f"   que por sua vez inicia: {sys.executable} -m rdagent.app.qlib_rd_loop.quant --loop_n {a.ciclos}")
        return 0

    if not tem_chave:
        print(
            f"RECUSADO: {frase}. O provedor desta configuração é {amb.provedor_da_conversa(valores)}; "
            "não há troca para outro provedor. Veja em config/env.exemplo os dois jeitos de dar a chave."
        )
        return SAIDA_CHAVE

    print("== Checagem antes de rodar ==", flush=True)
    if subprocess.run(checagem, check=False).returncode != 0:
        print("RECUSADO: a checagem falhou. Nada foi iniciado.")
        return SAIDA_CHECAGEM

    pasta.mkdir(parents=True)
    registro = pasta / "saida.log"
    servidor, base_emb = (None, None)
    rota = amb.rota_dos_embeddings(valores)
    parada = {"processo": None}

    def parar_por_autorizacao(codigo):
        """A NVIDIA recusou a chave num pedido de embeddings: anota e encerra o ciclo."""
        (pasta / ARQUIVO_AUTORIZACAO).write_text(f'{{"http": {int(codigo)}, "onde": "um pedido de embeddings"}}\n')
        if parada["processo"] is not None:
            try:
                os.killpg(parada["processo"].pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass

    encaminhador = encaminhador_da_nvidia(valores, raiz, pasta, parar_por_autorizacao)
    if usa_embeddings_locais(valores) or encaminhador is not None:
        servidor, base_emb = emb.iniciar(encaminhador=encaminhador)
        ok, frase_emb = (
            emb.conferir(base_emb)
            if encaminhador is None
            else emb.conferir(base_emb, limite_s=180, dim=None, nome=encaminhador.modelo)
        )
        if not ok:
            emb.parar(servidor)
            print(f"RECUSADO: {frase_emb}. Nada foi iniciado.")
            return SAIDA_EMBEDDINGS
        rota += f"; endereço nesta rodada: {base_emb}"
        print(f"Embeddings: {frase_emb}", flush=True)
    (pasta / "comando.txt").write_text(
        shlex.join(cmd)
        + f"\n# Provedor do modelo: {amb.provedor_da_conversa(valores)}; modelo: {valores['CHAT_MODEL']}"
        f"\n# Embeddings: {rota}\n# Backend: {valores['BACKEND']}\n"
    )
    print(f"== Ciclo de fatores: {a.ciclos} ciclos ==\nRegistro: {registro}", flush=True)
    inicio = time.time()
    try:
        processo = subprocess.Popen(
            cmd,
            cwd=pasta,
            env=acrescimos_da_rodada(ambiente_do_filho(valores), pasta, base_emb),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        parada["processo"] = processo
        try:
            codigo, custo, motivo = acompanhar(processo, registro, teto, tempo)
        except KeyboardInterrupt:
            os.killpg(processo.pid, signal.SIGTERM)
            codigo, custo, motivo = processo.wait(), float("nan"), "interrompida pelo usuário"
    finally:
        if servidor is not None:
            emb.parar(servidor)
    minutos = (time.time() - inicio) / 60
    parou_413 = bool(motivo) and (pasta / "parada_413.json").is_file()
    sem_autorizacao = (pasta / ARQUIVO_AUTORIZACAO).is_file()
    if sem_autorizacao and not motivo:
        motivo = "o fornecedor recusou a chave ou o crédito acabou (HTTP 401, 402 ou 403)"
    resumo = [
        f"Rodada encerrada: código {codigo}" + (f" ({motivo})" if motivo else ""),
        f"Provedor do modelo: {amb.provedor_da_conversa(valores)}; modelo: {valores['CHAT_MODEL']}",
        f"Embeddings: {rota}",
        f"Tempo: {minutos:.0f} min no total, {minutos / a.ciclos:.0f} min por ciclo pedido",
        f"Custo registrado pelo RD-Agent (só conversa, pela tabela de preços; confira no painel do provedor): "
        f"US$ {custo:.2f} no total, US$ {custo / a.ciclos:.2f} por ciclo pedido",
    ]
    chamadas = resumo_das_chamadas(pasta / ARQUIVO_CSV)
    if chamadas:
        resumo += [
            f"Pedidos de conversa atendidos: {chamadas['pedidos_ok']}; tokens de entrada: {chamadas['tokens_entrada']}; "
            f"tokens de saída: {chamadas['tokens_saida']}; maior pedido: {chamadas['maior_pedido_tokens']} tokens",
            f"Esperas por limite do provedor (HTTP 429): {chamadas['esperas_429']}, "
            f"{chamadas['segundos_esperando'] / 60:.0f} min no total; esperas de ritmo, antes de enviar: "
            f"{chamadas['segundos_de_ritmo'] / 60:.0f} min"
            + (
                f"; limites que barraram: {', '.join(chamadas['limites_recusados'])}"
                if chamadas["limites_recusados"]
                else ""
            ),
            f"Registro de cada pedido: {pasta / ARQUIVO_CSV}",
        ]
    if encaminhador is not None:
        c = encaminhador.contagem
        resumo.append(
            f"Embeddings pela NVIDIA: {c['pedidos']} pedidos, {c['textos']} textos, {c['do_cache']} vindos do cache, "
            f"{c['esperas_429']} esperas por limite; registro: {pasta / 'embeddings.csv'}"
        )
    resumo.append(f"Registros e relatório do RD-Agent: {raiz / 'mercados' / valores['RDCICLO_MERCADO']}")
    (pasta / "resumo.txt").write_text("\n".join(resumo) + "\n")
    print("\n".join(resumo))
    if parou_413:
        return SAIDA_413
    if sem_autorizacao:
        return SAIDA_AUTORIZACAO
    if motivo and (pasta / "parada_diaria.json").is_file():
        return SAIDA_TPD
    return SAIDA_TETO if motivo and "interrompida" not in motivo else codigo


if __name__ == "__main__":
    raise SystemExit(main())
