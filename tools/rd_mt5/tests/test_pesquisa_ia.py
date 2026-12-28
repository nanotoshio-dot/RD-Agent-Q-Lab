"""Offline tests of the bot's AI research (PESQUISA_IA.md). No provider is called and no Qlib data is needed.

    python -m pytest tools/rd_mt5/tests/test_pesquisa_ia.py

What they cover: the check of the AI's factor code and its isolated run, the copy of the data that stops at the
cut, the judge's dates and statistics, the keys (order NVIDIA then Groq, files only you read, no key of another
project passed on), the hand-over from NVIDIA to Groq, a whole research part with a fake RD-Agent, the record of
candidates and the bridge to the daily ranking.
"""

import io
import json
import os
import signal
import stat
import subprocess
import sys
import time
import types
import urllib.error
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chaves  # noqa: E402
import corte  # noqa: E402
import fatores_ia as fia  # noqa: E402
import juiz  # noqa: E402
import modelo  # noqa: E402
import pesquisa_ia as pia  # noqa: E402

pytestmark = pytest.mark.offline

MOMENTUM = '''
import numpy as np
import pandas as pd


def calculate_momentum_5():
    """Five-day return of the close."""
    df = pd.read_hdf("daily_pv.h5", key="data")
    close = df["$close"].unstack("instrument")
    result = (close / close.shift(5) - 1).stack().rename("momentum_5").to_frame()
    result.index.names = ["datetime", "instrument"]
    result.to_hdf("result.h5", key="data")


if __name__ == "__main__":
    calculate_momentum_5()
'''

# reads five days ahead: the values before the cut change when the data stops at the cut
LOOKAHEAD = MOMENTUM.replace("close / close.shift(5) - 1", "close.shift(-5) / close - 1")
# reads one day ahead: only the cut day itself changes when the data stops at the cut
LOOKAHEAD_1 = MOMENTUM.replace("close / close.shift(5) - 1", "close.shift(-1) / close - 1")


def write_daily_pv(path, days=120, names=25, start="2020-01-01"):
    """The factors' input as RD-Agent's generate.py writes it: (datetime, instrument) rows, $ columns."""
    dates = pd.bdate_range(start, periods=days)
    rng = np.random.default_rng(7)
    frames = []
    for i in range(names):
        close = (20 + i) * np.exp(np.cumsum(rng.normal(0, 0.01, days)))
        index = pd.MultiIndex.from_product([dates, [f"S{i:02d}"]], names=["datetime", "instrument"])
        frames.append(
            pd.DataFrame(
                {
                    "$open": close * 0.995,
                    "$close": close,
                    "$high": close * 1.01,
                    "$low": close * 0.99,
                    "$volume": rng.integers(100_000, 1_000_000, days).astype("float64"),
                    "$factor": 1.0,
                },
                index=index,
            )
        )
    data = pd.concat(frames).sort_index()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    data.to_hdf(path, key="data")
    return data


def write_calendar(provider, days):
    (provider / "calendars").mkdir(parents=True, exist_ok=True)
    (provider / "calendars/day.txt").write_text("".join(f"{d:%Y-%m-%d}\n" for d in days))
    return provider


def business_days(start, end):
    return [d.date() for d in pd.bdate_range(start, end)]


# ---------- the check of the AI's code ----------


def test_typical_factor_code_passes():
    assert fia.code_problems(MOMENTUM) == []
    # a column called open (daily_pv.h5 without its $) is not the builtin open
    assert fia.code_problems(MOMENTUM.replace('df["$close"]', 'df.rename(columns={"$open": "open"})["open"]')) == []


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("import os", "importa os"),
        ("from pandas.io.pickle import read_pickle", "importa pandas.io.pickle"),
        ("from scipy import io", "importa io de scipy"),
        ("import scipy.io", "importa scipy.io"),
        ("import operator", "importa operator"),
        ("from numpy import load", "importa load de numpy"),
        ("from numpy import *", "importa * de numpy"),
    ],
)
def test_imports_that_reach_files_or_other_code_are_refused(line, reason):
    source = MOMENTUM.replace("import numpy as np", "import numpy as np\n" + line, 1)
    assert reason in fia.code_problems(source)


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ('    df.to_csv("x.csv")', "usa .to_csv"),
        ('    df.agg("to_csv", "x.csv")', "usa o texto 'to_csv'"),
        ("    f = calculate_momentum_5.__globals__", "usa .__globals__"),
        ('    x = "__globals__"', "usa o texto '__globals__'"),
        ('    open("x", "w")', "usa open"),
        ('    __import__("os")', "usa __import__"),
        ('    exec("1")', "usa exec"),
        ('    getattr(df, "x")', "usa getattr"),
        ("    v = df._values", "usa ._values"),
        ('    np.save("x", df.values)', "usa .save"),
        ('    df.values.tofile("x")', "usa .tofile"),
        ('    df.query("x > 1")', "usa .query"),
        ('    pd.read_hdf("outro.h5")', "usa o arquivo outro.h5"),
        ('    name = "daily_pv.h5"\n    pd.read_hdf(name)', "read_hdf só pode usar o arquivo daily_pv.h5"),
        ('    df.to_hdf("daily_pv.h5", key="data")', "to_hdf só pode usar o arquivo result.h5"),
        ('    pd.read_hdf("daily_pv.h5", where="x")', "read_hdf com argumentos além de"),
    ],
)
def test_calls_that_reach_files_or_other_code_are_refused(line, reason):
    source = MOMENTUM.replace('    close = df["$close"]', line + '\n    close = df["$close"]', 1)
    problems = fia.code_problems(source)
    assert any(reason in problem for problem in problems), problems


def test_code_that_does_not_compile_or_misses_its_files_is_refused():
    assert fia.code_problems("def (:")[0].startswith("o código não compila")
    assert fia.code_problems("import pandas as pd\nx = 1\n") == ["não lê daily_pv.h5 ou não grava result.h5"]


def test_sample_price_factors_of_rdagent_pass():
    """The price and volume factors of RD-Agent's own benchmark are accepted; those reading other files are not."""
    root = Path(__file__).resolve().parents[3]
    bench = json.loads((root / "docs/_static/RD2bench.json").read_text())
    passed = {name for name, item in bench.items() if not fia.code_problems(item["gt_code"])}
    with_pv = {name for name, item in bench.items() if "daily_pv.h5" in item["gt_code"]}
    assert passed == with_pv and len(passed) >= 8


# ---------- the isolated run ----------


def test_factor_runs_apart_and_gives_float_values(tmp_path):
    pv = tmp_path / "dados" / "daily_pv.h5"
    data = write_daily_pv(pv)
    values = fia.run_factor(MOMENTUM, pv, tmp_path / "work")
    assert values.index.names == ["datetime", "instrument"]
    assert values.dtype == "float64"
    close = data["$close"].unstack("instrument")
    expected = (close / close.shift(5) - 1).stack()
    assert np.allclose(values.loc[expected.index], expected)
    assert list((tmp_path / "work").iterdir()) == []  # the folder of the run is gone


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ('    raise ValueError("falhou de propósito")', "o código falhou"),
        ('    df[["$close", "$open"]].to_hdf("result.h5", key="data")\n    return', "tem 2 colunas"),
        ('    df.reset_index()[["$close"]].to_hdf("result.h5", key="data")\n    return', "o índice de result.h5"),
        ('    (df["$close"] * np.nan).to_hdf("result.h5", key="data")\n    return', "nenhum valor"),
        ("    return", "não gravou result.h5"),
    ],
)
def test_factor_failures_are_explained(tmp_path, body, reason):
    pv = tmp_path / "daily_pv.h5"
    write_daily_pv(pv, days=30, names=3)
    source = MOMENTUM.replace('    close = df["$close"]', body + '\n    close = df["$close"]', 1)
    with pytest.raises(fia.FactorError, match=reason):
        fia.run_factor(source, pv, tmp_path / "work")


