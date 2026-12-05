"""Walk-forward test of the calibrated RD ranking model, as pre-registered in PROTOCOLO.md.

    python teste_sinal.py PROVIDER OUTDIR [--first 2012] [--last 2026] [--spy SPY.csv]

PROVIDER is a US Qlib provider built by rdagent.app.us_market_data and approved by tools/rd_mt5/auditar_dados.py.
For each test year it trains modelo.py's model exactly as gerar_sinais.py does (same Qlib config, features, label,
params and 26 trees) on 2010-01-01 .. 15 trading days before the year, scores every point-in-time S&P 500 member
on every trading day of the year, and then measures the daily rank IC and a top-20 portfolio. Scores are cached per
year in OUTDIR/notas, so an interrupted run resumes. SPY (with dividends) comes from Yahoo unless --spy gives a CSV
with columns date,adjclose. Writes CSVs, resumo.json and RELATORIO.md into OUTDIR.
"""

import argparse
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "tools/rd_mt5"))
os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

MARKET = "us-sp500"
UNIVERSE = "sp500"
GAP = 15  # trading days between the end of training and the first test day
HORIZON = 11  # the label reads the close 11 trading days ahead
TOPK = 20
HOLD = 10
COST = 0.001  # per side
FINANCING = 0.078  # CFD financing per year on the held value
BLOCK = 20
BOOT = 2000
NW_LAGS = 20
SEED = 12345
PER_YEAR = 252 / HOLD


def periods_for(year, calendar, last_label_day):
    days = [d for d in calendar if d.year == year and d <= last_label_day]
    if not days:
        return None
    first = calendar.index(days[0])
    train_end = calendar[first - GAP]
    import modelo  # noqa: PLC0415

    return [
        modelo.TRAIN_START,
        train_end,
        train_end + timedelta(days=1),
        calendar[first - 1],
        days[0],
        days[-1],
    ]


def scores_for_year(year, periods, provider, cache):
    path = cache / f"{year}.pkl"
    if path.exists():
        return pd.read_pickle(path)
    import modelo  # noqa: PLC0415
    import qlib  # noqa: PLC0415
    from qlib.utils import init_instance_by_config  # noqa: PLC0415

    from rdagent.utils.qlib import ALPHA20  # noqa: PLC0415

    features = {**ALPHA20, **modelo.EXTRA}
    env, config = modelo.qlib_config(PROJECT, MARKET, provider, periods, features, label=modelo.LABEL)
    qlib.init(provider_uri=str(provider), region=env["RD_MARKET_REGION"], kernels=1, skip_if_reg=True)
    dataset = init_instance_by_config(config["task"]["dataset"])
    booster = modelo.train(dataset)
    if booster.num_trees() != modelo.TREES:
        raise SystemExit(f"{year}: {booster.num_trees()} trees, expected {modelo.TREES}")
    scores = modelo.predict(booster, dataset).rename("score")
    print(f"{year}: train {periods[0]}..{periods[1]}, test {periods[4]}..{periods[5]}, {len(scores)} scores")
    scores.to_pickle(path)
    return scores


def realized(provider, start, end):
    """The label and the close of every S&P member: label point in time, closes for all codes ever listed."""
    import modelo  # noqa: PLC0415
    from qlib.data import D  # noqa: PLC0415

    label = D.features(D.instruments(UNIVERSE), [modelo.LABEL], start_time=start, end_time=end)
    label = label.iloc[:, 0].rename("label")
    if label.index.names[0] != "datetime":
        label = label.swaplevel().sort_index()
    codes = sorted({line.split("\t")[0] for line in (provider / f"instruments/{UNIVERSE}.txt").read_text().split("\n") if line})
    close = D.features(codes, ["$close"], start_time=start, end_time=None).iloc[:, 0]
    close = close.unstack(level=0) if close.index.names[0] != "datetime" else close.unstack(level=1)
    return label, close


def daily_ic(scores, label):
    frame = pd.concat([scores, label], axis=1, join="inner").dropna()
    def ic(group):
        if len(group) < 20 or group["score"].nunique() < 2:
            return np.nan
        return group["score"].rank().corr(group["label"].rank())
    out = frame.groupby(level="datetime").apply(ic).dropna().rename("ic")
    counts = frame.groupby(level="datetime").size().rename("n")
    return pd.concat([out, counts], axis=1, join="inner")


