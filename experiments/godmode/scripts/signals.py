# Signals of experiments/godmode (FUNDACAO.md, Signals). Date by ticker; the value for day t uses data up to the close
# of t. Features use each ticker's whole series, not only its member days.
#   python signals.py            builds ML, ML_ENS, ML_ATUAL, MOM_12_1 and the regime series into /tmp/godmode
# Only shapes, NaN shares and date ranges are printed: no return, IC or performance statistic.
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); sys.path.insert(0, HERE)
W = '/tmp/godmode'


def load():
    A = pd.read_pickle(f'{W}/panels.pkl'); U = pd.read_pickle(f'{W}/universes.pkl'); rf = pd.read_pickle(f'{W}/rf.pkl')
    return A, U, rf


# ---------- price building blocks
def block(A, name, cols=None):
    """A raw score, date x ticker, from adjusted closes. Names:
    RET<N>   close(t) / close(t-N) - 1                     (RET21, RET63, RET126, ...)
    VOL<N>   standard deviation of daily returns over N sessions (VOL20, VOL60, ...)
    MOM_<a>_<b>  close(t-b) / close(t-a) - 1, in sessions;  MOM_12_1 = MOM_252_21 = adjclose(t-21) / adjclose(t-252) - 1"""
    c = A['close'] if cols is None else A['close'][cols]
    if name == 'MOM_12_1': name = 'MOM_252_21'
    if name.startswith('RET'):
        n = int(name[3:]); return c / c.shift(n) - 1
    if name.startswith('VOL'):
        n = int(name[3:]); return (c / c.shift(1) - 1).rolling(n, min_periods=n).std()
    if name.startswith('MOM_'):
        a, b = (int(x) for x in name[4:].split('_')); return c.shift(b) / c.shift(a) - 1
    raise ValueError(name)


def cross(x, mask=None, how='z'):
    """Cross-sectional transform by day inside the universe mask: 'z' (z-score), 'rank' (percentile, 0..1) or 'raw'."""
    if mask is not None: x = x.where(mask.reindex_like(x).fillna(False).astype(bool))
    if how == 'raw': return x
    if how == 'rank': return x.rank(axis=1, pct=True)
    return x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1) + 1e-12, axis=0)


def make_score(A, weights, mask=None, how='z', extra=None):
    """A score on demand: sum of weight x transformed block, date x ticker, NaN outside the mask or when any block
    is missing. weights: {'MOM_12_1': 1, 'VOL60': -1, ...}; a name found in `extra` (dict of DataFrames, e.g. the ML
    signals) is taken from there. With one block and how='raw' this is the block itself inside the mask."""
    cols = None if mask is None else list(mask.columns)
    tot = None
    for k, w in weights.items():
        x = extra[k].reindex(index=A['close'].index, columns=cols) if extra is not None and k in extra else block(A, k, cols)
        x = cross(x, mask, how) * w
        tot = x if tot is None else tot + x
    return tot


def normal_scores(x, mask=None):
    """Daily normal scores inside a universe mask (plano.json, implementation_changes_first.normal_scores):
    q = inverse normal CDF of rank / (n + 1), ranks ascending by score (ties: average rank) among the shares of the
    universe that have a score that day; n is that day's count. NaN elsewhere. x: DataFrame date x ticker; mask: boolean
    DataFrame or array of the same shape (None = every share with a score)."""
    from scipy.special import ndtri
    if mask is not None:
        m = mask.reindex(index=x.index, columns=x.columns).fillna(False).values.astype(bool) if hasattr(mask, 'reindex') else np.asarray(mask, bool)
        x = x.where(m)
    r = x.rank(axis=1, method='average'); n = x.notna().sum(axis=1)
    return pd.DataFrame(ndtri(r.values / (n.values[:, None] + 1.0)), index=x.index, columns=x.columns)


# ---------- regime series from ^GSPC; the value on day t is known at the close of t and governs day t+1
def regimes(A):
    g = A['close']['^GSPC']                               # an index: adjusted close = close
    sma = g.rolling(200, min_periods=200).mean()
    out = pd.DataFrame(index=g.index)
    out['SMA200_ON'] = (g > sma).where(sma.notna(), False).astype(bool)
    ym = g.index.to_period('M')
    is_last = np.r_[ym[1:] != ym[:-1], False]             # last session of a finished month
    me = g[is_last]
    on = (me > me.rolling(10, min_periods=10).mean())     # month's last close above the mean of the last 10 month-ends
    on = on.where(me.rolling(10, min_periods=10).mean().notna(), False).astype(bool)
    out['SMA10M_ON'] = on.reindex(g.index).ffill().fillna(False).astype(bool)   # held for the whole next month
    return out


