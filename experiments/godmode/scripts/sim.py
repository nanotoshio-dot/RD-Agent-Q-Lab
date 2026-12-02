# The ranking robot of experiments/godmode (FUNDACAO.md, Simulator 1). It starts from
# experiments/rdcal_alvo8/scripts/ea_sim.py (copied beside this file as ea_sim.py, unchanged) and keeps its order of
# events, CFD accounting (equity = cash + unrealized P&L), lock scenarios A, B, C and exits. With the default rules
# the result equals ea_sim (test_sim.py checks it to 1e-9).
#
# New rules (all in the `rules` dict):
#   list_size L      buy from the top L of the ranking of the previous close (old name: topk)
#   sell_rank S      sell at the open when the share's rank is worse than S, or it has no score (default S = L);
#                    ranks count only shares with a score that day; exit_off_list=False turns this exit off
#   max_positions, max_buys
#   notional_pct     position notional as a fraction of the equity at the open (0.08)
#   stop             stop distance; None = no stop (the open risk of such a position is its whole notional)
#   risk_cap         largest sum of open risks, fraction of the equity at the open (0.08); None = off
#   margin_cap       0.30 with leverage 5; None = off
#   hold_days        calendar days (None = no limit); hold_sessions: the same limit counted in sessions (None)
#   target, trail_trigger/trail, be_trigger    as ea_sim
#   regime_mode      'no_new_buys' or 'flat'; the `regime` argument is a boolean array by session and its value on
#                    session i-1 governs session i. Off: no buys; 'flat' also sells everything at the open
#   lot_step         None = fractional sizes; else shares = floor(notional_pct x equity in USD / nominal open / lot_step)
#                    x lot_step; 0 shares: skip the share and try the next (a skip does not use up a buy);
#                    the position's notional is shares x nominal open; P&L uses adjusted prices
#   account_start    starting equity in USD (1000); the simulation itself runs in units of E0 (1.0), and
#                    equity in USD = equity x account_start / E0
#   fin_markup       None = the flat yearly rate `fin`; else the daily charge is
#                    (rf[i-1] + fin_markup) / 365 x calendar days x notional marked at the previous close
# Added for plano.json (implementation_changes_first); the defaults leave everything above unchanged:
#   cap_mode         'stop' (default, as ea_sim: a risk or margin cap hit ends the day's buying) or 'skip' (the share
#                    is skipped and the next on the list is tried; every skipped share counts in info['skips'])
#   stale_exit_sessions   None, or n: a position whose share has had no bar (no close) for n sessions in a row is
#                    closed on that n-th session at its last close (why = 'stale'); counted in info['stale_exits']
#   signal_lag       1 (the list of session i comes from the close of i-1) or 2 (from the close of i-2).
#                    The regime still uses i-1
#   buyable          argument of sim(): boolean (T,N); a share that is not buyable on session i is skipped as a buy
#                    (it does not use up a buy, counted in info['skips']['not_buyable']) but keeps its rank
# Outputs as ea_sim, plus daily['invested'] (notional / equity at the close) and info['skips'].
import numpy as np, pandas as pd

RULES = dict(list_size=20, sell_rank=None, exit_off_list=True, max_positions=5, max_buys=10,
             hold_days=10, hold_sessions=None, stop=0.20, notional_pct=0.08, risk_cap=0.08,
             leverage=5.0, margin_cap=0.30, daily_lock=0.04, dd_lock=0.15,
             target=None, trail_trigger=None, trail=None, be_trigger=None,
             regime_mode='no_new_buys', lot_step=None, account_start=1000.0, fin_markup=None,
             cap_mode='stop', stale_exit_sessions=None, signal_lag=1)
VARIANTS = {
    'V1_atual': {},
    'V2_alvo_20': dict(target=0.20),
    'V3_alvo_10': dict(target=0.10),
    'V4_stop_sobe': dict(trail_trigger=0.10, trail=0.10),
    'V5_qlib': dict(hold_days=None),
    'V6_5dias': dict(hold_days=5),
    'V7_zero5_alvo8': dict(be_trigger=0.05, target=0.08),
}
REASON = {'term': 'term', 'off_list': 'off_list', 'gap_stop': 'stop', 'stop': 'stop',
          'gap_target': 'target', 'target': 'target', 'gap_trail': 'rising_stop', 'trail': 'rising_stop',
          'gap_breakeven': 'breakeven', 'breakeven': 'breakeven', 'regime': 'regime', 'stale': 'stale'}
