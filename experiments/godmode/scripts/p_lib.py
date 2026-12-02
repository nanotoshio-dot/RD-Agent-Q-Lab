# Common code of the plan's runs (plano.json): cells, draws, the parallel worker and the summaries.
# A task is one score panel (signal, universe, draw) over one period with a list of runs on it, so the ranking is
# prepared once per task. Tasks run in 4 forked processes.
import os, sys, json, time
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); sys.path.insert(0, HERE)
import sim as SIM, alloc as ALLOC, signals as SG
RES = f'{EXP}/resultados'; W = SG.W
PLAN = json.load(open(f'{EXP}/plano.json'))
PERIODS = {k: tuple(v) for k, v in PLAN['periods'].items()}
PERIODS['MOM_2005_2015'] = ('2005-01-03', '2015-12-31')
COSTS = {k: dict(round_trip=v['round_trip'], fin_markup=v['fin_markup']) for k, v in PLAN['costs'].items() if isinstance(v, dict)}
COSTS['severe'] = COSTS.pop('severe_information_only')
SIZING = PLAN['factors']['sizing']
EXIT = {'X1': (10, 1), 'X2': (None, 1), 'X3': (None, 2)}             # hold_days, sell_rank as a multiple of list_size
REGIME = {'R0': (None, 'no_new_buys'), 'R1': ('SMA200_ON', 'no_new_buys'), 'R2': ('SMA200_ON', 'flat')}
NOISE = 0.06
ENV = {}; CACHE = {}


def rules(sizing, exit, regime, cost='base', **over):
    """The rules dict of sim.sim for one cell, with the plan's robot_defaults."""
    d = PLAN['robot_defaults']
    r = dict(stop=d['stop'], max_buys=d['max_buys'], margin_cap=d['margin_cap'], leverage=d['leverage'], lot_step=d['lot_step'],
             account_start=d['account_start'], cap_mode=d['cap_mode'], stale_exit_sessions=d['stale_exit_sessions'],
             exit_off_list=True)
    r.update(SIZING[sizing]); hd, mult = EXIT[exit]
    r['hold_days'] = hd; r['sell_rank'] = mult * r['list_size']; r['regime_mode'] = REGIME[regime][1]
    r['fin_markup'] = COSTS[cost]['fin_markup'] if isinstance(cost, str) else cost['fin_markup']
    r.update(over)
    return r


def run_spec(sizing, exit, regime, cost='base', scenario='A', buyable=False, keep=False, tag='', **over):
    c = COSTS[cost] if isinstance(cost, str) else cost
    return dict(sizing=sizing, exit=exit, regime=regime, cost=cost if isinstance(cost, str) else json.dumps(cost), scenario=scenario,
                round_trip=c['round_trip'], rules=rules(sizing, exit, regime, cost, **over), buyable=buyable, keep=keep, tag=tag)


def load_env():
    if ENV: return ENV
    A, U, rf = SG.load(); cols = U['stock_cols']
    S = pd.read_pickle(f'{W}/signals.pkl')
    neg = U['NEGOCIAVEL'].any(axis=0).values
    ENV.update(A=A, U=U, cols=cols, dates=A['close'].index, rf=rf.values.astype(float),
               O=A['open'][cols].values, H=A['high'][cols].values, L=A['low'][cols].values, C=A['close'][cols].values,
               NO=A['nominal_open'][cols].values, signals=S, regimes=pd.read_pickle(f'{W}/regimes.pkl'),
               masks={k: U[k].values for k in ('PIT', 'ATUAL', 'NEGOCIAVEL')},
               buyable=np.tile(neg, (len(A['close'].index), 1)))
    return ENV


def panel_name(signal, draw):
    """plano.json draws.model_seed: for the signal ML, draw 0 is ML_s42 and draw d >= 1 is ML_s(42 + ((d - 1) mod 10))."""
    if signal == 'ML': return 'ML_s42' if draw == 0 else f'ML_s{42 + ((draw - 1) % 10)}'
    return signal


def noise(draw, shape):
    return np.random.default_rng(1000 + draw).standard_normal(shape)


def rows_of(start, end, lag=2):
    d = ENV['dates']
    return max(0, int(np.searchsorted(d, pd.Timestamp(start))) - lag), int(np.searchsorted(d, pd.Timestamp(end), side='right')) - 1


