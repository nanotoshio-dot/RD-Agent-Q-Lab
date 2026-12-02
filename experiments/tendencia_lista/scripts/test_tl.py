# Plain-assert tests of tl_sim.py and of the cleaning rule on hand-made paths. Run: python3 test_tl.py
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tl_sim as S
from dados_tl import clean_fx


def close(a, b, tol=1e-12): return abs(a - b) < tol


def flat(T, M, v=0.0): return np.full((T, M), v)


def test_fx_returns():
    # base pays 5%, quote pays 1%, markup 1%, a 3-day weekend, the pair rises 0.2%
    lo, sh = S.fx_returns(0.002, 0.05, 0.01, 3, 0.01)
    assert close(lo, 0.002 + (0.05 - 0.01 - 0.01) * 3 / 365) and close(sh, -0.002 + (0.01 - 0.05 - 0.01) * 3 / 365)
    # the other sign of the difference: base 0%, quote 4%
    lo, sh = S.fx_returns(-0.001, 0.0, 0.04, 1, 0.01)
    assert close(lo, -0.001 - 0.05 / 365) and close(sh, 0.001 + 0.03 / 365)
    # long + short always lose twice the markup, whatever the rates
    assert close(lo + sh, -2 * 0.01 / 365)
    # with no markup and no move, the long earns the difference and the short pays it
    lo, sh = S.fx_returns(0.0, 0.03, 0.01, 1, 0.0); assert lo > 0 and close(lo, -sh)


def test_idx_returns():
    lo, sh = S.idx_returns(0.01, 0.038, 0.05, 3, 0.005)
    x = 0.01 + (0.038 - 0.05) * 3 / 365
    assert close(lo, x - 0.005 * 3 / 365) and close(sh, -x - 0.005 * 3 / 365)
    # a performance index (dividend 0) with a rate of zero: the excess return is the price return
    lo, sh = S.idx_returns(0.01, 0.0, 0.0, 1, 0.0); assert close(lo, 0.01) and close(sh, -0.01)
    # dividends help the long and cost the short
    a, b = S.idx_returns(0.0, 0.04, 0.0, 1, 0.0); assert close(a, 0.04 / 365) and close(b, -0.04 / 365)
    # cash CFD: a long pays rate + 3.7% and receives the dividend; a short receives rate - 3.7% and pays it
    lo, sh = S.idx_cash_returns(0.0, 0.02, 0.05, 1)
    assert close(lo, (0.02 - 0.087) / 365) and close(sh, (0.013 - 0.02) / 365)


def test_fund_and_crypto():
    lo, sh = S.fund_returns(-0.02, 0.007, 0.05, 1, 0.02)
    x = -0.02 + (0.007 - 0.05) / 365
    assert close(lo, x - 0.02 / 365) and close(sh, -x - 0.02 / 365)
    lo, sh = S.crypto_returns(0.03, 3, 0.15, 0.05)
    assert close(lo, 0.03 - 0.15 * 3 / 365) and close(sh, -0.03 - 0.05 * 3 / 365)


def test_signal():
    px = np.concatenate([np.full(199, 100.0), [101.0], [99.0], [100.4]])
    s = S.signal_ma(px, 200)
    assert np.isnan(s[:199]).all()                     # 199 closes: no signal yet
    assert s[199] == 1.0                               # exactly 200 closes, the last one above their mean (100.005)
    assert s[200] == -1.0                              # 99 is below the mean of the last 200
    assert s[201] == 1.0                               # mean of the last 200 is (197*100 + 101 + 99 + 100.4) / 200 = 100.002
    assert S.signal_ma(np.full(200, 100.0), 200)[199] == -1.0     # equal to the mean is not above it
    m = S.signal_mom(np.concatenate([np.full(252, 10.0), [10.1, 9.9]]), 252)
    assert np.isnan(m[:252]).all() and m[252] == 1.0 and m[253] == -1.0


