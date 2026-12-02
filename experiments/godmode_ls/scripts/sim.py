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
#
# Added for experiments/godmode_ls/plano_ls.json (the short side). Copied from experiments/godmode/scripts/sim.py; with
# the short side and the hedge switched off the result equals that file's (test_ls.py checks it to 1e-9).
#   short_positions  0 (default: no short side) or the largest number of short positions
#   short_list_size  sell short from the bottom L of the ranking (default: list_size); the bottom rank of a share is
#                    n - rank + 1, with n the number of shares with a score that day
#   short_sell_rank  buy back at the open when the share's bottom rank is worse than this, or it has no score
#                    (default: short_list_size); short_exit_off_list=False turns this exit off
#   short_notional_pct, short_stop, short_hold_days   as the long side's (default: the long side's values). The short
#                    stop is entry x (1 + short_stop): an open at or above it buys back at the open, a high at or above
#                    it buys back at the stop
#   short_fin_markup the short RECEIVES (rf[i-1] - short_fin_markup) / 365 x calendar days x notional marked at the
#                    previous close (it pays when rf is lower). Default: fin_markup. With the flat rate `fin`
#                    (fin_markup None) the short pays the flat yearly rate short_fin (default 0)
#   borrow           yearly borrow fee paid by a short on the same notional (default 0)
#   A short's P&L is notional x (1 - price / entry) on adjusted (total-return) prices, so it pays the dividends.
#   Entries: the day's candidates are taken in turn, best long, worst short, second best long, ... ; max_buys counts
#   buys and short sales together; the risk cap adds both sides' open risks and the margin cap uses the gross notional.
#   A share closed on a session (either side) is not entered again on that session. Locks and the regime block entries
#   on both sides; 'flat' closes both sides. Targets, the rising stop and the break-even stop exist only for longs.
#   hedge            argument of sim(): dict(on=(T,) booleans, O=(T,), C=(T,), round_trip, short_markup, borrow=0,
#                    NO=None, min_units=None). When on[i-1] is true, a short position in the hedge asset is set at the
#                    open of session i to the robot's long notional right after its own trades at that open (sum of
#                    notional x open / entry); it is adjusted at every open while on, and closed at the first open
#                    with on[i-1] false. Cost round_trip / 2 on every change; the short receives
#                    (rf[i-1] - short_markup) and pays borrow, per calendar day on the notional at the previous close.
#                    The hedge is outside the robot's risk and margin caps; its P&L is part of the equity.
# New outputs: tr['side'] (1 long, -1 short); daily long_notional, short_notional, hedge_notional (at the close),
# pl_long, pl_short, pl_hedge (the day's P&L of each part, after its costs and financing; they add up to the change in
# equity); info: financing_long, financing_short (net, negative = received), borrow_paid, hedge_cost, hedge_financing,
# hedge_trades, skips by side ('short_' prefix).
import numpy as np, pandas as pd

