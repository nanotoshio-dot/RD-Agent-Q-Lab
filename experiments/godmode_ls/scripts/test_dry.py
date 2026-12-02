# A dry run of the whole pipeline of s_ls.py on a SYNTHETIC panel (random walks, random scores), with 2 draws, 3 nulls
# and 50 bootstrap resamples. It checks only that the code runs end to end and that its outputs are consistent; it reads
# no market data and says nothing about any candidate. Run: python test_dry.py
import os, sys, json, tempfile
import numpy as np, pandas as pd
tmp = tempfile.mkdtemp(prefix='ls_dry_')
os.environ.update(LS_W=tmp, LS_RES=f'{tmp}/resultados', LS_DRAWS='2', LS_NULLS='3', LS_BOOT='50')
g = np.random.default_rng(0)
cal = pd.bdate_range('2003-06-02', '2026-11-27'); T = len(cal); N = 60; cols = [f'S{j:02d}' for j in range(N)]
C = 40 * np.exp(np.cumsum(g.normal(0.0002, 0.02, (T, N)), 0)) * g.uniform(0.3, 5, N)
O = C.copy(); O[1:] = C[:-1] * np.exp(g.normal(0, 0.008, (T - 1, N)))
H = np.maximum(O, C) * 1.004; L = np.minimum(O, C) * 0.996
spy = 100 * np.exp(np.cumsum(g.normal(0.0002, 0.011, T))); spyo = np.r_[spy[0], spy[:-1] * np.exp(g.normal(0, 0.003, T - 1))]
df = lambda X, c=cols: pd.DataFrame(X, index=cal, columns=c)
A = {'open': df(O), 'high': df(H), 'low': df(L), 'close': df(C), 'nominal_open': df(O * g.uniform(0.5, 6, N))}
for k, v in (('open', spyo), ('high', np.maximum(spy, spyo)), ('low', np.minimum(spy, spyo)), ('close', spy), ('nominal_open', spyo * 3)): A[k]['SPY'] = v
pit = df(g.random((T, N)) < 0.97).astype(bool); pit.iloc[:, :3] = False
neg = df(np.zeros((T, N), bool)); neg.iloc[:, 3:40] = pit.iloc[:, 3:40]
pd.to_pickle(A, f'{tmp}/panels.pkl'); pd.to_pickle(dict(PIT=pit, NEGOCIAVEL=neg, stock_cols=cols), f'{tmp}/universes.pkl')
pd.to_pickle(pd.Series(np.abs(np.cumsum(g.normal(0, 0.0005, T))) + 0.001, index=cal), f'{tmp}/rf.pkl')
mom = df(C).shift(21) / df(C).shift(252) - 1
S = {'MOM_12_1': mom}
for s in range(42, 52): S[f'ML_s{s}'] = df(np.where((cal >= '2016-01-01')[:, None], g.normal(0, 1, (T, N)), np.nan))
pd.to_pickle(S, f'{tmp}/signals.pkl')
sma = pd.Series(spy, index=cal).rolling(200).mean()
pd.to_pickle(pd.DataFrame({'SMA200_ON': (pd.Series(spy, index=cal) > sma).fillna(False)}), f'{tmp}/regimes.pkl')

import s_ls
from ls_lib import CANDIDATES, PERIODS
s_ls.main()
out = json.load(open(f'{tmp}/resultados/ls.json'))
assert set(out['verdicts']) == set(CANDIDATES) and all(v['verdict'] in ('PASSA', 'INDICATIVO', 'NAO_PASSA') for v in out['verdicts'].values())
assert set(out['criteria']['LS_MOM']) == {'L1', 'L2', 'L3', 'L4', 'L5', 'L6'} and set(out['criteria']['IDX_LS']) == {'L1', 'L2', 'L3', 'L4'}
assert set(out['criteria']['HEDGE_MOM']) == {'L1', 'L2', 'L3', 'L4', 'L6'}
assert set(out['runs']['LS_ML']) == {'P1_ML', 'P2'} and set(out['runs']['LS_MOM']) == {'P1_MOM_IDX', 'P2'}
r = out['runs']['LS_MOM']['P2']['base']['draw_averaged']
assert r['short_exposure'] > 0.2 and r['long_exposure'] > 0.2 and r['trades_year_short'] > 1 and abs(r['gross'] - r['long_exposure'] - r['short_exposure']) < 1e-6
assert out['runs']['F_MOM']['P2']['base']['draw_averaged']['short_exposure'] == 0 and out['runs']['HEDGE_MOM']['P2']['base']['draw_averaged']['hedge_exposure'] > 0
assert out['runs']['IDX_LS']['P2']['base']['value']['days_short'] > 0 and out['runs']['IDX_FUT']['P2']['base']['value']['days_short'] == 0
assert out['null']['LS_MOM']['P2']['runs'] == 3
tab = pd.read_csv(f'{tmp}/resultados/tabela_ls.csv'); cv = pd.read_csv(f'{tmp}/resultados/curvas_ls.csv'); ms = pd.read_csv(f'{tmp}/resultados/meses_ls.csv')
assert set(cv.period) == set(PERIODS) and {'LS_MOM', 'IDX_LS', 'HEDGE_MOM', 'IDX_FUT', 'T1', 'F_MOM'} <= set(cv.columns) and len(ms) > 500 and len(tab) > 30
# the parts add up: long + short + hedge contributions = mean daily return x 252
rows = pd.read_csv(f'{tmp}/resultados/por_sorteio_ls.csv')
pk = pd.read_pickle(f'{tmp}/ls_runs.pkl')
for (n, v, p), d in pk['R'].items():
    x = rows[(rows.name == n) & (rows['var'] == v) & (rows.period == p) & (rows.draw == 0)].iloc[0]
    assert abs(x.ret_long + x.ret_short + x.ret_hedge - d[0].mean() * 252) < 1e-6, (n, v, p)
print('dry run ok', tmp)