def test_slow_factor_is_stopped(tmp_path):
    pv = tmp_path / "daily_pv.h5"
    write_daily_pv(pv, days=30, names=3)
    source = MOMENTUM.replace('    close = df["$close"]', '    while True:\n        pass\n    close = df["$close"]')
    with pytest.raises(fia.FactorError, match="passou de 2 s"):
        fia.run_factor(source, pv, tmp_path / "work", seconds=2)


def test_sklearn_may_be_used_but_not_its_file_parts():
    model = MOMENTUM.replace("import numpy as np", "import numpy as np\nfrom sklearn.linear_model import Ridge")
    assert fia.code_problems(model) == []
    assert fia.code_problems(MOMENTUM.replace("import numpy as np", "from sklearn import datasets")) != []
    assert fia.code_problems(MOMENTUM.replace("import numpy as np", "import sklearn.datasets")) != []
    assert fia.code_problems(MOMENTUM.replace("import numpy as np", "import joblib")) != []


FAKE_GENERATE = r"""
import json, os
from pathlib import Path
Path(os.environ["FAKE_CONTADOR"]).open("a").write("x\n")
Path("daily_pv_all.h5").write_bytes(b"h5")
Path("daily_pv_debug.h5").write_bytes(b"debug")
names = ("RD_MARKET_PROVIDER_URI", "RD_MARKET_REGION", "RD_MARKET_QLIB_MARKET", "RD_MARKET_THREADS",
         "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
         "VECLIB_MAXIMUM_THREADS", "GROQ_API_KEY")
Path("ambiente.json").write_text(json.dumps({name: os.environ.get(name) for name in names}))
"""


def test_daily_pv_stamp_tracks_the_generator_market_and_provider_state(tmp_path, monkeypatch):
    provider = tmp_path / "provedor"
    write_calendar(provider, business_days("2020-01-01", "2020-01-03"))
    (provider / "features/AAA").mkdir(parents=True)
    close = provider / "features/AAA/close.day.bin"
    close.write_bytes(b"\x00\x00\x00\x00")
    (provider / "instruments").mkdir()
    members = provider / "instruments/sp500.txt"
    members.write_text("AAA\t2020-01-01\t2020-01-03\n")
    (provider / "_sources").mkdir()
    build_id = provider / "_sources/build_id.txt"
    build_id.write_text("id1\n")
    generator = tmp_path / "generate.py"
    generator.write_text(FAKE_GENERATE)
    monkeypatch.setattr(fia, "GENERATE", generator)
    counter = tmp_path / "execucoes"
    monkeypatch.setenv("FAKE_CONTADOR", str(counter))
    monkeypatch.setenv("GROQ_API_KEY", "gsk-de-fora")
    monkeypatch.setenv("RD_MARKET_THREADS", "3")
    folder = tmp_path / "fatores"

    def builds() -> int:
        return len(counter.read_text().splitlines()) if counter.exists() else 0

    target = fia.build_daily_pv(provider, folder, python=sys.executable, market="sp500")
    assert target.is_file() and builds() == 1
    env = json.loads((folder / "ambiente.json").read_text())
    assert env["RD_MARKET_THREADS"] == env["OMP_NUM_THREADS"] == env["NUMEXPR_NUM_THREADS"] == "3"
    assert env["VECLIB_MAXIMUM_THREADS"] == "3" and env["GROQ_API_KEY"] is None
    assert fia.build_daily_pv(provider, folder, python=sys.executable, market="sp500") == target and builds() == 1
    fia.build_daily_pv(provider, folder, python=sys.executable, market="nasdaq100")
    assert builds() == 2  # another market
    write_calendar(provider, business_days("2020-01-01", "2020-01-06"))
    fia.build_daily_pv(provider, folder, python=sys.executable, market="nasdaq100")
    assert builds() == 3  # the calendar changed
    members.write_text("AAA\t2020-01-01\t2020-01-06\nBBB\t2020-01-02\t2020-01-06\n")
    fia.build_daily_pv(provider, folder, python=sys.executable, market="nasdaq100")
    assert builds() == 4  # the members changed
    build_id.write_text("id2\n")
    fia.build_daily_pv(provider, folder, python=sys.executable, market="nasdaq100")
    assert builds() == 5  # the build changed
    close.write_bytes(b"\x00\x00\x00\x00\x00\x00")
    fia.build_daily_pv(provider, folder, python=sys.executable, market="nasdaq100")
    assert builds() == 6  # the data changed
    generator.write_text(FAKE_GENERATE + "\n# nova versao\n")
    fia.build_daily_pv(provider, folder, python=sys.executable, market="nasdaq100")
    assert builds() == 7  # the generator changed


def test_one_refused_factor_leaves_the_others_in(tmp_path, monkeypatch):
    pv = tmp_path / "dados" / "daily_pv.h5"
    data = write_daily_pv(pv)
    provider = write_calendar(
        tmp_path / "provedor", sorted({d.date() for d in data.index.get_level_values("datetime")})
    )
    monkeypatch.setattr(fia, "build_daily_pv", lambda provider, folder, python=None, market="sp500": pv)
    sources = {"IA1_bom": MOMENTUM, "IA1_ruim": MOMENTUM.replace("import numpy as np", "import os")}
    frame, dropped = fia.compute_each(sources, provider, tmp_path / "work")
    assert list(frame.columns) == [("feature", "IA1_bom")]
    assert list(dropped) == ["IA1_ruim"] and "importa os" in dropped["IA1_ruim"]
    with pytest.raises(fia.FactorError, match="IA1_ruim: código recusado"):
        fia.compute(sources, provider, tmp_path / "work")
    assert fia.compute_each({"IA1_ruim": sources["IA1_ruim"]}, provider, tmp_path / "work")[0] is None


def test_refused_code_never_runs(tmp_path):
    with pytest.raises(fia.FactorError, match="código recusado: importa os"):
        fia.run_factor(MOMENTUM.replace("import numpy as np", "import os"), tmp_path / "nada.h5", tmp_path)


def test_factor_that_reads_the_future_is_caught(tmp_path):
    pv = tmp_path / "dados" / "daily_pv.h5"
    write_daily_pv(pv)
    days = sorted(set(pd.read_hdf(pv).index.get_level_values("datetime")))
    cut = days[-40].date()
    stopped = fia.truncate_daily_pv(pv, cut, tmp_path / "cortado")
    assert pd.read_hdf(stopped).index.get_level_values("datetime").max().date() == cut
    assert not stat.S_IMODE(stopped.stat().st_mode) & 0o222  # read only
    for source, same in ((MOMENTUM, True), (LOOKAHEAD, False), (LOOKAHEAD_1, False)):
        full = fia.run_factor(source, pv, tmp_path / "work")
        before = fia.run_factor(source, stopped, tmp_path / "work")
        ok, share = juiz.same_before_cut(full, before, cut)
        assert ok is same, share
    # and a factor with no value on the last day is refused for the ranking
    values = fia.run_factor(LOOKAHEAD, pv, tmp_path / "work")
    with pytest.raises(fia.FactorError, match="têm valor no último dia"):
        fia.check_last_day(values, 25, days[-1])


def test_same_before_cut_includes_the_cut_day():
    """A factor that looks one day ahead only differs on the cut day itself; the window must include it."""
    days = pd.bdate_range("2025-01-01", periods=40)
    index = pd.MultiIndex.from_product([days, ["A", "B"]], names=["datetime", "instrument"])
    full = pd.Series(np.arange(len(index), dtype="float64"), index=index)
    cut = days[-10].date()
    altered = full.copy()
    altered.loc[full.index.get_level_values("datetime") == days[-10]] += 1.0
    ok, share = juiz.same_before_cut(full, altered, cut)
    assert not ok and share < juiz.LOOKAHEAD_SHARE
    assert juiz.same_before_cut(full, full, cut)[0]