RULES = dict(list_size=20, sell_rank=None, exit_off_list=True, max_positions=5, max_buys=10,
             hold_days=10, hold_sessions=None, stop=0.20, notional_pct=0.08, risk_cap=0.08,
             leverage=5.0, margin_cap=0.30, daily_lock=0.04, dd_lock=0.15,
             target=None, trail_trigger=None, trail=None, be_trigger=None,
             regime_mode='no_new_buys', lot_step=None, account_start=1000.0, fin_markup=None,
             cap_mode='stop', stale_exit_sessions=None, signal_lag=1,
             short_positions=0, short_list_size=None, short_sell_rank=None, short_exit_off_list=True,
             short_notional_pct=None, short_stop='same', short_hold_days='same', short_fin_markup=None,
             short_fin=0.0, borrow=0.0)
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
        NO=None, regime=None, rf=None, pre=None, buyable=None, hedge=None):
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
    # ---- the short side
    n_short = R['short_positions']; shorts = n_short > 0
    Lsh = R['short_list_size'] if R['short_list_size'] is not None else Lsz
    Ssh = R['short_sell_rank'] if R['short_sell_rank'] is not None else Lsh
    assert Ssh >= Lsh, 'short_sell_rank must not be better than short_list_size'
    sh_pct = R['short_notional_pct'] if R['short_notional_pct'] is not None else R['notional_pct']
    sh_stop = stop_d if R['short_stop'] == 'same' else R['short_stop']
    sh_hold = R['hold_days'] if R['short_hold_days'] == 'same' else R['short_hold_days']
    sh_mk = R['short_fin_markup'] if R['short_fin_markup'] is not None else R['fin_markup']
    borrow = R['borrow']
    if shorts:
        if pre is None: pre = prep(S)
        assert len(pre[0][0]) == int((pre[1][0] > 0).sum()), 'the short side needs the whole ranking (prep without max_list)'
    # ---- the index hedge
    hq = 0.0; hcash = 0.0; h_last = np.nan; hedge_cost = 0.0; hedge_fin = 0.0; hedge_trades = 0
    if hedge is not None:
        h_on = np.asarray(hedge['on'], bool); hO = np.asarray(hedge['O'], float); hC = pd.Series(np.asarray(hedge['C'], float)).ffill().values
        h_side = hedge['round_trip'] / 2; h_mk = hedge['short_markup']; h_borrow = hedge.get('borrow', 0.0)
        h_mu = hedge.get('min_units'); hNO = hedge.get('NO')
        assert rf is not None, 'the hedge needs the risk-free series'
        assert h_mu is None or hNO is not None, 'hedge min_units needs nominal opens'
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
    fin_long = 0.0; fin_short = 0.0; borrow_paid = 0.0
    real = {1: 0.0, -1: 0.0}                       # realised P&L minus costs and financing, by side
    val_prev = {1: 0.0, -1: 0.0, 0: 0.0}           # value of each part at the previous close (0 = the hedge)
    skips = dict.fromkeys(SKIPS, 0)
    if buyable is not None: skips['not_buyable'] = 0
    if shorts:
        skips.update({'short_' + k: 0 for k in ('lot_too_small', 'risk_cap', 'margin_cap')})
        if buyable is not None: skips['short_not_buyable'] = 0
    last = np.full(N, np.nan)                      # mark of each open position at the previous close

    def unreal(px_of):
        return sum(p['n'] * p['sd'] * (px_of(j) / p['e'] - 1) for j, p in pos.items())

    def close_pos(j, px, i, why):
        nonlocal cash
        p = pos.pop(j)
        pnl = p['n'] * p['sd'] * (px / p['e'] - 1); c = side * p['n'] * px / p['e']
        cash += pnl - c; p['cost'] += c; real[p['sd']] += pnl - c
        trades.append(dict(ticker=j, entry_date=dates[p['i0']], exit_date=dates[i], entry=p['e'], exit=px,
                           notional=p['n'], pnl=pnl, cost=p['cost'], fund=p['fund'], net=pnl - p['cost'] - p['fund'] - p['borrow'],
                           sessions=i - p['i0'], cal_days=(dates[i] - dates[p['i0']]).days, why=why,
                           max_close_ret=p['mfe'], armed=p['armed'], be=p['be'], stop_at_exit=p['stop'],
                           shares=p['sh'], side=p['sd'], borrow=p['borrow']))

    def stop_why(p, gap):
        return ('gap_' if gap else '') + ('trail' if p['armed'] else 'breakeven' if p['be'] else 'stop')

    def pos_risk(p):      # (entry - stop) x size, floored at 0; the whole notional when there is no stop
        if p['sd'] < 0: return p['n'] if np.isinf(p['stop']) else max(0.0, p['n'] * (p['stop'] - p['e']) / p['e'])
        return max(0.0, p['n'] * (p['e'] - p['stop']) / p['e'])

    for i in range(i0, i1 + 1):
        d = dates[i]
        # 1. financing for the calendar days since the previous session, on notional marked at the previous close
        if pos:
            cd = (d - dates[i - 1]).days
            rate = fin if R['fin_markup'] is None else rf[i - 1] + R['fin_markup']
            for j, p in pos.items():
                if p['sd'] > 0:
                    f = rate / 365.0 * cd * p['n'] * last[j] / p['e']
                    cash -= f; p['fund'] += f; fin_paid += f; fin_long += f; real[1] -= f
                else:              # the short receives rf - markup (pays when negative) and pays the borrow fee
                    base = cd / 365.0 * p['n'] * last[j] / p['e']
                    f = (R['short_fin'] if R['fin_markup'] is None else sh_mk - rf[i - 1]) * base; bw = borrow * base
                    cash -= f + bw; p['fund'] += f; p['borrow'] += bw; fin_paid += f; fin_short += f; borrow_paid += bw
                    real[-1] -= f + bw
        if hq > 0:
            cd = (d - dates[i - 1]).days
            f = (h_mk - rf[i - 1] + h_borrow) / 365.0 * cd * hq * h_last
            hcash -= f; hedge_fin += f
        # 2. equity at the open; check both locks
        opx = lambda j: O[i, j] if not np.isnan(O[i, j]) else last[j]
        E_open = cash + unreal(opx)
        if hedge is not None:
            h_o = hO[i] if not np.isnan(hO[i]) else h_last
            if hq > 0: E_open += hcash - hq * h_o
            else: E_open += hcash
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
            if pos[j]['sd'] < 0:
                if o >= pos[j]['stop']:
                    close_pos(j, o, i, 'gap_stop'); sold.add(j)
            elif o <= pos[j]['stop']:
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
            elif p['sd'] < 0:
                if sh_hold is not None and (d - dates[p['i0']]).days >= sh_hold:
                    close_pos(j, o, i, 'term'); sold.add(j)
                elif R['short_exit_off_list']:
                    r = pre[1][i - lag][j]
                    if r == 0 or len(pre[0][i - lag]) - r + 1 > Ssh:
                        close_pos(j, o, i, 'off_list'); sold.add(j)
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
            if not shorts: cands = ((j, 1) for j in order)
            else:
                lo_ = pre[0][i - lag]; worst = lo_[::-1][:Lsh]; cands = []
                for k in range(max(len(order), len(worst))):
                    if k < len(order): cands.append((order[k], 1))
                    if k < len(worst): cands.append((worst[k], -1))
            nL = sum(1 for q in pos.values() if q['sd'] > 0); nS = len(pos) - nL
            for j, sd in cands:
                if nb >= R['max_buys']: break
                if sd > 0:
                    if nL >= R['max_positions']:
                        if not shorts or nS >= n_short: break
                        continue
                elif nS >= n_short:
                    if nL >= R['max_positions']: break
                    continue
                if j in pos or j in sold: continue
                o = O[i, j]
                if np.isnan(o) or o <= 0: continue
                pre_ = '' if sd > 0 else 'short_'
                if buyable is not None and not buyable[i, j]:
                    skips[pre_ + 'not_buyable'] += 1; continue
                n_tg = n_target if sd > 0 else sh_pct * E_open
                st_d = stop_d if sd > 0 else sh_stop
                if lot is None:
                    n_new = n_tg; sh = np.nan
                else:
                    no = NO[i, j]
                    if np.isnan(no) or no <= 0: continue
                    sh = np.floor(n_tg * usd / no / lot + 1e-9) * lot
                    if sh <= 0:
                        skips[pre_ + 'lot_too_small'] += 1; continue
                    n_new = sh * no / usd
                if R['risk_cap'] is not None:
                    risk = n_new * (st_d if st_d is not None else 1.0)
                    open_risk = sum(pos_risk(q) for q in pos.values())
                    if open_risk + risk > R['risk_cap'] * E_open + EPS:
                        skips[pre_ + 'risk_cap'] += 1
                        if cap_skip: continue
                        break
                if R['margin_cap'] is not None:
                    marg = sum(q['n'] * opx(k) / q['e'] for k, q in pos.items()) / R['leverage']
                    if marg + n_new / R['leverage'] > R['margin_cap'] * E_open + EPS:
                        skips[pre_ + 'margin_cap'] += 1
                        if cap_skip: continue
                        break
                c = side * n_new; cash -= c; real[sd] -= c
                if sd > 0:
                    tgt = o * (1 + R['target']) if R['target'] is not None else np.inf
                    stp = o * (1 - stop_d) if stop_d is not None else 0.0; nL += 1
                else:
                    tgt = -np.inf; stp = o * (1 + sh_stop) if sh_stop is not None else np.inf; nS += 1
                pos[j] = dict(n=n_new, e=o, stop=stp, tgt=tgt, hh=o, sd=sd, borrow=0.0,
                              armed=False, be=False, mfe=-np.inf, i0=i, cost=c, fund=0.0, sh=sh, nobar=0)
                last[j] = o; nb += 1
        # 5b. the index hedge: set to the long notional the robot holds right after its trades at this open
        if hedge is not None and not np.isnan(hO[i]) and hO[i] > 0:
            tgt_h = 0.0
            if h_on[i - 1]:
                tgt_h = sum(q['n'] * opx(k) / q['e'] for k, q in pos.items() if q['sd'] > 0)
                if h_mu is not None:
                    tgt_h = np.floor(tgt_h * usd / hNO[i] / h_mu + 1e-9) * h_mu * hNO[i] / usd
            delta = tgt_h - hq * hO[i]
            if abs(delta) > EPS:
                c = h_side * abs(delta); hcash += delta - c; hedge_cost += c; hedge_trades += 1
                hq = tgt_h / hO[i]
                if tgt_h <= EPS: hq = 0.0
        # 6. intraday stops at the stop price, targets at the target price; both in one session: the stop first
        for j in list(pos):
            lo = L[i, j]; hi = H[i, j]
            if pos[j]['sd'] < 0:
                if not np.isnan(hi) and hi >= pos[j]['stop']:
                    close_pos(j, pos[j]['stop'], i, 'stop')
            elif not np.isnan(lo) and lo <= pos[j]['stop']:
                close_pos(j, pos[j]['stop'], i, stop_why(pos[j], False))
            elif not np.isnan(hi) and hi >= pos[j]['tgt']:
                close_pos(j, pos[j]['tgt'], i, 'target')
        # 7. mark at the close; stop updates; update the peak; check the drawdown lock
        for j in pos: last[j] = Cf[i, j] if not np.isnan(Cf[i, j]) else last[j]
        for j, p in pos.items():
            if not np.isnan(C[i, j]): p['mfe'] = max(p['mfe'], p['sd'] * (C[i, j] / p['e'] - 1))
            if p['sd'] < 0: continue
            # V7: a high at or above entry x (1 + be_trigger) moves the stop to the entry from the next session
            if R['be_trigger'] is not None and not np.isnan(H[i, j]) and not p['be'] \
                    and H[i, j] >= p['e'] * (1 + R['be_trigger']) - EPS:
                p['be'] = True; p['stop'] = max(p['stop'], p['e'])
            if R['trail'] is None or np.isnan(H[i, j]): continue
            p['hh'] = max(p['hh'], H[i, j])
            if not p['armed'] and p['hh'] >= p['e'] * (1 + R['trail_trigger']) - EPS: p['armed'] = True
            if p['armed']: p['stop'] = max(p['stop'], p['e'], (1 - R['trail']) * p['hh'])
        E = cash + sum(p['n'] * p['sd'] * (last[j] / p['e'] - 1) for j, p in pos.items())
        notional = sum(p['n'] * last[j] / p['e'] for j, p in pos.items())
        n_sh = sum(p['n'] * last[j] / p['e'] for j, p in pos.items() if p['sd'] < 0) if shorts else 0.0
        val = {1: real[1] + sum(p['n'] * (last[j] / p['e'] - 1) for j, p in pos.items() if p['sd'] > 0),
               -1: real[-1] - sum(p['n'] * (last[j] / p['e'] - 1) for j, p in pos.items() if p['sd'] < 0), 0: 0.0}
        h_not = 0.0
        if hedge is not None:
            if not np.isnan(hC[i]): h_last = hC[i]
            if hq > 0: h_not = hq * h_last
            val[0] = hcash - h_not; E += val[0]
        pl = (val[1] - val_prev[1], val[-1] - val_prev[-1], val[0] - val_prev[0]); val_prev = val
        if locks:
            peak = max(peak, E)
            if not dd_locked and E <= (1 - R['dd_lock']) * peak + EPS:
                dd_locked = True; lock_events.append(dict(date=str(d.date()), at='close', equity=E, peak=peak))
                if scenario == 'C': restart_next = True
        rows.append((d, E, E_open, cash, notional, len(pos), nb, daily_block, dd_block_today, peak, regime_on,
                     notional - n_sh, n_sh, h_not) + pl)
        eq_prev_close = E
    daily = pd.DataFrame(rows, columns=['date', 'equity', 'equity_open', 'cash', 'notional', 'npos', 'buys',
                                        'daily_lock', 'dd_lock', 'peak', 'regime_on', 'long_notional', 'short_notional',
                                        'hedge_notional', 'pl_long', 'pl_short', 'pl_hedge']).set_index('date')
    daily['invested'] = daily.notional / daily.equity
    tr = pd.DataFrame(trades)
    info = dict(lock_events=lock_events, days_blocked_daily_lock=blocked_daily, days_blocked_dd_lock=blocked_dd,
                financing_paid=fin_paid, open_positions_at_end=len(pos), skips=skips, stale_exits=stale_exits,
                financing_long=fin_long, financing_short=fin_short, borrow_paid=borrow_paid, hedge_cost=hedge_cost,
                hedge_financing=hedge_fin, hedge_trades=hedge_trades)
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
