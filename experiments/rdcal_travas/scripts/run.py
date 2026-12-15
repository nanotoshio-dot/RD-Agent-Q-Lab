# Run scenarios A, B, C at both costs over the test period, plus the references (plano.json)
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(os.path.dirname(HERE), 'resultados')
sys.path.insert(0, HERE)
from ea_sim import COSTS, metrics, sim

plan = json.load(open(os.path.join(os.path.dirname(HERE), 'plano.json')))
T0, T1 = [pd.Timestamp(x) for x in plan['test_period']]
A = pd.read_pickle('/tmp/rdcal_travas/panels.pkl')
pw = pd.read_pickle('/tmp/rdcal_travas/pred_sp500.pkl')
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
                worst_year=int(yr.idxmin()), worst_year_return=float(yr.min()), final_equity=float(eq.iloc[-1]),
                year_returns={int(k): float(v) for k, v in yr.items()})


res = {}; curves = {}; rows = []
for ck, cv in COSTS.items():
    for sc in 'ABC':
        eq, tr, info, d = sim(dates, O, H, L, C, Sv, sc, cv['round_trip'], cv['fin'], start=T0, end=T1)
        m = metrics(eq, tr, d, info)
        key = f'{sc}_{ck}'; res[key] = m; curves[key] = eq
        d.to_csv(f'/tmp/rdcal_travas/daily_{key}.csv'); tr.to_csv(f'/tmp/rdcal_travas/trades_{key}.csv', index=False)
        rows.append(dict(scenario=sc, cost=ck, **{k: v for k, v in m.items() if not isinstance(v, (dict, list))},
                         dd_lock_dates='; '.join(m['dd_lock_dates'])))
        print(key, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items() if k != 'year_returns'}, flush=True)

chk = pd.read_pickle('/tmp/rdcal_travas/check_eq.pkl')
spy = A['close']['SPY']; spy = spy[(dates >= T0) & (dates <= T1)] / spy[dates < T0].iloc[-1]
res['ref_check_full_investment'] = ref_stats(chk); curves['ref_check_full_investment'] = chk
res['ref_spy_total_return'] = ref_stats(spy); curves['ref_spy_total_return'] = spy
for k in ('ref_check_full_investment', 'ref_spy_total_return'):
    rows.append(dict(scenario=k, cost='base' if 'check' in k else '-', **{a: b for a, b in res[k].items() if not isinstance(b, dict)}))
    print(k, {a: b for a, b in res[k].items() if a != 'year_returns'})

out = dict(plan=plan['name'], test_period=plan['test_period'], universe=len(cols), costs=COSTS, results=res,
           notes=dict(cagr='annualized with 252 sessions a year, as lib.stats',
                      days_blocked='sessions on which the lock was in force at the buy step',
                      hold='mean_hold_cal_days in calendar days; mean_hold_sessions in sessions',
                      invested='mean over sessions of notional marked at the close / equity at the close',
                      end='positions still open on 2026-11-27 are marked at the close, not closed'))
json.dump(out, open(f'{OUT}/final.json', 'w'), indent=1, default=str)
pd.DataFrame(rows).to_csv(f'{OUT}/tabela.csv', index=False)
pd.DataFrame(curves).to_csv(f'{OUT}/curvas_patrimonio.csv', float_format='%.6f', index_label='date')
print('saved')
