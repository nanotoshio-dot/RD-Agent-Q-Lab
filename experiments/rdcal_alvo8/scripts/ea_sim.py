# Copy of experiments/rdcal_saidas/scripts/ea_sim.py (itself a copy of rdcal_travas), plus the V7 variant of
# experiments/rdcal_alvo8/plano.json (be_trigger: break-even stop; target 8%). The rdcal_saidas exit variants: hold_days (None = no holding limit), target (fraction above the entry,
# None = no target) and the V4 rising stop (trail_trigger, trail).
# CFD style: equity = cash + unrealized P&L. Notional = 8% of equity at the open, stop 20% below entry.
# Order of events each session: rdcal_travas plano.json, with targets checked next to the stops
# (at the open, then intraday; stop first when both are hit in one session) and the V4 stop updated at the close.
import numpy as np, pandas as pd

RULES = dict(topk=20, max_positions=5, max_buys=10, hold_days=10, stop=0.20,
             risk_pct=0.02, base_pct=0.80, risk_cap=0.10, leverage=5.0, margin_cap=0.30,
             daily_lock=0.04, dd_lock=0.15,
             target=None, trail_trigger=None, trail=None, be_trigger=None)
VARIANTS = {
    'V1_atual': {},
    'V2_alvo_20': dict(target=0.20),
    'V3_alvo_10': dict(target=0.10),
    'V4_stop_sobe': dict(trail_trigger=0.10, trail=0.10),
    'V5_qlib': dict(hold_days=None),
    'V6_5dias': dict(hold_days=5),
    'V7_zero5_alvo8': dict(be_trigger=0.05, target=0.08),
}
# exit reason -> plan category
REASON = {'term': 'term', 'off_list': 'off_list', 'gap_stop': 'stop', 'stop': 'stop',
          'gap_target': 'target', 'target': 'target', 'gap_trail': 'rising_stop', 'trail': 'rising_stop',
          'gap_breakeven': 'breakeven', 'breakeven': 'breakeven'}
COSTS = {'base': dict(round_trip=0.0015, fin=0.05), 'stress': dict(round_trip=0.004, fin=0.075)}
EPS = 1e-12


