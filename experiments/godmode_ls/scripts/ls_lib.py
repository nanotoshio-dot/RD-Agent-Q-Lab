# Common code of the runs of plano_ls.json: the candidates' rules, costs, draws, the parallel worker and the summaries.
# Data, universes and signals are the corrected ones of experiments/godmode, rebuilt in /tmp/godmode with that folder's
# scripts (dl.py, build.py, signals.py). The draw conventions are copied from experiments/godmode/scripts/p_lib.py.
# A task is one score panel (signal, draw, period) with a list of runs on it, so the ranking is prepared once.
import os, sys, json, time
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); sys.path.insert(0, HERE)
import sim as SIM, alloc as ALLOC, signals as SG
# LS_W and LS_RES point test_dry.py at a synthetic work folder; the real runs use /tmp/godmode and resultados/
W = os.environ.get('LS_W', SG.W); SG.W = W; RES = os.environ.get('LS_RES', f'{EXP}/resultados')
PLAN = json.load(open(f'{EXP}/plano_ls.json'))
PERIODS = {k: tuple(v) for k, v in PLAN['periods'].items() if k != 'note'}
NOISE = 0.06                                                         # experiments/godmode/plano.json, draws.noise
DRAWS = list(range(1, int(os.environ.get('LS_DRAWS', 20)) + 1))      # LS_DRAWS, LS_NULLS, LS_BOOT: only for dry runs of the code
N_NULL = int(os.environ.get('LS_NULLS', 100)); N_BOOT = int(os.environ.get('LS_BOOT', 5000)); BOOT_SEED = 20261202
ENV = {}

# ---- costs (plano_ls.json, costs): round trip, long markup over rf, short markup under rf, borrow
SHARE = {'base': (0.0015, 0.03, 0.03, 0.005), 'stress': (0.004, 0.055, 0.055, 0.015), 'severe': (0.008, 0.065, 0.065, 0.02)}
INDEX = {'base': (0.0005, 0.005, 0.005, 0.0), 'stress': (0.0015, 0.02, 0.02, 0.0), 'cash': (0.0015, 0.03, 0.03, 0.0)}

# ---- the robots. Common: top/bottom 20, 8% of equity each, 20% stop, max 10 entries a day, margin cap 30% with leverage 5,
# 0.1-share lots on USD 1,000, cap_mode 'skip', stale exit after 5 sessions (robot_defaults of experiments/godmode/plano.json)
ROBOTS = {
    'LS_MOM': dict(signal='MOM_12_1', hold_days=None, short_positions=5, risk_cap=0.16),
    'LS_ML': dict(signal='ML', hold_days=10, short_positions=5, risk_cap=0.16),
    'HEDGE_MOM': dict(signal='MOM_12_1', hold_days=None, short_positions=0, risk_cap=0.08, hedge=True),
    'F_MOM': dict(signal='MOM_12_1', hold_days=None, short_positions=0, risk_cap=0.08),
    'C0': dict(signal='ML', hold_days=10, short_positions=0, risk_cap=0.08),
}
CANDIDATES = ['LS_MOM', 'LS_ML', 'IDX_LS', 'HEDGE_MOM']


def periods_of(name):
    return ('P1_ML', 'P2') if ROBOTS.get(name, {}).get('signal') == 'ML' else ('P1_MOM_IDX', 'P2')


def rules(name, cost='base'):
    c = ROBOTS[name]; rt, lmk, smk, bw = SHARE[cost]
    return dict(list_size=20, sell_rank=20, exit_off_list=True, max_positions=5, max_buys=10, hold_days=c['hold_days'], stop=0.20,
                notional_pct=0.08, risk_cap=c['risk_cap'], leverage=5.0, margin_cap=0.30, lot_step=0.1, account_start=1000.0,
                cap_mode='skip', stale_exit_sessions=5, fin_markup=lmk, short_positions=c['short_positions'], short_list_size=20,
                short_sell_rank=20, short_fin_markup=smk, borrow=bw)


def run_spec(name, var='base', cost='base', scenario='A', buyable=False, hedge_units=None):
    """One run of a robot. var: the label of the variant (base, stress, severe, C, neg, hedge_1share)."""
    return dict(name=name, var=var, cost=cost, scenario=scenario, buyable=buyable, hedge_units=hedge_units,
                round_trip=SHARE[cost][0], rules=rules(name, cost), hedge=bool(ROBOTS[name].get('hedge')))


def load_env():
    if ENV: return ENV
    A, U, rf = SG.load(); cols = U['stock_cols']
    S = pd.read_pickle(f'{W}/signals.pkl')
    neg = U['NEGOCIAVEL'].any(axis=0).values
    ENV.update(A=A, U=U, cols=cols, dates=A['close'].index, rf=rf.values.astype(float),
               O=A['open'][cols].values, H=A['high'][cols].values, L=A['low'][cols].values, C=A['close'][cols].values,
               NO=A['nominal_open'][cols].values, signals=S, regimes=pd.read_pickle(f'{W}/regimes.pkl'),
               PIT=U['PIT'].values, buyable=np.tile(neg, (len(A['close'].index), 1)))
    return ENV