def build_scores(signal, universe, draw, start, end, raw=False, null_k=None, null_block=10):
    """(T,N) score array used by the robot, NaN outside the rows the period needs.
    raw: the signal as it is inside the universe (E2). Otherwise daily normal scores inside the universe, plus
    0.06 x Z_draw for draw >= 1. null_k: a random ranking, standard normal scores for the shares of the universe, redrawn
    every 10 sessions in blocks from the first day of the period, rng default_rng(5000 + k). null_block: the block length
    in sessions (10 in the plan; CORRECAO.md adds a null that redraws every N sessions, N the finalist's mean sessions held)."""
    E = ENV; T, N = E['C'].shape; a, b = rows_of(start, end)
    M = E['masks'][universe]
    S = np.full((T, N), np.nan)
    if null_k is not None:
        first = int(np.searchsorted(E['dates'], pd.Timestamp(start)))          # first session of the period
        nb = (b - first) // null_block + 1
        z = np.random.default_rng(5000 + null_k).standard_normal((nb, N))
        for r in range(a, b + 1):                                              # scores of row r are used on session r+1
            blk = max(0, (r + 1 - first) // null_block)
            S[r] = np.where(M[r], z[min(blk, nb - 1)], np.nan)
        return S
    x = E['signals'][panel_name(signal, draw)].iloc[a:b + 1]
    m = M[a:b + 1]
    if raw:
        S[a:b + 1] = np.where(m, x.values, np.nan); return S
    q = SG.normal_scores(x, m).values
    if draw >= 1: q = q + NOISE * noise(draw, (T, N))[a:b + 1]
    S[a:b + 1] = q
    return S


def summary(eq, tr, info, daily):
    m = SIM.metrics(eq, tr, daily, info)
    yrs = len(eq) / 252; me = float(daily.equity.mean())
    out = dict(sharpe=m['sharpe'], cagr=m['cagr'], mdd=m['mdd'], vol=m['vol'], trades=m['trades'], trades_year=m['trades'] / yrs,
               mean_hold_sessions=m.get('mean_hold_sessions', np.nan), hit=m.get('hit', np.nan),
               cost_pct_year=m['costs_paid'] / me / yrs, fin_pct_year=m['financing_paid'] / me / yrs,
               mean_positions=float(daily.npos.mean()), invested=m['mean_invested_fraction'], stale_exits=m['stale_exits'],
               final_equity=m['final_equity'], worst_year=m['worst_year'], worst_year_return=m['worst_year_return'],
               dd_locks=m['dd_locks'], dd_lock_dates=m['dd_lock_dates'])
    out.update({'skip_' + k: v for k, v in m['skips'].items()})
    out.update({'exit_' + k: v for k, v in m['exits_by_reason'].items()})
    return out


def run_task(t):
    """t: dict(signal, universe, draw, period or (start, end), raw=False, null_k=None, runs=[run_spec...], meta={...}).
    Returns a list of (row dict, equity Series or None)."""
    E = ENV
    start, end = PERIODS[t['period']] if isinstance(t['period'], str) else t['period']
    S = build_scores(t['signal'], t['universe'], t.get('draw', 0), start, end, t.get('raw', False), t.get('null_k'), t.get('null_block', 10))
    pre = SIM.prep(S)
    out = []
    for r in t['runs']:
        reg = REGIME[r['regime']][0]
        eq, tr, info, d = SIM.sim(E['dates'], E['O'], E['H'], E['L'], E['C'], S, r.get('scenario', 'A'), r['round_trip'],
                                  r.get('fin', 0.0), start=start, end=end, rules=r['rules'], NO=E['NO'],
                                  regime=E['regimes'][reg].values if reg else None, rf=E['rf'], pre=pre,
                                  buyable=E['buyable'] if r.get('buyable') else None)
        row = dict(signal=t['signal'], universe=t['universe'], draw=t.get('draw', 0), null_k=t.get('null_k'),
                   null_block=t.get('null_block', 10) if t.get('null_k') is not None else None,
                   period=t['period'] if isinstance(t['period'], str) else f'{start}..{end}',
                   sizing=r.get('sizing'), exit=r.get('exit'), regime=r['regime'], cost=r.get('cost'), scenario=r.get('scenario', 'A'),
                   lot=r['rules'].get('lot_step'), tag=r.get('tag', ''))
        row.update(t.get('meta') or {})
        row.update(summary(eq, tr, info, d))
        keep = r.get('keep')
        extra = None
        if keep == 'full': extra = dict(eq=eq, tr=tr, daily=d)
        elif keep: extra = eq
        out.append((row, extra))
    return out


def run_tasks(tasks, procs=4, label=''):
    load_env(); t0 = time.time(); res = []
    if procs > 1 and len(tasks) > 1:
        with Pool(procs) as p:
            for n, o in enumerate(p.imap(run_task, tasks, chunksize=1)):
                res.extend(o)
                if (n + 1) % max(1, len(tasks) // 10) == 0: print(f'  {label} {n + 1}/{len(tasks)} tasks {time.time() - t0:.0f}s', flush=True)
    else:
        for t in tasks: res.extend(run_task(t))
    rows = pd.DataFrame([r for r, _ in res]); kept = [e for _, e in res]
    print(f'{label}: {len(rows)} runs in {time.time() - t0:.0f}s', flush=True)
    return rows, kept


def returns(eq, E0=1.0):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] / E0 - 1
    return r


def sharpe(r):
    r = np.asarray(r, float); sd = r.std(ddof=1)
    return float(r.mean() / sd * np.sqrt(252)) if sd > 0 else float('nan')


def mdd_of_returns(r):
    e = np.r_[1.0, np.cumprod(1 + np.asarray(r, float))]
    return float((e / np.maximum.accumulate(e) - 1).min())


def jd(o):
    """JSON-safe copy."""
    if isinstance(o, dict): return {str(k): jd(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [jd(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else round(float(o), 6)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    return o