def sim(dates, O, H, L, C, S, scenario, round_trip, fin, start=None, end=None, rules=None, E0=1.0):
    """dates: DatetimeIndex of sessions; O,H,L,C: (T,N) arrays of adjusted prices (NaN = no bar);
    S: (T,N) scores known at the close of each row; the list used on session i is S[i-1].
    scenario: 'A' (no locks), 'B' (locks, never unlocked), 'C' (locks, unlocked next session).
    Returns (equity at the close as Series, trades DataFrame, info dict, daily DataFrame)."""
    R = dict(RULES); R.update(rules or {})
    side = round_trip / 2
    locks = scenario in ('B', 'C')
    T, N = O.shape
    Cf = pd.DataFrame(C).ffill().values          # last known close for marks
    i0 = 1 if start is None else max(1, int(np.searchsorted(dates, pd.Timestamp(start))))
    i1 = T - 1 if end is None else int(np.searchsorted(dates, pd.Timestamp(end), side='right')) - 1
    cash = E0; pos = {}                            # j -> dict(n, e, stop, tgt, hh, armed, mfe, i0, cost, fund)
    peak = E0; eq_prev_close = E0
    dd_locked = False; restart_next = False        # C: restart the peak at the next session's open
    trades = []; rows = []
    lock_events = []; blocked_daily = 0; blocked_dd = 0; fin_paid = 0.0
    last = np.full(N, np.nan)                      # mark of each open position at the previous close

    def unreal(px_of):
        return sum(p['n'] * (px_of(j) / p['e'] - 1) for j, p in pos.items())

    def close_pos(j, px, i, why):
        nonlocal cash
        p = pos.pop(j)
        pnl = p['n'] * (px / p['e'] - 1); c = side * p['n'] * px / p['e']
        cash += pnl - c; p['cost'] += c
        trades.append(dict(ticker=j, entry_date=dates[p['i0']], exit_date=dates[i], entry=p['e'], exit=px,
                           notional=p['n'], pnl=pnl, cost=p['cost'], fund=p['fund'], net=pnl - p['cost'] - p['fund'],
                           sessions=i - p['i0'], cal_days=(dates[i] - dates[p['i0']]).days, why=why,
                           max_close_ret=p['mfe'], armed=p['armed'], be=p['be'], stop_at_exit=p['stop']))

    def stop_why(p, gap):
        return ('gap_' if gap else '') + ('trail' if p['armed'] else 'breakeven' if p['be'] else 'stop')

    def pos_risk(p):      # (entry - stop) x size; equals 1.6% of equity at the entry unless the V4 stop has risen
        return max(0.0, p['n'] * (p['e'] - p['stop']) / p['e'])

    for i in range(i0, i1 + 1):
        d = dates[i]
        # 1. financing for the calendar days since the previous session, on notional marked at the previous close
        if pos:
            cd = (d - dates[i - 1]).days
            for j, p in pos.items():
                f = fin / 365.0 * cd * p['n'] * last[j] / p['e']
                cash -= f; p['fund'] += f; fin_paid += f
        # 2. equity at the open; check both locks
        opx = lambda j: O[i, j] if not np.isnan(O[i, j]) else last[j]
        E_open = cash + unreal(opx)
        daily_block = False; dd_block_today = False
        if locks:
            if scenario == 'C' and restart_next:
                peak = E_open; dd_locked = False; restart_next = False
            daily_block = E_open <= (1 - R['daily_lock']) * eq_prev_close + EPS
            peak = max(peak, E_open)
            if not dd_locked and E_open <= (1 - R['dd_lock']) * peak + EPS:
                dd_locked = True; lock_events.append(dict(date=str(d.date()), at='open', equity=E_open, peak=peak))
                if scenario == 'C': restart_next = True
            dd_block_today = dd_locked
        # list from the close of i-1
        s = S[i - 1]; ok = ~np.isnan(s); idx = np.where(ok)[0]
        order = idx[np.argsort(-s[idx], kind='stable')][:R['topk']]
        top = set(order.tolist())
        sold = set()
        # 3. stops or targets hit by a gap: sell at the open
        for j in list(pos):
            o = O[i, j]
            if np.isnan(o): continue
            if o <= pos[j]['stop']:
                close_pos(j, o, i, stop_why(pos[j], True)); sold.add(j)
            elif o >= pos[j]['tgt']:
                close_pos(j, o, i, 'gap_target'); sold.add(j)
        # 4. exits at the open: holding limit in calendar days (none if hold_days is None), or off the list
        for j in list(pos):
            o = O[i, j]
            if np.isnan(o): continue
            if R['hold_days'] is not None and (d - dates[pos[j]['i0']]).days >= R['hold_days']:
                close_pos(j, o, i, 'term'); sold.add(j)
            elif j not in top:
                close_pos(j, o, i, 'off_list'); sold.add(j)
        # 5. buys at the open in ranking order, within the limits
        if daily_block: blocked_daily += 1
        if dd_block_today: blocked_dd += 1
        nb = 0
        if not (daily_block or dd_block_today):
            base = R['base_pct'] * E_open
            risk = R['risk_pct'] * base                      # 1.6% of equity
            n_new = risk / R['stop']                         # 8% of equity
            for j in order:
                if len(pos) >= R['max_positions'] or nb >= R['max_buys']: break
                if j in pos or j in sold: continue
                o = O[i, j]
                if np.isnan(o) or o <= 0: continue
                open_risk = sum(pos_risk(p) for p in pos.values())
                if open_risk + risk > R['risk_cap'] * base + EPS: break
                marg = sum(p['n'] * opx(k) / p['e'] for k, p in pos.items()) / R['leverage']
                if marg + n_new / R['leverage'] > R['margin_cap'] * E_open + EPS: break
                c = side * n_new; cash -= c
                tgt = o * (1 + R['target']) if R['target'] is not None else np.inf
                pos[j] = dict(n=n_new, e=o, stop=o * (1 - R['stop']), tgt=tgt, hh=o, armed=False, be=False, mfe=-np.inf,
                              i0=i, cost=c, fund=0.0)
                last[j] = o; nb += 1
        # 6. intraday stops at the stop price, targets at the target price; both in one session: the stop first
        for j in list(pos):
            lo = L[i, j]; hi = H[i, j]
            if not np.isnan(lo) and lo <= pos[j]['stop']:
                close_pos(j, pos[j]['stop'], i, stop_why(pos[j], False))
            elif not np.isnan(hi) and hi >= pos[j]['tgt']:
                close_pos(j, pos[j]['tgt'], i, 'target')
        # 7. mark at the close; V4 stop update; update the peak; check the drawdown lock
        for j in pos: last[j] = Cf[i, j] if not np.isnan(Cf[i, j]) else last[j]
        for j, p in pos.items():
            if not np.isnan(C[i, j]): p['mfe'] = max(p['mfe'], C[i, j] / p['e'] - 1)
            # V7: a high at or above entry x (1 + be_trigger) moves the stop to the entry from the next session
            if R['be_trigger'] is not None and not np.isnan(H[i, j]) and not p['be'] \
                    and H[i, j] >= p['e'] * (1 + R['be_trigger']) - EPS:
                p['be'] = True; p['stop'] = max(p['stop'], p['e'])
            if R['trail'] is None or np.isnan(H[i, j]): continue
            p['hh'] = max(p['hh'], H[i, j])
            if not p['armed'] and p['hh'] >= p['e'] * (1 + R['trail_trigger']) - EPS: p['armed'] = True
            if p['armed']: p['stop'] = max(p['stop'], p['e'], (1 - R['trail']) * p['hh'])
        E = cash + sum(p['n'] * (last[j] / p['e'] - 1) for j, p in pos.items())
        notional = sum(p['n'] * last[j] / p['e'] for j, p in pos.items())
        if locks:
            peak = max(peak, E)
            if not dd_locked and E <= (1 - R['dd_lock']) * peak + EPS:
                dd_locked = True; lock_events.append(dict(date=str(d.date()), at='close', equity=E, peak=peak))
                if scenario == 'C': restart_next = True
        rows.append(dict(date=d, equity=E, equity_open=E_open, cash=cash, notional=notional, npos=len(pos),
                         buys=nb, daily_lock=daily_block, dd_lock=dd_block_today, peak=peak))
        eq_prev_close = E
    daily = pd.DataFrame(rows).set_index('date')
    tr = pd.DataFrame(trades)
    info = dict(lock_events=lock_events, days_blocked_daily_lock=blocked_daily, days_blocked_dd_lock=blocked_dd,
                financing_paid=fin_paid, open_positions_at_end=len(pos))
    return daily['equity'], tr, info, daily


