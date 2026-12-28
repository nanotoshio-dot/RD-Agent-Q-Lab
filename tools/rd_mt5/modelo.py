"""The calibrated RD model, shared by gerar_sinais.py (the daily ranking) and juiz.py (the judge of AI factors).

It was chosen on 2016-2019 only (docs/research/calibration-2026-11-29.md): Alpha20 plus nine price and volume
features, a 10-day label and a small LightGBM with 26 fixed trees. The constants moved here unchanged from
gerar_sinais.py, so that the judge tests exactly the model the ranking uses.

Nothing heavy is imported at module level: the callers set RD-Agent's environment variables first.
"""

import math
import os
from datetime import date
from pathlib import Path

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
LABEL = "Ref($close, -11)/Ref($close, -1) - 1"  # 10 trading days from the close of t+1
TREES = 26
TRAIN_START = date(2010, 1, 1)
THREAD_VARS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
)


def market_threads(default: int = 2) -> int:
    """Thread cap for Qlib, LightGBM and NumPy: RD_MARKET_THREADS, or 2 on this small WSL machine."""
    try:
        value = int(str(os.environ.get("RD_MARKET_THREADS", "")).strip() or default)
    except ValueError:
        value = default
    return max(1, value)


def thread_env(base=None) -> dict:
    """A copy of base (or os.environ) with every native thread cap set to RD_MARKET_THREADS."""
    env = dict(os.environ if base is None else base)
    threads = str(market_threads())
    env["RD_MARKET_THREADS"] = threads
    for name in THREAD_VARS:
        env[name] = threads
    return env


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
    "num_threads": market_threads(),
    "verbosity": -1,
}
PERIOD_NAMES = ("train_start", "train_end", "valid_start", "valid_end", "test_start", "test_end")
STATIC_LOADER = "qlib.data.dataset.loader.StaticDataLoader"


def qlib_config(project, market, provider, periods, features, label=None, factors=None):
    """Render the Qlib factor template for these periods and features; return (environment, config).

    label replaces the template's 1-day label. factors is a parquet file of extra feature columns (the AI
    factors approved by the judge), read by Qlib's StaticDataLoader next to the expressions.
    """
    import jinja2  # noqa: PLC0415
    import jinja2.meta  # noqa: PLC0415
    import yaml  # noqa: PLC0415

    from rdagent.app.market_launcher import (  # noqa: PLC0415
        build_child_environment,
        build_market_context,
    )

    env = build_child_environment(build_market_context(market, provider, *periods), base_env=os.environ)
    env = thread_env(env)
    env.update({name: value.isoformat() for name, value in zip(PERIOD_NAMES, periods, strict=True)})
    env.update(feature_names=str(list(features)), feature_expressions=str(list(features.values())))
    text = (Path(project) / "rdagent/scenarios/qlib/experiment/factor_template/conf_baseline.yaml").read_text()
    template = jinja2.Template(text)
    variables = jinja2.meta.find_undeclared_variables(template.environment.parse(text))
    config = yaml.safe_load(template.render({name: env[name] for name in variables if name in env}))
    loaders = config["task"]["dataset"]["kwargs"]["handler"]["kwargs"]["data_loader"]["kwargs"]["dataloader_l"]
    if label:
        loaders[0]["kwargs"]["config"]["label"] = [[label], ["LABEL0"]]
    if factors is not None:
        loaders.append({"class": STATIC_LOADER, "kwargs": {"config": str(factors)}})
    return env, config


def train(dataset):
    """The calibrated LightGBM on the dataset's train segment."""
    import lightgbm as lgb  # noqa: PLC0415
    from qlib.data.dataset.handler import DataHandlerLP  # noqa: PLC0415

    data = dataset.prepare("train", col_set=["feature", "label"], data_key=DataHandlerLP.DK_L)
    params = {**PARAMS, "num_threads": market_threads()}
    return lgb.train(
        params, lgb.Dataset(data["feature"].values, label=data["label"].values.ravel()), num_boost_round=TREES
    )


def predict(booster, dataset, segment="test"):
    """Scores for a segment, as a Series indexed by (datetime, instrument)."""
    import pandas as pd  # noqa: PLC0415
    from qlib.data.dataset.handler import DataHandlerLP  # noqa: PLC0415

    features = dataset.prepare(segment, col_set="feature", data_key=DataHandlerLP.DK_I)
    return pd.Series(booster.predict(features.values), index=features.index)


def long_short(scores, topk: int):
    """Disjoint long/short ranking of one day: (picks, sides, weights), in output order.

    Longs are the top names (side "compra") and shorts the bottom names (side "venda"); the sides do not come
    from the sign of the score. The two lists never overlap; with fewer names than topk all names enter once,
    split as evenly as possible. Weights are |score| normalised to one, or equal when the sum is zero/invalid.
    """
    import pandas as pd  # noqa: PLC0415

    scores = scores.sort_index().sort_values(ascending=False, kind="stable")
    available = len(scores)
    topk = max(0, int(topk))
    want_long = (topk + 1) // 2
    want_short = topk - want_long
    if available >= topk:
        n_long, n_short = want_long, want_short
    else:
        n_long = min(want_long, (available + 1) // 2)
        n_short = min(want_short, available - n_long)
        if n_long + n_short < available:
            n_long = min(want_long, available - n_short)
    longs = scores.head(n_long)
    shorts = scores.tail(n_short) if n_short else scores.iloc[0:0]
    picks = pd.concat([longs, shorts])
    sides = ["compra"] * len(longs) + ["venda"] * len(shorts)
    magnitude = picks.abs().astype("float64")
    total = float(magnitude.sum())
    if len(picks) and (not math.isfinite(total) or total <= 0):
        weights = pd.Series(1.0 / len(picks), index=picks.index, dtype="float64")
    else:
        weights = magnitude / total if len(picks) else magnitude
    return picks, sides, weights
