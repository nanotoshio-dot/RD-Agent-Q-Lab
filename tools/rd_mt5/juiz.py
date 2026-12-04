"""The judge: decides, by fixed rules, whether factors found by the AI may join the daily ranking.

A candidate is the set of factors one research run accepted. It has to pass twice, each time on days the AI
never saw and with the same three rules:
    A. on the year that was cut from the AI's data (the holdout), right after the run;
    B. on the first 126 trading days after the run (about six months of new data). Only then is it promoted.

Each time, two copies of the ranking model are trained on the same days and scored on the same window: the
model in use (the calibrated model plus the AI factors already promoted) and the same model plus the candidate.
    K1. the candidate's model has a positive mean daily rank IC (scores against the next 10 trading days);
    K2. it beats the model in use: the daily rank IC difference, averaged in blocks of 10 days, has a
        t-statistic of at least 2.0, over at least 12 blocks;
    K3. its top 20, the names the robot buys, do at least as well over the next 10 trading days.
Before A, each factor must give the same values when the data stops at the cut: a factor that reads the
future is refused. These rules were written before any candidate was judged; changing them needs a new note in
PESQUISA_IA.md and a new version number here.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path

RULES_VERSION = 1
T_MIN = 2.0
BLOCK = 10
MIN_BLOCKS = 12
TOP = 20
OBSERVATION_DAYS = 126
HOLDOUT_DAYS = 365  # calendar days cut from the end of the AI's data
LABEL_DAYS = 11  # the 10-day label ends 11 trading days after the signal
GAP_DAYS = 31  # calendar days between the end of training and the window, as in gerar_sinais.py
LOOKAHEAD_DAYS = 30  # calendar days before the cut where a factor must not change when the data stops there
LOOKAHEAD_SHARE = 0.99
MAX_IN_OBSERVATION = 3
MAX_FACTORS_PER_CANDIDATE = 10
MAX_AI_FACTORS = 20


def trading_days(provider: Path) -> list[date]:
    return [date.fromisoformat(day) for day in (Path(provider) / "calendars/day.txt").read_text().split()]


def cut_day(days: list[date], last: date | None = None) -> date:
    """The last trading day the AI may see: one year before the last day of the data."""
    last = last or days[-1]
    limit = last - timedelta(days=HOLDOUT_DAYS)
    earlier = [day for day in days if day <= limit]
    if not earlier:
        raise ValueError(f"os dados começam depois de {limit}")
    return earlier[-1]


def last_labelled(days: list[date]) -> date:
    """The last trading day whose 10-day label is known."""
    return days[-1 - LABEL_DAYS]


def holdout_window(days: list[date], cut: date) -> tuple[date, date]:
    after = [day for day in days if day > cut]
    return after[0], last_labelled(days)


def observation_window(days: list[date], frozen: date) -> tuple[date, date] | None:
    """The first 126 trading days after the freeze, once all their labels are known; None before that."""
    after = [day for day in days if day > frozen]
    if len(after) < OBSERVATION_DAYS + LABEL_DAYS:
        return None
    return after[0], after[OBSERVATION_DAYS - 1]


def research_periods(days: list[date], cut: date, first: date = date(2008, 12, 29)) -> dict[str, tuple[date, date]]:
    """Train, validation and test periods for the research loop, all on or before the cut.

    The loop's backtest needs the trading day after the test, so the test ends one trading day before the cut.
    """
    before_cut = [day for day in days if day < cut]
    test_end = before_cut[-1]
    test_start = _year_shift(cut, -2) + timedelta(days=1)
    valid_end = _year_shift(cut, -2)
    valid_start = _year_shift(cut, -4) + timedelta(days=1)
    train_end = _year_shift(cut, -4)
    if train_end <= first:
        raise ValueError("dados curtos demais para a pesquisa")
    return {"treino": (first, train_end), "validacao": (valid_start, valid_end), "teste": (test_start, test_end)}


def _year_shift(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February
        return day.replace(year=day.year + years, day=28)


# ---------- statistics ----------


def daily_rank_ic(scores, labels):
    """Spearman correlation between scores and labels, one value per day."""
    import pandas as pd  # noqa: PLC0415

    frame = pd.concat({"score": scores, "label": labels}, axis=1).dropna()
    frame = frame[frame.groupby(level="datetime")["score"].transform("size") >= 20]
    ranks = frame.groupby(level="datetime").rank()
    return ranks.groupby(level="datetime").apply(lambda day: day["score"].corr(day["label"])).dropna()


def daily_top_excess(scores, labels, top: int = TOP):
    """The 10-day return of the top names above the day's average, one value per day."""
    import pandas as pd  # noqa: PLC0415

    frame = pd.concat({"score": scores, "label": labels}, axis=1).dropna()

    def one_day(day):
        best = day.sort_values("score", ascending=False, kind="stable").head(top)
        return best["label"].mean() - day["label"].mean()

    return frame.groupby(level="datetime").apply(one_day)