def metrics(eq, tr, daily, info, E0=1.0):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] / E0 - 1
    yrs = len(r) / 252                              # same convention as lib.stats
    ye = eq.groupby(eq.index.year).last(); yprev = ye.shift(1); yprev.iloc[0] = E0
    yr = ye / yprev - 1
    out = dict(cagr=(eq.iloc[-1] / E0) ** (1 / yrs) - 1, sharpe=r.mean() / r.std() * np.sqrt(252),
               mdd=float((pd.concat([pd.Series([E0]), eq.reset_index(drop=True)]).pipe(lambda x: x / x.cummax() - 1)).min()),
               worst_year=int(yr.idxmin()), worst_year_return=float(yr.min()), final_equity=float(eq.iloc[-1]),
               trades=int(len(tr)))
    out['year_returns'] = {int(k): float(v) for k, v in yr.items()}
    if len(tr):
        out.update(hit=float((tr.net > 0).mean()), mean_hold_cal_days=float(tr.cal_days.mean()),
                   mean_hold_sessions=float(tr.sessions.mean()),
                   exits={k: int(v) for k, v in tr.why.value_counts().items()})
        cat = tr.why.map(REASON); rr = tr.net / tr.notional          # net return of each trade on its notional
        out['exits_by_reason'] = {k: int((cat == k).sum()) for k in ('term', 'off_list', 'stop', 'target', 'rising_stop', 'breakeven')}
        out['mean_win_trade'] = float(rr[rr > 0].mean()) if (rr > 0).any() else float('nan')
        out['mean_loss_trade'] = float(rr[rr <= 0].mean()) if (rr <= 0).any() else float('nan')
        up10 = tr.max_close_ret >= 0.10 - EPS
        out['trades_up10_at_a_close'] = int(up10.sum())
        out['share_up10_then_loss'] = float((up10 & (tr.net < 0)).mean())            # of all trades
        out['share_of_up10_ending_at_loss'] = float((tr.net[up10] < 0).mean()) if up10.any() else float('nan')
    out['mean_invested_fraction'] = float((daily.notional / daily.equity).mean())
    out['financing_paid'] = float(info['financing_paid'])
    out['financing_paid_pct_of_start'] = float(info['financing_paid'] / E0)
    out['costs_paid'] = float(tr.cost.sum()) if len(tr) else 0.0
    out['dd_locks'] = len(info['lock_events'])
    out['dd_lock_dates'] = [e['date'] + ' (' + e['at'] + ')' for e in info['lock_events']]
    out['days_buys_blocked_daily_lock'] = info['days_blocked_daily_lock']
    out['days_buys_blocked_dd_lock'] = info['days_blocked_dd_lock']
    out['open_positions_at_end'] = info['open_positions_at_end']
    return out