COSTS = {'base': dict(round_trip=0.0015, fin=0.05), 'stress': dict(round_trip=0.004, fin=0.075)}
EPS = 1e-12
SKIPS = ('lot_too_small', 'risk_cap', 'margin_cap', 'regime', 'daily_lock', 'dd_lock')


def prep(S, max_list=None):
    """Ranking of every session, reusable across runs with the same scores: (order, rank).
    order[i]: columns with a score on row i, best first (ties: lower column first), cut at max_list if given;
    rank[i, j]: 1 = best, 0 = no score."""
    T, N = S.shape
    order = []; rank = np.zeros((T, N), dtype=np.int32)
    for i in range(T):
        s = S[i]; idx = np.where(~np.isnan(s))[0]
        o = idx[np.argsort(-s[idx], kind='stable')]
        rank[i, o] = np.arange(1, len(o) + 1)
        order.append(o if max_list is None else o[:max_list])
    return order, rank


def sim(dates, O, H, L, C, S, scenario, round_trip, fin, start=None, end=None, rules=None, E0=1.0,
        NO=None, regime=None, rf=None, pre=None, buyable=None):
    """dates: DatetimeIndex of sessions; O,H,L,C: (T,N) arrays of adjusted prices (NaN = no bar);
    S: (T,N) scores known at the close of each row; the list used on session i is S[i-1].
    scenario: 'A' (no locks), 'B' (locks, never unlocked), 'C' (locks, unlocked next session).
    NO: (T,N) nominal opens (needed with lot_step); regime: (T,) booleans; rf: (T,) yearly risk-free rate
    (needed with fin_markup); pre: prep(S), to reuse the rankings.
    Returns (equity at the close as Series, trades DataFrame, info dict, daily DataFrame)."""
    R = dict(RULES)
    rules = dict(rules or {})
    if 'topk' in rules: rules['list_size'] = rules.pop('topk')
    unknown = set(rules) - set(R)
    assert not unknown, f'unknown rules: {unknown}'
    R.update(rules)
    Lsz = R['list_size']; Srank = Lsz if R['sell_rank'] is None else R['sell_rank']
    assert Srank >= Lsz, 'sell_rank must not be better than list_size'
    assert R['regime_mode'] in ('no_new_buys', 'flat')
    lot = R['lot_step']; usd = R['account_start'] / E0
    assert lot is None or NO is not None, 'lot_step needs nominal opens'
    assert R['fin_markup'] is None or rf is not None, 'fin_markup needs the risk-free series'
    assert R['cap_mode'] in ('stop', 'skip') and R['signal_lag'] in (1, 2)
    cap_skip = R['cap_mode'] == 'skip'; lag = R['signal_lag']; stale_n = R['stale_exit_sessions']; stale_exits = 0
    stop_d = R['stop']
    side = round_trip / 2
    locks = scenario in ('B', 'C')
    T, N = O.shape
    Cf = pd.DataFrame(C).ffill().values          # last known close for marks
    i0 = lag if start is None else max(lag, int(np.searchsorted(dates, pd.Timestamp(start))))
    i1 = T - 1 if end is None else int(np.searchsorted(dates, pd.Timestamp(end), side='right')) - 1
    cash = E0; pos = {}                            # j -> dict(n, e, stop, tgt, hh, armed, mfe, i0, cost, fund)
    peak = E0; eq_prev_close = E0
    dd_locked = False; restart_next = False        # C: restart the peak at the next session's open
    trades = []; rows = []
    lock_events = []; blocked_daily = 0; blocked_dd = 0; fin_paid = 0.0
    skips = dict.fromkeys(SKIPS, 0)
    if buyable is not None: skips['not_buyable'] = 0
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
                           max_close_ret=p['mfe'], armed=p['armed'], be=p['be'], stop_at_exit=p['stop'],
                           shares=p['sh']))

    def stop_why(p, gap):
        return ('gap_' if gap else '') + ('trail' if p['armed'] else 'breakeven' if p['be'] else 'stop')

    def pos_risk(p):      # (entry - stop) x size, floored at 0; the whole notional when there is no stop
        return max(0.0, p['n'] * (p['e'] - p['stop']) / p['e'])

    for i in range(i0, i1 + 1):
        d = dates[i]
        # 1. financing for the calendar days since the previous session, on notional marked at the previous close
        if pos:
            cd = (d - dates[i - 1]).days
            rate = fin if R['fin_markup'] is None else rf[i - 1] + R['fin_markup']
            for j, p in pos.items():
                f = rate / 365.0 * cd * p['n'] * last[j] / p['e']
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
        regime_on = True if regime is None else bool(regime[i - 1])
        # list from the close of i-1
        if pre is None:
            s = S[i - lag]; idx = np.where(~np.isnan(s))[0]
            full = idx[np.argsort(-s[idx], kind='stable')]
            order = full[:Lsz]
            rk = None
            if pos and R['exit_off_list']:
                rk = {int(j): n + 1 for n, j in enumerate(full[:Srank])}
        else:
            order = pre[0][i - lag][:Lsz]; rk = pre[1][i - lag]
        sold = set()
        # 3. stops or targets hit by a gap: sell at the open
        for j in list(pos):
            o = O[i, j]
            if np.isnan(o): continue
            if o <= pos[j]['stop']:
                close_pos(j, o, i, stop_why(pos[j], True)); sold.add(j)
            elif o >= pos[j]['tgt']:
                close_pos(j, o, i, 'gap_target'); sold.add(j)
        # 3b. stale positions: no bar for stale_exit_sessions sessions in a row -> closed at the last close
        if stale_n is not None:
            for j in list(pos):
                if np.isnan(C[i, j]) and np.isnan(O[i, j]):
                    pos[j]['nobar'] += 1
                    if pos[j]['nobar'] >= stale_n:
                        close_pos(j, last[j], i, 'stale'); sold.add(j); stale_exits += 1
                else: pos[j]['nobar'] = 0
        # 4. exits at the open: regime off in 'flat' mode, the holding limit, or a rank worse than sell_rank
        for j in list(pos):
            o = O[i, j]
            if np.isnan(o): continue
            p = pos[j]
            if not regime_on and R['regime_mode'] == 'flat':
                close_pos(j, o, i, 'regime'); sold.add(j)
            elif (R['hold_days'] is not None and (d - dates[p['i0']]).days >= R['hold_days']) or \
                    (R['hold_sessions'] is not None and i - p['i0'] >= R['hold_sessions']):
                close_pos(j, o, i, 'term'); sold.add(j)
            elif R['exit_off_list']:
                r = rk.get(j, 0) if isinstance(rk, dict) else rk[j]
                if r == 0 or r > Srank:
                    close_pos(j, o, i, 'off_list'); sold.add(j)
        # 5. buys at the open in ranking order, within the limits
        if daily_block: blocked_daily += 1; skips['daily_lock'] += 1
        if dd_block_today: blocked_dd += 1; skips['dd_lock'] += 1
        if not regime_on: skips['regime'] += 1
        nb = 0
        if not (daily_block or dd_block_today) and regime_on:
            n_target = R['notional_pct'] * E_open
            for j in order:
                if len(pos) >= R['max_positions'] or nb >= R['max_buys']: break
                if j in pos or j in sold: continue
                o = O[i, j]
                if np.isnan(o) or o <= 0: continue
                if buyable is not None and not buyable[i, j]:
                    skips['not_buyable'] += 1; continue
                if lot is None:
                    n_new = n_target; sh = np.nan
                else:
                    no = NO[i, j]
                    if np.isnan(no) or no <= 0: continue
                    sh = np.floor(n_target * usd / no / lot + 1e-9) * lot
                    if sh <= 0:
                        skips['lot_too_small'] += 1; continue
                    n_new = sh * no / usd
                if R['risk_cap'] is not None:
                    risk = n_new * (stop_d if stop_d is not None else 1.0)
                    open_risk = sum(pos_risk(q) for q in pos.values())
                    if open_risk + risk > R['risk_cap'] * E_open + EPS:
                        skips['risk_cap'] += 1
                        if cap_skip: continue
                        break
                if R['margin_cap'] is not None:
                    marg = sum(q['n'] * opx(k) / q['e'] for k, q in pos.items()) / R['leverage']
                    if marg + n_new / R['leverage'] > R['margin_cap'] * E_open + EPS:
                        skips['margin_cap'] += 1
                        if cap_skip: continue
                        break
                c = side * n_new; cash -= c
                tgt = o * (1 + R['target']) if R['target'] is not None else np.inf
                pos[j] = dict(n=n_new, e=o, stop=o * (1 - stop_d) if stop_d is not None else 0.0, tgt=tgt, hh=o,
                              armed=False, be=False, mfe=-np.inf, i0=i, cost=c, fund=0.0, sh=sh, nobar=0)
                last[j] = o; nb += 1
        # 6. intraday stops at the stop price, targets at the target price; both in one session: the stop first
        for j in list(pos):
            lo = L[i, j]; hi = H[i, j]
            if not np.isnan(lo) and lo <= pos[j]['stop']:
                close_pos(j, pos[j]['stop'], i, stop_why(pos[j], False))
            elif not np.isnan(hi) and hi >= pos[j]['tgt']:
                close_pos(j, pos[j]['tgt'], i, 'target')
        # 7. mark at the close; stop updates; update the peak; check the drawdown lock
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
        rows.append((d, E, E_open, cash, notional, len(pos), nb, daily_block, dd_block_today, peak, regime_on))
        eq_prev_close = E
    daily = pd.DataFrame(rows, columns=['date', 'equity', 'equity_open', 'cash', 'notional', 'npos', 'buys',
                                        'daily_lock', 'dd_lock', 'peak', 'regime_on']).set_index('date')
    daily['invested'] = daily.notional / daily.equity
    tr = pd.DataFrame(trades)
    info = dict(lock_events=lock_events, days_blocked_daily_lock=blocked_daily, days_blocked_dd_lock=blocked_dd,
                financing_paid=fin_paid, open_positions_at_end=len(pos), skips=skips, stale_exits=stale_exits)
    return daily['equity'], tr, info, daily


