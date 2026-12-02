# Independent replication: the ranking robot, written from the rules and order of events of rdcal_travas/plano.json
# (scenario A, no locks). CFD accounting: equity = cash + unrealized P&L.
import numpy as np, pandas as pd


def robot(S, A, start, end, top=20, maxpos=5, maxbuys=10, npct=0.08, stop=0.20, hold=10, risk_cap=0.08,
          side=0.00075, fin=0.05, eq0=1000.0):
    cols = list(S.columns); dates = A['close'].index
    O = A['open'][cols].values; Lo = A['low'][cols].values; C = A['close'][cols].values
    Cf = A['close'][cols].ffill().values
    lastpx = A['close'][cols].notna()[::-1].idxmax().values   # last day with a close, per column
    Sv = S.reindex(dates).values
    idx = np.where((dates >= start) & (dates <= end))[0]
    cash = eq0; pos = {}; eqs = []; trades = []; blocked = dict(risk_cap=0)

    def close(j, i, px, why):
        nonlocal cash
        p = pos.pop(j)
        gross = p['sh'] * (px - p['px']); c = p['sh'] * px * side
        cash += gross - c
        trades.append(dict(ticker=cols[j], d_in=dates[p['i0']], d_out=dates[i], px_in=p['px'], px_out=px, why=why,
                           pnl=gross - c - p['cin'] - p['fin'], notional=p['sh'] * p['px']))

    for i in idx:
        cd = (dates[i] - dates[i - 1]).days
        # 1 financing on the notional marked at the previous close
        for j, p in pos.items():
            f = fin / 365 * cd * p['sh'] * Cf[i - 1, j]; cash -= f; p['fin'] += f
        # 2 equity at the open
        eqo = cash + sum(p['sh'] * ((O[i, j] if O[i, j] == O[i, j] else Cf[i - 1, j]) - p['px']) for j, p in pos.items())
        # the list: top by score at the close of t-1
        s = Sv[i - 1]; ok = np.where(~np.isnan(s))[0]
        order = ok[np.argsort(-s[ok], kind='stable')][:top]; lst = set(order.tolist())
        sold = set()
        # 3 gap stops
        for j in list(pos):
            o = O[i, j]
            if o == o and o <= pos[j]['stop']: close(j, i, o, 'stop_gap'); sold.add(j)
        # 4 exits at the open: term, off list / no score
        for j in list(pos):
            o = O[i, j]; p = pos[j]
            if o != o:
                if dates[i] > lastpx[j]: close(j, i, Cf[i - 1, j], 'no_more_prices'); sold.add(j)
                continue
            if (dates[i] - dates[p['i0']]).days >= hold: close(j, i, o, 'term'); sold.add(j)
            elif j not in lst: close(j, i, o, 'off_list'); sold.add(j)
        # 5 buys in ranking order
        nb = 0
        for j in order:
            if len(pos) >= maxpos or nb >= maxbuys: break
            if j in pos or j in sold: continue
            o = O[i, j]
            if o != o or o <= 0: continue
            notional = npct * eqo; sh = notional / o; risk = sh * o * stop
            if risk_cap is not None and sum(q['sh'] * (q['px'] - q['stop']) for q in pos.values()) + risk > risk_cap * eqo + 1e-9:
                blocked['risk_cap'] += 1; break
            c = notional * side; cash -= c
            pos[j] = dict(sh=sh, px=o, i0=i, stop=o * (1 - stop), cin=c, fin=0.0); nb += 1
        # 6 intraday stops
        for j in list(pos):
            lo = Lo[i, j]
            if lo == lo and lo <= pos[j]['stop']: close(j, i, pos[j]['stop'], 'stop')
        # 7 mark at the close
        eqs.append(cash + sum(p['sh'] * (Cf[i, j] - p['px']) for j, p in pos.items()))
    eq = pd.Series(eqs, index=dates[idx])
    return eq, pd.DataFrame(trades), blocked


def stats(eq, eq0=1000.0):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] / eq0 - 1
    return dict(ann=(eq.iloc[-1] / eq0) ** (252 / len(eq)) - 1, sharpe=r.mean() / r.std() * np.sqrt(252),
                mdd=min((eq / np.maximum(eq.cummax(), eq0) - 1).min(), 0.0))


def _test():
    d = pd.bdate_range('2021-01-04', periods=30)
    def panel(o, h, l, c):
        return {k: pd.DataFrame(v, index=d) for k, v in zip(['open', 'high', 'low', 'close'], [o, h, l, c])}
    one = np.ones((30, 2)); px = one * 100.0
    S = pd.DataFrame(np.tile([1.0, np.nan], (30, 1)), index=d)
    # flat price: buy day 1 (list from day 0), term exit after 10 calendar days, rebuy next day (not same day)
    eq, tr, _ = robot(S, panel(px, px, px, px), d[1], d[-1], fin=0.0, side=0.0)
    assert abs(eq.iloc[-1] - 1000) < 1e-9 and (tr.why == 'term').all() and (tr.d_out - tr.d_in).dt.days.min() >= 10
    assert tr.d_in.iloc[1] > tr.d_out.iloc[0]
    # costs: one round trip of 80 notional costs 2 x 0.075% x 80 ; financing 5%/365 x days x 80
    eq, tr, _ = robot(S, panel(px, px, px, px), d[1], d[10], fin=0.05, side=0.00075)
    days = 10  # bought 01-05, term exit at the open of 01-15
    assert abs(tr.pnl.iloc[0] + (2 * 0.00075 * 80 + 0.05 / 365 * days * 80)) < 1e-9, tr
    # intraday stop at the stop price; gap stop at the open
    lo = px.copy(); lo[3, 0] = 70
    eq, tr, _ = robot(S, panel(px, px, lo, px), d[1], d[4], fin=0.0, side=0.0)
    assert tr.why.iloc[0] == 'stop' and abs(tr.pnl.iloc[0] + 16) < 1e-9
    o = px.copy(); o[3, 0] = 60; lo = o.copy()
    eq, tr, _ = robot(S, panel(o, px, lo, px), d[1], d[3], fin=0.0, side=0.0)
    assert tr.why.iloc[0] == 'stop_gap' and abs(tr.pnl.iloc[0] + 32) < 1e-9 and len(tr) == 1  # no rebuy on the sale day
    # off list
    S2 = S.copy(); S2.iloc[5:, 0] = np.nan
    eq, tr, _ = robot(S2, panel(px, px, px, px), d[1], d[-1], fin=0.0, side=0.0)
    assert len(tr) == 1 and tr.why.iloc[0] == 'off_list' and tr.d_out.iloc[0] == d[6]
    # max 5 positions of 8% each; risk cap blocks nothing at constant equity
    px7 = np.ones((30, 7)) * 50.0; S7 = pd.DataFrame(np.tile(np.arange(7, 0, -1.0), (30, 1)), index=d)
    P7 = {k: pd.DataFrame(px7, index=d) for k in ['open', 'high', 'low', 'close']}
    eq, tr, b = robot(S7, P7, d[1], d[5], fin=0.0, side=0.0)
    assert len(tr) == 0 and b['risk_cap'] == 0
    print('sim tests pass')


if __name__ == '__main__': _test()
