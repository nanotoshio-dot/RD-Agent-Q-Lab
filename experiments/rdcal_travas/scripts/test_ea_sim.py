# Hand-made price paths for ea_sim.sim, plain asserts. Run: python test_ea_sim.py
import numpy as np
import pandas as pd
from ea_sim import sim

dates = pd.bdate_range('2024-01-01', periods=30)   # 2024-01-01 is a Monday; session 0 is only the "previous" day


def paths(N, T=30, px=100.0):
    O = np.full((T, N), px); H = O.copy(); L = O.copy(); C = O.copy(); S = np.full((T, N), np.nan)
    return O, H, L, C, S


def bar(M, i, j, o, h, l, c):
    M[0][i, j], M[1][i, j], M[2][i, j], M[3][i, j] = o, h, l, c


def run(M, scen='A', rt=0.0, fin=0.0, rules=None, end=None):
    O, H, L, C, S = M
    return sim(dates, O, H, L, C, S, scen, rt, fin, start=dates[1], end=end or dates[-1], rules=rules)


def close(a, b, tol=1e-12): return abs(a - b) < tol


def test_notional_and_caps():
    # 6 tickers on the list: only 5 are bought (max positions), each 8% of the open equity
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1)
    eq, tr, info, d = run(M, rt=0.0)
    assert d.npos.iloc[0] == 5 and close(d.notional.iloc[0], 0.40), d.iloc[0]
    # later buy: ticker 0 leaves the list at session 3; its slot is refilled at 8% of that open's equity
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1); M[4][2:, 0] = np.nan
    for i in range(2, 30): bar(M, i, 1, 150, 150, 150, 150)   # ticker 1 +50% from session 2
    eq, tr, info, d = run(M, rt=0.0)
    E_open3 = d.equity_open.iloc[2]
    assert close(E_open3, 1 + 0.08 * 0.5) and close(eq.iloc[1], 1 + 0.08 * 0.5)
    t0 = tr[tr.ticker == 0].iloc[0]
    assert t0.why == 'off_list' and t0.exit_date == dates[3]
    t5 = tr[tr.ticker == 5]
    assert t5.iloc[0].entry_date == dates[3] and close(t5.iloc[0].notional, 0.08 * E_open3), t5
    # risk cap: 4 positions lose 15% -> base shrinks, 4 x 1.6% + 1.6% x 0.952 > 10% of base -> no 5th buy
    M = paths(5); M[4][:, :4] = 1.0; M[4][3:, 4] = 2.0   # ticker 4 enters the list for session 4
    for i in range(2, 30):
        for j in range(4): bar(M, i, j, 85, 85, 85, 85)
    eq, tr, info, d = run(M, end=dates[6])
    assert (d.npos == 4).all() and d.buys.iloc[3] == 0, d
    M[0][:, :4] = M[1][:, :4] = M[2][:, :4] = M[3][:, :4] = 100.0   # control: flat prices -> 5th buy happens
    eq, tr, info, d = run(M, end=dates[6])
    assert d.buys.iloc[3] == 1 and d.npos.iloc[3] == 5
    # margin cap (cap lowered to 5% of equity so it binds): 3 x 8% / 5 = 4.8% fits, the 4th does not
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1)
    eq, tr, info, d = run(M, rules=dict(margin_cap=0.05))
    assert d.npos.iloc[0] == 3, d.iloc[0]


def test_stops():
    M = paths(2); M[4][:, 0] = 1.0
    bar(M, 2, 0, 75, 76, 70, 72)                     # gap below the 80 stop: sold at the 75 open
    eq, tr, info, d = run(M, end=dates[2])
    t = tr.iloc[0]
    assert t.why == 'gap_stop' and close(t.exit, 75) and t.exit_date == dates[2]
    assert close(eq.iloc[-1], 1 - 0.08 * 0.25)
    M = paths(2); M[4][:, 0] = 1.0
    bar(M, 2, 0, 95, 96, 79, 90)                     # opens above, touches 79 intraday: sold at 80
    eq, tr, info, d = run(M, end=dates[2])
    t = tr.iloc[0]
    assert t.why == 'stop' and close(t.exit, 80) and close(eq.iloc[-1], 1 - 0.08 * 0.20)
    # same-day stop of a position bought at that open
    M = paths(2); M[4][:, 0] = 1.0
    bar(M, 1, 0, 100, 101, 79, 85)
    eq, tr, info, d = run(M, end=dates[1])
    assert tr.iloc[0].why == 'stop' and tr.iloc[0].sessions == 0 and close(tr.iloc[0].exit, 80)