def metrics(eq, tr, daily, info, E0=1.0):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] / E0 - 1
    yrs = len(r) / 252                              # same convention as lib.stats
    ye = eq.groupby(eq.index.year).last(); yprev = ye.shift(1); yprev.iloc[0] = E0
    yr = ye / yprev - 1
    sd = r.std()
    out = dict(cagr=(eq.iloc[-1] / E0) ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1.0,
               sharpe=r.mean() / sd * np.sqrt(252) if sd > 0 else float('nan'),
               vol=float(sd * np.sqrt(252)),
               mdd=float((pd.concat([pd.Series([E0]), eq.reset_index(drop=True)]).pipe(lambda x: x / x.cummax() - 1)).min()),
               worst_year=int(yr.idxmin()), worst_year_return=float(yr.min()), final_equity=float(eq.iloc[-1]),
               trades=int(len(tr)))
    out['year_returns'] = {int(k): float(v) for k, v in yr.items()}
    cats = ('term', 'off_list', 'stop', 'target', 'rising_stop', 'breakeven', 'regime', 'stale')
    out['exits_by_reason'] = dict.fromkeys(cats, 0)
    if len(tr):
        out.update(hit=float((tr.net > 0).mean()), mean_hold_cal_days=float(tr.cal_days.mean()),
                   mean_hold_sessions=float(tr.sessions.mean()),
                   exits={k: int(v) for k, v in tr.why.value_counts().items()})
        cat = tr.why.map(REASON); rr = tr.net / tr.notional          # net return of each trade on its notional
        out['exits_by_reason'] = {k: int((cat == k).sum()) for k in cats}
        out['mean_win_trade'] = float(rr[rr > 0].mean()) if (rr > 0).any() else float('nan')
        out['mean_loss_trade'] = float(rr[rr <= 0].mean()) if (rr <= 0).any() else float('nan')
        out['mean_trade'] = float(rr.mean())
    out['mean_invested_fraction'] = float(daily.invested.mean())
    out['financing_paid'] = float(info['financing_paid'])
    out['financing_paid_pct_of_start'] = float(info['financing_paid'] / E0)
    out['costs_paid'] = float(tr.cost.sum()) if len(tr) else 0.0
    out['dd_locks'] = len(info['lock_events'])
    out['dd_lock_dates'] = [e['date'] + ' (' + e['at'] + ')' for e in info['lock_events']]
    out['days_buys_blocked_daily_lock'] = info['days_blocked_daily_lock']
    out['days_buys_blocked_dd_lock'] = info['days_blocked_dd_lock']
    out['open_positions_at_end'] = info['open_positions_at_end']
    out['skips'] = dict(info['skips'])
    out['stale_exits'] = info.get('stale_exits', 0)
    return out
