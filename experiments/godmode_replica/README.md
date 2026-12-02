# godmode_replica: independent replication of the survivorship result

Written before opening `experiments/godmode/README.md`, `experiments/godmode/resultados/` or any script of
`experiments/godmode/scripts/` other than `dl.py` and `lib.py`. The comparison section at the end was added afterwards.

Own code (`scripts/`): `r_names.py` (rename table), `r_dl.py` (Yahoo download), `r_build.py` (panels, membership,
masks), `r_model.py` (yearly walk-forward, calling only `features/label/stack/fit_predict` of the pre-registered
`lib.py`), `r_sim.py` (the robot, with unit tests), `r_report.py` (tables).

## Data notes

- 988 tickers requested from Yahoo; 279 returned 404 and about 30 more came back with no bars. PIT coverage on June 30
  (members with a close / members in the file): 2016 407/505, 2020 457/505, 2023 479/503, 2026 497/503. The members
  without data are mostly delisted companies, so the PIT universe here is still survivorship-biased, only less.
- Volume is Yahoo's volume as given (not divided by the dividend factor).
- TODAY: 493 of the 503 tickers of `sp500_atual.txt` (at least 750 closes from 2009), eligible with a close and 252 closes.
- The rename rule of `FUNDACAO.md` ("only when the old ticker has no Yahoo series of its own") lets through Yahoo
  series of **another security that reused the ticker**. My first run (`resultados/v1_com_series_alheias/`) had nine:
  PARA, BBT, EP, CPWR, GENZ, KG, SII, SUN, CCU (see `FOREIGN` in `r_names.py`). Only PARA matters in the test years:
  Yahoo's `PARA` is Parabolic Technologies, a penny stock with reverse splits and daily moves of 25% to 90%, sitting in
  the index mask from 2022-02 to 2025-08 in place of Paramount Global. I found it through my own list of worst tickers,
  before seeing the other session's numbers. The final run drops the nine series (BBT then maps to TFC).

## Results (final run, foreign series dropped)

| universe | period | robot annual | Sharpe | max DD | universe EW annual | top-20 excess, 10 sessions | rank IC | trades |
|---|---|---|---|---|---|---|---|---|
| TODAY | 2016-2019 | +16.7% | 1.38 | -14.8% | +19.2% | +0.82% | 0.022 | 794 |
| TODAY | 2020-2026 | +11.4% | 0.68 | -41.6% | +17.0% | +0.91% | 0.015 | 1459 |
| PIT | 2016-2019 | +5.9% | 0.60 | -11.7% | +14.3% | +0.31% | 0.007 | 963 |
| PIT | 2020-2026 | +0.9% | 0.14 | -29.1% | +12.6% | +0.12% | 0.009 | 1640 |

Trades by exit reason (term / off list / stop intraday / stop gap): TODAY 2016-19 496/284/11/3; TODAY 2020-26
796/603/45/15; PIT 2016-19 380/571/11/1; PIT 2020-26 665/924/35/16.

First run, with the foreign series: PIT 2016-2019 +4.8% (Sharpe 0.52, DD -16.6%); PIT 2020-2026 **-5.2%** (Sharpe
-0.23, DD -49.9%), top-20 excess 0.00%, IC 0.011. PARA alone: 47 trades, -22.5% of starting equity, most of them 20%
stops. Same scores with PARA masked and nothing retrained: -0.6% a year (`resultados/isolamento_PARA.json`).

PIT 2020-2026, final run: worst 15 tickers in `resultados/replica_pit_piores15.csv`; 27.5% of the trades (451 of 1640)
were in tickers no longer in the index, with total P&L +4.5% of starting equity against +2.7% for the rest.

## Reading, before the comparison

- The gap between universes is real and large in my code: about 10 to 11 points a year in both periods, and the
  top-20 selection edge falls from about 0.9% to about 0.1-0.3% per 10 sessions.
- On PIT the robot is roughly flat in 2020-2026 (+0.9% a year, -0.6% to -5.2% in the variants above), far below the
  universe's own equal weight (+12.6%). Whether it "loses money" depends on one bad Yahoo series and is within the
  known noise of this 5-slot robot; that it has no edge is solid.
