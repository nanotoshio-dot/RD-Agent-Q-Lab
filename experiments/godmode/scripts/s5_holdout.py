# Step 5 of plano.json: the holdout runs, benchmarks, criteria K1..K7 and verdicts. Run only after
# resultados/selecao.json is committed and pushed. Writes resultados/holdout.json and resultados/curvas.csv, and
# keeps the daily returns of every run in /tmp/godmode/holdout_runs.pkl for the later steps.
import json, hashlib
import numpy as np, pandas as pd
from p_lib import *
BOOT_SEED = 20261201; H = 'HOLDOUT'


def key(c): return f"{c['signal']}|{c['sizing']}|{c['exit']}|{c['regime']}"


def bench_alloc(asset, w, rt, mk, period=H, band=0.05, **kw):
    E = ENV; A = E['A']; s, e = PERIODS[period] if isinstance(period, str) else period
    Wt = np.asarray(w, float).reshape(-1, 1)
    eq, tr, info, d = ALLOC.alloc(E['dates'], A['open'][[asset]].values, A['close'][[asset]].values, Wt, round_trip=rt, start=s, end=e,
                                  NO=A['nominal_open'][[asset]].values, rebalance_band=band, fin_markup=mk, rf=E['rf'], **kw)
    st = ALLOC.stats(eq)
    return eq, dict(sharpe=st['sharpe'], cagr=st['cagr'], mdd=st['mdd'], vol=st['vol'], trades=info['trades'],
                    invested=float(d.invested.mean()), costs_paid=info['costs_paid'], financing_paid=info['financing_paid'])


def excess_stats(r, period=H):
    """Sharpe on returns in excess of the risk-free rate (rf of the previous session, per calendar day)."""
    E = ENV; d = E['dates']; i = d.get_indexer(r.index)
    cd = np.array([(d[k] - d[k - 1]).days for k in i]); x = r.values - E['rf'][i - 1] * cd / 365.0
    eq = (1 + r).cumprod()
    return dict(sharpe=sharpe(x), sharpe_without_rf=sharpe(r.values), cagr=float(eq.iloc[-1] ** (252 / len(r)) - 1), mdd=mdd_of_returns(r.values),
                vol=float(r.std() * np.sqrt(252)))


def stationary_idx(T, B, mean_block, rng):
    idx = np.empty((B, T), dtype=np.int64); idx[:, 0] = rng.integers(0, T, B)
    jump = rng.random((B, T)) < 1.0 / mean_block; new = rng.integers(0, T, (B, T))
    for t in range(1, T): idx[:, t] = np.where(jump[:, t], new[:, t], (idx[:, t - 1] + 1) % T)
    return idx


def sh_rows(X):
    return X.mean(axis=1) / X.std(axis=1, ddof=1) * np.sqrt(252)


