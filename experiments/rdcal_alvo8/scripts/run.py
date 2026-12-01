# V1 and V7 x scenario (A, C) x cost (base, stress) x period (2016-2019, 2020-2026); verdict rule of
# experiments/rdcal_alvo8/plano.json; check of V1 against experiments/rdcal_saidas.
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); OUT = os.path.join(EXP, 'resultados')
sys.path.insert(0, HERE)
from ea_sim import sim, metrics, COSTS, VARIANTS as ALL
VARIANTS = {k: ALL[k] for k in ('V1_atual', 'V7_zero5_alvo8')}

plan = json.load(open(os.path.join(EXP, 'plano.json')))
SAI = os.path.join(os.path.dirname(EXP), 'rdcal_saidas')
base_plan = json.load(open(os.path.join(SAI, 'plano.json')))     # plan 'base': periods as rdcal_saidas
PER = {k: [pd.Timestamp(x) for x in v] for k, v in base_plan['periods'].items()}
A = pd.read_pickle('/tmp/rdcal_alvo8/panels.pkl')
pw = pd.read_pickle('/tmp/rdcal_alvo8/pred_sp500.pkl')
dates = A['close'].index
S = pw.unstack().reindex(dates)
cols = list(S.columns)
O, H, L, C = [A[k][cols].values for k in ('open', 'high', 'low', 'close')]
Sv = S.values


def ref_stats(eq):
    r = eq.pct_change(); r.iloc[0] = eq.iloc[0] - 1
    ye = eq.groupby(eq.index.year).last(); yp = ye.shift(1); yp.iloc[0] = 1.0; yr = ye / yp - 1
    return dict(cagr=float(eq.iloc[-1] ** (252 / len(r)) - 1), sharpe=float(r.mean() / r.std() * np.sqrt(252)),
                mdd=float((pd.concat([pd.Series([1.0]), eq.reset_index(drop=True)]).pipe(lambda x: x / x.cummax() - 1)).min()),
                worst_year=int(yr.idxmin()), worst_year_return=float(yr.min()), final_equity=float(eq.iloc[-1]))


res = {}; curves = {}; rows = []
for pk, (a, b) in PER.items():
    for v, rules in VARIANTS.items():
        for sc in 'AC':
            for ck, cv in COSTS.items():
                eq, tr, info, d = sim(dates, O, H, L, C, Sv, sc, cv['round_trip'], cv['fin'], start=a, end=b, rules=rules)
                m = metrics(eq, tr, d, info)
                key = f'{pk}|{v}|{sc}|{ck}'; res[key] = m; curves[key] = eq
                tr.to_csv(f'/tmp/rdcal_alvo8/trades_{pk}_{v}_{sc}_{ck}.csv', index=False)
                rows.append(dict(period=pk, variant=v, scenario=sc, cost=ck,
                                 **{k: x for k, x in m.items() if not isinstance(x, (dict, list))},
                                 **{'exit_' + k: x for k, x in m['exits_by_reason'].items()},
                                 dd_lock_dates='; '.join(m['dd_lock_dates'])))
                print(key, 'cagr %.4f sharpe %.3f mdd %.4f trades %d' % (m['cagr'], m['sharpe'], m['mdd'], m['trades']),
                      m['exits_by_reason'], flush=True)
    spy = A['close']['SPY']; spy = spy[(dates >= a) & (dates <= b)] / spy[dates < a].iloc[-1]
    res[f'{pk}|SPY'] = ref_stats(spy); curves[f'{pk}|SPY'] = spy
    rows.append(dict(period=pk, variant='SPY com dividendos', scenario='-', cost='-', **res[f'{pk}|SPY']))

# verdict rule: V7 better only if, in A at base cost, its annual return beats V1 in both periods
# and its max drawdown in the test period (2020-2026) is not worse than V1's
g = lambda pk, v: res[f'{pk}|{v}|A|base']
beats = {pk: bool(g(pk, 'V7_zero5_alvo8')['cagr'] > g(pk, 'V1_atual')['cagr']) for pk in PER}
mdd_ok = bool(g('test', 'V7_zero5_alvo8')['mdd'] >= g('test', 'V1_atual')['mdd'])
verdict = dict(rule=plan['verdict_rule'],
               cagr={pk: dict(V1=g(pk, 'V1_atual')['cagr'], V7=g(pk, 'V7_zero5_alvo8')['cagr']) for pk in PER},
               mdd_test=dict(V1=g('test', 'V1_atual')['mdd'], V7=g('test', 'V7_zero5_alvo8')['mdd']),
               beats_on_return=beats, mdd_test_not_worse=mdd_ok)
verdict['V7_better'] = all(beats.values()) and mdd_ok
v7share = {}
for k, m in res.items():
    if '|V7_zero5_alvo8|' in k:
        e = m['exits_by_reason']; n = m['trades']
        v7share[k] = dict(trades=n, target=e['target'] / n, breakeven=e['breakeven'] / n, stop_20=e['stop'] / n)
sai = json.load(open(os.path.join(SAI, 'resultados', 'final.json')))['results']
check = dict(what='V1 here vs rdcal_saidas V1, same key (period|V1_atual|scenario|cost)', items={},
             caveat='the 5-slot strategy is very sensitive to small changes in the scores (rdcal_travas and rdcal_saidas '
                    'README, Conferência): a fresh download and refit can move the annual return by several points')
for k, m in res.items():
    if '|V1_atual|' in k:
        o = sai[k]
        check['items'][k] = dict(this_cagr=m['cagr'], saidas_cagr=o['cagr'], diff_points=100 * (m['cagr'] - o['cagr']),
                                 this_mdd=m['mdd'], saidas_mdd=o['mdd'], this_trades=m['trades'], saidas_trades=o['trades'])
out = dict(plan=plan['name'], periods=base_plan['periods'], universe=len(cols), costs=COSTS, variants=VARIANTS,
           verdict=verdict, v7_exit_shares=v7share, check_vs_rdcal_saidas=check, results=res,
           notes=dict(cagr='annualized with 252 sessions a year, as lib.stats', key='period|variant|scenario|cost',
                      trade_return='net P&L (after costs and financing) over the notional',
                      hit='share of trades with net P&L > 0; losing trades are net <= 0',
                      breakeven='exits at the entry-price stop of V7 (intraday at the entry, or at the open after a gap below it)',
                      risk_cap='open risk = (entry - current stop) x size, floored at 0, as rdcal_saidas: a V7 position at break-even counts 0',
                      end='each period starts from 1.0 with no positions; positions open at the period end are marked at the close'))
json.dump(out, open(f'{OUT}/final.json', 'w'), indent=1, default=str)
pd.DataFrame(rows).to_csv(f'{OUT}/tabela.csv', index=False)
for pk in PER:
    cv = {k.split('|', 1)[1]: s for k, s in curves.items() if k.startswith(pk + '|')}
    pd.DataFrame(cv).to_csv(f'{OUT}/curvas_patrimonio_{pk}.csv', float_format='%.6f', index_label='date')
print(json.dumps(dict(verdict=verdict, v7=v7share, check=check), indent=1, default=str))