def test_ranking_long_short_is_disjoint_and_weights_are_valid():
    scores = pd.Series([-0.1, -0.5, -0.2, -0.4, -0.3], index=list("ABCDE"))
    picks, sides, weights = modelo.long_short(scores, 5)
    assert list(picks.index) == ["A", "C", "E", "D", "B"]
    assert sides == ["compra", "compra", "compra", "venda", "venda"]  # not the sign of the score
    assert len(set(picks.index)) == 5 and len(picks) == 5
    assert float(weights.sum()) == pytest.approx(1.0) and (weights >= 0).all()
    picks, sides, weights = modelo.long_short(scores, 4)
    assert len(picks) == 4 and sides.count("compra") == 2 and sides.count("venda") == 2
    assert not set(picks.index[:2]) & set(picks.index[2:])
    # fewer names than topk: no duplicates and no missing names
    few = scores.iloc[:3]
    picks, sides, weights = modelo.long_short(few, 20)
    assert sorted(picks.index) == ["A", "B", "C"] and len(picks) == 3
    assert sides.count("compra") == 2 and sides.count("venda") == 1
    # a zero score sum falls back to equal, finite weights
    zero = pd.Series([0.0, 0.0, 0.0], index=list("XYZ"))
    picks, sides, weights = modelo.long_short(zero, 4)
    assert np.isfinite(weights).all() and weights.tolist() == pytest.approx([1 / 3] * 3)


def test_modelo_qlib_config_keeps_external_env_and_limits_threads(tmp_path, monkeypatch):
    provider = write_calendar(tmp_path / "provedor", business_days("2020-01-01", "2020-01-10"))
    project = Path(__file__).resolve().parents[3]
    monkeypatch.setenv("RD_MARKET_THREADS", "3")
    monkeypatch.setenv("ALGUMA_EXTERNA", "sim")
    monkeypatch.setenv("RD_MARKET_TOPK", "999")
    periods = [
        date(2010, 1, 1),
        date(2018, 12, 31),
        date(2019, 1, 1),
        date(2019, 6, 30),
        date(2019, 7, 1),
        date(2020, 1, 10),
    ]
    env, config = modelo.qlib_config(project, "us-sp500", provider, periods, {"RET5": "$close/Ref($close, 5) - 1"})
    assert env["RD_MARKET_THREADS"] == "3" and env["ALGUMA_EXTERNA"] == "sim"
    assert env["RD_MARKET_TOPK"] == "50"  # the market rules replace values from the parent (999)
    for name in modelo.THREAD_VARS:
        assert env[name] == "3"
    assert config["task"]["model"]["kwargs"]["num_threads"] == 3
    monkeypatch.delenv("RD_MARKET_THREADS")
    assert modelo.market_threads() == 2


# ---------- the copy of the data up to the cut ----------


def write_bin(path, start, values):
    path.parent.mkdir(parents=True, exist_ok=True)
    np.hstack([[start], values]).astype("<f4").tofile(path)


def test_cut_provider_keeps_nothing_after_the_day(tmp_path):
    source = write_calendar(tmp_path / "fonte", business_days("2020-01-01", "2020-01-14"))  # 10 days
    write_bin(source / "features/aaa/close.day.bin", 0, np.arange(10.0))
    write_bin(source / "features/bbb/close.day.bin", 3, np.arange(3.0, 10.0))
    write_bin(source / "features/ccc/close.day.bin", 8, np.array([8.0, 9.0]))  # starts after the cut
    (source / "instruments").mkdir()
    (source / "instruments/sp500.txt").write_text(
        "AAA\t2020-01-01\t2020-01-14\nBBB\t2020-01-06\t2020-01-10\nCCC\t2020-01-13\t2020-01-14\n"
    )
    (source / "_sources").mkdir()
    (source / "_sources/cutover.txt").write_text("2020-01-03\n2020-01-13\n")
    day = date(2020, 1, 8)  # the sixth trading day
    target = tmp_path / "corte"
    kept = corte.cut_provider(source, target, day)
    assert kept == {"dias": 6, "ultimo_dia": "2020-01-08", "acoes": 2, "arquivos": 2}
    assert (target / "calendars/day.txt").read_text().split()[-1] == "2020-01-08"
    assert np.fromfile(target / "features/aaa/close.day.bin", dtype="<f4").tolist() == [0, 0, 1, 2, 3, 4, 5]
    assert np.fromfile(target / "features/bbb/close.day.bin", dtype="<f4").tolist() == [3, 3, 4, 5]
    assert not (target / "features/ccc").exists()
    assert (
        target / "instruments/sp500.txt"
    ).read_text() == "AAA\t2020-01-01\t2020-01-08\nBBB\t2020-01-06\t2020-01-08\n"
    assert (target / "_sources/cutover.txt").read_text() == "2020-01-03\n"
    assert corte.is_current(target, source, day) and not corte.is_current(target, source, date(2020, 1, 9))
    assert len((source / "calendars/day.txt").read_text().split()) == 10  # the source is untouched
    for outside in (date(2019, 12, 31), date(2020, 1, 14)):
        with pytest.raises(ValueError, match="não corta os dados"):
            corte.cut_provider(source, tmp_path / "outro", outside)


# ---------- the judge ----------


def test_judge_dates():
    days = business_days("2008-12-29", "2026-11-30")
    cut = juiz.cut_day(days)
    assert cut == date(2025, 11, 28) and cut <= days[-1] - timedelta(days=365)
    first, last = juiz.holdout_window(days, cut)
    assert first == date(2025, 12, 1) and last == days[-12]
    periods = juiz.research_periods(days, cut)
    train, valid, test = periods["treino"], periods["validacao"], periods["teste"]
    assert train == (date(2008, 12, 29), date(2021, 11, 28))
    assert train[1] < valid[0] <= valid[1] < test[0] <= test[1] < cut
    assert test[1] == date(2025, 11, 27)
    assert juiz.observation_window(days, days[-100]) is None
    window = juiz.observation_window(days, days[-200])
    assert window == (days[-199], days[-199 + juiz.OBSERVATION_DAYS - 1])
    with pytest.raises(ValueError):
        juiz.research_periods(business_days("2010-01-01", "2014-06-30"), date(2013, 6, 28), first=date(2010, 1, 1))
    assert juiz._year_shift(date(2024, 2, 29), -2) == date(2022, 2, 28)


def test_block_t_and_the_verdict():
    blocks = pd.Series([1.0] * 10 + [2.0] * 10 + [3.0] * 10 + [float("nan")])
    t, n = juiz.block_t(blocks)
    assert n == 3 and t == pytest.approx(2 * 3**0.5)
    assert juiz.block_t(pd.Series([1.0] * 15))[1] == 1
    days = pd.bdate_range("2025-01-01", periods=130)
    rng = np.random.default_rng(1)
    base = pd.Series(0.02 + rng.normal(0, 0.01, 130), index=days)
    better = base + 0.03 + rng.normal(0, 0.005, 130)
    top = pd.Series(0.001, index=days)
    result = juiz.verdict(base, better, top, top + 0.001)
    assert result["passou"] and result["numeros"]["blocos"] == 13 and result["versao_das_regras"] == 1
    worse_top = juiz.verdict(base, better, top, top - 0.001)
    assert not worse_top["passou"] and not worse_top["regras"]["K3_top20_nao_piora"]
    short = juiz.verdict(base.iloc[:100], better.iloc[:100], top, top)
    assert not short["regras"]["K2_ganha_do_modelo_em_uso"]  # 10 blocks, fewer than 12
    swings = np.tile(np.r_[np.full(10, 0.01), np.full(10, -0.01)], 7)[:130]  # block means +0.01, -0.01, ...
    no_gain = juiz.verdict(base, base + swings, top, top)
    assert not no_gain["regras"]["K2_ganha_do_modelo_em_uso"] and no_gain["numeros"]["t_da_diferenca"] < 1
    negative = juiz.verdict(base - 0.1, base - 0.1 + 0.03, top, top)
    assert not negative["regras"]["K1_ic_positivo"]


def test_rank_ic_and_top_excess():
    index = pd.MultiIndex.from_product([pd.bdate_range("2025-01-01", periods=3), range(25)], names=["datetime", "i"])
    labels = pd.Series(np.tile(np.arange(25.0), 3), index=index)
    assert juiz.daily_rank_ic(labels, labels).tolist() == pytest.approx([1.0] * 3)
    assert juiz.daily_rank_ic(-labels, labels).tolist() == pytest.approx([-1.0] * 3)
    assert juiz.daily_top_excess(labels, labels).tolist() == pytest.approx([14.5 - 12.0] * 3)
    few = labels[labels.index.get_level_values("i") < 10]  # fewer than 20 names a day: no IC
    assert juiz.daily_rank_ic(few, few).empty


