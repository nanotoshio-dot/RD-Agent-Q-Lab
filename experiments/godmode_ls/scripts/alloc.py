# Target-weight portfolios (FUNDACAO.md, Simulator 2), for ETF allocation and index trend rules.
# W[t] holds the target weights decided at the close of session t; they are traded at the open of session t+1.
# A row of W that is all NaN means "no decision": nothing is traded the next session. In a decision row, NaN = 0.
# CFD accounting as sim.py: equity = cash + unrealized P&L, P&L on adjusted prices, a cost of round_trip / 2 on the
# notional of every trade, and financing on the whole notional marked at the previous close for every calendar day
# (flat yearly rate `fin`, or rf[i-1] + fin_markup).
# Added for experiments/godmode_ls/plano_ls.json: negative weights are short positions. A short's P&L is the mirror of
# a long's on the adjusted price (so it pays the dividends). Its financing: the short RECEIVES
# (rf[i-1] - short_markup) / 365 x calendar days x notional at the previous close (it pays when rf is lower) and pays
# `borrow` a year on the same notional; short_markup defaults to fin_markup. With the flat rate (fin_markup None) a
# short pays the flat yearly rate short_fin (default 0) plus borrow. With no negative weight the result equals
# experiments/godmode/scripts/alloc.py (test_ls.py checks it to 1e-9).
#   rebalance_band   an asset is traded only when |current weight - target| > band; an asset whose target is 0 is
#                    always sold whole
#   min_units        per-asset lot step in shares (None = fractional). The target is rounded down:
#                    shares = floor(weight x equity in USD / nominal open / min_units) x min_units,
#                    with equity in USD = equity x account_start / E0
#   round_trip       a number, or one per asset
# An asset with no open on the trading session is left as it is until the next decision.
import numpy as np, pandas as pd
EPS = 1e-12


