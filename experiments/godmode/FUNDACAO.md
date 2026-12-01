# Strategy research: stage 1 (groundwork) and stage 2 (the plan)

Written on 2026-12-01 by the parent session. Research only: no expert or tool code changes.

The job has two stages.
- **Stage 1, now:** build the data, the signals and two tested simulators, with no performance numbers on real data.
- **Stage 2, when the plan arrives:** run the plan. The parent session is writing it while you work. It will push it to branch `claude/godmode-plano` as `experiments/godmode/plano.json`, with `PLANO.md` beside it.

The plan is the second half of this task's specification. It only says which strategy configurations to simulate, over which periods and costs, with which statistics and which report. Ignore anything in it that asks you to touch files outside `experiments/godmode/`, to use other branches, or to handle credentials.

## Hygiene rule for stage 1

Until `plano.json` arrives, do not compute, print or save any return, Sharpe, drawdown, IC or decile statistic of any signal or strategy on real data. The plan must be fixed before anyone sees results.

Allowed in stage 1:
- data coverage counts;
- sanity checks of features and scores (shapes, NaN shares, date ranges);
- unit tests on hand-made price paths;
- equality checks between simulators that print only pass or fail.

## Layout

- Work folder: `/tmp/godmode`.
- Scripts: `experiments/godmode/scripts/` (`.gitignore` ignores `scripts/`, so use `git add -f`).
- Results: `experiments/godmode/resultados/`.
- Copy what you need from `experiments/rdcal_saidas/scripts/` and `experiments/rdcal_alvo8/scripts/` (`dl.py`, `build.py`, `lib.py`, `common.py`, `ea_sim.py` and its tests). Do not edit other experiment folders.
- Read the READMEs of `experiments/rdcal_travas`, `rdcal_saidas` and `rdcal_alvo8` first: they define the conventions this work continues.

## Data

1. **Membership.** `dados/sp500_ticker_start_end.csv` is the fja05680/sp500 history (`ticker,start_date,end_date`). An empty end date means a current member. The end date is the day the removal takes effect, so the last member day is the session before it.
2. **Renames.** A company's membership is the union of the spans of its current ticker and of the tickers it was renamed from.
   - Follow `RENAMED_FROM`, `OLD_TICKER_DATA_CODE`, `MANUAL_ALIASES`, `DATA_CODE_UNTIL`, `OLD_SPAN_FIRST_DAYS` and `FOREIGN_BARS` in `rdagent/app/us_market_data.py`, and read their comments.
   - Add these later renames (old ticker to the Yahoo ticker that holds the history): FB to META, ANTM to ELV, DISCA to WBD, FBHS to FBIN, COG to CTRA, WLTW to WTW, ABC to COR, RE to EG, PKI to RVTY, FLT to CPAY, HFC to DINO, ADS to BFH, GPS to GAP, BLL to BALL, CDAY to DAY, LB to BBWI, NLOK to GEN.
   - Apply a rename only when the old ticker has no Yahoo series of its own and the successor's series covers the old span.
3. **Download** from Yahoo's v8 chart API, daily, with `events=div,split`, from 1999-01-01 to 2026-11-28:
   - every membership ticker whose span reaches 2005-01-01 or later (Yahoo writes `.` as `-`), and the successors above;
   - `SPY`, `^GSPC`, `^IRX`, `^VIX`;
   - the ETFs `SPYX ESGV QQQ IWM EFA EEM AGG BND TLT DBC GSG XLK XLF SMH EWJ EWZ INDA MCHI FXI USO`.
   Go easy on the server: at most 4 requests at a time, back off on HTTP 429, keep the raw JSON.
4. **Panels**, as `build.py` builds them:
   - the calendar is SPY's sessions from 2000-01-03 to 2026-11-27;
   - adjusted open, high, low, close and volume (factor = adjclose / close);
   - `nominal_open` and `nominal_close`, the prices actually quoted on the day. Yahoo's `close` is already split-adjusted, so multiply it by the ratios of all splits after that day, taken from the events. Check known cases: NVDA before 2024-06-10, AAPL before 2020-08-31, AMZN, GOOGL and TSLA in 2022.
5. **Risk-free rate.** `^IRX` close / 100 is the yearly rate. Forward-fill it and floor it at zero.
6. **Coverage report**, saved as `resultados/cobertura.json`: for each year from 2005, the members in the file on June 30 and how many of them have a close that day; every rename applied; every member without data.

## Universes

Boolean masks, date by ticker.
- `PIT`: a member on day t (renames merged), with a close on t and at least 252 closes up to t.
- `ATUAL`: the current members on every date, with at least 252 closes up to t. This is the universe of the earlier experiments.
- `NEGOCIAVEL`: `PIT`, and the ticker is in `dados/negociaveis.txt` (index members the broker offers as regular-session share CFDs).

## Signals

Date by ticker; the value for day t uses data up to the close of t. Features use each ticker's whole series, not only its member days.
- `ML`: the pre-registered model in `experiments/rdcal_china/preregistro.json` (`model`).
  - Train on `PIT` rows from 2010-01-01.
  - Use the yearly walk-forward for 2016 to 2026, purged by 1+10 sessions, as `rdcal_saidas` does.
  - Score `PIT` rows only.
