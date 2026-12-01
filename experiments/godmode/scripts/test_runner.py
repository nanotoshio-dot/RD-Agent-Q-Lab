# The parallel helper on a synthetic panel (no real data): the parallel result equals the serial one, the CSV is
# tidy, and a 7-year run of sim.py on a panel of the real size takes about a second.
import os, time, tempfile
import numpy as np, pandas as pd
import runner, sim as SIM
from signals import regimes, block, make_score, cross

T, N = 6767, 679
g = np.random.default_rng(11)
dates = pd.bdate_range('2000-01-03', periods=T)
r = g.normal(0.0002, 0.02, (T, N)); C = 50 * np.exp(np.cumsum(r, 0))
O = np.vstack([C[:1], C[:-1]]) * np.exp(g.normal(0, 0.01, (T, N)))
H = np.maximum(O, C) * 1.01; L = np.minimum(O, C) * 0.99
cols = [f'T{j:03d}' for j in range(N)]
df = lambda X: pd.DataFrame(X, index=dates, columns=cols)
A = dict(open=df(O), high=df(H), low=df(L), close=df(C), nominal_open=df(O * 3))
A['close']['^GSPC'] = 1000 * np.exp(np.cumsum(g.normal(0.0003, 0.01, T)))
mask = df(g.random((T, N)) < 0.7).astype(bool)
runner.ENV.update(A=A, U=dict(PIT=mask, stock_cols=cols), cols=cols, dates=dates, rf=np.full(T, 0.03), O=O, H=H, L=L, C=C,
                  NO=O * 3, signals=dict(RND=df(g.normal(0, 1, (T, N)))), regimes=regimes(A))


def test_blocks_and_regimes():
    c = A['close'][cols]
    m = block(A, 'MOM_12_1', cols)
    assert np.allclose(m.iloc[300].values, (c.iloc[279] / c.iloc[48] - 1).values)
    assert np.allclose(block(A, 'RET63', cols).iloc[100].values, (c.iloc[100] / c.iloc[37] - 1).values)
    v = block(A, 'VOL20', cols); rr = c.pct_change()
    assert np.allclose(v.iloc[50].values, rr.iloc[31:51].std().values) and v.iloc[19].isna().all()
    z = cross(m, mask); assert abs(z.iloc[300].mean()) < 1e-9 and z.iloc[300][~mask.iloc[300]].isna().all()
    s = make_score(A, {'MOM_12_1': 1.0, 'VOL60': -0.5}, mask)
    assert np.allclose(s.iloc[300].dropna().values, (cross(m, mask) - 0.5 * cross(block(A, 'VOL60', cols), mask)).iloc[300].dropna().values)
    reg = runner.ENV['regimes']; gs = A['close']['^GSPC']
    i = 1000; assert reg.SMA200_ON.iloc[i] == (gs.iloc[i] > gs.iloc[i - 199:i + 1].mean()) and not reg.SMA200_ON.iloc[:199].any()
    # SMA10M: constant inside a month from its first session to the session before the last; changes only on a month's
    # last session; equals the comparison made on the previous month's last close
    ym = dates.to_period('M'); last = np.r_[ym[1:] != ym[:-1], False]
    chg = reg.SMA10M_ON.values[1:] != reg.SMA10M_ON.values[:-1]
    assert not chg[~last[1:]].any()
    me = gs[last]; k = 30; d = me.index[k]
    assert reg.SMA10M_ON.loc[d] == (me.iloc[k] > me.iloc[k - 9:k + 1].mean())
    nxt = dates[dates.get_loc(d) + 1: dates.get_loc(me.index[k + 1])]
    assert (reg.SMA10M_ON.loc[nxt] == reg.SMA10M_ON.loc[d]).all() and len(nxt) > 15


def test_parallel_equals_serial_and_speed():
    base = dict(signal='RND', universe='PIT', start='2020-01-01', end='2026-12-31', scenario='A', round_trip=0.0015, fin=0.05)
    cfgs = [dict(base, id=i, rules=dict(list_size=l, sell_rank=2 * l, max_positions=p, notional_pct=1.0 / p, risk_cap=None,
                                        margin_cap=None, hold_days=None, lot_step=0.1, fin_markup=0.03),
                 regime=rg, save_curve=(i == 0))
            for i, (l, p, rg) in enumerate([(l, p, rg) for l in (10, 20) for p in (5, 10) for rg in (None, 'SMA200_ON', 'SMA10M_ON')])]
    cfgs.append(dict(base, id='mom', signal=dict(weights={'MOM_12_1': 1, 'VOL20': -1}, how='rank'), rules={}))
    tmp = tempfile.mkdtemp()
    a = runner.run_configs(cfgs, f'{tmp}/a.csv', procs=1)
    b = runner.run_configs(cfgs, f'{tmp}/b.csv', procs=4, curves_dir=tmp)
    num = [c for c in a.columns if a[c].dtype.kind == 'f' and c != 'seconds']
    assert np.allclose(a[num].values, b[num].values, equal_nan=True) and len(pd.read_csv(f'{tmp}/b.csv')) == len(cfgs)
    assert os.path.exists(f'{tmp}/curvas.csv') and {'id', 'rule_list_size', 'cagr', 'skips_lot_too_small', 'mean_invested_fraction'} <= set(a.columns)
    t0 = time.time(); runner.run_one(cfgs[0]); dt = time.time() - t0     # scores are cached by now
    print('one 7-year run: %.2f s' % dt); assert dt < 3


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
