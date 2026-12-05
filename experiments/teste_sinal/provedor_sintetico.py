"""A small synthetic US Qlib provider, only to check teste_sinal.py end to end where the real data is missing.

    python provedor_sintetico.py PASTA [--sinal 0.0]

80 codes from 2009-06 to 2026-12-04, with members joining and leaving the sp500 universe and one code whose prices
stop in 2018 (a delisting). With --sinal > 0, the next 10-day return leans on the last 20-day return, so the test
must find a positive IC; with 0 it must not.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("pasta", type=Path)
parser.add_argument("--sinal", type=float, default=0.0)
args = parser.parse_args()
root = args.pasta
rng = np.random.default_rng(7)
days = pd.bdate_range("2009-06-01", "2026-12-04")
n_days, n_codes = len(days), 80
(root / "calendars").mkdir(parents=True, exist_ok=True)
(root / "instruments").mkdir(exist_ok=True)
(root / "calendars/day.txt").write_text("\n".join(d.strftime("%Y-%m-%d") for d in days) + "\n")

noise = rng.normal(0.0003, 0.018, size=(n_days, n_codes))
returns = noise.copy()
for t in range(21, n_days):
    momentum = np.log1p(returns[t - 20 : t]).sum(axis=0)
    returns[t] += args.sinal * (momentum - momentum.mean()) / 10
close = 50 * np.exp(np.cumsum(np.log1p(returns), axis=0))
volume = rng.lognormal(14, 0.4, size=(n_days, n_codes))

all_rows, sp_rows = [], []
for i in range(n_codes):
    code = f"S{i:03d}"
    last = n_days - 1 if i != 5 else days.get_loc(pd.Timestamp("2018-06-29"))
    c = close[: last + 1, i]
    o = c * (1 + rng.normal(0, 0.003, len(c)))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.005, len(c))))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.005, len(c))))
    fields = {"open": o, "high": h, "low": l, "close": c, "volume": volume[: last + 1, i],
              "factor": np.ones(len(c)), "change": np.r_[np.nan, c[1:] / c[:-1] - 1]}
    folder = root / "features" / code.lower()
    folder.mkdir(parents=True, exist_ok=True)
    for name, values in fields.items():
        np.r_[0, values].astype("<f4").tofile(folder / f"{name}.day.bin")
    start, end = days[0].strftime("%Y-%m-%d"), days[last].strftime("%Y-%m-%d")
    all_rows.append(f"{code}\t{start}\t{end}")
    if i % 10 == 3:  # joins in 2015
        sp_rows.append(f"{code}\t2015-03-02\t{end}")
    elif i % 10 == 7:  # leaves in 2020, comes back in 2023
        sp_rows.append(f"{code}\t{start}\t2020-06-30")
        sp_rows.append(f"{code}\t2023-01-03\t{end}")
    else:
        sp_rows.append(f"{code}\t{start}\t{end}")
(root / "instruments/all.txt").write_text("\n".join(all_rows) + "\n")
(root / "instruments/sp500.txt").write_text("\n".join(sp_rows) + "\n")
print(f"{n_codes} codes, {n_days} days in {root}")