def panel_name(signal, draw):
    """experiments/godmode/plano.json draws.model_seed: for ML, draw 0 is ML_s42 and draw d >= 1 is ML_s(42 + ((d - 1) mod 10))."""
    if signal == 'ML': return 'ML_s42' if draw == 0 else f'ML_s{42 + ((draw - 1) % 10)}'
    return signal


def rows_of(start, end, lag=2):
    d = ENV['dates']
    return max(0, int(np.searchsorted(d, pd.Timestamp(start))) - lag), int(np.searchsorted(d, pd.Timestamp(end), side='right')) - 1


def build_scores(signal, draw, start, end, null_k=None, null_block=10):
    """(T,N) scores used by the robot, NaN outside the rows the period needs: daily normal scores inside PIT, plus
    0.06 x Z_draw for draw >= 1 (Z_draw = default_rng(1000 + draw) on the whole panel). null_k: a random ranking, standard
    normal scores for the shares of PIT, redrawn every null_block sessions in blocks from the first day of the period,
    rng default_rng(7000 + k) (plano_ls.json, benchmarks.NULL)."""
    E = ENV; T, N = E['C'].shape; a, b = rows_of(start, end)
    M = E['PIT']; S = np.full((T, N), np.nan)
    if null_k is not None:
        first = int(np.searchsorted(E['dates'], pd.Timestamp(start)))
        nb = (b - first) // null_block + 1
        z = np.random.default_rng(7000 + null_k).standard_normal((nb, N))
        for r in range(a, b + 1):                                      # the scores of row r are used on session r + 1
            S[r] = np.where(M[r], z[min(max(0, (r + 1 - first) // null_block), nb - 1)], np.nan)
        return S
    x = E['signals'][panel_name(signal, draw)].iloc[a:b + 1]
    q = SG.normal_scores(x, M[a:b + 1]).values
    if draw >= 1: q = q + NOISE * np.random.default_rng(1000 + draw).standard_normal((T, N))[a:b + 1]
    S[a:b + 1] = q
    return S


def monthly(eq, E0=1.0):
    me = eq.groupby(eq.index.to_period('M')).last(); prev = me.shift(1); prev.iloc[0] = E0
    return me / prev - 1


def month_stats(m):
    return dict(months=int(len(m)), months_positive=float((m > 0).mean()), month_median=float(m.median()), month_best=float(m.max()),
                month_worst=float(m.min()), months_10pct_or_more=int((m >= 0.10).sum()))


def returns(eq, E0=1.0):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] / E0 - 1
    return r


def summary_sim(eq, tr, info, daily):
    m = SIM.metrics(eq, tr, daily, info); yrs = len(eq) / 252; me = float(daily.equity.mean())
    prev = daily.equity.shift(1); prev.iloc[0] = 1.0
    out = dict(cagr=m['cagr'], sharpe=m['sharpe'], mdd=m['mdd'], vol=m['vol'], worst_year=m['worst_year'], worst_year_return=m['worst_year_return'],
               final_equity=m['final_equity'], trades_year=m['trades'] / yrs, mean_hold_sessions=m.get('mean_hold_sessions', np.nan),
               # each part's P&L over the previous close's equity, summed over a year (the parts add up to the mean daily return x 252)
               ret_long=float((daily.pl_long / prev).mean() * 252), ret_short=float((daily.pl_short / prev).mean() * 252),
               ret_hedge=float((daily.pl_hedge / prev).mean() * 252),
               gross=float(((daily.notional + daily.hedge_notional) / daily.equity).mean()),
               net=float(((daily.long_notional - daily.short_notional - daily.hedge_notional) / daily.equity).mean()),
               long_exposure=float((daily.long_notional / daily.equity).mean()), short_exposure=float((daily.short_notional / daily.equity).mean()),
               hedge_exposure=float((daily.hedge_notional / daily.equity).mean()), hedge_days=float((daily.hedge_notional > 0).mean()),
               mean_positions=float(daily.npos.mean()),
               cost_pct_year=(m['costs_paid'] + info['hedge_cost']) / me / yrs,
               fin_long_pct_year=info['financing_long'] / me / yrs, fin_short_pct_year=info['financing_short'] / me / yrs,
               borrow_pct_year=info['borrow_paid'] / me / yrs, hedge_cost_pct_year=info['hedge_cost'] / me / yrs,
               hedge_fin_pct_year=info['hedge_financing'] / me / yrs, hedge_trades_year=info['hedge_trades'] / yrs,
               stale_exits=m['stale_exits'], dd_locks=m['dd_locks'])
    for sd, k in ((1, 'long'), (-1, 'short')):
        t = tr[tr.side == sd] if len(tr) else tr
        out[f'trades_year_{k}'] = len(t) / yrs
        out[f'mean_hold_sessions_{k}'] = float(t.sessions.mean()) if len(t) else np.nan
        out[f'hit_{k}'] = float((t.net > 0).mean()) if len(t) else np.nan
        out[f'stops_year_{k}'] = float(t.why.isin(['stop', 'gap_stop']).sum() / yrs) if len(t) else 0.0
    out.update({'skip_' + k: v / yrs for k, v in m['skips'].items()})
    out.update(month_stats(monthly(eq)))
    return out


def hedge_arg(units=None):
    E = ENV; A = E['A']
    return dict(on=~E['regimes']['SMA200_ON'].values.astype(bool), O=A['open']['SPY'].values, C=A['close']['SPY'].values,
                NO=A['nominal_open']['SPY'].values, min_units=units)


def run_task(t):
    """t: dict(signal, draw, period, null_k=None, null_block=None, runs=[run_spec...]). Returns a list of dicts:
    row (scalars), r (daily returns), and for draw 0 the equity."""
    E = ENV; start, end = PERIODS[t['period']]
    S = build_scores(t['signal'], t.get('draw', 0), start, end, t.get('null_k'), t.get('null_block') or 10)
    pre = SIM.prep(S); out = []
    for r in t['runs']:
        hg = None
        if r['hedge']:
            rt, lmk, smk, bw = INDEX[r['cost']]
            hg = dict(hedge_arg(r.get('hedge_units')), round_trip=rt, short_markup=smk, borrow=bw)
        eq, tr, info, d = SIM.sim(E['dates'], E['O'], E['H'], E['L'], E['C'], S, r['scenario'], r['round_trip'], 0.0, start=start, end=end,
                                  rules=r['rules'], NO=E['NO'], rf=E['rf'], pre=pre, buyable=E['buyable'] if r['buyable'] else None, hedge=hg)
        row = dict(name=r['name'], var=r['var'], period=t['period'], draw=t.get('draw', 0), null_k=t.get('null_k'), null_block=t.get('null_block'))
        row.update(summary_sim(eq, tr, info, d))
        out.append(dict(row=row, r=returns(eq).values, eq=eq if (t.get('draw', 0) == 0 and t.get('null_k') is None) else None))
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
    print(f'{label}: {len(res)} runs in {time.time() - t0:.0f}s', flush=True)
    return res


def run_alloc(w, cost, period, min_units=None, band=0.05):
    """A weight series on SPY (decided at the close, traded at the next open) under an index cost model."""
    E = ENV; A = E['A']; s, e = PERIODS[period]; rt, lmk, smk, bw = INDEX[cost] if isinstance(cost, str) else cost
    eq, tr, info, d = ALLOC.alloc(E['dates'], A['open'][['SPY']].values, A['close'][['SPY']].values, np.asarray(w, float).reshape(-1, 1),
                                  round_trip=rt, start=s, end=e, NO=A['nominal_open'][['SPY']].values, rebalance_band=band, fin_markup=lmk,
                                  short_markup=smk, borrow=bw, rf=E['rf'], min_units=min_units, account_start=1000.0)
    st = ALLOC.stats(eq); yrs = len(eq) / 252; me = float(d.equity.mean())
    row = dict(cagr=st['cagr'], sharpe=st['sharpe'], mdd=st['mdd'], vol=st['vol'], worst_year=st['worst_year'], worst_year_return=st['worst_year_return'],
               final_equity=st['final_equity'], trades_year=info['trades'] / yrs, switches_year=info['sign_flips'] / yrs,
               gross=float((d.notional / d.equity).mean()), net=float((d.net_notional / d.equity).mean()),
               days_short=float((d.net_notional < 0).mean()), days_flat=float((d.notional == 0).mean()),
               cost_pct_year=info['costs_paid'] / me / yrs, fin_long_pct_year=info['financing_long'] / me / yrs,
               fin_short_pct_year=info['financing_short'] / me / yrs, borrow_pct_year=info['borrow_paid'] / me / yrs,
               year_returns=st['year_returns'])
    row.update(month_stats(monthly(eq)))
    return eq, row


def sharpe_rows(X):
    return X.mean(axis=-1) / X.std(axis=-1, ddof=1) * np.sqrt(252)


def stationary_idx(T, B, mean_block, rng):
    """As experiments/godmode/scripts/s5_holdout.py: B stationary-bootstrap resamples of T sessions."""
    idx = np.empty((B, T), dtype=np.int64); idx[:, 0] = rng.integers(0, T, B)
    jump = rng.random((B, T)) < 1.0 / mean_block; new = rng.integers(0, T, (B, T))
    for t in range(1, T): idx[:, t] = np.where(jump[:, t], new[:, t], (idx[:, t - 1] + 1) % T)
    return idx


def jd(o):
    """JSON-safe copy."""
    if isinstance(o, dict): return {str(k): jd(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [jd(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else round(float(o), 6)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.bool_,)): return bool(o)
    return o
