# Step 6 of plano.json: the information-only parts E1..E5. Run after s5_holdout.py.
#   python s6_info.py e1 e2 e3 e4 e4v e5     (any subset)
import sys, json, itertools
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from p_lib import *
from s5_holdout import key, bench_alloc, excess_stats
H = 'HOLDOUT'; E3_DRAWS = list(range(1, 21)); E4_DRAWS = list(range(1, 21))


def e1():
    E = ENV; S = E['signals']; U = E['U']; C = E['A']['close'][E['cols']]
    fwd = {10: (C.shift(-11) / C.shift(-1) - 1).values, 21: (C.shift(-22) / C.shift(-1) - 1).values}
    items = [(f'ML_s{s}', 'PIT', 'ML') for s in range(42, 52)] + [('ML_ENS', 'PIT', 'ML_ENS'), ('MOM_12_1', 'PIT', 'MOM_12_1'), ('ML_ATUAL', 'ATUAL', 'ML_ATUAL')]
    rows = []
    for name, uni, label in items:
        x = S[name].where(U[uni]).values
        for per in ['DEV_ML', H] + (['MOM_2005_2015'] if label == 'MOM_12_1' else []):
            a, b = rows_of(*PERIODS[per], lag=0)
            acc = {h: dict(ic=[], top20=[], dec=[]) for h in fwd}; turn = []; prev = None
            for i in range(a, b + 1):
                s = x[i]; ok = ~np.isnan(s)
                if ok.sum() < 50: prev = None; continue
                idx = np.where(ok)[0]; o = idx[np.argsort(-s[idx], kind='stable')]
                t20 = set(o[:20].tolist())
                if prev is not None: turn.append(1 - len(t20 & prev) / 20.0)
                prev = t20
                for h, F in fwd.items():
                    f = F[i]; k = ok & ~np.isnan(f)
                    if k.sum() < 50: continue
                    acc[h]['ic'].append(spearmanr(s[k], f[k])[0])
                    ok2 = o[~np.isnan(f[o])]; ew = f[k].mean()
                    acc[h]['top20'].append(f[ok2[:20]].mean() - ew); acc[h]['dec'].append(f[ok2[:max(1, len(ok2) // 10)]].mean() - ew)
            r = dict(signal=label, panel=name, universe=uni, period=per, days=len(acc[10]['ic']), top20_replaced_per_day=float(np.mean(turn)))
            for h in fwd:
                ic = np.array(acc[h]['ic'])
                r[f'ic{h}'] = ic.mean(); r[f'ic{h}_t_naive'] = ic.mean() / ic.std(ddof=1) * np.sqrt(len(ic))
                r[f'top20_excess{h}'] = np.mean(acc[h]['top20']); r[f'decile_excess{h}'] = np.mean(acc[h]['dec'])
            rows.append(r)
    d = pd.DataFrame(rows)
    num = [c for c in d.columns if c not in ('signal', 'panel', 'universe', 'period')]
    g = d.groupby(['signal', 'universe', 'period'], sort=False)[num].mean().reset_index()
    g.insert(1, 'panels', g.signal.map(d.groupby('signal').panel.nunique()))
    g.to_csv(f'{RES}/e1_sinais.csv', index=False, float_format='%.6f'); print(g.to_string())


def e2():
    # the earlier setup: C0 rules with sim's defaults (fractional lots, flat financing 0.05, cap_mode 'stop', no stale exit), raw scores, draw 0
    r = dict(round_trip=0.0015, fin=0.05, rules={}, regime='R0', sizing='P5x8', exit='X1', cost='rt 0.0015, fin 0.05 flat')
    tasks = [dict(signal=s, universe=u, draw=0, raw=True, period=p, runs=[r]) for s, u in (('ML_ATUAL', 'ATUAL'), ('ML', 'PIT')) for p in ('DEV_ML', H)]
    rows, _ = run_tasks(tasks, procs=1, label='E2')
    ref = {('ML_ATUAL', 'DEV_ML'): 0.242, ('ML_ATUAL', H): 0.099}
    rows['rdcal_alvo8_V1_cagr'] = [ref.get((a, b)) for a, b in zip(rows.signal, rows.period)]
    rows = rows[['signal', 'universe', 'period', 'cagr', 'sharpe', 'mdd', 'trades', 'hit', 'mean_hold_sessions', 'worst_year', 'worst_year_return', 'rdcal_alvo8_V1_cagr']]
    rows.to_csv(f'{RES}/e2_sobrevivencia.csv', index=False, float_format='%.6f'); print(rows.to_string())


def e3():
    sel = json.load(open(f'{RES}/selecao.json'))['finalists']
    tasks = []
    for sig in ('ML', 'ML_ENS', 'MOM_12_1'):
        dev = 'DEV_MOM' if sig == 'MOM_12_1' else 'DEV_ML'
        for per, kind in ((dev, 'DEV'), (H, H)):
            for d in E3_DRAWS:
                tasks.append(dict(signal=sig, universe='PIT', draw=d, period=per, meta=dict(kind=kind),
                                  runs=[run_spec(sz, ex, rg) for sz in SIZING for ex in EXIT for rg in REGIME]))
    rows, _ = run_tasks(tasks, label='E3')
    pd.to_pickle(rows, f'{W}/e3_runs.pkl')
    cell = rows.groupby(['kind', 'signal', 'sizing', 'exit', 'regime'])[['sharpe', 'cagr', 'mdd']].mean().reset_index()
    out = []
    for kind in ('DEV', H):
        c = cell[cell.kind == kind]
        for f in ('signal', 'sizing', 'exit', 'regime'):
            for l, g in c.groupby(f, sort=False):
                out.append(dict(period=kind, factor=f, level=l, cells=len(g), sharpe=g.sharpe.mean(), cagr=g.cagr.mean(), mdd=g.mdd.mean()))
    m = pd.DataFrame(out); m.to_csv(f'{RES}/e3_medias_por_nivel.csv', index=False, float_format='%.6f'); print(m.to_string())
    piv = cell.pivot(index=['signal', 'sizing', 'exit', 'regime'], columns='kind', values='sharpe')
    assert len(piv) == 108
    rk = piv[H].rank(ascending=False)
    extra = dict(cells=108, draws=f'{E3_DRAWS[0]}..{E3_DRAWS[-1]}',
                 rank_on_holdout_by_sharpe={n: int(rk[(c['signal'], c['sizing'], c['exit'], c['regime'])]) for n, c in sel.items() if isinstance(c, dict)},
                 rank_on_dev_by_sharpe={n: int(piv['DEV'].rank(ascending=False)[(c['signal'], c['sizing'], c['exit'], c['regime'])]) for n, c in sel.items() if isinstance(c, dict)},
                 spearman_dev_vs_holdout_sharpe=dict(all_108=float(spearmanr(piv['DEV'], piv[H])[0]),
                                                     ML_cells_72=float(spearmanr(piv['DEV'].drop('MOM_12_1'), piv[H].drop('MOM_12_1'))[0]),
                                                     MOM_cells_36=float(spearmanr(piv['DEV'].loc['MOM_12_1'], piv[H].loc['MOM_12_1'])[0])),
                 note='ML cells use DEV_ML and MOM cells DEV_MOM as their development period')
    json.dump(jd(extra), open(f'{RES}/e3_postos.json', 'w'), indent=1); print(json.dumps(jd(extra), indent=1))


def finalists():
    sel = json.load(open(f'{RES}/selecao.json'))['finalists']
    F = {n: sel[n] for n in ('F_ML', 'F_MOM', 'C0')}
    uniq = {}
    for n, c in F.items(): uniq.setdefault(key(c), (c, []))[1].append(n)
    return F, uniq


def e4v():
    F, uniq = finalists()
    grid = [dict(round_trip=rt, fin_markup=mk) for rt in (0.0015, 0.004, 0.008, 0.012) for mk in (0.03, 0.05, 0.08)]
    tasks = []
    for k, (c, names) in uniq.items():
        z = (c['sizing'], c['exit'], c['regime'])
        for d in [0] + E4_DRAWS:
            runs = [run_spec(*z, scenario='B', tag='scenario_B'), run_spec(*z, scenario='C', tag='scenario_C')]
            if d >= 1:
                runs += [run_spec(*z, tag='base'), run_spec(*z, tag='lot_step_None', lot_step=None), run_spec(*z, tag='account_500', account_start=500),
                         run_spec(*z, tag='account_5000', account_start=5000), run_spec(*z, tag='as_live', buyable=True),
                         run_spec(*z, tag='signal_lag_2', signal_lag=2), run_spec(*z, cost='severe', tag='severe_cost')]
                runs += [run_spec(*z, cost=g, tag=f"grid_rt{g['round_trip']}_fin{g['fin_markup']}") for g in grid]
            tasks.append(dict(signal=c['signal'], universe='PIT', draw=d, period=H, runs=runs, meta=dict(cfg=k)))
            if d >= 1:
                # universe ATUAL: the ML signals score PIT rows only, so the ML family uses ML_ATUAL there (one model, no seed draws)
                sig = c['signal'] if c['signal'] == 'MOM_12_1' else 'ML_ATUAL'
                tasks.append(dict(signal=sig, universe='ATUAL', draw=d, period=H, runs=[run_spec(*z, tag='universe_ATUAL')], meta=dict(cfg=k)))
    rows, _ = run_tasks(tasks, label='E4 variants')
    pd.to_pickle(rows, f'{W}/e4_runs.pkl')
    out = []
    for (k, tag), g in rows.groupby(['cfg', 'tag'], sort=False):
        g1 = g[g.draw >= 1]; r = dict(config='/'.join(uniq[k][1]), cfg=k, variant=tag, draws=len(g1))
        for c in ('sharpe', 'cagr', 'mdd', 'trades_year', 'mean_positions', 'invested', 'cost_pct_year', 'fin_pct_year', 'dd_locks', 'skip_lot_too_small', 'skip_not_buyable'):
            r[c] = g1[c].mean() if c in g1 and g1[c].notna().any() else np.nan
        if tag.startswith('scenario'):
            r['dd_lock_dates_draw_0'] = g[g.draw == 0].dd_lock_dates.iloc[0]
            r['days_buys_blocked_draw_0'] = int(g[g.draw == 0].skip_dd_lock.iloc[0] + g[g.draw == 0].skip_daily_lock.iloc[0])
        if tag.startswith('grid'):
            r['round_trip'] = float(tag.split('_')[1][2:]); r['fin_markup'] = float(tag.split('_')[2][3:])
        out.append(r)
    o = pd.DataFrame(out); o.to_csv(f'{RES}/e4_variantes.csv', index=False, float_format='%.6f')
    print(o.drop(columns=['cfg']).to_string())


def e4f():
    E = ENV; F, uniq = finalists(); dts = E['dates']
    b = rows_of(*PERIODS[H])[1]; per = (str(dts[b - 251].date()), str(dts[b].date()))
    cfgs = {'/'.join(n): c for k, (c, n) in uniq.items()}
    for sz in SIZING: cfgs[f'ML {sz} X1 R0'] = dict(signal='ML', sizing=sz, exit='X1', regime='R0')
    out = []
    for name, c in cfgs.items():
        for case in ('PIT', 'as_live'):
            t = dict(signal=c['signal'], universe='PIT', draw=0, period=per,
                     runs=[run_spec(c['sizing'], c['exit'], c['regime'], buyable=case == 'as_live', keep='full')])
            (row, e), = run_task(t)
            d = e['daily']; tr = e['tr']; R = t['runs'][0]['rules']; L = R['list_size']; pct = R['notional_pct']
            S = build_scores(c['signal'], 'PIT', 0, *per); order = SIM.prep(S)[0]
            names = 0; refused = 0; nb = 0
            for day in d.index:
                i = dts.get_loc(day); o = order[i - 1][:L]; no = E['NO'][i, o]; ok = ~np.isnan(no)
                if case == 'as_live': nb += int((~E['buyable'][i, o]).sum()); ok &= E['buyable'][i, o]
                sh = np.floor(pct * d.equity_open[day] * 1000.0 / no[ok] / 0.1 + 1e-9) * 0.1
                names += len(o); refused += int((sh <= 0).sum())
            ticket = (tr.notional / (pct * d.equity_open.reindex(tr.entry_date).values)).mean() if len(tr) else np.nan
            out.append(dict(config=name, case=case, sessions=len(d), list_names=names, share_refused_for_lot_size=refused / names,
                            share_not_offered=nb / names if case == 'as_live' else 0.0, realised_over_target_ticket=ticket,
                            mean_positions=row['mean_positions'], max_positions=R['max_positions'], invested_fraction=row['invested'],
                            target_invested=R['max_positions'] * pct, skips_lot_too_small=row['skip_lot_too_small'],
                            skips_risk_cap=row['skip_risk_cap'], skips_margin_cap=row['skip_margin_cap'], trades_closed=row['trades']))
    o = pd.DataFrame(out); o.insert(2, 'period', f'{per[0]}..{per[1]}')
    o.to_csv(f'{RES}/e4_viabilidade.csv', index=False, float_format='%.6f'); print(o.to_string())


def e5():
    E = ENV; A = E['A']; dts = E['dates']; reg = E['regimes']
    cm = {'cash_cfd': (0.0015, 0.03), 'futures_cfd': (0.0005, 0.005)}
    pers = {'2005-2019': ('2005-01-03', '2019-12-31'), H: PERIODS[H]}
    one = np.ones(len(dts))
    W1 = {'T0': one, 'T1': reg['SMA200_ON'].values.astype(float), 'T2': reg['SMA10M_ON'].values.astype(float)}
    # G1: one third each in SPY, EFA, EEM when its own month-end close (quoted close, without dividends) is above the mean
    # of its last 10 month-end closes; decided at month end, traded at the next open, nothing done in between
    g = ['SPY', 'EFA', 'EEM']; rc = A['rawclose'][g]
    ym = dts.to_period('M'); last = np.r_[ym[1:] != ym[:-1], False]
    me = rc[last]; on = (me > me.rolling(10, min_periods=10).mean())
    Wg = pd.DataFrame(np.nan, index=dts, columns=g); Wg.loc[me.index] = on.astype(float).values / 3.0
    out = []
    for pn, per in pers.items():
        a, b = rows_of(*per, lag=1); r_spy = (A['close']['SPY'] / A['close']['SPY'].shift(1) - 1).iloc[a + 1:b + 1]
        out.append(dict(rule='SPY_TR (no cost, Sharpe in excess of rf)', cost_model='none', lots='fractional', period=pn, **{k: v for k, v in excess_stats(r_spy).items() if k != 'sharpe_without_rf'}))
        for cn, (rt, mk) in cm.items():
            for rule, w in W1.items():
                eq, st = bench_alloc('SPY', w, rt, mk, period=per)
                out.append(dict(rule=rule, cost_model=cn, lots='fractional', period=pn, holdable_at_usd_1000='yes', **st))
                if cn == 'futures_cfd' and rule in ('T1', 'T2'):
                    eq, st = bench_alloc('SPY', w, rt, mk, period=per, min_units=1.0, account_start=1000.0)
                    out.append(dict(rule=rule, cost_model=cn, lots='1 SPY share (0.1 index lot), USD 1,000', period=pn, holdable_at_usd_1000='yes', **st))
            eq, tr, info, d = ALLOC.alloc(dts, A['open'][g].values, A['close'][g].values, Wg.values, round_trip=rt, start=per[0], end=per[1],
                                          fin_markup=mk, rf=E['rf'])
            st = ALLOC.stats(eq)
            out.append(dict(rule='G1', cost_model=cn, lots='fractional', period=pn, holdable_at_usd_1000='no', sharpe=st['sharpe'], cagr=st['cagr'], mdd=st['mdd'],
                            vol=st['vol'], trades=info['trades'], invested=float(d.invested.mean()), costs_paid=info['costs_paid'], financing_paid=info['financing_paid']))
    o = pd.DataFrame(out); o.to_csv(f'{RES}/e5_tendencia.csv', index=False, float_format='%.6f'); print(o.to_string())


if __name__ == '__main__':
    load_env()
    for a in sys.argv[1:]: print('=====', a, flush=True); globals()[a]()
