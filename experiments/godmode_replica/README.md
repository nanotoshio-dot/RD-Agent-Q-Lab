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

## Comparison with `experiments/godmode` (added after commit fd3feb2)

Opened only now: `godmode/resultados/e2_sobrevivencia.csv`, section 2 of `godmode/README.md`, then `cobertura.json`
and `build.py` to check the PARA point.

| universe | period | godmode annual / max DD | replica, same data handling (first run) | replica, foreign series dropped |
|---|---|---|---|---|
| TODAY | 2016-2019 | +20.8% / -12.2% | +16.7% / -14.8% | +16.7% / -14.8% |
| TODAY | 2020-2026 | +10.6% / -37.1% | +11.4% / -41.6% | +11.4% / -41.6% |
| PIT | 2016-2019 | +6.2% / -14.4% | +4.8% / -16.6% | +5.9% / -11.7% |
| PIT | 2020-2026 | **-8.4% / -56.5%** | **-5.2% / -49.9%** | **+0.9% / -29.1%** |
| gap TODAY minus PIT, 2016-2019 | | 14.6 points | 11.9 | 10.8 |
| gap TODAY minus PIT, 2020-2026 | | 19.0 points | 16.6 | 10.5 |

Trades: godmode 815 / 1437 / 947 / 1636; replica first run 794 / 1459 / 984 / 1669.

Verdict:

1. **Reproduced as computed.** With the same data handling, an independent implementation gives the same signs and
   similar sizes in all four cells, each within the known 5 points a year.
2. **Reproduced in substance: the old gain came from the universe.** The robot earns 10 to 17 points a year less on
   the members of each day than on today's members, in both periods, and falls far below the universe's equal weight.
3. **Not robust: "loses money on PIT in 2020-2026".** About 6 of the lost points a year come from one Yahoo series
   that is not an index member. `PARA` on Yahoo is Parabolic Technologies, which reused Paramount Global's ticker.
   `godmode`'s `cobertura.json` does not list PARA among the members without data, and its `build.py` accepts a
   reused ticker whenever the series has a close inside the member span, so the same series is in its PIT mask from
   2022-02 to 2025-08. Without it the PIT robot is about flat (+0.9% a year retrained, -0.6% with the same scores),
   not at -5% to -8%. I did not rerun `godmode`'s code without PARA.
4. Both PIT universes still miss the delisted members that Yahoo no longer carries (about 48 of 505 in 2020), so the
   true point-in-time result is unknown and could be worse or better than "flat".
5. Any other `godmode` result that uses the PIT mask in 2022-2025 with a volatility- or reversal-seeking signal may
   carry the same PARA trades and deserves a rerun with the nine series of `FOREIGN` (`scripts/r_names.py`) removed.
