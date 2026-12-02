# Tests of the changes plano.json asks for before any run (implementation_changes_first): plain asserts on hand-made
# paths. Run: python test_plano.py
import numpy as np, pandas as pd
from scipy.stats import norm
from sim import sim, prep, metrics, RULES
from signals import normal_scores
from old_test_ea_sim import dates, paths, bar, close


def run(M, rules=None, end=None, scen='A', rt=0.0, fin=0.0, **kw):
    O, H, L, C, S = M
    return sim(dates, O, H, L, C, S, scen, rt, fin, start=dates[1], end=end or dates[-1], rules=rules, **kw)


def test_defaults():
    assert RULES['cap_mode'] == 'stop' and RULES['stale_exit_sessions'] is None and RULES['signal_lag'] == 1


def test_cap_mode():
    # lots make the tickets differ: ticker 0 (rank 1) 2 shares of 50 = 10%, ticker 1 (rank 2) is too big for the risk
    # cap, ticker 2 (rank 3) fits
    M = paths(3); M[4][:, :] = [3, 2, 1]
    NO = np.array([[50.0, 100.0, 20.0]] * 30)
    r = dict(notional_pct=0.10, lot_step=1.0, risk_cap=0.036, hold_days=None)   # risks: 2%, then 2% (>3.6%), or 5 x 20 = 2%
    NO[:, 2] = 16.0                                                    # 6 shares of 16 = 9.6% -> risk 1.92%: 3.92% > 3.6%
    NO[:, 2] = 10.0                                                    # 10 shares of 10 = 10% -> the same as ticker 1
    NO[:, 2] = 70.0                                                    # 1 share of 70 = 7% -> risk 1.4%: 3.4% fits
    eq, tr, info, d = run(M, r, end=dates[1], NO=NO)
    assert d.npos.iloc[0] == 1 and info['skips']['risk_cap'] == 1      # 'stop': the cap ends the day's buying
    eq, tr, info, d = run(M, dict(r, cap_mode='skip'), end=dates[1], NO=NO)
    assert d.npos.iloc[0] == 2 and info['skips']['risk_cap'] == 1 and close(d.notional.iloc[0], 0.17)
    # the same with the margin cap: 0.10 / 5 = 2% each; cap 3.5% lets in the 7% ticket (1.4%) but not a second 10%
    r = dict(notional_pct=0.10, lot_step=1.0, risk_cap=None, margin_cap=0.035, hold_days=None)
    eq, tr, info, d = run(M, r, end=dates[1], NO=NO)
    assert d.npos.iloc[0] == 1 and info['skips']['margin_cap'] == 1
    eq, tr, info, d = run(M, dict(r, cap_mode='skip'), end=dates[1], NO=NO)
    assert d.npos.iloc[0] == 2 and info['skips']['margin_cap'] == 1 and close(d.notional.iloc[0], 0.17)
    # 'skip' counts every share skipped, and a skip does not use up a buy
    M = paths(4); M[4][:, :] = [4, 3, 2, 1]
    eq, tr, info, d = run(M, dict(notional_pct=0.10, risk_cap=0.02, cap_mode='skip', max_buys=1, hold_days=None), end=dates[1])
    assert d.npos.iloc[0] == 1 and d.buys.iloc[0] == 1 and info['skips']['risk_cap'] == 0   # max_buys ends the loop first
    eq, tr, info, d = run(M, dict(notional_pct=0.10, risk_cap=0.02, cap_mode='skip', hold_days=None), end=dates[1])
    assert d.npos.iloc[0] == 1 and info['skips']['risk_cap'] == 3