def test_term_and_off_list_at_open():
    # bought Tuesday 2024-01-02 (session 1); 10 calendar days later is Friday 2024-01-12 (session 9)
    M = paths(1); M[4][:, 0] = 1.0
    for i in range(30): bar(M, i, 0, 100 + i, 200, 100 + i - 0.5, 100 + i + 0.5)
    eq, tr, info, d = run(M, end=dates[9])
    t = tr.iloc[0]
    assert t.why == 'term' and t.exit_date == pd.Timestamp('2024-01-12') and t.cal_days == 10
    assert close(t.exit, 109) and close(t.entry, 101)   # both at the open
    # not rebought on the day it was sold; rebought the next session
    assert d.loc['2024-01-12', 'buys'] == 0 and d.loc['2024-01-12', 'npos'] == 0
    eq, tr, info, d = run(M, end=dates[10])
    assert d.loc['2024-01-15', 'buys'] == 1
    # off the list: ticker 0's score is missing for the list of session 3 -> sold at session 3's open
    M = paths(1); M[4][:, 0] = 1.0; M[4][2, 0] = np.nan
    for i in range(30): bar(M, i, 0, 100 + i, 200, 100 + i - 0.5, 100 + i + 0.5)
    eq, tr, info, d = run(M, end=dates[3])
    t = tr.iloc[0]
    assert t.why == 'off_list' and t.exit_date == dates[3] and close(t.exit, 103)
    # off the list by rank: topk=1 and a better ticker appears
    M = paths(2); M[4][:, 0] = 1.0; M[4][2:, 1] = 2.0
    eq, tr, info, d = run(M, end=dates[3], rules=dict(topk=1))
    assert tr.iloc[0].why == 'off_list' and tr.iloc[0].exit_date == dates[3] and d.loc[dates[3], 'buys'] == 1


def daily_lock_paths():
    M = paths(3); M[4][:2, :2] = 1.0; M[4][1:, 2] = 0.5   # ticker 2 enters the list for session 2; 0,1 leave it
    for j in range(2): bar(M, 2, j, 70, 70, 70, 70)        # -30% gap on 2 x 8%: equity at the open 0.952
    for i in range(3, 30):
        for j in range(2): M[0][i, j] = M[1][i, j] = M[2][i, j] = M[3][i, j] = 70
    return M


def test_daily_lock():
    M = daily_lock_paths()
    for scen in 'BC':
        eq, tr, info, d = run(M, scen, end=dates[4])
        assert close(d.equity_open.iloc[1], 1 - 0.16 * 0.30)
        assert d.daily_lock.iloc[1] and d.buys.iloc[1] == 0 and not d.dd_lock.iloc[1]
        assert set(tr.why) == {'gap_stop'}                   # the gap stops still sell
        assert d.buys.iloc[2] == 1 and not d.daily_lock.iloc[2]   # next session buys again
        assert info['days_blocked_daily_lock'] == 1
    eq, tr, info, d = run(M, 'A', end=dates[4])
    assert d.buys.iloc[1] == 1                               # without locks it buys that day