def test_vol_ready_targets():
    rng = np.random.default_rng(1); pr = rng.normal(0, 0.01, 80)
    v = S.vol_ann(pr, 60)
    assert np.isnan(v[58]) and close(v[59], pr[:60].std(ddof=1) * np.sqrt(252)) and close(v[79], pr[20:80].std(ddof=1) * np.sqrt(252))
    own = np.ones(300, bool); own[10] = False                    # one weekday without a close
    rd = S.ready_flags(own, 260)
    assert not rd[260] and rd[261] and rd.sum() == 300 - 261     # session 261 is the first with 260 own closes before it
    # size: 0.10 / vol, capped at 2, divided by the number of ready markets
    sig = np.array([[1.0, -1.0, 1.0]]); vol = np.array([[0.20, 0.04, 0.10]]); ready = np.array([[True, True, False]])
    t = S.targets(sig, vol, ready, 'LS'); assert np.allclose(t, [[0.25, -1.0, 0.0]])
    t = S.targets(sig, vol, ready, 'LF'); assert np.allclose(t, [[0.25, 0.0, 0.0]])
    t = S.targets(sig, vol, ready, 'BH'); assert np.allclose(t, [[0.25, 1.0, 0.0]])


def test_delay():
    # one market, target +1 decided from the close of session 0; every session returns +1% long
    T = 6; tgt = flat(T, 1, 1.0); rl = flat(T, 1, 0.01); rs = -rl; pr = rl.copy(); can = np.ones((T, 1), bool)
    r = S.simulate(tgt, rl, rs, pr, can, np.zeros(1), 0, T - 1)
    assert r[0] == 0 and r[1] == 0 and close(r[2], 0.01)        # the decision of the close of 0 earns nothing before session 2
    r0 = S.simulate(tgt, rl, rs, pr, can, np.zeros(1), 0, T - 1, delay=0)
    assert r0[0] == 0 and close(r0[1], 0.01)                    # information-only variant: traded at the same close
    # a start in the middle: nothing before i0 + 2 either, even though targets exist before
    r = S.simulate(tgt, rl, rs, pr, can, np.zeros(1), 2, T - 1)
    assert (r[:4] == 0).all() and close(r[4], 0.01)
    # a market without a close of its own does not trade: the trade waits for the next close of its own
    can2 = can.copy(); can2[1, 0] = False
    r = S.simulate(tgt, rl, rs, pr, can2, np.zeros(1), 0, T - 1)
    assert (r[:3] == 0).all() and close(r[3], 0.01)


def test_trade_cost_and_short():
    T = 5; tgt = flat(T, 1, -0.5); pr = flat(T, 1, 0.0); rl = flat(T, 1, 0.0); rs = flat(T, 1, 0.002); can = np.ones((T, 1), bool)
    r, held, traded = S.simulate(tgt, rl, rs, pr, can, np.array([0.0005]), 0, T - 1, detail=True)
    assert close(r[1], -0.5 * 0.0005)                           # round trip 0.10%: half of it on a notional of 0.5
    assert close(r[2], 0.5 * 0.002) and close(held[2, 0], -0.5) and close(traded[1, 0], 0.5) and traded[2, 0] == 0
    # a flip from +1 to -1 trades a notional of 2
    tgt = np.array([[1.0], [1.0], [-1.0], [-1.0], [-1.0]]); z = flat(T, 1)
    r, held, traded = S.simulate(tgt, z, z, z, can, np.array([0.001]), 0, T - 1, detail=True)
    assert close(r[1], -0.001) and close(r[3], -0.002) and close(traded[3, 0], 2.0) and close(held[4, 0], -1.0)
    # a target of zero closes the position
    tgt = np.array([[1.0], [0.0], [0.0], [0.0], [0.0]])
    r, held, traded = S.simulate(tgt, z, z, z, can, np.array([0.001]), 0, T - 1, detail=True)
    assert close(traded[2, 0], 1.0) and held[3, 0] == 0