def test_stale_exit():
    M = paths(2); M[4][:, 0] = 1.0
    bar(M, 2, 0, 110, 110, 110, 110)                                   # last bar of ticker 0: close 110 on session 2
    for i in range(3, 30): bar(M, i, 0, np.nan, np.nan, np.nan, np.nan)
    r = dict(hold_days=None)
    eq, tr, info, d = run(M, r, end=dates[12])
    assert tr.empty and d.npos.iloc[-1] == 1 and info['stale_exits'] == 0          # default: it stays for ever
    eq, tr, info, d = run(M, dict(r, stale_exit_sessions=5), end=dates[12], rt=0.002)
    t = tr.iloc[0]
    assert len(tr) == 1 and t.why == 'stale' and t.exit_date == dates[7] and close(t.exit, 110)   # sessions 3..7 = 5
    assert info['stale_exits'] == 1 and metrics(eq, tr, d, info)['exits_by_reason']['stale'] == 1
    assert metrics(eq, tr, d, info)['stale_exits'] == 1
    assert close(eq.iloc[-1], 1 + 0.08 * 0.10 - 0.001 * 0.08 - 0.001 * 0.088)     # the exit pays its half cost
    assert d.npos.iloc[5] == 1 and d.npos.iloc[6] == 0
    # a bar before the n-th session restarts the count; the 10-day limit cannot sell without a bar either
    bar(M, 5, 0, 110, 110, 110, 110)
    eq, tr, info, d = run(M, dict(r, stale_exit_sessions=5), end=dates[12])
    assert tr.iloc[0].exit_date == dates[10]
    eq, tr, info, d = run(M, dict(hold_days=3, stale_exit_sessions=5, exit_off_list=False), end=dates[12])
    assert tr.iloc[0].why == 'term' and tr.iloc[0].exit_date == dates[5]           # the term exit at the first bar
    # the slot is free for a buy on the same session
    M = paths(2); M[4][:, 0] = 2.0; M[4][5:, 0] = np.nan; M[4][5:, 1] = 1.0
    for i in range(2, 30): bar(M, i, 0, np.nan, np.nan, np.nan, np.nan)
    eq, tr, info, d = run(M, dict(hold_days=None, max_positions=1, list_size=1, stale_exit_sessions=5), end=dates[8])
    assert tr.iloc[0].why == 'stale' and tr.iloc[0].exit_date == dates[6] and d.npos.iloc[5] == 1 and d.buys.iloc[5] == 1


def test_buyable():
    M = paths(3); M[4][:, :] = [3, 2, 1]
    B = np.ones((30, 3), bool); B[:, 0] = False; B[4:, 1] = False
    r = dict(list_size=2, max_positions=1, max_buys=1, hold_days=None)
    eq, tr, info, d = run(M, r, end=dates[2])
    assert 'not_buyable' not in info['skips']
    eq, tr, info, d = run(M, r, end=dates[2], buyable=B)
    assert d.npos.iloc[0] == 1 and d.buys.iloc[0] == 1                 # ticker 0 skipped, ticker 1 bought: no buy used up
    assert info['skips']['not_buyable'] == 1                            # session 2: the position is full, nothing is tried
    # it keeps its rank: with list 1 the only list name is not buyable, and nothing else is bought
    eq, tr, info, d = run(M, dict(r, list_size=1), end=dates[3], buyable=B)
    assert d.npos.max() == 0 and info['skips']['not_buyable'] == 3
    # a share that stops being buyable is not sold for that
    eq, tr, info, d = run(M, r, end=dates[8], buyable=B)
    assert tr.empty and d.npos.iloc[-1] == 1


