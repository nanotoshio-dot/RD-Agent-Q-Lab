# Registro curto do progresso de uma rodada longa: uma linha por ciclo terminado, sem métricas de resultado.
#
#   python progresso.py --pasta <pasta da rodada> --raiz <pasta das rodadas> --saida resultados/progresso_x.csv
#
# Lê os ciclos terminados no relatório do próprio RD-Agent (rdagent.app.market_report) e soma, para cada um,
# os pedidos, os tokens e as esperas anotados em chamadas.csv. Devolve 0 e imprime quantas linhas novas há.
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

COLUNAS = (
    "ciclo",
    "comecou",
    "terminou",
    "minutos",
    "pedidos",
    "tokens_entrada",
    "tokens_saida",
    "maior_pedido_tokens",
    "esperas_429",
    "segundos_de_espera",
    "erros",
    "fatores_propostos",
    "fatores_aceitos_pelo_avaliador",
    "fatores_que_passaram_pela_poda",
    "chegou_a_simulacao",
    "rodadas_do_programador",
)


def chamadas_por_ciclo(arquivo):
    """{índice do ciclo: totais} a partir de chamadas.csv."""
    totais = {}
    if not Path(arquivo).is_file():
        return totais
    with open(arquivo, newline="") as f:
        for linha in csv.DictReader(f):
            if not linha["tipo"].startswith("Loop_"):
                continue
            ciclo = int(linha["tipo"].split(".")[0].split("_")[1])
            t = totais.setdefault(
                ciclo,
                {
                    "comecou": linha["hora"],
                    "terminou": linha["hora"],
                    "pedidos": 0,
                    "tokens_entrada": 0,
                    "tokens_saida": 0,
                    "maior_pedido_tokens": 0,
                    "esperas_429": 0,
                    "segundos_de_espera": 0.0,
                    "erros": 0,
                },
            )
            t["terminou"] = linha["hora"]
            entrada = int(float(linha["tokens_entrada"] or 0))
            t["maior_pedido_tokens"] = max(t["maior_pedido_tokens"], entrada)
            if linha["situacao"] == "ok":
                t["pedidos"] += 1
                t["tokens_entrada"] += entrada
                t["tokens_saida"] += int(float(linha["tokens_saida"] or 0))
            elif linha["situacao"] == "espera_429":
                t["esperas_429"] += 1
                t["segundos_de_espera"] += float(linha["espera_s"] or 0)
            else:
                t["erros"] += 1
            t["segundos_de_espera"] += float(linha.get("ritmo_s") or 0)
    return totais


def linhas_de_progresso(ciclos, chamadas):
    """Uma linha por ciclo terminado (o RD-Agent chegou ao passo 'record')."""
    linhas = []
    for c in ciclos:
        if c.get("last_step") != "record":
            continue
        t = chamadas.get(c["loop"], {})
        poda = c.get("pruning") or []
        passaram = sum(1 for p in poda if not p.get("reason"))
        linhas.append(
            {
                "ciclo": c["loop"] + 1,
                "comecou": t.get("comecou", ""),
                "terminou": t.get("terminou", ""),
                "minutos": f"{sum((c.get('seconds') or {}).values()) / 60:.1f}",
                "pedidos": t.get("pedidos", 0),
                "tokens_entrada": t.get("tokens_entrada", 0),
                "tokens_saida": t.get("tokens_saida", 0),
                "maior_pedido_tokens": t.get("maior_pedido_tokens", 0),
                "esperas_429": t.get("esperas_429", 0),
                "segundos_de_espera": f"{t.get('segundos_de_espera', 0.0):.0f}",
                "erros": t.get("erros", 0),
                "fatores_propostos": len(c.get("tasks") or []),
                "fatores_aceitos_pelo_avaliador": sum(1 for x in c.get("coder_accepted") or [] if x),
                "fatores_que_passaram_pela_poda": passaram,
                "chegou_a_simulacao": "sim" if c.get("metrics") else "nao",
                "rodadas_do_programador": c.get("coder_rounds", ""),
            }
        )
    return linhas


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Registro curto do progresso de uma rodada, uma linha por ciclo terminado."
    )
    ap.add_argument("--pasta", required=True, help="pasta da rodada (onde está chamadas.csv)")
    ap.add_argument("--raiz", required=True, help="pasta das rodadas (RDCICLO_RAIZ)")
    ap.add_argument("--mercado", default="us-sp500")
    ap.add_argument("--saida", required=True)
    a = ap.parse_args(argv)
    mercados = Path(a.raiz) / "mercados"
    r = subprocess.run(
        [sys.executable, "-m", "rdagent.app.market_report", "--market", a.mercado, "--root", str(mercados)],
        capture_output=True,
        text=True,
        check=False,
    )
    relatorios = sorted((mercados / a.mercado / "reports").glob("*/loops.json"))
    if r.returncode != 0 or not relatorios:
        print("0 (ainda sem relatório)")
        return 0
    linhas = linhas_de_progresso(
        json.loads(relatorios[-1].read_text()), chamadas_por_ciclo(Path(a.pasta) / "chamadas.csv")
    )
    saida = Path(a.saida)
    antes = sum(1 for _ in open(saida)) - 1 if saida.is_file() else 0
    saida.parent.mkdir(parents=True, exist_ok=True)
    with open(saida, "w", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUNAS)
        escritor.writeheader()
        escritor.writerows(linhas)
    print(len(linhas) - antes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