# ---------- the model
def zday(p):
    g = p.groupby(level='date'); return (p - g.transform('mean')) / (g.transform('std') + 1e-12)


def build_ml():
    from common import panel, walk_forward, P, features, stack, label, HZ
    A, U, rf = load(); cal = A['close'].index
    cols = U['stock_cols']
    # features on every ticker's whole series; rows are then cut to the point-in-time universe
    X, y = panel(A, cols)
    pit = U['PIT'].stack(future_stack=True); pit.index.names = ['date', 'ticker']
    keep = pit.reindex(X.index).fillna(False).values.astype(bool)
    Xp, yp = X[keep], y[keep]
    print('PIT rows', Xp.shape, 'from', Xp.index.get_level_values(0).min().date(), 'label NaN share %.4f' % yp.isna().mean(), flush=True)
    # plano.json (signals_single_seeds): the 10 single-seed panels that ML_ENS averages are saved as ML_s42 .. ML_s51,
    # and ML is ML_s42 (the separate fit with only `seed` set, which stage 1 called ML, is no longer made)
    zs = []; single = {}
    for seed in range(42, 52):
        p = dict(P, seed=seed, bagging_seed=seed, feature_fraction_seed=seed)
        s = walk_forward(Xp, yp, cal, range(2016, 2027), params=p, quiet=True)
        s.to_pickle(f'{W}/pred_ML_s{seed}.pkl'); single[f'ML_s{seed}'] = s
        zs.append(zday(s)); print('seed', seed, 'done', len(s), flush=True)
    ml = single['ML_s42']
    ens = pd.concat(zs, axis=1).mean(axis=1)
    ens.to_pickle(f'{W}/pred_ML_ENS.pkl')
    del X, y, Xp, yp
    # ML_ATUAL: as rdcal_saidas/scripts/pred.py: data from 2009, the tickers of rdcal_china/dados/sp500_atual.txt with
    # at least 750 sessions, trained and scored on that universe
    sp = [l.strip() for l in open(f'{os.path.dirname(EXP)}/rdcal_china/dados/sp500_atual.txt') if l.strip()]
    A9 = {k: v[v.index >= '2009-01-01'] for k, v in A.items()}
    n = A9['close'].notna().sum()
    Ua = [t for t in sorted(set(sp)) if t in n.index and n[t] >= 750]
    Xa, ya = panel(A9, Ua)
    atual = walk_forward(Xa, ya, A9['close'].index, range(2016, 2027), params=P)
    atual.to_pickle(f'{W}/pred_ML_ATUAL.pkl')
    return dict(ML=ml, ML_ENS=ens, ML_ATUAL=atual, **single), len(Ua)


if __name__ == '__main__':
    A, U, rf = load(); cal = A['close'].index; cols = U['stock_cols']
    preds, n_atual = build_ml()
    S = {k: v.unstack().reindex(index=cal, columns=cols) for k, v in preds.items()}
    S['MOM_12_1'] = block(A, 'MOM_12_1', cols)
    reg = regimes(A)
    pd.to_pickle(S, f'{W}/signals.pkl'); pd.to_pickle(reg, f'{W}/regimes.pkl')
    san = {}
    for k, v in S.items():
        d = v.notna().any(axis=1)
        san[k] = dict(shape=list(v.shape), first=str(v.index[d][0].date()), last=str(v.index[d][-1].date()),
                      scored_per_day_mean=float(v.notna().sum(axis=1)[d].mean()), scored_per_day_min=int(v.notna().sum(axis=1)[d].min()),
                      nan_share_inside_PIT=float(v.where(U['PIT']).loc[d].isna().values[U['PIT'].loc[d].values].mean()),
                      scored_outside_PIT=int((v.notna() & ~U['PIT']).values.sum()))
    san['ML_ATUAL']['universe'] = n_atual
    san['regimes'] = {c: dict(first_on=str(reg.index[reg[c]][0].date()), share_on_from_2005=float(reg[c][reg.index >= '2005-01-01'].mean()),
                              switches_from_2005=int((reg[c] != reg[c].shift()).loc['2005-01-01':].sum())) for c in reg}
    json.dump(san, open(f'{W}/signals_sanity.json', 'w'), indent=1); print(json.dumps(san, indent=1))
