# Calibration of the MT5 ranking and robot rules, 2026-11-29

Two independent backtests, both pre-registered before the test period was looked at. Everything ran in the cloud.
The data came from Yahoo, and nothing was traded.

## 1. RD ranking and RD_Demo rules (S&P 500)

**Setup**
- **Universe:** 495 current S&P 500 members plus SPY, daily adjusted prices from 2009 to 2026-11-27.
- **Costs:** 0.15% round trip as the base case, 0.40% as stress.

**Reproduction.** The old setup reproduced the earlier result for 2021-2026: −7.8% a year against −9.5% before. Seeds alone move it between −2% and −16%. The conventions were then fixed:
- signal at the close of t, trades at the open of t+1;
- stops intraday, or at the open on a gap;
- the holding period counted in calendar days.

**Selection, using 2016-2019 only**
- **Validation:** two folds, train 2010-2015 to validate 2016-2017, and train 2010-2017 to validate 2018-2019.
- **Model candidates:** 96 in all. Labels of 1, 5 and 10 days, Alpha20 with and without nine extra features, and 8 LightGBM settings. The criterion was mean daily rank IC.
- **Extra features:** returns over 5, 10, 20, 60 and 120 days, 20- and 60-day volatility, distance to the 52-week high, and a 20-day volume z-score.
- **Robot rules:** 60 combinations of the inputs the expert already has: ranking size, maximum positions, holding days and stop. The criterion was net Sharpe on the 2016-2019 out-of-sample predictions.

**Chosen**
- **Label:** 10-day return from the close of t+1, z-scored by day.
- **Features:** Alpha20 plus the extras.
- **LightGBM:** learning rate 0.05, 31 leaves, at least 2000 rows per leaf, `lambda_l2` 10, feature and bagging fraction 0.8. It uses 26 fixed trees and is retrained every year. Validation rank IC was 0.026.
- **Rules:** top 20, 5 positions, 10 buys a day, 10 days, 20% stop. Only the stop differs from the old defaults.

**Test, 2020-01-02 to 2026-11-27, walk-forward with yearly retraining**

| | Cost | Return a year | Sharpe | Max drawdown | Trades a day | Rank IC | t of daily excess vs SPY |
|---|---|---|---|---|---|---|---|
| Calibrated | 0.15% | +30.1% | 0.79 | −66.1% | 0.91 | 0.016 | 1.59 |
| Old baseline | 0.15% | −4.4% | 0.04 | −58.0% | 2.52 | 0.0005 | −1.41 |
| Calibrated | 0.40% | +16.2% | 0.55 | −68.3% | 0.91 | 0.016 | 0.79 |
| Old baseline | 0.40% | −30.4% | −0.86 | −92.4% | 2.52 | 0.0005 | −4.66 |
| SPY with dividends | – | +14.2% | 0.76 | −33.7% | – | – | – |
| Equal-weight universe | – | +17.1% | 0.86 | −38.3% | – | – | – |

**Verdict: did not pass.** It beat SPY and all 100 random portfolios. The random benchmark is weak, though: it redraws the ranking every day and is killed by costs, and even the old baseline beats it. It failed the other two criteria:
- the t-statistic of the daily excess over SPY was 1.59, below the required 2.0;
- the drawdown of −66% was beyond 1.5 times SPY's.

The 2016-2019 Sharpe of 2.1 fell to 0.79 in the test, a sign of selection optimism and survivorship bias.

**Use.** The calibrated model and the 20% stop are now the defaults of `tools/rd_mt5`, for demo accounts only. That is because they did far better than the old setup in the same test. `RD_MODELO=baseline` restores the old model.

## 2. Entry rules for the multi-market expert (RD_Multi)

**Setup**
- **Universe:** 45 instruments: 12 currency pairs, 11 indices, energy, silver and copper, BTC and ETH, and 15 US shares. Gold was left out on purpose.
- **Money management, as in the expert:**
  - risk 2% of 80% of equity per trade, with a 2 x ATR(14) stop and a 1:1 target;
  - at most 10% of the base at risk in total, 30% margin, 2 positions per group and 1 per instrument;
  - a 4% daily stop and a 15% drawdown lock;
  - a signal that does not fit is discarded.
- **Costs:** by asset class, plus overnight financing.
- **Rules:** fixed and not optimised.
  - R1: a 20-day breakout in the direction of SMA50 against SMA200.
  - R2: RSI(2) below 10 or above 90 in the direction of SMA200.
- **Controls:** each rule against 100 random entry runs with the same signal counts.

| 2020-2026, base cost | Return a year | Sharpe | Max drawdown | Hit rate (needed) | Random runs beaten |
|---|---|---|---|---|---|
| R1 trend | −21.0% | −0.96 | −83.4% | 47.3% (52.6%) | 4 of 100 |
| R2 reversal | −11.1% | −0.49 | −57.7% | 49.6% (52.6%) | 43 of 100 |
| SPY buy and hold | +14.0% | 0.75 | −33.7% | – | – |

**Verdict: neither rule passed any of the five criteria, and both also lost in 2010-2019.**
- With a 1:1 target, costs need a hit rate of about 53%.
- R1 loses even with zero cost.
- The 15% lock would have stopped either rule within two years.

The expert is kept for demo testing of the mechanics only.

## Caveats
- **Survivorship:** the universe holds only current index members, which inflates every equity number.
- **No slippage:** fills are exact at the open or at the stop.
- **Sizing:** fractional, so the experts' minimum lots differ.
- **Futures data:** Yahoo's continuous contracts have roll jumps.
