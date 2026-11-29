"""How much a backtest's model ranks, from what its run recorded.

A model that stops after a few trees, or that gives most names the same score, leaves part of the top-k
choice to the order of ties. Its return then says little about the features. read_exp_res.py adds these
figures to qlib_res.csv.
"""

import pandas as pd


def best_iteration(history: list) -> int | None:
    """The boosting round with the lowest validation loss, from MLflow metric history (step 0 is round 1)."""
    losses = [(float(entry.value), int(entry.step)) for entry in history if entry.value == entry.value]
    return min(losses)[1] + 1 if losses else None


def ranking_stats(pred: pd.DataFrame, topk: int) -> dict[str, float]:
    """Medians per day of distinct scores and of names, and the mean share of top-k places decided by ties."""
    distinct, names, tied_share = [], [], []
    for _, day in pred.iloc[:, 0].dropna().groupby(level="datetime"):
        distinct.append(day.nunique())
        names.append(len(day))
        if len(day) <= topk:
            tied_share.append(0.0)
            continue
        cut = day.nlargest(topk).iloc[-1]
        places = topk - int((day > cut).sum())
        # The places at the cut are decided by tie order only when more names share that score than fit.
        tied_share.append(places / topk if int((day == cut).sum()) > places else 0.0)
    if not names:
        return {}
    return {
        "signal.median_distinct_scores": float(pd.Series(distinct).median()),
        "signal.median_names": float(pd.Series(names).median()),
        "signal.topk_share_in_ties": float(pd.Series(tied_share).mean()),
    }