if __name__ == '__main__':
    E = load_env()
    sel = json.load(open(f'{RES}/selecao.json')); FIN = sel['finalists']
    F = {'F_ML': FIN['F_ML'], 'F_MOM': FIN['F_MOM'], 'C0': FIN['C0']}
    twins = {n: dict(c, exit='X1') for n, c in F.items() if n != 'C0' and c['exit'] in ('X2', 'X3')}
    cfgs = {}
    for c in list(F.values()) + list(twins.values()): cfgs[key(c)] = c
    main_keys = {key(c) for c in F.values()}
    # ---- A. PIT, draws 0..50, base and stress (twins: draws 1..50, base); B. NEGOCIAVEL, draws 1..50, base
    tasks = []
    for sig in sorted({c['signal'] for c in cfgs.values()}):
        cs = [c for c in cfgs.values() if c['signal'] == sig]
        for d in range(0, 51):
            runs = []
            for c in cs:
                k = key(c)
                if k in main_keys:
                    runs += [run_spec(c['sizing'], c['exit'], c['regime'], cost=cc, keep='full' if d == 0 else True, tag=k) for cc in ('base', 'stress')]
                elif d >= 1:
                    runs.append(run_spec(c['sizing'], c['exit'], c['regime'], keep=True, tag=k))
            if runs: tasks.append(dict(signal=sig, universe='PIT', draw=d, period=H, runs=runs))
            runs = [run_spec(c['sizing'], c['exit'], c['regime'], tag=key(c)) for c in cs if key(c) in main_keys]
            if d >= 1: tasks.append(dict(signal=sig, universe='NEGOCIAVEL', draw=d, period=H, runs=runs))
    # ---- C. NULL: 100 random rankings with each configuration's own rules, regime, lots and base costs
    for k in range(100):
        tasks.append(dict(signal='NULL', universe='PIT', draw=0, null_k=k, period=H,
                          runs=[run_spec(c['sizing'], c['exit'], c['regime'], tag=key(c)) for c in cfgs.values() if key(c) in main_keys]))
    rows, kept = run_tasks(tasks, label='holdout')
    rows['cfg'] = rows.tag
    # ---- C2 (CORRECAO.md, addition 2, information only): a turnover-matched null. 100 random rankings that redraw every N
    # sessions, N = the configuration's own draw-averaged mean sessions held (rounded, at least 1), same rng seeds
    names = {key(c): n for n, c in F.items()}
    mh = rows[(rows.universe == 'PIT') & (rows.signal != 'NULL') & (rows.cost == 'base') & (rows.draw >= 1)].groupby('cfg').mean_hold_sessions.mean()
    NB = {k: max(1, int(round(mh[k]))) for k in main_keys}
    t2 = [dict(signal='NULL', universe='PIT', draw=0, null_k=k, null_block=nb, period=H,
               runs=[run_spec(c['sizing'], c['exit'], c['regime'], tag=key(c)) for c in cfgs.values() if key(c) in main_keys and NB[key(c)] == nb])
          for nb in sorted(set(NB.values())) for k in range(100)]
    rows2, _ = run_tasks(t2, label='turnover-matched null'); rows2['cfg'] = rows2.tag
    rows['null_kind'] = np.where(rows.signal == 'NULL', 'plan_10_sessions', ''); rows2['null_kind'] = 'matched_to_mean_hold'
    # ---- CORRECAO.md, addition 1: save what the criteria are computed from
    mcols = ['sharpe', 'cagr', 'mdd', 'vol', 'trades_year', 'mean_hold_sessions', 'cost_pct_year', 'fin_pct_year', 'mean_positions', 'invested']
    nn = pd.concat([rows[rows.signal == 'NULL'], rows2], ignore_index=True)
    nn.assign(config=nn.cfg.map(names))[['config', 'cfg', 'null_kind', 'null_block', 'null_k'] + mcols].sort_values(['config', 'null_kind', 'null_k']) \
        .to_csv(f'{RES}/nulo_sharpes.csv', index=False, float_format='%.6f')
    pd_ = rows[rows.signal != 'NULL']
    pd_.assign(config=pd_.cfg.map(names).fillna('X1 twin'))[['config', 'cfg', 'universe', 'cost', 'draw'] + mcols + ['hit', 'stale_exits', 'final_equity']] \
        .sort_values(['config', 'cfg', 'universe', 'cost', 'draw']).to_csv(f'{RES}/holdout_por_sorteio.csv', index=False, float_format='%.6f')
    R = {}                                                         # (cfg, cost) -> DataFrame draws x sessions of daily returns
    curves0 = {}; full0 = {}
    for (i, r), e in zip(rows.iterrows(), kept):
        if e is None or r.signal == 'NULL' or r.universe != 'PIT': continue
        eq = e['eq'] if isinstance(e, dict) else e
        R.setdefault((r.cfg, r.cost), {})[int(r.draw)] = returns(eq)
        if isinstance(e, dict) and r.cost == 'base': curves0[r.cfg] = eq; full0[r.cfg] = e
    R = {k: pd.DataFrame(v).T.sort_index() for k, v in R.items()}
    pd.to_pickle(dict(rows=rows, R=R, rows_null_matched=rows2), f'{W}/holdout_runs.pkl')
    pit = rows[(rows.universe == 'PIT') & (rows.signal != 'NULL')]
    neg = rows[rows.universe == 'NEGOCIAVEL']; nul = rows[rows.signal == 'NULL']

    def avg(df, cfg, cost='base', col='sharpe'):
        x = df[(df.cfg == cfg) & (df.cost == cost) & (df.draw >= 1)]
        return float(x[col].mean())

    # ---- benchmarks
    A = E['A']; dts = E['dates']; ones = np.ones(len(dts)); sma = E['regimes']['SMA200_ON'].values.astype(float)
    a, b = rows_of(*PERIODS[H], lag=1); hs = slice(a + 1, b + 1)
    spy = A['close']['SPY']; r_spy = (spy / spy.shift(1) - 1).iloc[hs]
    C = pd.DataFrame(E['C'], index=dts); ret = (C / C.shift(1) - 1).values; m = E['masks']['PIT']
    r_ew = pd.Series([np.nanmean(ret[i][m[i - 1]]) for i in range(a + 1, b + 1)], index=dts[hs])
    B = {'SPY_TR': excess_stats(r_spy), 'EW_PIT': excess_stats(r_ew)}
    curves = {'SPY_TR': (1 + r_spy).cumprod(), 'EW_PIT': (1 + r_ew).cumprod()}
    for name, w, rt, mk in (('SPY_CFD', ones, 0.0015, 0.03), ('IDX_FUT', ones, 0.0005, 0.005),
                            ('T1_cash_cfd', sma, 0.0015, 0.03), ('T1_futures_cfd', sma, 0.0005, 0.005)):
        curves[name], B[name] = bench_alloc('SPY', w, rt, mk)
    idx_name = max(('SPY_CFD', 'IDX_FUT'), key=lambda k: B[k]['sharpe']); B['IDX'] = dict(B[idx_name], is_=idx_name)
    t1_name = max(('T1_cash_cfd', 'T1_futures_cfd'), key=lambda k: B[k]['sharpe'])

    # ---- K3: one set of resampled sessions for every run and draw
    Th = len(r_spy); rng = np.random.default_rng(BOOT_SEED); IDX = stationary_idx(Th, 5000, 20, rng)

    def k3(fk, ck):
        Fm = R[(fk, 'base')].loc[1:50].values; Cm = R[(ck, 'base')].loc[1:50].values
        assert Fm.shape == Cm.shape == (50, Th)
        dif = np.array([(sh_rows(Fm[:, ix]) - sh_rows(Cm[:, ix])).mean() for ix in IDX])
        return dict(share_positive=float((dif > 0).mean()), mean=float(dif.mean()), p05=float(np.quantile(dif, 0.05)), p95=float(np.quantile(dif, 0.95)))

    def k2(fk, ck):
        Fm = R[(fk, 'base')].loc[1:50].values; Cm = R[(ck, 'base')].loc[1:50].values
        return float(np.mean([mdd_of_returns(f * (c.std(ddof=1) / f.std(ddof=1))) for f, c in zip(Fm, Cm)]))

    def report(cfg):
        out = {}
        for cost in ('base', 'stress'):
            x = pit[(pit.cfg == cfg) & (pit.cost == cost)]; x1 = x[x.draw >= 1]; x0 = x[x.draw == 0].iloc[0]
            d = dict(draw_averaged={c: float(x1[c].mean()) for c in ('cagr', 'sharpe', 'mdd', 'vol', 'trades_year', 'mean_hold_sessions', 'hit',
                                                                    'cost_pct_year', 'fin_pct_year', 'mean_positions', 'invested', 'stale_exits')},
                     p10={c: float(x1[c].quantile(0.10)) for c in ('cagr', 'sharpe', 'mdd')},
                     p90={c: float(x1[c].quantile(0.90)) for c in ('cagr', 'sharpe', 'mdd')},
                     draw_0={c: float(x0[c]) for c in ('cagr', 'sharpe', 'mdd', 'trades_year', 'worst_year', 'worst_year_return', 'final_equity')},
                     skipped_buys_per_year={c[5:]: float(x1[c].mean() / (Th / 252)) for c in x1.columns if c.startswith('skip_') and x1[c].notna().any()},
                     exits_per_year={c[5:]: float(x1[c].mean() / (Th / 252)) for c in x1.columns if c.startswith('exit_')})
            out[cost] = d
        out['negociavel_base'] = {c: avg(neg, cfg, col=c) for c in ('sharpe', 'cagr', 'mdd')}
        n = nul[nul.cfg == cfg]
        out['null'] = dict(runs=int(len(n)), sharpe_mean=float(n.sharpe.mean()), sharpe_p50=float(n.sharpe.median()), sharpe_p90=float(n.sharpe.quantile(0.90)),
                           cagr_mean=float(n.cagr.mean()), cagr_p90=float(n.cagr.quantile(0.90)), mdd_mean=float(n.mdd.mean()),
                           share_of_null_below=float((n.sharpe < avg(pit, cfg)).mean()))
        n2 = rows2[rows2.cfg == cfg]
        out['null_turnover_matched_information_only'] = dict(
            runs=int(len(n2)), redraw_every_sessions=int(NB[cfg]), sharpe_mean=float(n2.sharpe.mean()), sharpe_p50=float(n2.sharpe.median()),
            sharpe_p90=float(n2.sharpe.quantile(0.90)), cagr_mean=float(n2.cagr.mean()), mdd_mean=float(n2.mdd.mean()),
            trades_year=float(n2.trades_year.mean()), mean_hold_sessions=float(n2.mean_hold_sessions.mean()), cost_pct_year=float(n2.cost_pct_year.mean()),
            share_of_null_below=float((n2.sharpe < avg(pit, cfg)).mean()))
        out['null'].update(trades_year=float(n.trades_year.mean()), mean_hold_sessions=float(n.mean_hold_sessions.mean()), cost_pct_year=float(n.cost_pct_year.mean()))
        return out

    ck = key(F['C0']); out = dict(plan_sha256=hashlib.sha256(open(f'{EXP}/plano.json', 'rb').read()).hexdigest(), period=PERIODS[H], sessions=Th,
                                  finalists=F, bootstrap=dict(kind='stationary', mean_block=20, resamples=5000, seed=BOOT_SEED),
                                  benchmarks=B, IDX_is=idx_name, T1_better=t1_name, runs={n: report(key(c)) for n, c in F.items()},
                                  sharpe_note='CFD runs pay the risk-free rate inside the financing; the Sharpe of SPY_TR and EW_PIT is on returns in excess of the risk-free rate')
    S0 = avg(pit, ck); S0s = avg(pit, ck, 'stress'); M0 = avg(pit, ck, col='mdd')
    out['criteria'] = {}; out['verdicts'] = {}
    c0 = dict(K4=dict(sharpe=S0, idx=B['IDX']['sharpe'], holds=bool(S0 > B['IDX']['sharpe'])),
              K5=dict(cagr_stress=avg(pit, ck, 'stress', 'cagr'), holds=bool(avg(pit, ck, 'stress', 'cagr') > 0)),
              K7=dict(sharpe=S0, null_p90=out['runs']['C0']['null']['sharpe_p90'], holds=bool(S0 > out['runs']['C0']['null']['sharpe_p90'])))
    out['criteria']['C0'] = c0
    for n in ('F_ML', 'F_MOM'):
        c = F[n]; fk = key(c)
        if fk == ck:
            out['criteria'][n] = 'F_ML is C0: see criteria.C0'
            out['verdicts'][n] = dict(verdict='SEM_MUDANCA', note='no alternative cleared the bar on the window the default was tuned on, which is not '
                                      'the same as the default being best', C0_K4=c0['K4']['holds'], C0_K5=c0['K5']['holds'], C0_K7=c0['K7']['holds'])
            continue
        Sf = avg(pit, fk); Mf = avg(pit, fk, col='mdd'); Sfs = avg(pit, fk, 'stress')
        K = {}
        K['K1'] = dict(sharpe_F=Sf, sharpe_C0=S0, gap=Sf - S0, holds=bool(Sf - S0 >= 0.10), at_stress=dict(sharpe_F=Sfs, sharpe_C0=S0s, gap=Sfs - S0s, holds=bool(Sfs - S0s >= 0.10)))
        m2 = k2(fk, ck)
        K['K2'] = dict(mdd_F_risk_matched=m2, mdd_C0=M0, mdd_F_unscaled=Mf, holds=bool(abs(m2) <= abs(M0)))
        b3 = k3(fk, ck); K['K3'] = dict(b3, holds=bool(b3['share_positive'] >= 0.90), indicative=bool(0.80 <= b3['share_positive'] < 0.90))
        has_reg = c['regime'] != 'R0'
        k4 = Sf > B['IDX']['sharpe'] and (not has_reg or Sf > B[t1_name]['sharpe'])
        K['K4'] = dict(sharpe_F=Sf, idx=B['IDX']['sharpe'], t1=B[t1_name]['sharpe'] if has_reg else None, holds=bool(k4),
                       at_stress=dict(sharpe_F=Sfs, holds=bool(Sfs > B['IDX']['sharpe'] and (not has_reg or Sfs > B[t1_name]['sharpe'])),
                                      note='against the same IDX and T1, which keep their own cost models'))
        K['K5'] = dict(cagr_stress=avg(pit, fk, 'stress', 'cagr'), holds=bool(avg(pit, fk, 'stress', 'cagr') > 0))
        K['K6'] = dict(sharpe_F=avg(neg, fk), sharpe_C0=avg(neg, ck), holds=bool(avg(neg, fk) > avg(neg, ck)))
        K['K7'] = dict(sharpe_F=Sf, null_p90=out['runs'][n]['null']['sharpe_p90'], holds=bool(Sf > out['runs'][n]['null']['sharpe_p90']))
        out['criteria'][n] = K
        common = all(K[k]['holds'] for k in ('K2', 'K4', 'K5', 'K6', 'K7'))
        route_a = K['K1']['holds'] and K['K3']['holds']
        route_b = (Sf >= S0 - 0.05) and (abs(Mf) <= 0.80 * abs(M0))
        if common and (route_a or route_b): v = 'PASSA'
        elif common and K['K1']['holds'] and K['K3']['indicative']: v = 'INDICATIVO'
        else: v = 'NAO_PASSA'
        V = dict(verdict=v, route_a=bool(route_a), route_b=bool(route_b), route_b_numbers=dict(sharpe_gap=Sf - S0, mdd_ratio=abs(Mf) / abs(M0)),
                 failed=[k for k in ('K1', 'K2', 'K3', 'K4', 'K5', 'K6', 'K7') if not K[k]['holds']])
        if n in twins:
            tk = key(twins[n]); St = avg(pit, tk); gap = Sf - S0; tgap = St - S0
            V['x1_twin'] = dict(twin=twins[n], sharpe_twin=St, cagr_twin=avg(pit, tk, col='cagr'), mdd_twin=avg(pit, tk, col='mdd'), gap_F=gap, gap_twin=tgap,
                                nao_cego=bool(gap > 0 and tgap < 0.5 * gap),
                                note='the gap of F over C0 is not positive, so the test does not apply' if gap <= 0 else '')
            if V['x1_twin']['nao_cego']: V['verdict'] += ' + NAO CEGO'
        out['verdicts'][n] = V
    out['two_finalists_note'] = 'two candidates roughly double the chance of a false PASSA'
    json.dump(jd(out), open(f'{RES}/holdout.json', 'w'), indent=1)
    # ---- curves: draw 0, base cost, and the benchmarks
    cv = {n: curves0[key(c)] for n, c in F.items()}; cv.update(curves)
    cv = pd.DataFrame(cv); cv.loc[dts[a]] = 1.0; cv = cv.sort_index()
    cv.to_csv(f'{RES}/curvas.csv', float_format='%.6f', index_label='date')
    pd.to_pickle(dict(full0=full0, curves=cv), f'{W}/holdout_draw0.pkl')
    print(json.dumps(jd({k: out[k] for k in ('benchmarks', 'criteria', 'verdicts')}), indent=1))
    for n in F: print(n, json.dumps(jd(out['runs'][n]['base']['draw_averaged'])), json.dumps(jd(out['runs'][n]['null'])), json.dumps(jd(out['runs'][n]['null_turnover_matched_information_only'])))
