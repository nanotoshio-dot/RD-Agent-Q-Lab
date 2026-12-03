# Lança o ciclo de fatores do RD-Agent no S&P 500 cortado em 2019-12-31. Chamado por rodar_ciclo.sh.
#
#   python ciclo.py --ciclos 2             # ensaio
#   python ciclo.py --ciclos 30            # o plano
#   python ciclo.py --ciclos 30 --simular  # só mostra o que rodaria
#
# Recusa: número de ciclos fora do plano (sem --forcar), falta de chave, provedor com dados depois do corte.
import argparse
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb  # noqa: E402
import provedor as pv  # noqa: E402

SAIDA_NUMERO = 2      # número de ciclos recusado
SAIDA_CHAVE = 3       # falta a chave
SAIDA_PROVEDOR = 4    # provedor ruim
SAIDA_CONFIG = 5      # configuração incompleta ou fora do plano
SAIDA_CHECAGEM = 6    # a checagem falhou
SAIDA_TETO = 7        # custo ou tempo acima do teto
CUSTO = re.compile(r"Accumulated Cost: \$([0-9.]+)")
# Variáveis da configuração que seguem para o RD-Agent. As RDCICLO_* viram argumentos do lançador.
PASSAM = ("BACKEND", "CHAT_MODEL", "EMBEDDING_MODEL", "OPENAI_API_KEY", "OPENAI_API_BASE", "OLLAMA_API_BASE",
          "CHAT_TOKEN_LIMIT", "MAX_RETRY",
          "RETRY_WAIT_SECONDS", "FACTOR_CoSTEER_FILE_BASED_EXECUTION_TIMEOUT", "QLIB_QUANT_ACTION_SELECTION",
          *amb.CHAVE_POR_PREFIXO.values())


def argumentos_do_lancador(valores, ciclos, provedor, raiz):
    return ["--market", valores["RDCICLO_MERCADO"], "--provider-uri", str(provedor),
            "--train-start", valores["RDCICLO_TREINO_INICIO"], "--train-end", valores["RDCICLO_TREINO_FIM"],
            "--valid-start", valores["RDCICLO_VALIDACAO_INICIO"], "--valid-end", valores["RDCICLO_VALIDACAO_FIM"],
            "--test-start", valores["RDCICLO_TESTE_INICIO"], "--test-end", valores["RDCICLO_TESTE_FIM"],
            "--root", str(raiz / "mercados"), "--loop-n", str(ciclos), "--model-env", valores["RDCICLO_AMBIENTE"],
            "--execute"]


def comando(valores, ciclos, provedor, raiz, python=sys.executable):
    return [python, str(AQUI / "lancador_spy.py"), *argumentos_do_lancador(valores, ciclos, provedor, raiz)]


def ambiente_do_filho(valores, base=None):
    env = dict(os.environ if base is None else base)
    for nome in PASSAM:
        if valores.get(nome):
            env[nome] = valores[nome]
    env["QLIB_QUANT_ACTION_SELECTION"] = "factor"     # só fatores, sempre
    return env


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