def block_t(differences, block: int = BLOCK) -> tuple[float, int]:
    """t-statistic of the mean of consecutive non-overlapping block means, and the number of blocks.

    The 10-day labels of neighbouring days overlap, so daily values are not independent; block means are
    close to it.
    """
    values = [value for value in differences.sort_index().tolist() if value == value]  # noqa: PLR0124 - drops NaN
    blocks = len(values) // block
    if blocks < 2:
        return float("nan"), blocks
    means = [sum(values[i * block : (i + 1) * block]) / block for i in range(blocks)]
    mean = sum(means) / blocks
    sd = math.sqrt(sum((value - mean) ** 2 for value in means) / (blocks - 1))
    if sd == 0:
        return (math.inf if mean > 0 else 0.0), blocks
    return mean / (sd / math.sqrt(blocks)), blocks


def verdict(ic_base, ic_new, top_base, top_new) -> dict:
    """The three rules on one window. ic_* and top_* are daily Series over the same days."""
    common = ic_base.index.intersection(ic_new.index)
    t, blocks = block_t(ic_new.loc[common] - ic_base.loc[common])
    figures = {
        "dias": int(len(common)),
        "ic_em_uso": round(float(ic_base.loc[common].mean()), 5),
        "ic_com_candidato": round(float(ic_new.loc[common].mean()), 5),
        "t_da_diferenca": round(float(t), 3) if t == t else None,  # noqa: PLR0124
        "blocos": blocks,
        "top20_em_uso": round(float(top_base.mean()), 5),
        "top20_com_candidato": round(float(top_new.mean()), 5),
    }
    rules = {
        "K1_ic_positivo": figures["ic_com_candidato"] > 0,
        "K2_ganha_do_modelo_em_uso": blocks >= MIN_BLOCKS and t == t and t >= T_MIN,  # noqa: PLR0124
        "K3_top20_nao_piora": figures["top20_com_candidato"] >= figures["top20_em_uso"],
    }
    return {"passou": all(rules.values()), "regras": rules, "numeros": figures, "versao_das_regras": RULES_VERSION}


# ---------- the models ----------


def score_window(project, provider, features, factors, train_end: date, window: tuple[date, date], market="us-sp500"):
    """Train the calibrated model on [2010, train_end] and score the window; return (scores, labels)."""
    import modelo  # noqa: PLC0415
    from qlib.data.dataset.handler import DataHandlerLP  # noqa: PLC0415
    from qlib.utils import init_instance_by_config  # noqa: PLC0415

    periods = [
        modelo.TRAIN_START,
        train_end,
        train_end + timedelta(days=1),
        train_end + timedelta(days=10),
        window[0],
        window[1],
    ]
    _, config = modelo.qlib_config(project, market, provider, periods, features, label=modelo.LABEL, factors=factors)
    dataset = init_instance_by_config(config["task"]["dataset"])
    booster = modelo.train(dataset)
    scores = modelo.predict(booster, dataset)
    labels = dataset.prepare("test", col_set="label", data_key=DataHandlerLP.DK_R).iloc[:, 0]
    return scores, labels


def judge(project, provider, features, base_factors, new_factors, train_end: date, window, market="us-sp500"):
    """Compare the model in use with the model plus the candidate on one window; return the verdict."""
    scores_base, labels = score_window(project, provider, features, base_factors, train_end, window, market)
    scores_new, _ = score_window(project, provider, features, new_factors, train_end, window, market)
    result = verdict(
        daily_rank_ic(scores_base, labels),
        daily_rank_ic(scores_new, labels),
        daily_top_excess(scores_base, labels),
        daily_top_excess(scores_new, labels),
    )
    result["janela"] = [window[0].isoformat(), window[1].isoformat()]
    result["treino_ate"] = train_end.isoformat()
    return result


def same_before_cut(full, cut_values, cut: date) -> tuple[bool, float]:
    """Do the values computed on data that stops at the cut match the full ones in the days before it?"""
    import numpy as np  # noqa: PLC0415
    import pandas as pd  # noqa: PLC0415

    start = pd.Timestamp(cut - timedelta(days=LOOKAHEAD_DAYS))
    end = pd.Timestamp(cut)

    def part(values):
        dates = values.index.get_level_values("datetime")
        return values[(dates > start) & (dates <= end)]

    a, b = part(full).align(part(cut_values), join="outer")
    if len(a) == 0:
        return False, 0.0
    equal = (a.isna() & b.isna()) | np.isclose(a.to_numpy(), b.to_numpy(), rtol=1e-6, atol=1e-9, equal_nan=False)
    share = float(np.asarray(equal).mean())
    return share >= LOOKAHEAD_SHARE, share