# ---------- the keys ----------


class Answer:
    def __init__(self, body, status=200):
        self.status, self.body = status, json.dumps(body).encode()

    def read(self, *_):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def refuse(code):
    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, code, "recusado", {}, io.BytesIO(b"{}"))

    return opener


def test_keys_are_files_only_you_read_and_nvidia_comes_first(tmp_path, monkeypatch):
    monkeypatch.setenv("RD_CHAVES", str(tmp_path / "chaves"))
    assert chaves.available() == [] and chaves.read("groq") is None
    chaves.save("nvidia", "  nv-123 \n")
    chaves.save("groq", "gsk-456")
    assert chaves.read("nvidia") == "nv-123" and chaves.available() == ["nvidia", "groq"]
    assert stat.S_IMODE((tmp_path / "chaves/groq").stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "chaves").stat().st_mode) == 0o700
    (tmp_path / "chaves/groq").write_text("\n")
    assert chaves.available() == ["nvidia"]


def test_key_checks_without_network():
    seen = []

    def groq(request, timeout):
        seen.append(request)
        return Answer({"data": [{"id": chaves.GROQ_CHAT}, {"id": "outro"}]})

    assert chaves.check("groq", "gsk-x", groq)[0] is True
    assert seen[0].get_header("Authorization") == "Bearer gsk-x"
    assert seen[0].get_header("User-agent") == "rd-bot/1.0"  # nothing about the user
    assert chaves.check("groq", "gsk-x", lambda r, timeout: Answer({"data": [{"id": "outro"}]}))[0] is False
    assert chaves.check("groq", "gsk-x", refuse(401))[0] is False
    assert chaves.check("groq", "gsk-x", refuse(429))[0] is True
    assert chaves.check("nvidia", "nv-x", refuse(403))[0] is False

    def offline(request, timeout):
        raise urllib.error.URLError("sem rede")

    assert chaves.check("groq", "gsk-x", offline)[0] is None
    asked = []

    def nvidia(request, timeout):
        model = json.loads(request.data)["model"]
        asked.append(model)
        if model == chaves.NVIDIA_CHAT[0]:
            raise urllib.error.HTTPError(request.full_url, 404, "fora", {}, io.BytesIO(b"{}"))
        return Answer({"choices": []})

    ok, sentence = chaves.check("nvidia", "nv-x", nvidia)
    assert ok is True and chaves.NVIDIA_CHAT[1] in sentence and asked == list(chaves.NVIDIA_CHAT[:2])
    assert chaves.check("nvidia", "nv-x", refuse(404))[0] is False


def test_saving_a_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RD_CHAVES", str(tmp_path))
    monkeypatch.setattr(chaves.getpass, "getpass", lambda prompt: "nv-bom")
    monkeypatch.setattr(chaves, "check", lambda name, key: (False, "a NVIDIA recusou a chave (HTTP 401)"))
    assert chaves.main(["gravar", "nvidia"]) == 1 and chaves.read("nvidia") is None
    monkeypatch.setattr(chaves, "check", lambda name, key: (True, "a NVIDIA aceitou a chave"))
    assert chaves.main(["gravar", "nvidia"]) == 0 and chaves.read("nvidia") == "nv-bom"
    monkeypatch.setattr(chaves.getpass, "getpass", lambda prompt: "com espaco")
    assert chaves.main(["gravar", "groq"]) == 1 and chaves.read("groq") is None
    assert chaves.main(["ver"]) == 0
    out = capsys.readouterr().out
    assert "nv-bom" not in out and "Ordem da pesquisa: NVIDIA" in out
    assert chaves.main(["apagar", "nvidia"]) == 0 and chaves.available() == []


def test_no_key_of_another_project_is_passed_on():
    env = {
        "PATH": "/usr/bin",
        "HOME": "/home/x",
        "HTTPS_PROXY": "http://proxy:3128",
        "CHAT_MODEL": "x",
        "RDCICLO_CHAVE_NO_PROXY": "nao",
        "GROQ_API_KEY": "gsk-de-outro-projeto",
        "OPENAI_API_KEY": "sk",
        "OPENAI_API_BASE": "http://x",
        "NVIDIA_NIM_API_KEY": "nv",
        "LITELLM_PROXY_API_KEY": "l",
        "HF_TOKEN": "h",
        "AWS_SECRET_ACCESS_KEY": "a",
        "MY_PASSWORD": "p",
    }
    assert sorted(chaves.without_keys(env)) == ["CHAT_MODEL", "HOME", "HTTPS_PROXY", "PATH", "RDCICLO_CHAVE_NO_PROXY"]


# ---------- the research: providers and hand-over ----------

PERIODS = {
    "treino": (date(2008, 12, 29), date(2021, 11, 28)),
    "validacao": (date(2021, 11, 29), date(2023, 11, 28)),
    "teste": (date(2023, 11, 29), date(2025, 11, 27)),
}


def test_provider_values():
    groq = pia.provider_values("groq", "gsk-x", PERIODS, chaves.GROQ_CHAT, None)
    assert groq["CHAT_MODEL"] == "groq/openai/gpt-oss-120b" and groq["GROQ_API_KEY"] == "gsk-x"
    assert groq["RDCICLO_TESTE_FIM"] == "2025-11-27" and groq["RDCICLO_ESPERAR_LIMITE_DIARIO"] == "nao"
    assert "NVIDIA_NIM_API_KEY" not in groq and groq["QLIB_QUANT_ACTION_SELECTION"] == "factor"
    nvidia = pia.provider_values("nvidia", "nv-x", PERIODS, chaves.NVIDIA_CHAT[0], "nvidia/emb", ("truncate",))
    assert nvidia["CHAT_MODEL"] == f"nvidia_nim/{chaves.NVIDIA_CHAT[0]}" and nvidia["NVIDIA_NIM_API_KEY"] == "nv-x"
    assert nvidia["EMBEDDING_MODEL"] == "litellm_proxy/rdciclo-nvidia/nvidia/emb"
    assert nvidia["RDCICLO_EMB_TRUNCATE"] == "nenhum" and "RDCICLO_EMB_INPUT_TYPE" not in nvidia
    assert nvidia["RDCICLO_JANELA_TOKENS"] == "262144" and "GROQ_API_KEY" not in nvidia
    # every NVIDIA request asks for the whole output room; Groq counts it against the minute's tokens, so not there
    assert nvidia["CHAT_MAX_TOKENS"] == nvidia["RDCICLO_SAIDA_TOKENS"] == "16384" and "CHAT_MAX_TOKENS" not in groq


def test_benchmark_reaches(tmp_path):
    (tmp_path / "calendars").mkdir()
    (tmp_path / "calendars/day.txt").write_text("2020-11-09\n2020-11-10\n2020-11-11\n2025-11-27\n")
    for symbol, start, closes in (("spy", 0, 2), ("^gspc", 1, 3)):
        (tmp_path / "features" / symbol).mkdir(parents=True)
        np.array([start, *range(closes)], "<f4").tofile(tmp_path / "features" / symbol / "close.day.bin")
    # SPY stops at 2020-11-10, as on the bot's computer: the research falls back to ^GSPC
    assert not pia.benchmark_reaches(tmp_path, "spy", "2025-11-27")
    assert pia.benchmark_reaches(tmp_path, "spy", "2020-11-10")
    assert pia.benchmark_reaches(tmp_path, "^gspc", "2025-11-27")
    assert not pia.benchmark_reaches(tmp_path, "^ndx", "2025-11-27")


