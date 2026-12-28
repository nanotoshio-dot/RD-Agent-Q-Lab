"""Train the calibrated RD model on the active data and write the latest day's ranking for the MT5 experts.

Usage: python -I gerar_sinais.py [MARKET] [TOPK] [OUTPUT_CSV]
The model was chosen on 2016-2019 only and tested once on 2020-2026 (docs/research/calibration-2026-11-29.md):
Alpha20 plus nine price and volume features, a 10-day label, and a small LightGBM with 26 fixed trees, retrained
on all data up to the label horizon. In that test it beat the old baseline by a wide margin but did not pass the
pre-registered bar (daily excess over SPY t = 1.59, max drawdown -66%). It is for demo accounts only and is not a
recommendation. Set RD_MODELO=baseline to go back to the Alpha20 baseline of the Qlib factor template.
AI factors that the judge approved (PESQUISA_IA.md) join the calibrated model as extra features; with none, or
when computing them fails, the ranking is the one above. RD_IA=nao leaves them out.
Data folder: RD_DADOS (default ~/.qlib/qlib_data). Work folder: RD_ESTADO (default ~/.rdagent/rd_mt5).
"""

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

# Native libraries read these before they start: keep the WSL VM within its RAM/CPU limits.
_THREADS = str(os.environ.get("RD_MARKET_THREADS") or "2").strip()
_THREADS = _THREADS if _THREADS.isdigit() and int(_THREADS) > 0 else "2"
os.environ["RD_MARKET_THREADS"] = _THREADS
for _NAME in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_NAME] = _THREADS

PROJECT = Path(os.environ.get("RD_PROJETO") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"

state = Path(os.environ.get("RD_ESTADO", Path.home() / ".rdagent/rd_mt5"))
data = Path(os.environ.get("RD_DADOS", Path.home() / ".qlib/qlib_data"))
market = sys.argv[1] if len(sys.argv) > 1 else "us-sp500"
topk = int(sys.argv[2]) if len(sys.argv) > 2 else 20
output = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else state / "rd_sinais.csv"
provider = data / ("cn_data" if market == "china" else "us_data_2026")
work = state / "work"
work.mkdir(parents=True, exist_ok=True)
os.environ["WORKSPACE_PATH"] = str(work / "rd_ws")
os.chdir(work)

import fatores_ia  # noqa: E402
import modelo  # noqa: E402
import pandas as pd  # noqa: E402
import qlib  # noqa: E402
from qlib.utils import init_instance_by_config  # noqa: E402
from qlib.workflow import R  # noqa: E402

from rdagent.utils.qlib import ALPHA20  # noqa: E402

CALIBRATED = os.environ.get("RD_MODELO", "calibrado") != "baseline"
FEATURES = {**ALPHA20, **modelo.EXTRA} if CALIBRATED else ALPHA20

last_day = date.fromisoformat((provider / "calendars/day.txt").read_text().split()[-1])
if CALIBRATED:
    periods = [
        modelo.TRAIN_START,
        last_day - timedelta(days=31),
        last_day - timedelta(days=30),
        last_day - timedelta(days=20),
        last_day - timedelta(days=15),
        last_day,
    ]
else:
    periods = [
        date(2010, 1, 1),
        date(2017, 12, 31),
        date(2018, 1, 1),
        date(2019, 12, 31),
        last_day - timedelta(days=15),
        last_day,
    ]
factors, ai_note = (None, "")
if CALIBRATED and market == "us-sp500":
    factors, ai_note = fatores_ia.para_o_ranking(state / "ia", provider, work / "fatores_ia")
    if ai_note:
        print(ai_note)
env, config = modelo.qlib_config(
    PROJECT, market, provider, periods, FEATURES, label=modelo.LABEL if CALIBRATED else None, factors=factors
)

qlib.init(provider_uri=str(provider), region=env["RD_MARKET_REGION"], kernels=1)
dataset = init_instance_by_config(config["task"]["dataset"])
with R.start(experiment_name="sinais_rd"):
    if CALIBRATED:
        booster = modelo.train(dataset)
        prediction = modelo.predict(booster, dataset)
        trees = booster.num_trees()
    else:
        model = init_instance_by_config(config["task"]["model"])
        model.fit(dataset)
        prediction = model.predict(dataset, segment="test")
        trees = model.model.num_trees()

day = prediction.index.get_level_values("datetime").max()
if day.date() != last_day:
    sys.exit(f"Sem previsao para o ultimo dia dos dados ({last_day}); a mais nova e de {day.date()}")
scores = prediction.xs(day, level="datetime").dropna()
scores = scores.sort_index().sort_values(ascending=False, kind="stable")

# ===== LONG-SHORT COM SIZING POR CONVICÇÃO =====
all_picks, lados, weights = modelo.long_short(scores, topk)
n_long = lados.count("compra")
n_short = lados.count("venda")

plan = provider / "_sources/plan.json"
current = {code: ticker for ticker, code in json.loads(plan.read_text())["aliases"].items()} if plan.exists() else {}

rows = pd.DataFrame(
    {
        "data_sinal": day.date().isoformat(),
        "mercado": market,
        "posicao": range(1, len(all_picks) + 1),
        "simbolo": [current.get(code, code) for code in all_picks.index],
        "nota": [f"{value:.6f}" for value in all_picks.values],
        "empatados": [int((scores == value).sum()) for value in all_picks.values],
        "total": len(all_picks),
        "lado": lados,
        "peso": [f"{w:.6f}" for w in weights.values],
    }
)
temporary = output.with_name(output.name + ".tmp")
rows.to_csv(temporary, index=False, encoding="ascii")
temporary.replace(output)
print(f"{len(rows)} sinais de {day.date()} em {output}")
print(
    f"modelo: {'calibrado' if CALIBRATED else 'baseline'}, {trees} arvore(s), "
    f"{scores.nunique()} notas distintas para {len(scores)} acoes"
    + (f", com {fatores_ia.colunas(factors)} fator(es) da IA" if factors is not None else "")
    + f", longs={n_long} shorts={n_short}"
)
