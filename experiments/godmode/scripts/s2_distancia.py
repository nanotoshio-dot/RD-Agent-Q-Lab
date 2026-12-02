# Step 2 of plano.json: how far two model seeds are apart on PIT rows, next to the 0.06 noise. No return is used.
import itertools, json
import numpy as np, pandas as pd
from p_lib import *
E = load_env(); PIT = E['U']['PIT']; S = E['signals']
d0, d1 = PERIODS['DEV_ML'][0], PERIODS['HOLDOUT'][1]
rows = slice(*[x + y for x, y in zip(rows_of(d0, d1, lag=1), (0, 1))])
m = PIT.iloc[rows]
seeds = [f'ML_s{s}' for s in range(42, 52)]
Zs = {k: SG.cross(S[k].iloc[rows], m, 'z') for k in seeds}                  # daily z-scores inside PIT
Q = {k: SG.normal_scores(S[k].iloc[rows], m) for k in seeds}                # daily normal scores inside PIT


def top(x, n):
    v = x.values; out = []
    for r in v:
        idx = np.where(~np.isnan(r))[0]
        out.append(set(idx[np.argsort(-r[idx], kind='stable')][:n].tolist()))
    return out


def dist(a, b, ta, tb):
    d = (a - b)
    x = d.values[:-1].ravel(); y = d.values[1:].ravel(); ok = ~np.isnan(x) & ~np.isnan(y)
    return dict(sd_diff=float(np.nanstd(d.values)), autocorr_1d=float(np.corrcoef(x[ok], y[ok])[0, 1]),
                top5_differ=float(np.mean([5 - len(p & q) for p, q in zip(ta[5], tb[5]) if len(p) == 5])),
                top20_differ=float(np.mean([20 - len(p & q) for p, q in zip(ta[20], tb[20]) if len(p) == 20])))


T5 = {k: {n: top(Q[k], n) for n in (5, 20)} for k in seeds}
pz = [dist(Zs[a], Zs[b], T5[a], T5[b]) for a, b in itertools.combinations(seeds, 2)]
pq = [dist(Q[a], Q[b], T5[a], T5[b]) for a, b in itertools.combinations(seeds, 2)]
avg = lambda L: {k: float(np.mean([x[k] for x in L])) for k in L[0]}
# the 0.06 noise: the normal scores of each signal against the same scores plus 0.06 x Z_d, draws 1..10
T, N = E['C'].shape
nz = {}
for sig, base in (('ML_s42', Q['ML_s42']), ('ML_ENS', SG.normal_scores(S['ML_ENS'].iloc[rows], m)),
                  ('MOM_12_1', SG.normal_scores(S['MOM_12_1'].iloc[rows], m))):
    tb = {n: top(base, n) for n in (5, 20)}; L = []
    for d in range(1, 11):
        x = base + NOISE * noise(d, (T, N))[rows]
        L.append(dist(x, base, {n: top(x, n) for n in (5, 20)}, tb))
    nz[sig] = avg(L)
# two noise draws against each other (what two draws of ML_ENS or MOM_12_1 differ by)
b = Q['ML_s42']; L = []
for d1_, d2_ in ((1, 2), (3, 4), (5, 6), (7, 8), (9, 10)):
    x = b + NOISE * noise(d1_, (T, N))[rows]; y = b + NOISE * noise(d2_, (T, N))[rows]
    L.append(dist(x, y, {n: top(x, n) for n in (5, 20)}, {n: top(y, n) for n in (5, 20)}))
out = dict(rows='PIT rows, %s to %s' % (m.index[0].date(), m.index[-1].date()),
           two_model_seeds=dict(pairs=len(pz), daily_z_scores=avg(pz), daily_normal_scores=avg(pq),
                                note='mean over the 45 pairs of ML_s42..ML_s51; sd of the difference of the two panels, the '
                                     'correlation of that difference with itself one session later (same share), and the mean '
                                     'number of names of the top 5 and of the top 20 that differ'),
           noise_006=dict(against_the_clean_score=nz, two_noise_draws_of_ML_s42=avg(L),
                          note='normal score + 0.06 x Z_d against the normal score, mean of draws 1..10; by construction the sd '
                               'is 0.06 and the noise is new every day'))
json.dump(jd(out), open(f'{RES}/distancia_sementes.json', 'w'), indent=1)
print(json.dumps(jd(out), indent=1))