def test_choose_models(monkeypatch):
    import sondar_nvidia as sn

    monkeypatch.setattr(chaves, "check", lambda name, key: (False, "recusou"))
    assert pia.choose_models("groq", "k") == (None, None, (), "recusou")
    monkeypatch.setattr(chaves, "check", lambda name, key: (True, "aceitou"))
    assert pia.choose_models("groq", "k")[:3] == (chaves.GROQ_CHAT, None, ())
    monkeypatch.setattr(sn, "testar_conversa", lambda base, key, model: {"passou": model == sn.CONVERSA[1]})
    monkeypatch.setattr(
        sn, "testar_embeddings", lambda base, key, model: {"passou": True, "parametros_recusados": ["truncate"]}
    )
    chat, embedding, refused, _ = pia.choose_models("nvidia", "k")
    assert (chat, embedding, refused) == (sn.CONVERSA[1], sn.CANDIDATOS[0], ("truncate",))
    monkeypatch.setattr(sn, "testar_conversa", lambda base, key, model: {"modelo": model, "passou": False})
    waits, logged = [], []
    monkeypatch.setattr(pia.time, "sleep", waits.append)
    monkeypatch.setattr(pia, "log", logged.append)
    assert pia.choose_models("nvidia", "k")[0] is None
    # down at the start (2026-12-06 08:00): tried 3 times, 10 min apart, and each failure is in the log
    assert waits == [600, 600] and sum("teste do modelo" in line for line in logged) == 3 * len(sn.CONVERSA)
    # a refused key ends at once, without waiting
    waits.clear()
    monkeypatch.setattr(chaves, "check", lambda name, key: (False, "recusou"))
    assert pia.choose_models("nvidia", "k") == (None, None, (), "recusou") and waits == []
    # passes on the second try
    tries = iter([False] * len(sn.CONVERSA) + [True])
    monkeypatch.setattr(chaves, "check", lambda name, key: (True, "aceitou"))
    monkeypatch.setattr(sn, "testar_conversa", lambda base, key, model: {"modelo": model, "passou": next(tries)})
    assert pia.choose_models("nvidia", "k")[0] == sn.CONVERSA[0] and waits == [600]


def test_probe_note():
    record = {
        "modelo": "m",
        "testes": {"a_responde_com_a_chave": True, "d_codigo_em_ate_120_s": False},
        "a_responde": {"http": 200},
        "c_codigo": {"http": 200, "segundos": 250.0, "finish_reason": "stop"},
    }
    assert pia._probe_note(record) == "m: falhou d_codigo_em_ate_120_s (c_codigo 250.0 s, fim stop)"
    record["a_responde"] = {"http": 503, "aviso": "upstream busy"}
    assert "a_responde http 503 upstream busy" in pia._probe_note(record)


@pytest.mark.parametrize(
    ("kind", "done", "step"),
    [
        ("ok", 30, "fim"),
        ("limite_diario", 10, "proximo"),
        ("chave", 0, "proximo"),
        ("413", 4, "proximo"),
        ("falha", 2, "proximo"),
        ("embeddings", 0, "proximo"),
        ("tempo", 5, "fim"),
        ("custo", 5, "fim"),
        ("interrompida", 5, "fim"),
        ("memoria", 5, "fim"),
    ],
)
def test_what_comes_after_a_provider_stops(kind, done, step):
    assert pia.next_step({"tipo": kind}, 30, done) == step


def test_stop_kinds(tmp_path):
    assert pia._stop_kind(tmp_path, 0, None) == "ok"
    assert pia._stop_kind(tmp_path, 1, None) == "falha"
    assert pia._stop_kind(tmp_path, -15, "a rodada passou do tempo máximo de 9 segundos") == "tempo"
    assert pia._stop_kind(tmp_path, -15, "o custo acumulado (US$ 6.00) passou do teto de US$ 5.00") == "custo"
    for name, kind in (("parada_diaria.json", "limite_diario"), ("parada_autorizacao.json", "chave")):
        (tmp_path / name).write_text("{}")
        assert pia._stop_kind(tmp_path, -15, "x") == kind
    (tmp_path / "parada_413.json").write_text("{}")
    assert pia._stop_kind(tmp_path, -15, "x") == "413"
    memory_dir = tmp_path / "memoria"
    memory_dir.mkdir()
    (memory_dir / pia.MEMORY_MARKER).write_text("{}")
    assert pia._stop_kind(memory_dir, -15, "x") == "memoria"


FAKE_RDAGENT = r"""
import json, os, sys, time
names = [n for n in os.environ if "KEY" in n or n.startswith(("LITELLM", "CHAT_", "EMBEDDING", "PYTHON"))]
json.dump({n: os.environ[n] for n in names}, open("ambiente.json", "w"))
json.dump(sys.argv[1:], open("argumentos.json", "w"))
print("Log: " + os.path.join(os.getcwd(), "log"), flush=True)
if os.environ.get("FALSO") == "diario":
    open("parada_diaria.json", "w").write("{}")
    print("RDCICLO_PARADA_DIARIA: o limite de tokens por dia foi atingido", flush=True)
    time.sleep(30)
"""


def fake_rdagent(monkeypatch):
    real = subprocess.Popen

    def popen(command, **kwargs):
        return real([sys.executable, "-c", FAKE_RDAGENT, *command[2:]], **kwargs)

    monkeypatch.setattr(pia, "memory_problem", lambda values=None: None)
    monkeypatch.setattr(pia.subprocess, "Popen", popen)
    monkeypatch.setattr(pia, "finished_loops", lambda log_dir: 3 if log_dir else 0)


