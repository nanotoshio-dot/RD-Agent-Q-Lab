# Independent replication: robot runs and report tables for TODAY and PIT, 2016-2019 and 2020-2026.
import os, sys, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from r_names import REPO
from r_sim import robot, stats
OUT = '/tmp/replica'; RES = f'{REPO}/experiments/godmode_replica/resultados'
P = pd.read_pickle(f'{OUT}/panel.pkl'); A = P['A']; cal = P['cal']; C = A['close']
PERIODS = {'2016-2019': ('2016-01-04', '2019-12-31'), '2020-2026': ('2020-01-02', '2026-11-27')}
ret1 = C / C.shift(1) - 1
fwd = C.shift(-11) / C.shift(-1) - 1      # close t+1 -> close t+11
rows = []; ex = {}
for U in ['TODAY', 'PIT']:
    S = pd.read_pickle(f'{OUT}/scores_{U}.pkl').reindex(cal); mask = P[U]
    for pn, (a, b) in PERIODS.items():
        eq, tr, blk = robot(S, A, pd.Timestamp(a), pd.Timestamp(b))
        st = stats(eq)
        d = cal[(cal >= a) & (cal <= b)]
        # equal weight of the universe: members eligible the day before, close to close, rebalanced daily, no cost
        ew = ret1.where(mask.shift(1, fill_value=False)).loc[d].mean(axis=1).fillna(0)
        ew_ann = (1 + ew).prod() ** (252 / len(d)) - 1
        ew_eq = (1 + ew).cumprod(); ew_mdd = (ew_eq / ew_eq.cummax() - 1).min()
        # top-20 excess over the universe's equal weight, next 10 sessions; daily rank IC
        s = S.loc[d]; f = fwd.loc[d].where(s.notna())
        rk = s.rank(axis=1, ascending=False, method='first')
        top = f.where(rk <= 20).mean(axis=1); allm = f.mean(axis=1)
        exc = (top - allm).dropna()
        ic = s.rank(axis=1).corrwith(f.rank(axis=1), axis=1).dropna() if False else pd.Series(
            {t: s.loc[t][f.loc[t].notna()].rank().corr(f.loc[t].dropna().rank()) for t in d if f.loc[t].notna().sum() > 10}).dropna()
        why = tr.why.value_counts().to_dict()
        rows.append(dict(universe=U, period=pn, ann=st['ann'], sharpe=st['sharpe'], mdd=st['mdd'], ew_ann=ew_ann, ew_mdd=ew_mdd,
                         top20_excess_10d=exc.mean(), top20_excess_t=exc.mean() / exc.std() * np.sqrt(len(exc) / 10),
                         rank_ic=ic.mean(), n_names=float(mask.loc[d].sum(axis=1).mean()), trades=len(tr),
                         hit=float((tr.pnl > 0).mean()), blocked_risk_cap=blk['risk_cap'], **{'exit_' + k: v for k, v in why.items()}))
        eq.to_csv(f'{RES}/equity_{U}_{pn}.csv', header=['equity'])
        tr.to_csv(f'{RES}/trades_{U}_{pn}.csv', index=False); ex[(U, pn)] = tr
T = pd.DataFrame(rows).fillna(0); T.to_csv(f'{RES}/replica_resumo.csv', index=False)
pd.set_option('display.width', 250); print(T.round(4).T.to_string())
# PIT 2020-2026: losers and trades in tickers no longer in the index
tr = ex[('PIT', '2020-2026')].copy(); left = P['left']
tr['left_index'] = tr.ticker.map(left).fillna('')
g = tr.groupby('ticker').agg(pnl_pct=('pnl', lambda x: x.sum() / 1000 * 100), trades=('pnl', 'size')).sort_values('pnl_pct')
g['left_index'] = g.index.map(left)
g.head(15).to_csv(f'{RES}/replica_pit_piores15.csv'); print(g.head(15).round(2).to_string())
gone = tr.left_index != ''
sp = dict(trades=len(tr), trades_gone=int(gone.sum()), share_gone=float(gone.mean()),
          pnl_pct_gone=float(tr.pnl[gone].sum() / 10), pnl_pct_rest=float(tr.pnl[~gone].sum() / 10),
          mean_pnl_pct_gone=float(tr.pnl[gone].mean() / 10), mean_pnl_pct_rest=float(tr.pnl[~gone].mean() / 10),
          final_equity=float(1000 + tr.pnl.sum()))
json.dump(sp, open(f'{RES}/replica_pit_fora_do_indice.json', 'w'), indent=1); print(sp)