def block_bootstrap_p(series, rng):
    x = np.asarray(series, dtype=float)
    n = len(x)
    centered = x - x.mean()
    starts = rng.integers(0, n, size=(BOOT, int(np.ceil(n / BLOCK))))
    index = (starts[:, :, None] + np.arange(BLOCK)[None, None, :]).reshape(BOOT, -1)[:, :n] % n
    means = centered[index].mean(axis=1)
    return float((means >= x.mean()).mean())


def newey_west_t(series):
    import statsmodels.api as sm  # noqa: PLC0415

    x = np.asarray(series, dtype=float)
    fit = sm.OLS(x, np.ones_like(x)).fit(cov_type="HAC", cov_kwds={"maxlags": NW_LAGS})
    return float(fit.params[0]), float(fit.tvalues[0])


def spy_series(path, start, end):
    if path:
        frame = pd.read_csv(path, parse_dates=["date"]).set_index("date")["adjclose"]
        return frame.sort_index()
    period1 = int(pd.Timestamp(start).timestamp())
    period2 = int((pd.Timestamp(end) + pd.Timedelta(days=2)).timestamp())
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/SPY?interval=1d&events=div%7Csplit"
        f"&includeAdjustedClose=true&period1={period1}&period2={period2}"
    )
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research)"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - fixed https URL
        result = json.loads(response.read())["chart"]["result"][0]
    gmt = result["meta"].get("gmtoffset", 0)
    index = pd.to_datetime(np.array(result["timestamp"]) + gmt, unit="s").normalize()
    series = pd.Series(result["indicators"]["adjclose"][0]["adjclose"], index=index, dtype=float)
    return series[~series.index.duplicated(keep="last")].dropna()


def held_return(close, entry_pos, exit_pos, codes):
    """Close-to-close return of each code; a code without a price at the exit leaves at its last price."""
    window = close.iloc[entry_pos : exit_pos + 1].reindex(columns=codes)
    entry = window.iloc[0]
    last = window.ffill().iloc[-1]
    ret = last / entry - 1
    return ret.fillna(0.0)  # no price at entry: the slot stays in cash


def backtest(scores, close, spy, test_days):
    calendar = list(close.index)
    pos = {d: i for i, d in enumerate(calendar)}
    rows = []
    prev = {"top": None, "ew": None}
    rebalances = [d for d in test_days[::HOLD] if pos[d] + HORIZON < len(calendar)]
    by_day = scores.groupby(level="datetime")
    for day in rebalances:
        day_scores = by_day.get_group(day).droplevel("datetime").dropna()
        entry, exit_ = pos[day] + 1, pos[day] + HORIZON
        top = day_scores.sort_index().sort_values(ascending=False, kind="stable").head(TOPK).index
        row = {"data": day, "entrada": calendar[entry], "saida": calendar[exit_]}
        for name, codes in (("top", list(top)), ("ew", list(day_scores.index))):
            r = held_return(close, entry, exit_, codes)
            w = pd.Series(1 / len(codes), index=codes)
            gross = float((w * r).sum())
            if prev[name] is None:
                traded = 1.0
            else:
                old_w, old_r = prev[name]
                drift = old_w * (1 + old_r)
                drift = drift / drift.sum()
                traded = float(w.sub(drift, fill_value=0).abs().sum())
            prev[name] = (w, r)
            row[f"{name}_bruto"] = gross
            row[f"{name}_giro"] = traded
        spy_entry = spy.asof(calendar[entry])
        spy_exit = spy.asof(calendar[exit_])
        row["spy_bruto"] = spy_exit / spy_entry - 1
        rows.append(row)
    frame = pd.DataFrame(rows).set_index("data")
    financing = FINANCING * HOLD / 252
    for name in ("top", "ew", "spy"):
        if name == "spy":
            cost = pd.Series(0.0, index=frame.index)
            cost.iloc[0] = COST
        else:
            cost = COST * frame[f"{name}_giro"]
        net = (1 - cost) * (1 + frame[f"{name}_bruto"]) - 1
        net.iloc[-1] = (1 + net.iloc[-1]) * (1 - COST) - 1  # the final sale
        frame[f"{name}_liquido"] = net
        frame[f"{name}_liq_cfd"] = net - financing
    return frame


