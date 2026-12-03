# Copied unchanged from experiments/godmode/scripts/triagem.py (branch claude/godmode).
# The screen of member spans (CORRECAO.md, "What to fix", item 2). Yahoo reuses tickers, so a member span can carry the
# prices of another security. For each member span with prices, inside the span:
#   median_dollar_volume   median of adjusted close x adjusted volume (= quoted close x quoted volume)
#   n_abs_ret_over_40pct   sessions with an absolute daily return above 40%
#   n_nominal_close_below_1  sessions with a nominal close below USD 1
# A span is dropped only on the first: a median daily dollar volume below USD 5 million. The other two only mark a suspect.
import numpy as np
MIN_MEDIAN_DOLLAR_VOLUME = 5e6
BIG_MOVE = 0.40


def screen_span(close, volume, nominal_close, days):
    """close, volume: adjusted, one series on the calendar (NaN = no bar); nominal_close: the price quoted on the day;
    days: boolean array, the member days of the span. Statistics over the member days that have a close."""
    close = np.asarray(close, float); volume = np.asarray(volume, float); nominal_close = np.asarray(nominal_close, float)
    days = np.asarray(days, bool); has = ~np.isnan(close)
    ret = np.full(len(close), np.nan); idx = np.where(has)[0]
    ret[idx[1:]] = close[idx[1:]] / close[idx[:-1]] - 1                 # return from the previous close of the series
    d = days & has
    dv = (close * volume)[d]; dv = dv[~np.isnan(dv)]
    return dict(days_with_close=int(d.sum()),
                median_dollar_volume=float(np.median(dv)) if len(dv) else float('nan'),
                n_abs_ret_over_40pct=int((np.abs(ret[d]) > BIG_MOVE).sum()),
                n_nominal_close_below_1=int((nominal_close[d] < 1.0).sum()))


def drops(stats):
    """True when the span is dropped: it has prices and their median daily dollar volume is below USD 5 million."""
    return bool(stats['days_with_close'] > 0 and stats['median_dollar_volume'] < MIN_MEDIAN_DOLLAR_VOLUME)


def suspect(stats):
    return bool(stats['n_abs_ret_over_40pct'] > 0 or stats['n_nominal_close_below_1'] > 0)
