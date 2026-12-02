# Step 4 of plano_ls.json: every candidate, benchmark, null, bootstrap and criterion in both periods.
# Run only after sim.py, alloc.py and test_ls.py are committed and pushed.
# Writes resultados/ls.json, tabela_ls.csv, meses_ls.csv, curvas_ls.csv, and also por_sorteio_ls.csv (every draw) and
# nulo_ls.csv (the Sharpe of every random-ranking run), which the criteria are computed from.
import hashlib
from ls_lib import *

KEYS = ('cagr', 'sharpe', 'mdd')
LS = ('LS_MOM', 'LS_ML')


def main():
    E = load_env(); os.makedirs(RES, exist_ok=True)
    # ---- 1. the robots: draw 0 and draws 1..20; base, stress and scenario C everywhere; the long-short candidates also at
    # the severe cost; in P2 also with only the broker's shares buyable or shortable; HEDGE_MOM also with whole SPY shares
    tasks = []
    for sig in ('MOM_12_1', 'ML'):
        names = [n for n, c in ROBOTS.items() if c['signal'] == sig]
        for per in periods_of(names[0]):
            for d in [0] + DRAWS:
                runs = []
                for n in names:
                    runs += [run_spec(n), run_spec(n, 'stress', cost='stress'), run_spec(n, 'C', scenario='C')]
                    if n in LS: runs.append(run_spec(n, 'severe', cost='severe'))
                    if per == 'P2' and n in CANDIDATES: runs.append(run_spec(n, 'neg', buyable=True))
                    if n == 'HEDGE_MOM': runs.append(run_spec(n, 'hedge_1share', hedge_units=1.0))
                tasks.append(dict(signal=sig, draw=d, period=per, runs=runs))
    res = run_tasks(tasks, label='robots')
    rows = pd.DataFrame([x['row'] for x in res])
    R = {}; EQ0 = {}
    for x in res:
        r = x['row']; R.setdefault((r['name'], r['var'], r['period']), {})[r['draw']] = x['r']
        if x['eq'] is not None and r['var'] == 'base': EQ0[(r['name'], r['period'])] = x['eq']

    def avg(name, per, var='base', col='sharpe'):
        x = rows[(rows.name == name) & (rows.period == per) & (rows['var'] == var) & (rows.draw >= 1)]
        return float(x[col].mean())

    # ---- 2. the index runs: IDX_LS (fractional, and one SPY share at a time), IDX_FUT, T1
    sma = E['regimes']['SMA200_ON'].values.astype(float); ones = np.ones(len(sma))
    WT = {'IDX_LS': 2 * sma - 1, 'IDX_FUT': ones, 'T1': sma}
    IDX = {}; RI = {}
    for per in ('P1_MOM_IDX', 'P1_ML', 'P2'):
        for name, w in WT.items():
            for var, cost, mu in (('base', 'base', None), ('stress', 'stress', None), ('cash_cfd', 'cash', None), ('1share', 'base', 1.0)):
                eq, row = run_alloc(w, cost, per, min_units=mu)
                IDX[(name, var, per)] = row; RI[(name, var, per)] = returns(eq).values
                if var == 'base': EQ0[(name, per)] = eq

    # ---- 3. NULL for LS_MOM and LS_ML: 100 random rankings redrawn every N sessions, N = the candidate's mean sessions
    # held (draws 1..20, base cost, both sides together, rounded), with the candidate's rules and base costs
    NB = {(n, per): max(1, int(round(avg(n, per, col='mean_hold_sessions')))) for n in LS for per in periods_of(n)}
    nt = [dict(signal='NULL', null_k=k, null_block=nb, period=per, runs=[run_spec(n, 'null')]) for (n, per), nb in NB.items() for k in range(N_NULL)]
    nres = run_tasks(nt, label='null')
    nul = pd.DataFrame([x['row'] for x in nres])

    # ---- 4. L3: paired stationary bootstrap of the daily returns against IDX_FUT, one set of resampled sessions per period
    BOOT = {}
    for per in ('P1_MOM_IDX', 'P1_ML', 'P2'):
        ri = RI[('IDX_FUT', 'base', per)]; T = len(ri)
        ix = stationary_idx(T, N_BOOT, 20, np.random.default_rng(BOOT_SEED))
        si = np.array([sharpe_rows(ri[i]) for i in ix])
        for n in CANDIDATES:
            if per not in periods_of(n): continue
            if n == 'IDX_LS': X = RI[('IDX_LS', 'base', per)][None, :]
            else: X = np.array([R[(n, 'base', per)][d] for d in DRAWS])
            assert X.shape[1] == T
            dif = np.array([sharpe_rows(X[:, i]).mean() for i in ix]) - si
            BOOT[(n, per)] = dict(share_higher_sharpe=float((dif > 0).mean()), mean_difference=float(dif.mean()),
                                  p05=float(np.quantile(dif, 0.05)), p95=float(np.quantile(dif, 0.95)))

    # ---- 5. the report of every run
    def report(name, per, var='base'):
        if (name, var, per) in IDX:
            row = IDX[(name, var, per)]
            return dict(runs=1, value={k: v for k, v in row.items()})
        x = rows[(rows.name == name) & (rows.period == per) & (rows['var'] == var)]
        if not len(x): return None
        x1 = x[x.draw >= 1]; x0 = x[x.draw == 0].iloc[0]
        num = [c for c in x1.columns if c not in ('name', 'var', 'period', 'draw', 'null_k', 'null_block', 'worst_year') and x1[c].notna().any()]
        return dict(runs=int(len(x1)), draw_averaged={c: float(x1[c].mean()) for c in num},
                    p10={c: float(x1[c].quantile(0.10)) for c in KEYS}, p90={c: float(x1[c].quantile(0.90)) for c in KEYS},
                    draw_0={c: float(x0[c]) for c in KEYS + ('worst_year', 'worst_year_return', 'final_equity', 'months_positive', 'month_median',
                                                              'month_best', 'month_worst', 'months_10pct_or_more')})

    def val(name, per, var='base', col='sharpe'):
        rp = report(name, per, var)
        return rp['value'][col] if 'value' in rp else rp['draw_averaged'][col]

    names = CANDIDATES + ['IDX_FUT', 'T1', 'F_MOM', 'C0']
    out = dict(plan_sha256=hashlib.sha256(open(f'{EXP}/plano_ls.json', 'rb').read()).hexdigest(), periods=PERIODS, draws=DRAWS,
               sessions={p: int(len(RI[('IDX_FUT', 'base', p)])) for p in PERIODS},
               bootstrap=dict(kind='stationary', mean_block=20, resamples=N_BOOT, seed=BOOT_SEED,
                              note='the generator is started again from the seed for each period; in each resample, the '
                                   'candidate\'s Sharpe averaged over draws 1..20 minus the Sharpe of IDX_FUT'),
               sharpe_note='every run is a CFD account that pays or receives the risk-free rate inside the financing', runs={}, null={})
    for n in names:
        out['runs'][n] = {}
        for per in (periods_of(n) if n in ROBOTS else ('P1_MOM_IDX', 'P1_ML', 'P2')):
            out['runs'][n][per] = {v: report(n, per, v) for v in ('base', 'stress', 'C', 'severe', 'neg', 'hedge_1share', 'cash_cfd', '1share')
                                   if (n, v, per) in IDX or ((rows.name == n) & (rows.period == per) & (rows['var'] == v)).any()}
    for (n, per), nb in NB.items():
        x = nul[(nul.name == n) & (nul.period == per)]; s = avg(n, per)
        out['null'].setdefault(n, {})[per] = dict(
            runs=int(len(x)), redraw_every_sessions=nb, sharpe_mean=float(x.sharpe.mean()), sharpe_p50=float(x.sharpe.median()),
            sharpe_p90=float(x.sharpe.quantile(0.90)), cagr_mean=float(x.cagr.mean()), mdd_mean=float(x.mdd.mean()),
            trades_year=float(x.trades_year.mean()), mean_hold_sessions=float(x.mean_hold_sessions.mean()),
            cost_pct_year=float(x.cost_pct_year.mean()), ret_long=float(x.ret_long.mean()), ret_short=float(x.ret_short.mean()),
            candidate_sharpe=s, share_of_null_below=float((x.sharpe < s).mean()))

    # ---- 6. criteria L1..L6 and verdicts
    out['criteria'] = {}; out['verdicts'] = {}
    for n in CANDIDATES:
        pers = periods_of(n); K = {}
        g = lambda per, var='base', col='sharpe': val(n, per, var, col)
        idx = lambda per, col='sharpe': IDX[('IDX_FUT', 'base', per)][col]
        K['L1'] = dict(by_period={p: dict(sharpe=g(p), idx_fut=idx(p), holds=bool(g(p) > idx(p))) for p in pers})
        K['L2'] = dict(by_period={p: dict(cagr_stress=g(p, 'stress', 'cagr'), holds=bool(g(p, 'stress', 'cagr') > 0)) for p in pers})
        b2 = BOOT[(n, 'P2')]['share_higher_sharpe']
        K['L3'] = dict(P2=BOOT[(n, 'P2')], P1_reported=BOOT[(n, pers[0])], holds=bool(b2 >= 0.90), indicative=bool(0.80 <= b2 < 0.90))
        K['L4'] = dict(by_period={p: dict(mdd=g(p, col='mdd'), idx_fut=idx(p, 'mdd'), holds=bool(abs(g(p, col='mdd')) < abs(idx(p, 'mdd')))) for p in pers})
        if n in LS:
            K['L5'] = dict(by_period={p: dict(sharpe=g(p), null_p90=out['null'][n][p]['sharpe_p90'], share_of_null_below=out['null'][n][p]['share_of_null_below'],
                                              holds=bool(g(p) > out['null'][n][p]['sharpe_p90'])) for p in pers})
        if n != 'IDX_LS':
            K['L6'] = dict(sharpe_broker_shares=g('P2', 'neg'), cagr_broker_shares=g('P2', 'neg', 'cagr'), mdd_broker_shares=g('P2', 'neg', 'mdd'),
                           idx_fut=idx('P2'), holds=bool(g('P2', 'neg') > idx('P2')))
        for k, v in K.items():
            if 'by_period' in v: v['holds'] = bool(all(x['holds'] for x in v['by_period'].values()))
        failed = [k for k, v in K.items() if not v['holds']]
        others = all(v['holds'] for k, v in K.items() if k != 'L3')
        verdict = 'PASSA' if not failed else 'INDICATIVO' if others and K['L3']['indicative'] else 'NAO_PASSA'
        out['criteria'][n] = K
        out['verdicts'][n] = dict(verdict=verdict, failed=failed, does_not_apply=[k for k in ('L5', 'L6') if k not in K])
    out['several_candidates_note'] = 'four candidates raise the chance that one passes by luck'
    out['replication_rule'] = 'a PASSA or INDICATIVO is not a result until an independent replication confirms it'

    # ---- 7. information only
    yr = lambda n, per, y: IDX[(n, 'base', per)]['year_returns'].get(y)
    out['information_only'] = dict(
        IDX_LS_cash_cfd={p: IDX[('IDX_LS', 'cash_cfd', p)] for p in ('P1_MOM_IDX', 'P2')},
        IDX_LS_switches_year={p: IDX[('IDX_LS', 'base', p)]['switches_year'] for p in ('P1_MOM_IDX', 'P2')},
        IDX_LS_years={str(y): {n: yr(n, 'P1_MOM_IDX' if y < 2020 else 'P2', y) for n in ('IDX_LS', 'IDX_FUT', 'T1')} for y in (2008, 2020, 2022)},
        severe_cost={n: {p: {c: avg(n, p, 'severe', c) for c in KEYS} for p in periods_of(n)} for n in LS})
    json.dump(jd(out), open(f'{RES}/ls.json', 'w'), indent=1)

    # ---- 8. tables
    tab = []
    for n in names:
        for per, vs in out['runs'][n].items():
            for v, rp in vs.items():
                if rp is None: continue
                if 'value' in rp:
                    row = dict(name=n, period=per, variant=v, runs=1, **{k: x for k, x in rp['value'].items() if k != 'year_returns'})
                else:
                    row = dict(name=n, period=per, variant=v, runs=rp['runs'], **rp['draw_averaged'])
                    row.update({f'{c}_p10': rp['p10'][c] for c in KEYS}); row.update({f'{c}_p90': rp['p90'][c] for c in KEYS})
                    row.update({f'{c}_draw0': rp['draw_0'][c] for c in KEYS}); row['worst_year_draw0'] = rp['draw_0']['worst_year']
                tab.append(row)
    for n in out['null']:
        for per, x in out['null'][n].items():
            tab.append(dict(name=f'NULL_{n}', period=per, variant='base', runs=x['runs'], cagr=x['cagr_mean'], sharpe=x['sharpe_mean'], mdd=x['mdd_mean'],
                            sharpe_p90=x['sharpe_p90'], trades_year=x['trades_year'], mean_hold_sessions=x['mean_hold_sessions'],
                            cost_pct_year=x['cost_pct_year'], ret_long=x['ret_long'], ret_short=x['ret_short']))
    tab = pd.DataFrame(tab); first = ['name', 'period', 'variant', 'runs', 'cagr', 'sharpe', 'mdd', 'vol', 'worst_year_return', 'months_positive',
                                      'month_median', 'month_best', 'month_worst', 'months_10pct_or_more', 'months']
    tab[first + [c for c in tab.columns if c not in first]].to_csv(f'{RES}/tabela_ls.csv', index=False, float_format='%.6f')
    rows.drop(columns=['null_k', 'null_block']).sort_values(['name', 'period', 'var', 'draw']).to_csv(f'{RES}/por_sorteio_ls.csv', index=False, float_format='%.6f')
    nul[['name', 'period', 'null_block', 'null_k', 'sharpe', 'cagr', 'mdd', 'trades_year', 'mean_hold_sessions', 'cost_pct_year', 'ret_long', 'ret_short']] \
        .sort_values(['name', 'period', 'null_k']).to_csv(f'{RES}/nulo_ls.csv', index=False, float_format='%.6f')
    # monthly returns: draw 0 and the mean over draws 1..20, base cost
    ms = []
    for (n, per), eq in EQ0.items():
        m0 = monthly(eq); df = pd.DataFrame(dict(name=n, period=per, month=m0.index.astype(str), ret_draw0=m0.values))
        if (n, 'base', per) in R:
            dts = eq.index
            df['ret_mean_draws'] = np.mean([monthly(pd.Series(np.cumprod(1 + R[(n, 'base', per)][d]), index=dts)).values for d in DRAWS], axis=0)
        ms.append(df)
    pd.concat(ms).sort_values(['period', 'name', 'month']).to_csv(f'{RES}/meses_ls.csv', index=False, float_format='%.6f')
    # daily equity of draw 0 at base cost; every curve starts at 1.0 on the session before its period
    cv = []
    for per in PERIODS:
        c = pd.DataFrame({n: eq for (n, p), eq in EQ0.items() if p == per and (n not in ROBOTS or per in periods_of(n))})
        a = E['dates'][E['dates'].get_loc(c.index[0]) - 1]; c.loc[a] = 1.0; c = c.sort_index(); c.insert(0, 'period', per); cv.append(c)
    pd.concat(cv).to_csv(f'{RES}/curvas_ls.csv', float_format='%.6f', index_label='date')
    pd.to_pickle(dict(rows=rows, nul=nul, R=R, RI=RI, IDX=IDX, EQ0=EQ0), f'{W}/ls_runs.pkl')
    print(json.dumps(jd(dict(criteria=out['criteria'], verdicts=out['verdicts'], null=out['null'], info=out['information_only'])), indent=1))
    pd.set_option('display.width', 250)
    print(tab[tab.variant.isin(['base', 'stress'])][first[:14]].to_string())


if __name__ == '__main__':
    main()