def stats(returns):
    r = np.asarray(returns, dtype=float)
    if len(r) == 0:
        return {"cagr": np.nan, "queda_max": np.nan, "sharpe": np.nan, "n": 0}
    wealth = np.cumprod(1 + r)
    peak = np.maximum.accumulate(np.concatenate([[1.0], wealth]))[1:]
    sd = r.std(ddof=1) if len(r) > 1 else np.nan
    return {
        "cagr": float(wealth[-1] ** (PER_YEAR / len(r)) - 1),
        "queda_max": float((wealth / peak - 1).min()),
        "sharpe": float(r.mean() / sd * np.sqrt(PER_YEAR)) if sd and sd > 0 else np.nan,
        "n": len(r),
    }


def economic_tables(frame):
    columns = [f"{n}_{k}" for k in ("bruto", "liquido", "liq_cfd") for n in ("top", "ew", "spy")]
    groups = {"2012-2019": frame.index.year <= 2019, "2020-2026": frame.index.year >= 2020}
    groups.update({str(y): frame.index.year == y for y in sorted(set(frame.index.year))})
    rows = []
    for group, mask in groups.items():
        for column in columns:
            rows.append({"periodo": group, "serie": column, **stats(frame.loc[mask, column])})
    return pd.DataFrame(rows)


def fmt(x, pct=False, digits=4):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"{x * 100:.1f}%" if pct else f"{x:.{digits}f}"