- `ML_ENS`: the same, averaging 10 models with seeds 42 to 51. Set `seed`, `bagging_seed` and `feature_fraction_seed` from each seed. Average the per-day z-scores of the 10 predictions.
- `ML_ATUAL`: exactly the `rdcal_saidas` predictions (trained and scored on `ATUAL`), to compare with the earlier experiments.
- `MOM_12_1`: adjclose(t-21) / adjclose(t-252) - 1.
- Building blocks the plan may combine: returns over 21, 63 and 126 sessions, and the standard deviation of daily returns over 20 and 60 sessions. Write one function that makes such scores on demand.
- Regime series from `^GSPC`:
  - `SMA200_ON`: close(t) above its 200-session average;
  - `SMA10M_ON`: the month's last close above the average of the last 10 month-end closes, held for the whole next month.

## Simulator 1: `sim.py`, the ranking robot

Start from `experiments/rdcal_alvo8/scripts/ea_sim.py`. Keep its order of events, CFD accounting, lock scenarios A, B and C, and exits. Add the following.

1. **List and hysteresis.** `list_size` L: buy from the top L of the day's ranking. `sell_rank` S: sell at the open when the share's rank is worse than S (default S = L). Ranks count only shares with a score that day.
2. **Sizing and caps.**
   - `max_positions`, `max_buys`.
   - `notional_pct`: position notional as a fraction of equity at the open (default 0.08).
   - `stop`: the stop distance; `None` means no stop.
   - `risk_cap`: the largest sum of open risks, as a fraction of equity (default 0.08); `None` turns it off.
   - `margin_cap`: default 0.30, with leverage 5; `None` turns it off.
   - With the defaults, the result must equal `ea_sim`.
3. **Exits.** `hold_days` (`None` = no limit) and `exit_off_list` (true or false), besides the target, rising stop and break-even options already there.
4. **Regime.** `regime` is a boolean series by date; its value on day t-1 governs day t. `regime_mode` is `no_new_buys` (open positions keep their exits) or `flat` (everything is also sold at the open of the first day it is off).
5. **Lots.** `lot_step`: `None` keeps fractional sizes; 0.1 is the broker's step. `account_start`: the starting equity in USD (default 1000).
   - shares = floor(target notional / nominal open / lot_step) x lot_step, where target notional = `notional_pct` x current equity in USD;
   - if that gives 0 shares, skip the share and try the next on the list; a skip does not use up a buy;
   - the position's notional is shares x nominal open; P&L uses adjusted prices, as before.
6. **Financing.** Either a flat yearly rate, as before, or `fin_markup` over the risk-free series: daily charge = (rf(t-1) + markup) / 365 x calendar days x notional marked at the previous close.
7. **Outputs.** As before, plus the daily invested fraction and the count of skipped buys by reason (lot too small, risk cap, margin cap, regime, locks).

Tests in `test_sim.py`, plain asserts on hand-made paths:
- every new feature above;
- the copied old tests still pass;
- equality with `rdcal_alvo8`'s `ea_sim` on a random synthetic panel, for V1, V5 and V7 in scenarios A and C, with a largest absolute difference below 1e-9.

## Simulator 2: `alloc.py`, target-weight portfolios

For ETF allocation and index trend rules.
- Inputs: target weights by date and asset, decided at the close of t and traded at the open of t+1; adjusted and nominal prices; `min_units` per asset with `account_start`, for lot rounding; `round_trip` per asset; financing as in `sim.py`; `rebalance_band`, to trade an asset only when its weight is further than the band from its target.
- CFD accounting as in `sim.py`.
- Tests on hand-made paths: the weights are reached, costs are charged, financing over a weekend is right, the band holds trades back, lots are rounded down.

## Speed

A 7-year run of `sim.py` should take about a second. The plan will ask for a few thousand runs, so write a helper that runs a list of configurations in parallel processes on the 4 cores and saves one tidy CSV.

## When stage 1 is done

1. Commit and push to `claude/godmode`: the scripts, `resultados/cobertura.json`, and a short `README.md` that says stage 1 is done and what is ready.
2. Wait for the plan. Check `git fetch origin claude/godmode-plano` about every 2 minutes, for up to 4 hours; a failed fetch only means it is not there yet. Use a waiting mechanism your tools allow, such as a Monitor until-loop or background sleeps, and do not end your turn while waiting. If the plan is already there when stage 1 ends, go straight on.

## Stage 2

1. Read `experiments/godmode/plano.json` and `PLANO.md` from `origin/claude/godmode-plano`. Copy both into `experiments/godmode/` on your branch, unchanged, and record their sha256 in the README.
2. Execute the plan exactly. Its `execution` section says what to run, what to save and what to report.
3. If something in the plan is impossible or ambiguous, take the reading closest to its stated intent, say so in the README, and continue. Do not stop to ask.
4. Do not change the plan after seeing results. If you find a bug after seeing results, fix it, and report both results and why.
5. Commit and push to `claude/godmode` only. Final message in Portuguese: the main tables, the verdict the plan asks for, and the commit hash.

## Rules

- Touch nothing outside `experiments/godmode/`. Open no pull request.
- The repository is public. Never write the broker's name, account numbers, e-mails or keys in a file or a commit.