def acompanhar(processo, registro, teto_usd, tempo_maximo_s, eco=sys.stdout):
    """Copia a saída para a tela e para o registro; encerra o processo se o custo ou o tempo passarem do teto.

    Devolve (código de saída, último custo acumulado visto, motivo do encerramento ou None).
    """
    inicio, custo, motivo = time.time(), 0.0, None
    with open(registro, "a", buffering=1) as arquivo:
        for linha in processo.stdout:
            eco.write(linha)
            arquivo.write(linha)
            achado = CUSTO.search(linha)
            if achado:
                custo = float(achado.group(1))
            if custo > teto_usd:
                motivo = f"o custo acumulado (US$ {custo:.2f}) passou do teto de US$ {teto_usd:.2f}"
            elif time.time() - inicio > tempo_maximo_s:
                motivo = f"a rodada passou do tempo máximo de {tempo_maximo_s} segundos"
            if motivo:
                try:
                    os.killpg(processo.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    processo.terminate()
                break
    return processo.wait(), custo, motivo


def main(argv=None):
    ap = argparse.ArgumentParser(description="Roda o ciclo de fatores do RD-Agent no S&P 500 (dados até 2019-12-31).")
    ap.add_argument("--ciclos", type=int, required=True, help="2 (ensaio) ou 30 (o plano)")
    ap.add_argument("--forcar", action="store_true", help="aceita outro número de ciclos ou outra configuração")
    ap.add_argument("--simular", action="store_true", help="só mostra o que rodaria")
    ap.add_argument("--env", default=None, help="arquivo de configuração (padrão: config/.env, senão config/env.exemplo)")
    ap.add_argument("--provedor", default=None, help="pasta do provedor Qlib")
    ap.add_argument("--raiz", default=None, help="pasta das rodadas")
    a = ap.parse_args(argv)

    plano = amb.plano()
    permitidos = (plano["ciclo"]["ciclos_de_ensaio"], plano["ciclo"]["ciclos"])
    if a.ciclos < 1 or (a.ciclos not in permitidos and not a.forcar):
        print(f"RECUSADO: --ciclos {a.ciclos}. O plano só tem {permitidos[0]} (ensaio) e {permitidos[1]} (rodada). "
              "Para outro número, acrescente --forcar.")
        return SAIDA_NUMERO

    valores, arquivo = amb.carregar(a.env)
    faltam = amb.variaveis_que_faltam(valores)
    if faltam:
        print(f"RECUSADO: faltam variáveis em {arquivo}: {', '.join(faltam)}")
        return SAIDA_CONFIG
    diferencas = fora_do_plano(valores)
    if diferencas and not a.forcar:
        print("RECUSADO: a configuração difere do plano: " + "; ".join(diferencas) + ". Para rodar assim mesmo, acrescente --forcar.")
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
    checagem = [sys.executable, str(AQUI / "checar.py"), "--provedor", str(provedor), "--testar-chave"] + (["--env", str(arquivo)] if a.env else [])
    teto, tempo = float(valores["RDCICLO_TETO_USD"]), int(valores["RDCICLO_TEMPO_MAXIMO_S"])

    if a.simular:
        print("SIMULAÇÃO: nada foi iniciado e nenhum modelo foi chamado.")
        print(f"Configuração: {arquivo}")
        print(f"Chave: {frase}" + ("" if tem_chave else " (a rodada de verdade seria recusada)"))
        print(f"Provedor: {provedor} (conferido: nada depois de {pv.CORTE})")
        print(f"Modelo: {valores['CHAT_MODEL']}; embeddings: {valores['EMBEDDING_MODEL']}")
        print(f"Ciclos: {a.ciclos}; teto de custo: US$ {teto:.2f}; tempo máximo: {tempo} s")
        print(f"Pasta da rodada: {pasta}")
        print("1) Checagem: " + shlex.join(checagem))
        print("2) Ciclo (só fatores, QLIB_QUANT_ACTION_SELECTION=factor): " + shlex.join(cmd))
        print(f"   que por sua vez inicia: {sys.executable} -m rdagent.app.qlib_rd_loop.quant --loop_n {a.ciclos}")
        return 0

    if not tem_chave:
        print(f"RECUSADO: {frase}. Veja em config/env.exemplo os dois jeitos de dar a chave.")
        return SAIDA_CHAVE

    print("== Checagem antes de rodar ==", flush=True)
    if subprocess.run(checagem, check=False).returncode != 0:
        print("RECUSADO: a checagem falhou. Nada foi iniciado.")
        return SAIDA_CHECAGEM

    pasta.mkdir(parents=True)
    registro = pasta / "saida.log"
    (pasta / "comando.txt").write_text(shlex.join(cmd) + "\n")
    print(f"== Ciclo de fatores: {a.ciclos} ciclos ==\nRegistro: {registro}", flush=True)
    inicio = time.time()
    processo = subprocess.Popen(cmd, cwd=pasta, env=ambiente_do_filho(valores), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    try:
        codigo, custo, motivo = acompanhar(processo, registro, teto, tempo)
    except KeyboardInterrupt:
        os.killpg(processo.pid, signal.SIGTERM)
        codigo, custo, motivo = processo.wait(), float("nan"), "interrompida pelo usuário"
    minutos = (time.time() - inicio) / 60
    resumo = [f"Rodada encerrada: código {codigo}" + (f" ({motivo})" if motivo else ""),
              f"Tempo: {minutos:.0f} min no total, {minutos / a.ciclos:.0f} min por ciclo pedido",
              f"Custo registrado pelo RD-Agent (só conversa; confira no painel do provedor): US$ {custo:.2f} no total, "
              f"US$ {custo / a.ciclos:.2f} por ciclo pedido",
              f"Registros e relatório do RD-Agent: {raiz / 'mercados' / valores['RDCICLO_MERCADO']}"]
    (pasta / "resumo.txt").write_text("\n".join(resumo) + "\n")
    print("\n".join(resumo))
    return SAIDA_TETO if motivo and "interrompida" not in motivo else codigo


if __name__ == "__main__":
    raise SystemExit(main())