def test_drift_and_band():
    # two markets at 0.5 each; market 0 rises 10% in session 2, market 1 is flat. No costs.
    T = 6; tgt = flat(T, 2, 0.5); pr = flat(T, 2); pr[2, 0] = 0.10; can = np.ones((T, 2), bool)
    r, held, traded = S.simulate(tgt, pr, -pr, pr, can, np.zeros(2), 0, T - 1, detail=True)
    assert close(r[2], 0.05)
    # drift: 0.5 x 1.10 / 1.05 and 0.5 x 1.00 / 1.05; both within 25% of the target, so nothing trades
    assert close(held[3, 0], 0.55 / 1.05) and close(held[3, 1], 0.5 / 1.05) and traded[2].sum() == 0
    # a 40% rise takes market 0 to 0.7 / 1.2 = 0.583 (still inside) and market 1 to 0.5 / 1.2 = 0.4167 (inside)
    pr2 = flat(T, 2); pr2[2, 0] = 0.40
    r, held, traded = S.simulate(tgt, pr2, -pr2, pr2, can, np.zeros(2), 0, T - 1, detail=True)
    assert traded[2].sum() == 0 and close(held[3, 0], 0.7 / 1.2)
    # a 100% rise takes it to 1.0 / 1.5 = 0.667, which is more than 25% away from 0.5: it trades back; market 1 at 0.333 too
    pr3 = flat(T, 2); pr3[2, 0] = 1.00
    r, held, traded = S.simulate(tgt, pr3, -pr3, pr3, can, np.zeros(2), 0, T - 1, detail=True)
    assert close(traded[2, 0], 1 / 1.5 - 0.5) and close(traded[2, 1], 0.5 - 0.5 / 1.5) and np.allclose(held[3], 0.5)
    # a change of target inside the band is ignored; outside it is followed
    tgt2 = flat(T, 1, 1.0); tgt2[2:, 0] = 1.2; z = flat(T, 1); c1 = np.ones((T, 1), bool)
    _, held, _ = S.simulate(tgt2, z, z, z, c1, np.zeros(1), 0, T - 1, detail=True); assert close(held[5, 0], 1.0)     # |1 - 1.2| = 0.2 < 0.3
    tgt2[2:, 0] = 1.5
    _, held, _ = S.simulate(tgt2, z, z, z, c1, np.zeros(1), 0, T - 1, detail=True); assert close(held[4, 0], 1.5)     # 0.5 > 0.375
    # a short drifts the same way: -0.5 with the market up 10% and the portfolio down 5%
    tg = flat(T, 1, -0.5); p = flat(T, 1); p[2, 0] = 0.10
    r, held, _ = S.simulate(tg, p, -p, p, c1, np.zeros(1), 0, T - 1, detail=True)
    assert close(r[2], -0.05) and close(held[3, 0], -0.5 * 1.10 / 0.95)


def test_split_with_entry():
    # three markets ready, a fourth becomes ready at session 3: targets go from 1/3 to 1/4 of the size
    T = 8; sig = np.ones((T, 4)); vol = np.full((T, 4), 0.10); ready = np.ones((T, 4), bool); ready[:3, 3] = False
    t = S.targets(sig, vol, ready, 'LS')
    assert np.allclose(t[2], [1 / 3, 1 / 3, 1 / 3, 0]) and np.allclose(t[3], [0.25] * 4)
    z = flat(T, 4); can = np.ones((T, 4), bool)
    r, held, traded = S.simulate(t, z, z, z, can, np.zeros(4), 0, T - 1, detail=True)
    assert np.allclose(held[4], [1 / 3, 1 / 3, 1 / 3, 0])       # decided at the close of 2, traded at 3, held during 4
    assert np.allclose(held[5], [0.25] * 4)                     # 1/3 is 33% above 1/4: outside the band, so the old three are cut
    # from 11 to 12 markets the cut (1/11 against 1/12, 9%) is inside the band: only the new market trades
    ready = np.ones((T, 12), bool); ready[:3, 11] = False
    t = S.targets(np.ones((T, 12)), np.full((T, 12), 0.10), ready, 'LS'); z = flat(T, 12)
    r, held, traded = S.simulate(t, z, z, z, np.ones((T, 12), bool), np.zeros(12), 0, T - 1, detail=True)
    assert np.allclose(held[5, :11], 1 / 11) and close(held[5, 11], 1 / 12)


