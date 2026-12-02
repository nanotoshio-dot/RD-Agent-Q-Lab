# Independent replication: yearly walk-forward of the pre-registered model, on TODAY and on PIT.
# Reuses only features/label/stack/fit_predict from experiments/godmode/scripts/lib.py (pre-registered model code).
import os, sys, json, importlib.util, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from r_names import REPO
spec = importlib.util.spec_from_file_location('prelib', f'{REPO}/experiments/godmode/scripts/lib.py')
L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
OUT = '/tmp/replica'
pre = json.load(open(f'{REPO}/experiments/rdcal_china/preregistro.json'))['model']
PARAMS = dict(pre['lightgbm']); ROUNDS = pre['rounds']; HZ = 10


def run(name, A, mask, cal):
    cols = [c for c in mask.columns if mask[c].any()]
    F = L.features(A, cols, extra=True)
    y = L.label(A, cols, HZ)
    d0 = cal[cal >= '2010-01-01'][0]
    m = mask.loc[d0:, cols]
    X = L.stack({k: v.loc[d0:] for k, v in F.items()})
    keep = m.stack(future_stack=True).values
    X = X[keep]; yraw = y.loc[d0:].stack(future_stack=True)[keep]; yraw.index = X.index
    print(name, 'rows', X.shape, 'tickers', len(cols), flush=True)
    preds = []
    for yr in range(2016, 2027):
        tr_end = cal[cal < f'{yr}-01-01'][-1]
        p, _ = L.fit_predict(X, yraw, 'z', PARAMS, ('2010-01-01', tr_end), None, (f'{yr}-01-01', f'{yr}-12-31'),
                             cal=cal, hz=HZ, fixed_rounds=ROUNDS)
        preds.append(p); print(name, yr, len(p), flush=True)
    S = pd.concat(preds).unstack('ticker').reindex(columns=mask.columns)
    S.to_pickle(f'{OUT}/scores_{name}.pkl')


if __name__ == '__main__':
    P = pd.read_pickle(f'{OUT}/panel.pkl')
    for name in ['TODAY', 'PIT']: run(name, P['A'], P[name], P['cal'])