def report(out, per_year, pooled, verdict, economic, beats):
    protocol = (Path(__file__).with_name("PROTOCOLO.md")).read_text()
    lines = [
        "# Relatório — o modelo calibrado tem sinal fora da amostra?",
        "",
        "## Protocolo (escrito antes do resultado, sem mudança)",
        "",
        protocol.split("\n", 2)[2].strip(),
        "",
        "## Resultado por ano (IC diário de Spearman, fora da amostra)",
        "",
        "| Ano | Dias | Ações/dia | IC médio | p (bootstrap em blocos) | Positivo e p<0,05 |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in per_year.iterrows():
        lines.append(
            f"| {r['ano']} | {r['dias']} | {r['acoes_por_dia']:.0f} | {fmt(r['ic_medio'])} | {fmt(r['p'], digits=3)} "
            f"| {'sim' if r['passa'] else 'não'} |"
        )
    lines += [
        "",
        f"Anos aprovados: **{int(per_year['passa'].sum())} de {len(per_year)}** (precisa de 10 de 15). IC médio agregado "
        f"{fmt(pooled['ic_medio'])}, t de Newey-West ({NW_LAGS} defasagens) = {pooled['t_nw']:.2f} (precisa > 2).",
        "",
        f"## Veredito: **{verdict}**",
        "",
        "## Checagem econômica (informativa) — líquido de 0,10% por lado",
        "",
        "| Período | Série | CAGR | Queda máx. | Sharpe |",
        "|---|---|---|---|---|",
    ]
    names = {"top": "Top-20", "ew": "Peso igual (universo)", "spy": "SPY"}
    for period in ("2012-2019", "2020-2026"):
        for kind, label in (("liquido", "líquido"), ("liq_cfd", "líquido + CFD 7,8%"), ("bruto", "bruto")):
            for n in ("top", "ew", "spy"):
                r = economic[(economic.periodo == period) & (economic.serie == f"{n}_{kind}")].iloc[0]
                lines.append(
                    f"| {period} | {names[n]} ({label}) | {fmt(r.cagr, True)} | {fmt(r.queda_max, True)} "
                    f"| {fmt(r.sharpe, digits=2)} |"
                )
    lines += [
        "",
        f"Top-20 bate o peso igual do universo, líquido de 0,10%, em 2020-2026? **{'sim' if beats else 'não'}**.",
        "Por ano: `economico.csv`. IC diário: `ic_diario.csv`. Por ano: `ic_por_ano.csv`.",
        "",
        "## O que isso quer dizer (para quem não é técnico)",
        "",
    ]
    if verdict == "PASSA":
        lines += [
            "1. A ordem em que o modelo coloca as ações acerta mais do que o acaso, e isso se repetiu na maioria dos anos.",
            "2. O teste usou só dados que o modelo não tinha visto, um ano de cada vez, como seria na vida real.",
            "3. Ter sinal não garante lucro: custos, financiamento do CFD e quedas fortes ainda pesam (tabela acima).",
            "4. O tamanho do sinal é pequeno; ele aparece na média de muitos dias, não em cada operação.",
            "5. Faz sentido seguir em conta demo e comparar com a tabela econômica antes de pensar em dinheiro real.",
        ]
    else:
        lines += [
            "1. O modelo não mostrou, de forma repetida e confiável, que ordena as ações melhor do que o acaso.",
            "2. O teste usou só dados que o modelo não tinha visto, um ano de cada vez, como seria na vida real.",
            "3. Algum ano bom pode ter sido sorte: a regra pedia acerto consistente em pelo menos 10 de 15 anos.",
            "4. Sem sinal comprovado, qualquer lucro do robô depende do mercado subir, não da escolha das ações.",
            "5. Não use dinheiro real com este modelo; se continuar, só em conta demo.",
        ]
    (out / "RELATORIO.md").write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", type=Path)
    parser.add_argument("outdir", type=Path)
    parser.add_argument("--first", type=int, default=2012)
    parser.add_argument("--last", type=int, default=2026)
    parser.add_argument("--spy", type=Path)
    args = parser.parse_args()
    provider = args.provider.expanduser().absolute()
    out = args.outdir.absolute()
    (out / "notas").mkdir(parents=True, exist_ok=True)
    work = out / "trabalho"
    work.mkdir(exist_ok=True)
    os.environ["WORKSPACE_PATH"] = str(work / "rd_ws")
    os.chdir(work)  # Qlib's recorder writes ./mlruns

    calendar = [date.fromisoformat(d) for d in (provider / "calendars/day.txt").read_text().split()]
    last_label_day = calendar[-1 - HORIZON]
    all_scores = []
    for year in range(args.first, args.last + 1):
        periods = periods_for(year, calendar, last_label_day)
        if periods is None:
            continue
        all_scores.append(scores_for_year(year, periods, provider, out / "notas"))
    scores = pd.concat(all_scores).sort_index()
    if scores.index.names[0] != "datetime":
        scores = scores.swaplevel().sort_index()

    import qlib  # noqa: PLC0415

    qlib.init(provider_uri=str(provider), region="us", kernels=1, skip_if_reg=True)
    start = scores.index.get_level_values("datetime").min()
    label, close = realized(provider, start, pd.Timestamp(last_label_day))
    ic = daily_ic(scores, label)
    ic.to_csv(out / "ic_diario.csv")

    rng = np.random.default_rng(SEED)
    rows = []
    for year, part in ic.groupby(ic.index.year):
        p = block_bootstrap_p(part["ic"], rng)
        mean = float(part["ic"].mean())
        rows.append(
            {"ano": year, "dias": len(part), "acoes_por_dia": float(part["n"].mean()), "ic_medio": mean, "p": p,
             "passa": bool(mean > 0 and p < 0.05)}
        )
    per_year = pd.DataFrame(rows)
    mean, t = newey_west_t(ic["ic"])
    pooled = {"ic_medio": mean, "t_nw": t, "dias": len(ic)}
    per_year.to_csv(out / "ic_por_ano.csv", index=False)
    signal = int(per_year["passa"].sum()) >= 10 and mean > 0 and t > 2
    verdict = "PASSA" if signal else "REPROVA"

    test_days = list(scores.index.get_level_values("datetime").unique().sort_values())
    spy = spy_series(args.spy, test_days[0] - pd.Timedelta(days=10), close.index[-1])
    spy.to_csv(out / "spy_adjclose.csv", header=["adjclose"], index_label="date")
    frame = backtest(scores, close, spy, test_days)
    frame.to_csv(out / "carteira_periodos.csv")
    economic = economic_tables(frame)
    economic.to_csv(out / "economico.csv", index=False)
    late = economic[economic.periodo == "2020-2026"].set_index("serie")
    beats = bool(late.loc["top_liquido", "cagr"] > late.loc["ew_liquido", "cagr"])

    summary = {"veredito": verdict, "anos_aprovados": int(per_year["passa"].sum()), "agregado": pooled,
               "top20_bate_peso_igual_liquido_2020_2026": beats}
    (out / "resumo.json").write_text(json.dumps(summary, indent=2))
    report(out, per_year, pooled, verdict, economic, beats)
    print(per_year.to_string(index=False))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