def test_all():
    T = 6; a = np.full(T, 0.03); b = np.full(T, 0.06); c = np.full(T, 0.09)
    r = S.combine_all([a, b, c], [0, 0, 3])                     # the third tab starts at session 3
    assert np.allclose(r[:3], 0.045) and np.allclose(r[3:], 0.06)
    r = S.combine_all([a, b, c], [2, 4, 4])
    assert np.allclose(r[:2], 0) and np.allclose(r[2:4], 0.03) and np.allclose(r[4:], 0.06)
    r = S.combine_all([np.stack([a, 2 * a]), np.stack([b, b])], [0, 0])      # runs in rows (the NULL) are combined run by run
    assert r.shape == (2, T) and np.allclose(r[0], 0.045) and np.allclose(r[1], 0.06)


def test_null_rotation():
    sig = np.arange(20, dtype=float)
    out = S.rotate(sig, 5, 4)
    assert (out[:5] == sig[:5]).all()                           # before the series starts: untouched
    assert out[5 + 4] == sig[5] and out[5] == sig[20 - 4]       # moved 4 sessions later, the end wraps to the start
    assert sorted(out[5:]) == sorted(sig[5:])                   # same values: same share of time long and short
    s = np.array([1.0] * 7 + [-1.0] * 5 + [1.0] * 8)
    o = S.rotate(s, 0, 9); flips = lambda x: int((np.roll(x, 1) != x).sum())
    assert flips(o) == flips(s)                                 # same number of changes of side (counted around the circle)
    rng = np.random.default_rng(9000); sh = [S.null_shift(rng, 1000) for _ in range(2000)]
    assert min(sh) >= 250 and max(sh) <= 750 and min(sh) < 260 and max(sh) > 740
    assert S.null_shift(np.random.default_rng(9003), 5000) == S.null_shift(np.random.default_rng(9003), 5000)


def test_mix_and_scaling():
    rng = np.random.default_rng(3); ri = rng.normal(0.0003, 0.012, 500); rc = rng.normal(0.0001, 0.004, 500)
    ratio = S.mix_ratio(ri, rc); assert close(ratio, ri.std(ddof=1) / rc.std(ddof=1))
    assert close(S.vol_of(ratio * rc), S.vol_of(ri), 1e-10)     # the candidate's half has the index's volatility
    m = S.mix(ri, rc, ratio); assert np.allclose(m, 0.5 * ri + 0.5 * ratio * rc)
    k = S.scale_k(rc); assert close(S.vol_of(k * rc), 0.10, 1e-10)
    assert close(float(S.sharpe(k * rc)), float(S.sharpe(rc)), 1e-10)        # the Sharpe ratio does not depend on k
    # compounding onto the index's sessions: the weekday the index lacks is folded into its next session
    dates = pd.DatetimeIndex(['2020-01-02', '2020-01-03', '2020-01-06', '2020-01-07', '2020-01-08'])
    sess = pd.DatetimeIndex(['2020-01-02', '2020-01-03', '2020-01-07', '2020-01-08'])
    out = S.compound_on([0.01, 0.02, 0.03, 0.04, 0.05], dates, sess)
    assert np.allclose(out.values, [0.01, 0.02, 1.03 * 1.04 - 1, 0.05])


def test_stats():
    r = np.array([0.10, -0.50, 0.20]); st = S.stats(r, 1.0)
    assert close(st['ann_return'], 1.1 * 0.5 * 1.2 - 1) and close(st['max_drawdown'], -0.5)
    st = S.stats(np.array([-0.1, 0.05]), 2.0); assert close(st['max_drawdown'], -0.1) and close(st['ann_return'], (0.9 * 1.05) ** 0.5 - 1)
    d = pd.DatetimeIndex(['2020-01-30', '2020-01-31', '2020-02-03', '2020-02-04'])
    ms, m = S.month_stats([0.10, 0.01, -0.02, -0.01], d)
    assert ms['months'] == 2 and ms['positive_months'] == 0.5 and ms['months_plus10'] == 1 and close(ms['worst_month'], 0.98 * 0.99 - 1)
    ix = S.stationary_idx(50, 7, 20, np.random.default_rng(1)); assert ix.shape == (7, 50) and ix.min() >= 0 and ix.max() < 50


