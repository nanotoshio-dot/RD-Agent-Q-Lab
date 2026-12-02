"""Train the calibrated RD model on the active data and write the latest day's ranking for the MT5 experts.

Usage: python -I gerar_sinais.py [MARKET] [TOPK] [OUTPUT_CSV]
The model was chosen on 2016-2019 only and tested once on 2020-2026 (docs/research/calibration-2026-11-29.md):
Alpha20 plus nine price and volume features, a 10-day label, and a small LightGBM with 26 fixed trees, retrained
on all data up to the label horizon. In that test it beat the old baseline by a wide margin but did not pass the
pre-registered bar (daily excess over SPY t = 1.59, max drawdown -66%). It is for demo accounts only and is not a
recommendation. Set RD_MODELO=baseline to go back to the Alpha20 baseline of the Qlib factor template.
Data folder: RD_DADOS (default ~/.qlib/qlib_data). Work folder: RD_ESTADO (default ~/.rdagent/rd_mt5).
"""

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(os.environ.get("RD_PROJETO") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(PROJECT))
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
os.chdir(work)  # Qlib's recorder writes ./mlruns

import jinja2  # noqa: E402
import jinja2.meta  # noqa: E402
import pandas as pd  # noqa: E402
import qlib  # noqa: E402
import yaml  # noqa: E402
from qlib.utils import init_instance_by_config  # noqa: E402
from qlib.workflow import R  # noqa: E402

from rdagent.app.market_launcher import (  # noqa: E402
    build_child_environment,
    build_market_context,
)
from rdagent.utils.qlib import ALPHA20  # noqa: E402

# The calibrated model (docs/research/calibration-2026-11-29.md); RD_MODELO=baseline keeps the old one.
CALIBRATED = os.environ.get("RD_MODELO", "calibrado") != "baseline"
EXTRA = {
    "RET5": "$close/Ref($close, 5) - 1",
    "RET10": "$close/Ref($close, 10) - 1",
    "RET20": "$close/Ref($close, 20) - 1",
    "RET60": "$close/Ref($close, 60) - 1",
    "RET120": "$close/Ref($close, 120) - 1",
    "VOL20": "Std($close/Ref($close, 1) - 1, 20)",
    "VOL60": "Std($close/Ref($close, 1) - 1, 60)",
    "MAX252": "$close/Max($high, 252) - 1",
    "VZ20": "($volume - Mean($volume, 20))/(Std($volume, 20) + 1e-12)",
}
FEATURES = {**ALPHA20, **EXTRA} if CALIBRATED else ALPHA20
LABEL = "Ref($close, -11)/Ref($close, -1) - 1"  # 10 trading days from the close of t+1
TREES = 26
# LightGBM trained directly, with no validation set: with one, early stopping would cut the model at the
# "best" tree of a short window, and the model would no longer be the one that was tested
PARAMS = {
    "objective": "regression",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_data_in_leaf": 2000,
    "lambda_l2": 10.0,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "seed": 42,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": os.cpu_count() or 1,
    "verbosity": -1,
}

last_day = date.fromisoformat((provider / "calendars/day.txt").read_text().split()[-1])
if CALIBRATED:
    # the periods must not overlap: training up to a month before the last day, then a short validation
    # window (it only reports, the tree count is fixed) whose 10-day labels are already known, then the test
    periods = [
        date(2010, 1, 1),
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
env = build_child_environment(build_market_context(market, provider, *periods), base_env={})
names = ("train_start", "train_end", "valid_start", "valid_end", "test_start", "test_end")
env.update({name: value.isoformat() for name, value in zip(names, periods)})
env.update(feature_names=str(list(FEATURES)), feature_expressions=str(list(FEATURES.values())))
text = (PROJECT / "rdagent/scenarios/qlib/experiment/factor_template/conf_baseline.yaml").read_text()
template = jinja2.Template(text)
variables = jinja2.meta.find_undeclared_variables(template.environment.parse(text))
config = yaml.safe_load(template.render({name: env[name] for name in variables if name in env}))
if CALIBRATED:
    loader = config["task"]["dataset"]["kwargs"]["handler"]["kwargs"]["data_loader"]["kwargs"]["dataloader_l"][0]
    loader["kwargs"]["config"]["label"] = [[LABEL], ["LABEL0"]]

qlib.init(provider_uri=str(provider), region=env["RD_MARKET_REGION"], kernels=1)
dataset = init_instance_by_config(config["task"]["dataset"])
with R.start(experiment_name="sinais_rd"):
    if CALIBRATED:
        import lightgbm as lgb  # noqa: PLC0415
        from qlib.data.dataset.handler import DataHandlerLP  # noqa: PLC0415

        train = dataset.prepare("train", col_set=["feature", "label"], data_key=DataHandlerLP.DK_L)
        booster = lgb.train(
            PARAMS, lgb.Dataset(train["feature"].values, label=train["label"].values.ravel()), num_boost_round=TREES
        )
        test = dataset.prepare("test", col_set="feature", data_key=DataHandlerLP.DK_I)
        prediction = pd.Series(booster.predict(test.values), index=test.index)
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
top = scores.head(topk)
# The data keeps some companies under their old ticker; the broker lists the current one.
plan = provider / "_sources/plan.json"
current = {code: ticker for ticker, code in json.loads(plan.read_text())["aliases"].items()} if plan.exists() else {}
rows = pd.DataFrame(
    {
        "data_sinal": day.date().isoformat(),
        "mercado": market,
        "posicao": range(1, len(top) + 1),
        "simbolo": [current.get(code, code) for code in top.index],
        "nota": [f"{value:.6f}" for value in top],
        "empatados": [int((scores == value).sum()) for value in top],
        "total": len(top),  # the expert rejects a file with fewer rows
    }
)
temporary = output.with_name(output.name + ".tmp")
rows.to_csv(temporary, index=False, encoding="ascii")
temporary.replace(output)
print(f"{len(rows)} sinais de {day.date()} em {output}")
print(
    f"modelo: {'calibrado' if CALIBRATED else 'baseline'}, {trees} arvore(s), "
    f"{scores.nunique()} notas distintas para {len(scores)} acoes"
)