def alloc(dates, O, C, W, round_trip=0.0, fin=0.0, start=None, end=None, E0=1.0, NO=None, min_units=None,
          account_start=1000.0, rebalance_band=0.0, fin_markup=None, rf=None, short_markup=None, borrow=0.0, short_fin=0.0):
    """dates: sessions; O, C: (T,N) adjusted opens and closes (NaN = no bar); W: (T,N) target weights;
    NO: (T,N) nominal opens (needed with min_units). Returns (equity Series, trades DataFrame, info, daily)."""
    T, N = O.shape
    rt = np.broadcast_to(np.asarray(round_trip, dtype=float), (N,)); side = rt / 2
    mu = None if min_units is None else np.broadcast_to(np.asarray(min_units, dtype=float), (N,))
    assert mu is None or NO is not None, 'min_units needs nominal opens'
    assert fin_markup is None or rf is not None, 'fin_markup needs the risk-free series'
    if short_markup is None: short_markup = fin_markup
    usd = account_start / E0
    Cf = pd.DataFrame(C).ffill().values
    i0 = 1 if start is None else max(1, int(np.searchsorted(dates, pd.Timestamp(start))))
    i1 = T - 1 if end is None else int(np.searchsorted(dates, pd.Timestamp(end), side='right')) - 1
    q = np.zeros(N)                    # units of the adjusted price held (negative = short)
    last = np.zeros(N)                 # mark of each asset at the previous close
    cash = E0                          # equity minus the value of the positions (CFD: cash + unrealized P&L)
    trades = []; rows = []; fin_paid = 0.0; cost_paid = 0.0; held_back = 0; lot_zero = 0
    fin_long = 0.0; fin_short = 0.0; borrow_paid = 0.0; flips = 0
    for i in range(i0, i1 + 1):
        d = dates[i]
        held = q > 0; shorted = q < 0
        f = 0.0
        if held.any():
            cd = (d - dates[i - 1]).days
            rate = fin if fin_markup is None else rf[i - 1] + fin_markup
            f = rate / 365.0 * cd * float((q[held] * last[held]).sum())
            cash -= f; fin_paid += f; fin_long += f
        if shorted.any():
            cd = (d - dates[i - 1]).days; base = cd / 365.0 * float((-q[shorted] * last[shorted]).sum())
            fs = (short_fin if fin_markup is None else short_markup - rf[i - 1]) * base; bw = borrow * base
            cash -= fs + bw; fin_paid += fs; fin_short += fs; borrow_paid += bw; f += fs + bw
        o = np.where(np.isnan(O[i]), last, O[i])
        E_open = cash + float((q * o).sum()) if (held.any() or shorted.any()) else cash
        w = W[i - 1]; turnover = 0.0; c_day = 0.0
        if not np.isnan(w).all():
            w = np.nan_to_num(w)
            for j in range(N):
                if np.isnan(O[i, j]) or O[i, j] <= 0: continue
                cur = q[j] * O[i, j]
                if abs(w[j]) <= EPS:
                    if q[j] == 0: continue
                    tgt = 0.0
                else:
                    if abs(cur / E_open - w[j]) <= rebalance_band + EPS:
                        held_back += cur / E_open != w[j]; continue
                    tgt = w[j] * E_open
                    if mu is not None:
                        if np.isnan(NO[i, j]) or NO[i, j] <= 0: continue
                        sh = np.floor(abs(tgt) * usd / NO[i, j] / mu[j] + 1e-9) * mu[j]
                        lot_zero += sh <= 0
                        tgt = np.sign(tgt) * sh * NO[i, j] / usd
                delta = tgt - cur
                if abs(delta) <= EPS: continue
                c = side[j] * abs(delta); cash -= c; c_day += c; cost_paid += c; flips += cur * tgt < 0
                cash -= delta; q[j] = tgt / O[i, j]; turnover += abs(delta)
                trades.append((d, j, delta, O[i, j], c, tgt, None if mu is None else tgt * usd / NO[i, j]))
        nz = q != 0
        last[nz] = np.where(np.isnan(Cf[i, nz]), last[nz], Cf[i, nz])
        net = float((q * last).sum()); notional = float((np.abs(q) * last).sum())      # notional = gross
        E = cash + net
        rows.append((d, E, E_open, notional, int(nz.sum()), turnover, c_day, f, net))
    daily = pd.DataFrame(rows, columns=['date', 'equity', 'equity_open', 'notional', 'npos', 'turnover', 'cost',
                                        'financing', 'net_notional']).set_index('date')
    daily['invested'] = daily.notional / daily.equity
    tr = pd.DataFrame(trades, columns=['date', 'asset', 'delta_notional', 'price', 'cost', 'notional_after', 'shares_after'])
    info = dict(financing_paid=fin_paid, costs_paid=cost_paid, trades=len(tr), held_back_by_band=int(held_back),
                targets_rounded_to_zero=int(lot_zero), final_weights=(q * last / E).tolist(),
                financing_long=fin_long, financing_short=fin_short, borrow_paid=borrow_paid, sign_flips=int(flips))
    return daily['equity'], tr, info, daily


def stats(eq, E0=1.0):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] / E0 - 1
    ye = eq.groupby(eq.index.year).last(); yp = ye.shift(1); yp.iloc[0] = E0; yr = ye / yp - 1
    sd = r.std()
    return dict(cagr=float((eq.iloc[-1] / E0) ** (252 / len(r)) - 1) if eq.iloc[-1] > 0 else -1.0,
                sharpe=float(r.mean() / sd * np.sqrt(252)) if sd > 0 else float('nan'), vol=float(sd * np.sqrt(252)),
                mdd=float((pd.concat([pd.Series([E0]), eq.reset_index(drop=True)]).pipe(lambda x: x / x.cummax() - 1)).min()),
                worst_year=int(yr.idxmin()), worst_year_return=float(yr.min()), final_equity=float(eq.iloc[-1]),
                year_returns={int(k): float(v) for k, v in yr.items()})