def test_cleaning():
    d = pd.bdate_range('2015-01-05', periods=12)
    # a 6% spike that the next session takes back: replaced by the previous close
    s = pd.Series([1.10, 1.10, 1.166, 1.101, 1.10, 1.10, 1.10, 1.10, 1.10, 1.10, 1.10, 1.10], index=d)
    c, bad, kept, sw = clean_fx(s); assert bad == [str(d[2].date())] and c.iloc[2] == 1.10 and c.iloc[3] == 1.101
    # the Swiss franc move: a 16% fall that stays. It must survive
    s = pd.Series([1.20, 1.20, 1.20, 1.00, 0.99, 1.02, 1.03, 1.03, 1.03, 1.03, 1.03, 1.03], index=d)
    c, bad, kept, sw = clean_fx(s); assert bad == [] and (c == s).all()
    # a 4% move reversed by only half is kept
    s = pd.Series([1.00, 1.00, 1.04, 1.02, 1.02, 1.02, 1.02, 1.02, 1.02, 1.02, 1.02, 1.02], index=d)
    c, bad, kept, sw = clean_fx(s); assert bad == []
    # a 2.9% spike fully reversed is below the 3% threshold and is kept
    s = pd.Series([1.00, 1.00, 1.029, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00], index=d)
    c, bad, kept, sw = clean_fx(s); assert bad == []
    # with a second source that shows a move of the same sign and at least half the size, the spike is kept
    s = pd.Series([1.10, 1.10, 1.166, 1.101, 1.10, 1.10, 1.10, 1.10, 1.10, 1.10, 1.10, 1.10], index=d)
    b = s.copy(); b.iloc[2] = 1.16
    c, bad, kept, sw = clean_fx(s, b); assert bad == [] and kept == 1
    # a second source that differs by more than 1% replaces the close of that date
    b = s.copy(); b.iloc[2] = 1.10
    c, bad, kept, sw = clean_fx(s, b); assert sw == 1 and c.iloc[2] == 1.10 and bad == []


def test_lots():
    # an account of 1,000 with a target weight of 0.5 and a lot worth 300: one lot (0.3), not 1.67 lots
    T = 6; tgt = flat(T, 1, 0.5); z = flat(T, 1); can = np.ones((T, 1), bool); lv = flat(T, 1, 300.0)
    rl = flat(T, 1, 0.01)
    r, eq, share, ntr = S.simulate_lots(tgt, rl, -rl, can, np.zeros(1), lv, 0, T - 1, 1000.0)
    assert r[1] == 0 and close(r[2], 0.3 * 0.01) and share == 1.0 and ntr == 1
    # a lot worth 600 does not fit in a target of 500: nothing is held
    r, eq, share, ntr = S.simulate_lots(tgt, rl, -rl, can, np.zeros(1), flat(T, 1, 600.0), 0, T - 1, 1000.0)
    assert (r == 0).all() and share == 0.0 and ntr == 0
    # trade cost on the notional of the lots traded
    r, eq, share, ntr = S.simulate_lots(tgt, z, z, can, np.array([0.001]), lv, 0, T - 1, 1000.0)
    assert close(r[1], -0.3 * 0.001) and close(eq[1], 1000 * (1 - 0.0003))
    # a short of two lots
    r, eq, share, ntr = S.simulate_lots(-tgt, z, flat(T, 1, 0.01), can, np.zeros(1), flat(T, 1, 200.0), 0, T - 1, 1000.0)
    assert close(r[2], 0.4 * 0.01)


if __name__ == '__main__':
    n = 0
    for k, f in sorted(globals().items()):
        if k.startswith('test_') and callable(f): f(); n += 1; print('ok', k)
    print(f'{n} tests passed')