def dd_lock_paths():
    # 5 positions; at session 2 tickers 0-3 gap to 55 (sold), ticker 4 opens 98 and closes 90:
    # equity at the open 0.8544 (> 85%), at the close 0.848 -> drawdown lock at the close of session 2
    M = paths(8); M[4][:, :5] = np.arange(5, 0, -1); M[4][1:, 5:] = 0.5; M[4][2:, :4] = np.nan
    for j in range(4): bar(M, 2, j, 55, 55, 55, 55)
    bar(M, 2, 4, 98, 99, 90, 90)
    for i in range(3, 30):
        for j in range(4): M[0][i, j] = M[1][i, j] = M[2][i, j] = M[3][i, j] = 55
        M[0][i, 4] = M[1][i, 4] = M[2][i, 4] = M[3][i, 4] = 90
    return M


def test_dd_lock_keeps_exits():
    M = dd_lock_paths()
    eq, tr, info, d = run(M, 'B', end=dates[15])
    assert close(d.equity_open.iloc[1], 1 - 4 * 0.08 * 0.45 - 0.08 * 0.02)
    assert close(eq.iloc[1], 1 - 4 * 0.08 * 0.45 - 0.08 * 0.10)
    assert info['lock_events'][0]['date'] == str(dates[2].date()) and info['lock_events'][0]['at'] == 'close'
    assert d.buys.iloc[2:].sum() == 0 and d.dd_lock.iloc[2:].all()
    t4 = tr[tr.ticker == 4]
    assert len(t4) == 1 and t4.iloc[0].why == 'term' and t4.iloc[0].exit_date == pd.Timestamp('2024-01-12')
    assert info['days_blocked_dd_lock'] == len(d) - 2
    eq, tr, info, d = run(M, 'A', end=dates[15])
    assert d.buys.iloc[1] == 3                      # without locks it buys at session 2


def test_c_restarts_peak():
    M = dd_lock_paths()
    eq, tr, info, d = run(M, 'C', end=dates[15])
    assert len(info['lock_events']) == 1 and info['lock_events'][0]['at'] == 'close'
    s3 = d.iloc[2]
    assert close(s3.peak, s3.equity_open) and not s3.dd_lock and s3.buys == 3   # tickers 5,6,7 bought
    assert info['days_blocked_dd_lock'] == 0          # locked at a close, unlocked at the next open
    eqB, trB, infoB, dB = run(M, 'B', end=dates[15])
    assert close(dB.peak.iloc[2], 1.0) and dB.buys.iloc[2] == 0
    # a lock at an open blocks that session's buys; C buys again on the next session
    M = paths(8); M[4][:, :5] = np.arange(5, 0, -1); M[4][1:, 5:] = 0.5
    for i in range(2, 30):
        for j in range(5): M[0][i, j] = M[1][i, j] = M[2][i, j] = M[3][i, j] = 55   # equity at the open 0.82
    eq, tr, info, d = run(M, 'C', end=dates[5])
    assert info['lock_events'][0]['at'] == 'open' and d.dd_lock.iloc[1] and d.buys.iloc[1] == 0
    assert not d.dd_lock.iloc[2] and d.buys.iloc[2] > 0 and close(d.peak.iloc[2], d.equity_open.iloc[2])
    assert info['days_blocked_dd_lock'] == 1


def test_weekend_financing():
    # bought Friday 2024-01-05 at 100, closes 110; Monday's financing = 5%/365 x 3 days x 0.08 x 1.10
    M = paths(1); M[4][3:, 0] = 1.0                   # list from Thursday's close -> buy Friday (session 4)
    bar(M, 4, 0, 100, 112, 99, 110)
    for i in range(5, 30): M[0][i, 0] = M[1][i, 0] = M[2][i, 0] = M[3][i, 0] = 110
    eq, tr, info, d = run(M, rt=0.0, fin=0.05, end=dates[5])
    assert dates[4].day_name() == 'Friday' and dates[5].day_name() == 'Monday'
    f = 0.05 / 365 * 3 * 0.08 * 1.10
    assert close(d.cash.iloc[3], 1.0) and close(d.cash.iloc[4], 1.0 - f)
    assert close(info['financing_paid'], f)
    # with costs: half the round trip on each side
    eq, tr, info, d = run(M, rt=0.004, fin=0.05, end=dates[5])
    assert close(d.cash.iloc[3], 1.0 - 0.002 * 0.08)


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
