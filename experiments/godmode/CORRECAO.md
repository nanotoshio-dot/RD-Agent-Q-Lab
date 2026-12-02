# Correction 1: another company's prices inside the point-in-time universe

Written on 2026-12-02 by the parent session, after the first full run of the plan. The plan (`plano.json`) does not change.

## What was found

An independent replication (branch `claude/godmode-replica`, `experiments/godmode_replica/README.md`) rebuilt the universe with its own code and found the bug. Read its README before starting: it says how each case was identified.

Yahoo reuses tickers. The replication reports that `build.py` accepts a ticker's Yahoo series whenever it has a close inside the member span, so nine member spans carried the prices of another security. Confirm this in the code before changing it:

| Ticker | Yahoo's series today | The index member it stood in for |
|---|---|---|
| PARA | Parabolic Technologies | Paramount Global, 2022-02 to 2025-08 |
| BBT | Beacon Financial | BB&T, whose history is under TFC |
| EP | Empire Petroleum | El Paso |
| CPWR | Ocean Thermal Energy | Compuware |
| GENZ | VanEck Digital Native Economy ETF | Genzyme |
| KG | Kestrel Group | King Pharmaceuticals |
| SII | Sprott | Smith International |
| SUN | Sunoco LP | Sunoco Inc. |
| CCU | Compania Cervecerias Unidas | Clear Channel |

Only PARA falls in 2020-2026. It is a penny stock with reverse splits and daily moves of 25% to 90%. In the replication the ML robot traded it 47 times and lost about 22% of its starting equity on it, mostly through 20% stops. With PARA masked, the same robot goes from about -5% a year to about flat. The other eight fall in the development years.

## What to fix

1. **Drop the nine series** from the panels, every universe and the training rows. Their member spans then have no prices, except BBT's, which maps to TFC as a rename.
2. **Screen every member span for more cases**, and save the screen as `resultados/triagem_series.csv`. For each member span with prices, compute inside the span:
   - the median daily dollar volume (adjusted close x adjusted volume);
   - the number of sessions with an absolute daily return above 40%;
   - the number of sessions with a nominal close below USD 1;
   - Yahoo's `longName` or `shortName` and first trade date from the raw JSON's meta, when present.
   
   Drop a span whose median daily dollar volume is below USD 5 million, and list it with the reason. Do not drop on the other two counts alone; list those spans as suspects in the README.
3. **Merge the two 2026 renames** the first README noted: BK to BNY and MMC to MRSH.
4. **Add a test** that fails if any of the nine tickers has a price inside its old member span, and a test for the dollar-volume rule on a hand-made panel.

## What to rerun

Everything from the build: panels, universes, signals (retrained, since the training rows change), the seed distance, the selection, the holdout and the information-only parts. Follow `plano.json`'s `execution.order` again, including the commit and push of the new `resultados/selecao.json` before any holdout number is computed.

The first run's holdout numbers have been seen. The selection rule is mechanical and the fix is a data error found independently, so the rerun stands as the result. Say in the README that it is a second look.

## Additions from the audit of the first run

A second audit checked the first run against the plan. It found the selection and the verdicts executed as written. It asked for these additions, none of which changes a rule:

1. **Save what the criteria are computed from:** the 100 Sharpe values of each random-ranking null, and the metrics of every draw of the finalists and C0, as `resultados/nulo_sharpes.csv` and `resultados/holdout_por_sorteio.csv`.
2. **A turnover-matched null, for information only.** The plan's null redraws its ranking every 10 sessions, so it trades far more than a slow finalist and pays more costs. Also run 100 nulls that redraw every N sessions, with N the finalist's own mean sessions held, and report the finalist's place in both.
3. **Report the 10th to 90th percentile over draws** for Sharpe and max drawdown too, not only for the annual return.
4. **Say how close each selection decision was** when a threshold was cleared or missed by less than 0.02 of Sharpe or by one matched pair.

## How to report

- Move the first run's outputs to `resultados/v1_com_series_alheias/` and leave them in the repository.
- Rewrite `README.md` in the same short plain Portuguese, leading with the corrected result.
- Add one section, "O que mudou com a correção", with the first run's and the corrected headline numbers side by side: the selection decisions, the finalists, the holdout table and each criterion.
- Name the replication as the source of the finding.
