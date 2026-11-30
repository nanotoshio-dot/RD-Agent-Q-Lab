# Every exit variant x scenario (A, C) x cost (base, stress) x period (selection, test); selection rule; checks.
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); OUT = os.path.join(EXP, 'resultados')
sys.path.insert(0, HERE)
from ea_sim import sim, metrics, COSTS, VARIANTS

plan = json.load(open(os.path.join(EXP, 'plano.json')))
PER = {k: [pd.Timestamp(x) for x in v] for k, v in plan['periods'].items()}
A = pd.read_pickle('/tmp/rdcal_saidas/panels.pkl')
pw = pd.read_pickle('/tmp/rdcal_saidas/pred_sp500.pkl')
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
                tr.to_csv(f'/tmp/rdcal_saidas/trades_{pk}_{v}_{sc}_{ck}.csv', index=False)
                rows.append(dict(period=pk, variant=v, scenario=sc, cost=ck,
                                 **{k: x for k, x in m.items() if not isinstance(x, (dict, list))},
                                 **{'exit_' + k: x for k, x in m['exits_by_reason'].items()},
                                 dd_lock_dates='; '.join(m['dd_lock_dates'])))
                print(key, 'cagr %.4f sharpe %.3f mdd %.4f trades %d' % (m['cagr'], m['sharpe'], m['mdd'], m['trades']),
                      m['exits_by_reason'], flush=True)
    spy = A['close']['SPY']; spy = spy[(dates >= a) & (dates <= b)] / spy[dates < a].iloc[-1]
    res[f'{pk}|SPY'] = ref_stats(spy); curves[f'{pk}|SPY'] = spy
    rows.append(dict(period=pk, variant='SPY com dividendos', scenario='-', cost='-', **res[f'{pk}|SPY']))

# selection rule: highest Sharpe in the selection period, scenario A, base cost
sel = {v: res[f'selection|{v}|A|base']['sharpe'] for v in VARIANTS}
pick = max(sel, key=sel.get)
tp, t1 = res[f'test|{pick}|A|base'], res['test|V1_atual|A|base']
verdict = dict(rule=plan['selection_rule'], selection_sharpe=sel, picked=pick,
               test_picked=dict(cagr=tp['cagr'], mdd=tp['mdd'], sharpe=tp['sharpe']),
               test_V1=dict(cagr=t1['cagr'], mdd=t1['mdd'], sharpe=t1['sharpe']),
               beats_V1_on_return=bool(tp['cagr'] > t1['cagr']), beats_V1_on_mdd=bool(tp['mdd'] > t1['mdd']))
verdict['beats_V1_on_both'] = verdict['beats_V1_on_return'] and verdict['beats_V1_on_mdd']
if pick == 'V1_atual': verdict['note'] = 'the rule picks the current exit, so there is nothing to beat'
v1share = {pk: dict(trades=res[f'{pk}|V1_atual|A|base']['trades'],
                    up10_at_a_close=res[f'{pk}|V1_atual|A|base']['trades_up10_at_a_close'],
                    share_of_all_trades_up10_then_loss=res[f'{pk}|V1_atual|A|base']['share_up10_then_loss'],
                    share_of_up10_trades_ending_at_loss=res[f'{pk}|V1_atual|A|base']['share_of_up10_ending_at_loss'])
           for pk in PER}
trav = json.load(open(os.path.join(os.path.dirname(EXP), 'rdcal_travas', 'resultados', 'final.json')))['results']['A_base']
check = dict(what='V1, scenario A, base cost, test period vs rdcal_travas A base',
             this_run_cagr=t1['cagr'], rdcal_travas_cagr=trav['cagr'], diff_points=100 * (t1['cagr'] - trav['cagr']),
             this_run_mdd=t1['mdd'], rdcal_travas_mdd=trav['mdd'], this_run_trades=t1['trades'], rdcal_travas_trades=trav['trades'],
             caveat='the 5-slot strategy is very sensitive to small changes in the scores (rdcal_travas README, Conferência): '
                    'a fresh download and refit can move the annual return by several points')
out = dict(plan=plan['name'], periods=plan['periods'], universe=len(cols), costs=COSTS, variants=VARIANTS,
           selection=verdict, v1_up10_then_loss=v1share, check_vs_rdcal_travas=check, results=res,
           notes=dict(cagr='annualized with 252 sessions a year, as lib.stats', key='period|variant|scenario|cost',
                      trade_return='net P&L (after costs and financing) over the notional',
                      hit='share of trades with net P&L > 0; losing trades are net <= 0',
                      up10='a trade is "up 10%" if some close while held was >= 10% above the entry; "loss" is net P&L < 0',
                      risk_cap='open risk = (entry - current stop) x size, floored at 0; differs from rdcal_travas only once a V4 stop has risen',
                      end='each period starts from 1.0 with no positions; positions open at the period end are marked at the close'))
json.dump(out, open(f'{OUT}/final.json', 'w'), indent=1, default=str)
pd.DataFrame(rows).to_csv(f'{OUT}/tabela.csv', index=False)
for pk in PER:
    cv = {k.split('|', 1)[1]: s for k, s in curves.items() if k.startswith(pk + '|')}
    pd.DataFrame(cv).to_csv(f'{OUT}/curvas_patrimonio_{pk}.csv', float_format='%.6f', index_label='date')
print(json.dumps(dict(selection=verdict, v1=v1share, check=check), indent=1, default=str))