def test_memory_guard_reads_meminfo_and_keeps_a_floor(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 4000000 kB\nMemAvailable: 2048000 kB\nSwapFree: 524288 kB\n")
    assert pia.read_meminfo(str(meminfo)) == {"MemAvailable": 2000, "SwapFree": 512}
    assert pia.read_meminfo(str(tmp_path / "nao_existe")) == {}
    assert pia.memory_problem({"MemAvailable": 2000, "SwapFree": 512}) is None
    assert "memória" in pia.memory_problem({"MemAvailable": 100, "SwapFree": 512})
    assert "swap" in pia.memory_problem({"MemAvailable": 2000, "SwapFree": 10})
    assert pia.memory_problem({}) is None


def test_memory_precheck_stops_the_part_before_starting_rdagent(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(pia, "memory_problem", lambda values=None: "memória livre baixa: 50 MB (mínimo 512 MB)")
    monkeypatch.setattr(pia.subprocess, "Popen", lambda *a, **k: started.append(a) or pytest.fail("iniciou"))
    folder = tmp_path / "rodada"
    part = pia.run_part("groq", {"CHAT_MODEL": "groq/x"}, 7, tmp_path / "dados", tmp_path / "raiz", folder)
    assert part["tipo"] == "memoria" and "memória" in part["motivo"] and started == []
    marker = json.loads((folder / pia.MEMORY_MARKER).read_text())
    assert "memória" in marker["motivo"] and "memoria_mb" in marker


def test_memory_watch_stops_a_silent_run_and_leaves_the_marker(tmp_path, monkeypatch):
    import ciclo

    calls = []

    def low_at_second_check(values=None):
        calls.append(1)
        if len(calls) >= 2:
            return "memória livre baixa: 50 MB (mínimo 512 MB)"
        return None

    monkeypatch.setattr(pia, "memory_problem", low_at_second_check)
    monkeypatch.setattr(ciclo, "INTERVALO_MEMORIA", 0.05)
    real = subprocess.Popen

    def silent(command, **kwargs):
        return real([sys.executable, "-c", "import time; time.sleep(30)"], **kwargs)

    monkeypatch.setattr(pia.subprocess, "Popen", silent)
    values = pia.provider_values("groq", "gsk-x", PERIODS, chaves.GROQ_CHAT, None)
    values["EMBEDDING_MODEL"] = "sem-embeddings"  # no local server in this test
    folder = tmp_path / "rodada"
    part = pia.run_part("groq", values, 7, tmp_path / "dados", tmp_path / "raiz", folder)
    assert part["tipo"] == "memoria" and "memória" in part["motivo"] and part["codigo"] != 0
    assert (folder / pia.MEMORY_MARKER).is_file()


def test_a_research_part_with_a_fake_rdagent(tmp_path, monkeypatch):
    fake_rdagent(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-de-outro-projeto")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-de-outro-projeto")
    values = pia.provider_values("groq", "gsk-do-bot", PERIODS, chaves.GROQ_CHAT, None)
    folder = tmp_path / "rodada_groq"
    part = pia.run_part("groq", values, 7, tmp_path / "dados", tmp_path / "raiz", folder)
    assert part["tipo"] == "ok" and part["ciclos"] == 3 and part["log"] == str(folder / "log")
    env = json.loads((folder / "ambiente.json").read_text())
    assert env["GROQ_API_KEY"] == "gsk-do-bot" and "OPENAI_API_KEY" not in env
    assert env["PYTHONUNBUFFERED"] == "1"  # the "Log:" line reaches saida.log even when the run is stopped
    assert env["LITELLM_PROXY_API_BASE"].startswith("http://127.0.0.1:")  # the local embeddings server
    assert str(pia.RESEARCH) in env["PYTHONPATH"]
    arguments = json.loads((folder / "argumentos.json").read_text())
    assert arguments[arguments.index("--loop-n") + 1] == "7"
    assert arguments[arguments.index("--test-end") + 1] == "2025-11-27"
    assert arguments[arguments.index("--provider-uri") + 1] == str(tmp_path / "dados")
    monkeypatch.setenv("FALSO", "diario")
    stopped = pia.run_part("groq", values, 7, tmp_path / "dados", tmp_path / "raiz", tmp_path / "rodada_2")
    assert stopped["tipo"] == "limite_diario" and "limite de tokens por dia" in stopped["motivo"]
    nvidia = pia.provider_values("nvidia", "nv-do-bot", PERIODS, chaves.NVIDIA_CHAT[0], None)
    monkeypatch.delenv("FALSO")
    pia.run_part("nvidia", nvidia, 4, tmp_path / "dados", tmp_path / "raiz", tmp_path / "rodada_nv")
    env = json.loads((tmp_path / "rodada_nv/ambiente.json").read_text())
    assert env["NVIDIA_NIM_API_KEY"] == "nv-do-bot" and "GROQ_API_KEY" not in env


# ---------- candidates, the judge's record and the bridge to the ranking ----------


@pytest.fixture
def bot(tmp_path, monkeypatch):
    """The bot's folders in tmp_path, with data in use that runs from 2008-12-29 to 2026-11-30."""
    monkeypatch.setattr(pia, "AI", tmp_path / "ia")
    active = write_calendar(tmp_path / "us_data_2026", business_days("2008-12-29", "2026-11-30"))
    (active / "features").mkdir()
    (active / "instruments").mkdir()
    (active / "instruments/sp500.txt").write_text("AAA\t2008-12-29\t2026-11-30\n")
    monkeypatch.setattr(pia, "ACTIVE", active)
    monkeypatch.setenv("RD_CHAVES", str(tmp_path / "chaves"))
    return tmp_path


def factor(name, source=MOMENTUM, loop=1):
    return {"nome": name, "codigo": source, "ciclo": loop, "hipotese": f"hipótese de {name}"}


META = {"dados_da_ia_ate": "2025-11-28", "congelado_em_dados_ate": "2026-11-30"}


def test_freeze_keeps_the_code_and_its_digest(bot):
    first = pia.freeze([factor("momentum_5"), factor("momentum 5")], dict(META))
    assert first["id"] == f"{date.today()}_001" and first["status"] == "congelado"
    columns = [f["coluna"] for f in first["fatores"]]
    assert columns == ["IA1_momentum_5", "IA1_momentum_5_"]
    saved = bot / "ia/candidatos" / first["id"]
    assert (saved / "IA1_momentum_5.py").read_text() == MOMENTUM
    assert fia.factor_sources(bot / "ia", first) == {"IA1_momentum_5": MOMENTUM, "IA1_momentum_5_": MOMENTUM}
    many = pia.freeze([factor(f"f{i}") for i in range(12)], dict(META))
    assert many["id"].endswith("_002") and len(many["fatores"]) == juiz.MAX_FACTORS_PER_CANDIDATE
    assert many["fatores_deixados_de_fora"] == 2 and many["fatores"][0]["coluna"] == "IA2_f0"
    (saved / "IA1_momentum_5.py").write_text(MOMENTUM + "\n# mudou\n")
    with pytest.raises(fia.FactorError, match="mudou depois de congelado"):
        fia.factor_sources(bot / "ia", first)
    events = (bot / "ia/historico.csv").read_text().splitlines()
    assert events[0] == "quando,evento,candidato,detalhe" and len(events) == 3


class FakeJudge:
    """Stands in for the judge's models: returns the verdicts the test asks for."""

    answers = {}
    base_notes = []

    def rule_a(self, candidate):
        return self._answer("A")

    def rule_b(self, candidate):
        return self._answer("B")

    def _answer(self, rule):
        answer = FakeJudge.answers[rule]
        if isinstance(answer, Exception):
            raise answer
        return answer


def verdict(passed, failing=()):
    rules = {
        name: name not in failing for name in ("K1_ic_positivo", "K2_ganha_do_modelo_em_uso", "K3_top20_nao_piora")
    }
    figures = {"ic_em_uso": 0.02, "ic_com_candidato": 0.03, "t_da_diferenca": 2.5, "blocos": 20}
    figures |= {"top20_em_uso": 0.001, "top20_com_candidato": 0.002}
    return {"passou": passed, "regras": rules, "numeros": figures, "versao_das_regras": 1}


def test_a_candidate_is_promoted_only_after_both_rules(bot, monkeypatch):
    monkeypatch.setattr(pia, "Judge", FakeJudge)
    meta = dict(META, congelado_em_dados_ate="2026-03-02")  # 190 trading days before the last one
    candidate = pia.freeze([factor("momentum_5")], meta)
    FakeJudge.answers = {"A": verdict(True), "B": verdict(True)}
    assert "regra A -> em_observacao" in pia.judge_waiting(only=candidate)[0]
    assert fia.approved(bot / "ia") == []
    assert "regra B -> aprovado" in pia.judge_waiting()[0]
    assert [c["id"] for c in fia.approved(bot / "ia")] == [candidate["id"]]
    assert pia.judge_waiting() == []  # nothing waits any more


def test_rule_b_waits_for_six_months_of_new_data(bot, monkeypatch):
    monkeypatch.setattr(pia, "Judge", FakeJudge)
    candidate = pia.freeze([factor("momentum_5")], dict(META))
    FakeJudge.answers = {"A": verdict(True), "B": AssertionError("rule B is not due yet")}
    pia.judge_waiting()
    assert pia.judge_waiting() == []
    assert fia.candidates(bot / "ia")[0]["status"] == "em_observacao" and candidate["id"]


def test_failed_rules_and_failing_judges(bot, monkeypatch):
    monkeypatch.setattr(pia, "Judge", FakeJudge)
    pia.freeze([factor("a")], dict(META))
    FakeJudge.answers = {"A": verdict(False, failing=("K2_ganha_do_modelo_em_uso",))}
    pia.judge_waiting()
    failed = fia.candidates(bot / "ia")[0]
    assert failed["status"] == "reprovado" and failed["motivo"] == "não passou em K2_ganha_do_modelo_em_uso"
    pia.freeze([factor("b")], dict(META))
    FakeJudge.answers = {"A": RuntimeError("sem memória")}
    for attempt in range(1, pia.JUDGE_ATTEMPTS + 1):
        sentence = pia.judge_waiting()[0]
        assert "o juiz falhou na regra A (RuntimeError: sem memória)" in sentence
        second = fia.candidates(bot / "ia")[1]
        assert second["tentativas_do_juiz"] == attempt
    assert sentence.endswith("; reprovado")
    assert second["status"] == "reprovado" and "falhou 3 vezes" in second["motivo"]
    # a factor that fails fails the same way next week: rejected at once, with the reason
    pia.freeze([factor("c")], dict(META))
    FakeJudge.answers = {"A": fia.FactorError("IA3_c: só 0 de 500 ações têm valor no último dia (2026-11-30)")}
    monkeypatch.setattr(FakeJudge, "base_notes", ["candidato 2026-01-01_001 fora: o código falhou"])
    sentences = pia.judge_waiting()
    assert sentences[0] == "Aviso: candidato 2026-01-01_001 fora: o código falhou"
    assert sentences[1].endswith("regra A -> reprovado (IA3_c: só 0 de 500 ações têm valor no último dia (2026-11-30))")
    third = fia.candidates(bot / "ia")[2]
    assert third["status"] == "reprovado" and third["tentativas_do_juiz"] == 0 and "último dia" in third["motivo"]


def test_the_judged_candidate_keeps_only_the_factors_that_work(bot, monkeypatch):
    monkeypatch.setattr(pia, "Judge", FakeJudge)
    pia.freeze([factor("bom"), factor("ruim")], dict(META))
    out = [{"coluna": "IA1_ruim", "motivo": "código recusado: importa os"}]
    FakeJudge.answers = {"A": {**verdict(True), "fatores_fora": out}}
    sentences = pia.judge_waiting()
    assert sentences[0].endswith("fora sozinhos: IA1_ruim (código recusado: importa os)")
    assert "regra A -> em_observacao" in sentences[1]
    judged = fia.candidates(bot / "ia")[0]
    assert [f["coluna"] for f in judged["fatores"]] == ["IA1_bom"]
    assert judged["fatores_fora"][0]["coluna"] == "IA1_ruim" and "importa os" in judged["fatores_fora"][0]["motivo"]
    assert "fatores_fora" not in judged["regra_A"]
    assert list(fia.factor_sources(bot / "ia", judged)) == ["IA1_bom"]  # rule B and the ranking use only this one


def test_only_a_candidate_refused_without_figures_is_judged_again(bot, monkeypatch):
    monkeypatch.setattr(pia, "Judge", FakeJudge)
    refused = pia.freeze([factor("a")], dict(META))
    FakeJudge.answers = {"A": fia.FactorError("IA1_a: código recusado: importa sklearn.linear_model")}
    assert "reprovado" in pia.judge_waiting()[0]
    FakeJudge.answers = {"A": verdict(True)}
    assert "regra A -> em_observacao" in pia.rejudge(refused["id"])[0]
    assert fia.candidates(bot / "ia")[0]["status"] == "em_observacao"
    assert "não pode" in pia.rejudge(refused["id"])[0]  # not refused
    on_figures = pia.freeze([factor("b")], dict(META))
    FakeJudge.answers = {"A": verdict(False, failing=("K2_ganha_do_modelo_em_uso",))}
    pia.judge_waiting()
    FakeJudge.answers = {"A": verdict(True)}
    assert "já tem números" in pia.rejudge(on_figures["id"])[0]
    assert fia.candidates(bot / "ia")[1]["status"] == "reprovado"
    assert "não encontrado" in pia.rejudge("2000-01-01_001")[0]
    assert "rejulgar" in (bot / "ia/historico.csv").read_text()


def test_the_ranking_gets_the_approved_factors_or_nothing(bot, monkeypatch):
    pv = bot / "fatores" / "daily_pv.h5"
    data = write_daily_pv(pv)
    provider = write_calendar(bot / "provedor", sorted({d.date() for d in data.index.get_level_values("datetime")}))
    monkeypatch.setattr(fia, "build_daily_pv", lambda provider, folder, python=None, market="sp500": pv)
    ai, work = bot / "ia", bot / "work"
    assert fia.para_o_ranking(ai, provider, work) == (None, "")  # nothing approved: the ranking as it was
    candidate = pia.freeze([factor("momentum_5")], dict(META))
    fia.approve(ai, candidate["id"])
    path, note = fia.para_o_ranking(ai, provider, work)
    frame = pd.read_parquet(path)
    assert list(frame.columns) == [("feature", "IA1_momentum_5")] and frame.index.names == ["datetime", "instrument"]
    assert frame.dtypes.iloc[0] == "float64" and fia.colunas(path) == 1 and "IA1_momentum_5" in note
    monkeypatch.setenv("RD_IA", "nao")
    assert fia.para_o_ranking(ai, provider, work)[0] is None
    monkeypatch.delenv("RD_IA")
    (ai / "DESLIGAR").touch()
    assert "desligados" in fia.para_o_ranking(ai, provider, work)[1]
    (ai / "DESLIGAR").unlink()
    second = pia.freeze([factor("momentum_5", source=MOMENTUM.replace("shift(5)", "shift(6)"))], dict(META))
    fia.approve(ai, second["id"])
    assert fia.colunas(fia.para_o_ranking(ai, provider, work)[0]) == 2
    code = ai / "candidatos" / candidate["id"] / "IA1_momentum_5.py"
    code.write_text(LOOKAHEAD)  # changed after it was frozen: that candidate is left out, the other stays
    path, note = fia.para_o_ranking(ai, provider, work)
    assert list(pd.read_parquet(path).columns) == [("feature", "IA2_momentum_5")]
    assert note.startswith("fatores da IA no ranking: 1 (IA2_momentum_5) | AVISO: candidato") and "mudou" in note
    (ai / "candidatos" / second["id"] / "IA2_momentum_5.py").unlink()  # gone: nothing is left
    path, note = fia.para_o_ranking(ai, provider, work)
    assert path is None and note.startswith("AVISO: fatores da IA ignorados hoje") and "sumiu" in note


# ---------- the weekly job ----------


def test_research_without_any_key_calls_nothing(bot):
    lines = pia.research(30, "auto")
    assert lines[0].startswith("Sem chave de IA gravada") and not (bot / "ia/dados").exists()


def test_nvidia_first_then_groq_with_the_loops_left(bot, monkeypatch):
    chaves.save("nvidia", "nv-x")
    chaves.save("groq", "gsk-x")
    monkeypatch.setattr(pia, "choose_models", lambda name, key: ("modelo-" + name, None, (), f"{name} ok"))
    asked = []

    def run_part(name, values, loops, provider, root, folder, seconds):
        asked.append((name, loops, values["CHAT_MODEL"]))
        first = name == "nvidia"
        return {
            "fornecedor": name,
            "modelo": values["CHAT_MODEL"],
            "tipo": "limite_diario" if first else "ok",
            "motivo": "o limite de tokens por dia foi atingido" if first else "",
            "ciclos": 12 if first else 18,
            "minutos": 1,
            "log": str(folder / "log"),
        }

    monkeypatch.setattr(pia, "run_part", run_part)
    monkeypatch.setattr(pia, "accepted_factors", lambda logs: [factor("momentum_5")])
    monkeypatch.setattr(pia, "judge_waiting", lambda only=None: [f"juiz de {only['id']}"])
    lines = pia.research(30, "auto")
    assert asked == [("nvidia", 30, "nvidia_nim/modelo-nvidia"), ("groq", 18, "groq/modelo-groq")]
    candidate = fia.candidates(bot / "ia")[0]
    assert candidate["fornecedores"] == ["nvidia", "groq"] and candidate["ciclos_feitos"] == 30
    assert candidate["dados_da_ia_ate"] == "2025-11-28" and candidate["congelado_em_dados_ate"] == "2026-11-30"
    assert lines[-1] == f"juiz de {candidate['id']}"
    assert not (bot / "ia/dados/ate_2025-11-28").exists()  # tidied after the research; cut again next week


def test_a_refused_nvidia_key_goes_straight_to_groq_and_time_ends_it(bot, monkeypatch):
    chaves.save("nvidia", "nv-x")
    chaves.save("groq", "gsk-x")
    monkeypatch.setattr(
        pia, "choose_models", lambda name, key: (None, None, (), "recusou") if name == "nvidia" else ("m", None, (), "")
    )
    asked = []

    def run_part(name, values, loops, provider, root, folder, seconds):
        asked.append((name, loops))
        return {"fornecedor": name, "modelo": "m", "tipo": "tempo", "motivo": "tempo", "ciclos": 0, "minutos": 1}

    monkeypatch.setattr(pia, "run_part", run_part)
    lines = pia.research(30, "auto")
    assert asked == [("groq", 30)] and lines[0] == "NVIDIA não foi usado: recusou."
    assert lines[-1] == "Nenhum fator foi aceito pelo ciclo: nada para o juiz."


def test_a_memory_stop_ends_the_week_without_another_provider_or_the_judge(bot, monkeypatch):
    chaves.save("nvidia", "nv-x")
    chaves.save("groq", "gsk-x")
    monkeypatch.setattr(pia, "choose_models", lambda name, key: ("m", None, (), ""))
    asked = []

    def run_part(name, values, loops, provider, root, folder, seconds):
        asked.append(name)
        return {
            "fornecedor": name,
            "modelo": "m",
            "tipo": "memoria",
            "motivo": "a pesquisa parou por falta de memória: memória livre baixa",
            "ciclos": 0,
            "minutos": 0,
            "log": None,
        }

    monkeypatch.setattr(pia, "run_part", run_part)
    monkeypatch.setattr(pia, "judge_waiting", lambda only=None: pytest.fail("nao devia julgar"))
    lines = pia.research(30, "auto")
    assert asked == ["nvidia"] and any("falta de memória" in line for line in lines)
    assert lines[-1] == "A pesquisa parou por falta de memória: nada foi congelado nem julgado nesta semana."


def test_one_time_limit_for_the_whole_week(bot, monkeypatch):
    chaves.save("nvidia", "nv-x")
    chaves.save("groq", "gsk-x")
    monkeypatch.setattr(pia, "choose_models", lambda name, key: ("m", None, (), ""))
    monkeypatch.setattr(pia, "MAX_SECONDS", 3600)
    clock = [0.0]
    monkeypatch.setattr(pia, "time", types.SimpleNamespace(time=lambda: clock[0]))
    given = []

    def run_part(name, values, loops, provider, root, folder, seconds):
        given.append((name, seconds))
        clock[0] += 2000  # the first provider stops at its limit after 2000 s: 1600 s left, less than half an hour
        return {
            "fornecedor": name,
            "modelo": "m",
            "tipo": "limite_diario",
            "motivo": "limite",
            "ciclos": 5,
            "minutos": 33,
        }

    monkeypatch.setattr(pia, "run_part", run_part)
    lines = pia.research(30, "auto")
    assert given == [("nvidia", 3600)] and "Groq não foi usado: o tempo máximo da pesquisa acabou." in lines


def test_pause_and_the_line_of_candidates(bot, monkeypatch):
    monkeypatch.chdir(bot)
    monkeypatch.setenv("WORKSPACE_PATH", "x")
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "x")
    monkeypatch.setattr(pia, "judge_waiting", lambda only=None: [])
    called = []
    monkeypatch.setattr(pia, "research", lambda loops, choice: called.append(loops) or ["pesquisou"])
    (bot / "ia").mkdir()
    (bot / "ia/PAUSAR").touch()
    assert pia.main([]) == 0 and called == []
    assert "Pesquisa pausada" in (bot / "ia/resumo.txt").read_text()
    (bot / "ia/PAUSAR").unlink()
    for name in "abc":
        candidate = pia.freeze([factor(name)], dict(META))
        fia.save_candidate(bot / "ia", dict(candidate, status="em_observacao"))
    pia.main([])
    assert called == [] and "Já há 3 candidatos em observação" in (bot / "ia/resumo.txt").read_text()
    (bot / "ia/work/dados").mkdir(parents=True, exist_ok=True)
    (bot / "ia/work/dados/daily_pv.h5").touch()
    (bot / "ia/work/candidato.parquet").touch()
    assert pia.main(["--so-juiz"]) == 0 and called == []
    assert sorted(path.name for path in (bot / "ia/work").iterdir()) == []  # the judge's copies are gone


def test_simulation_calls_no_provider(bot, monkeypatch, capsys):
    monkeypatch.chdir(bot)
    monkeypatch.setenv("WORKSPACE_PATH", "x")
    monkeypatch.setenv("MLFLOW_ALLOW_FILE_STORE", "x")
    monkeypatch.setattr(chaves, "check", lambda name, key: pytest.fail("a provider was called"))
    assert pia.main(["--simular"]) == 0
    out = capsys.readouterr().out
    assert "nenhum fornecedor foi chamado" in out and "A IA veria até 2025-11-28" in out


def test_tidy_keeps_the_newest_logs(bot):
    root = bot / "ia/pesquisa"
    market = root / "mercados/us-sp500"
    for name in ("workspace/x", "cache/y"):
        (market / name).mkdir(parents=True)
    for day in range(1, 7):
        (market / f"log/2026-01-0{day}").mkdir(parents=True)
    for day in range(1, 11):
        (root / f"rodadas/2026-01-{day:02d}_groq").mkdir(parents=True)
    (bot / "ia/dados/ate_x").mkdir(parents=True)
    pia.tidy(root)
    assert not (market / "workspace").exists() and not (market / "cache").exists()
    assert sorted(p.name for p in (market / "log").iterdir()) == [f"2026-01-0{d}" for d in range(3, 7)]
    assert len(list((root / "rodadas").iterdir())) == 2 * pia.KEEP_RUN_LOGS
    assert not (bot / "ia/dados").exists()


def test_loop_budget_counts_the_whole_windows_task(monkeypatch):
    monkeypatch.delenv("RD_IA_INICIO", raising=False)
    assert pia.loop_budget(1000.0) == min(pia.MAX_SECONDS, pia.TASK_SECONDS - pia.RESERVE_SECONDS)
    assert pia.MAX_SECONDS == 48 * 3600 and pia.TASK_SECONDS == 72 * 3600
    # 4 h waiting for the 10:00 update: the loop still gets its 48 h, within the 72 h of the task
    monkeypatch.setenv("RD_IA_INICIO", "0")
    assert pia.loop_budget(4 * 3600.0) == 48 * 3600
    # started 30 h ago: the task ends before Windows stops it, with 1.5 h kept to freeze and judge
    assert pia.loop_budget(30 * 3600.0) == 72 * 3600 - 5400 - 30 * 3600
    assert pia.loop_budget(80 * 3600.0) == 0.0
    monkeypatch.setenv("RD_IA_INICIO", "nada")
    assert pia.loop_budget(5.0) == min(pia.MAX_SECONDS, pia.TASK_SECONDS - pia.RESERVE_SECONDS)


def test_the_log_folder_is_found_without_the_log_line(tmp_path):
    import os
    import time

    old, new = tmp_path / "mercados/a/log/2026-01-01", tmp_path / "mercados/a/log/2026-12-06"
    for folder, when in ((old, 1000.0), (new, time.time())):
        folder.mkdir(parents=True)
        (folder / "run.json").write_text("{}")
        os.utime(folder / "run.json", (when, when))
    (tmp_path / "saida.log").write_text("Market: us-sp500\n")  # stopped before the buffered "Log:" line was written
    assert pia._log_dir(tmp_path / "saida.log") is None
    assert pia._newest_log(tmp_path, time.time() - 60) == new
    assert pia._newest_log(tmp_path, time.time() + 60) is None


@pytest.mark.parametrize(("sign", "code"), [(signal.SIGINT, 130), (signal.SIGTERM, 143)])
def test_an_interrupted_research_is_not_logged_as_a_success(tmp_path, sign, code):
    fake = tmp_path / "python"
    fake.write_text("#!/usr/bin/env bash\nsleep 30\n")
    fake.chmod(0o755)
    env = {**os.environ, "RD_PYTHON": str(fake), "RD_ESTADO": str(tmp_path / "estado")}
    script = Path(__file__).resolve().parents[1] / "pesquisa_ia.sh"
    run = subprocess.Popen([str(script)], env=env, stdout=subprocess.PIPE, start_new_session=True)
    log = tmp_path / "estado" / "pesquisa_ia.log"
    for _ in range(100):
        if "inicio" in (log.read_text() if log.exists() else ""):
            break
        time.sleep(0.1)
    time.sleep(0.5)
    os.killpg(run.pid, sign)
    shown = run.communicate(timeout=20)[0].decode()
    assert run.returncode == code
    assert f"fim rc={code}" in log.read_text()
    assert "nao deu certo" in shown