def test_signal_lag():
    M = paths(2)
    M[4][2, 0] = 1.0                                                   # ticker 0 has a score only at the close of session 2
    r = dict(hold_days=None, exit_off_list=False)
    eq, tr, info, d = run(M, r, end=dates[6])
    assert d.buys.tolist() == [0, 0, 1, 0, 0, 0]                        # lag 1: bought on session 3
    eq, tr, info, d = run(M, dict(r, signal_lag=2), end=dates[6])
    assert d.index[0] == dates[2] and d.buys.tolist() == [0, 0, 1, 0, 0]   # lag 2: the run starts at session 2; bought on session 4
    # the off-list exit uses the same lagged list; the regime keeps its one-session lag
    eq, tr, info, d = run(M, dict(hold_days=None, signal_lag=2), end=dates[6])
    assert tr.iloc[0].exit_date == dates[5]
    reg = np.ones(30, bool); reg[3] = False                             # off at the close of session 3 -> no buy on 4
    eq, tr, info, d = run(M, dict(r, signal_lag=2), end=dates[6], regime=reg)
    assert d.buys.sum() == 0
    # with a prepared ranking the result is the same; a run cannot start before session 2
    O, H, L, C, S = M
    a = sim(dates, O, H, L, C, S, 'A', 0, 0, rules=dict(r, signal_lag=2))
    b = sim(dates, O, H, L, C, S, 'A', 0, 0, rules=dict(r, signal_lag=2), pre=prep(S))
    assert a[3].index[0] == dates[2] and (a[0] == b[0]).all() and a[3].buys.tolist() == b[3].buys.tolist()


def test_normal_scores():
    idx = pd.date_range('2024-01-01', periods=3); cols = list('abcde')
    x = pd.DataFrame([[5.0, 1.0, 3.0, np.nan, 2.0], [1.0, 2.0, 3.0, 4.0, 5.0], [np.nan] * 5], index=idx, columns=cols)
    q = normal_scores(x)
    assert np.allclose(q.iloc[0].dropna().values, norm.ppf(np.array([4, 1, 3, 2]) / 5.0))   # n = 4 with a score
    assert np.isnan(q.iloc[0, 3]) and q.iloc[2].isna().all()
    assert np.allclose(q.iloc[1].values, norm.ppf(np.arange(1, 6) / 6.0))
    m = pd.DataFrame(True, index=idx, columns=cols); m.iloc[1, 4] = False; m.iloc[1, 0] = False
    q = normal_scores(x, m)                                             # ranks only inside the universe: n = 3
    assert np.allclose(q.iloc[1, 1:4].values, norm.ppf(np.array([1, 2, 3]) / 4.0)) and np.isnan(q.iloc[1, 0]) and np.isnan(q.iloc[1, 4])
    assert abs(q.iloc[1].sum()) < 1e-12                                 # symmetric
    # only ranks matter: the same order gives the same ranking for the robot
    assert (prep(q.values)[1] == prep(x.where(m).values)[1]).all()


def test_null_block():
    # CORRECAO.md, addition 2: the random ranking redraws every null_block sessions, counted from the first day of the
    # period; 10 stays the default and gives the plan's null
    import p_lib as PL
    T, N = 60, 8; d = pd.bdate_range('2020-01-01', periods=T)
    old = dict(PL.ENV); PL.ENV.clear(); PL.ENV.update(C=np.ones((T, N)), dates=d, masks={'PIT': np.ones((T, N), bool)})
    try:
        s0, e0 = str(d[5].date()), str(d[-1].date())
        S10 = PL.build_scores('NULL', 'PIT', 0, s0, e0, null_k=3); S10b = PL.build_scores('NULL', 'PIT', 0, s0, e0, null_k=3, null_block=10)
        assert np.array_equal(S10, S10b, equal_nan=True)
        for nb in (10, 7, 23):
            S = PL.build_scores('NULL', 'PIT', 0, s0, e0, null_k=3, null_block=nb)
            # row r is used on session r + 1: sessions 5 .. 5 + nb - 1 share one draw, the next block has another
            chg = [r + 1 for r in range(4, T - 1) if not np.array_equal(S[r], S[r - 1]) and not np.isnan(S[r - 1]).all()]
            assert chg == list(range(5 + nb, T, nb)), (nb, chg)
        assert not np.array_equal(PL.build_scores('NULL', 'PIT', 0, s0, e0, null_k=4), S10, equal_nan=True)
    finally:
        PL.ENV.clear(); PL.ENV.update(old)


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
