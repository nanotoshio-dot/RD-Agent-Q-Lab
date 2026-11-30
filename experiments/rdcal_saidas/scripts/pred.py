# Yearly walk-forward 2016..2026 of the pre-registered model on the S&P 500 panel (plano.json 'walk_forward'),
# plus the rdcal_travas check (lib.simulate, 5 equal slots, 2020-2026) as a sanity reference.
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from common import *
OUT = os.path.join(os.path.dirname(HERE), 'resultados')
A = pd.read_pickle('/tmp/rdcal_saidas/panels.pkl'); U = pd.read_pickle('/tmp/rdcal_saidas/universe.pkl'); cal = A['close'].index
X, y = panel(A, U)
pw = walk_forward(X, y, cal, range(2016, 2027)); pw.to_pickle('/tmp/rdcal_saidas/pred_sp500.pkl')
out = dict(universe=len(U), first_pred=str(pw.index.get_level_values(0).min().date()),
           last_pred=str(pw.index.get_level_values(0).max().date()))
for a, b in (('2016-01-04', '2019-12-31'), ('2020-01-02', '2026-11-27')):
    eq, tr = simulate(pw.unstack(), A, 20, 5, 10, 0.20, 0.0015, pd.Timestamp(a), pd.Timestamp(b))
    o, _ = stats(eq, tr)
    ic = rank_ic(pw, y); ic = ic[(ic.index >= cal[cal < pd.Timestamp(a)][-1]) & (ic.index <= pd.Timestamp(b))].mean()
    out[f'lib_simulate_{a[:4]}_{b[:4]}'] = {**{k: float(v) for k, v in o.items()}, 'ic': float(ic)}
out['rdcal_travas_check_2020_2026_cagr'] = json.load(open(f'{os.path.dirname(os.path.dirname(HERE))}/rdcal_travas/resultados/check.json'))['this_run']['cagr']
print(json.dumps(out, indent=1))
json.dump(out, open(f'{OUT}/check_previsoes.json', 'w'), indent=1)
