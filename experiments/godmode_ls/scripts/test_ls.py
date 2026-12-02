# Tests of the short side added for plano_ls.json (execution.order, step 2): plain asserts on hand-made paths.
# Run: python test_ls.py
# The last tests compare sim.py and alloc.py of this folder, short side off, with the long-only originals in
# experiments/godmode/scripts on a random synthetic panel (to 1e-9).
import os, importlib.util
import numpy as np, pandas as pd
from sim import sim, prep, metrics, RULES
from alloc import alloc

HERE = os.path.dirname(os.path.abspath(__file__))
dates = pd.bdate_range('2024-01-01', periods=30)   # 2024-01-01 is a Monday; session 0 is only the "previous" day
SHORT = dict(max_positions=0, short_positions=5, hold_days=None)       # only the short side, no holding limit


def original(name):
    spec = importlib.util.spec_from_file_location('orig_' + name, f'{HERE}/../../godmode/scripts/{name}.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def paths(N, T=30, px=100.0):
    O = np.full((T, N), px); H = O.copy(); L = O.copy(); C = O.copy(); S = np.full((T, N), np.nan)
    return O, H, L, C, S


def bar(M, i, j, o, h, l, c):
    M[0][i, j], M[1][i, j], M[2][i, j], M[3][i, j] = o, h, l, c


def run(M, rules=None, end=None, scen='A', rt=0.0, fin=0.0, **kw):
    O, H, L, C, S = M
    return sim(dates, O, H, L, C, S, scen, rt, fin, start=dates[1], end=end or dates[-1], rules=rules, **kw)


def close(a, b, tol=1e-12): return abs(a - b) < tol


def test_defaults_have_no_short_side():
    assert RULES['short_positions'] == 0 and RULES['borrow'] == 0.0
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1)
    eq, tr, info, d = run(M, end=dates[3])
    assert d.npos.iloc[0] == 5 and (d.short_notional == 0).all() and close(d.long_notional.iloc[0], 0.40)
    assert not any(k.startswith('short_') for k in info['skips'])


def test_short_pnl_with_a_dividend():
    # nominal 100; a dividend of 5 on session 3: the nominal price falls to 95, the adjusted series is flat at 95.
    # A short on the nominal price would gain 5%; on the adjusted price it gains nothing: it paid the dividend.
    M = paths(1, px=95.0); M[4][:, 0] = 1.0
    NO = np.full((30, 1), 100.0); NO[3:] = 95.0
    r = dict(SHORT, lot_step=0.1)
    eq, tr, info, d = run(M, r, end=dates[4], NO=NO)
    assert d.npos.iloc[0] == 1 and close(d.short_notional.iloc[0], 0.08) and close(d.long_notional.iloc[0], 0.0)
    assert all(close(e, 1.0) for e in eq)                              # nothing gained on the ex-dividend day
    # then the adjusted price falls 10% (95 -> 85.5) from session 5: the short gains 10% of its notional
    for i in range(5, 30): bar(M, i, 0, 85.5, 85.5, 85.5, 85.5)
    eq, tr, info, d = run(M, r, end=dates[6], NO=NO)
    assert close(eq.iloc[-1], 1 + 0.08 * 0.10) and close(d.short_notional.iloc[-1], 0.08 * 0.9)
    assert close(d.pl_short.sum(), 0.008) and close(d.pl_long.sum(), 0.0)
    # and a rise of 10% loses 10%; the cost is round_trip / 2 on the notional of each side of the trade
    for i in range(5, 30): bar(M, i, 0, 104.5, 104.5, 104.5, 104.5)
    M[4][6:, 0] = np.nan                                               # no score at the close of 6 -> bought back at the open of 7
    eq, tr, info, d = run(M, r, end=dates[8], NO=NO, rt=0.002)
    t = tr.iloc[0]
    assert t.side == -1 and t.why == 'off_list' and close(t.pnl, -0.008) and close(t.cost, 0.001 * 0.08 + 0.001 * 0.088)
    assert close(eq.iloc[-1], 1 - 0.008 - 0.001 * 0.08 - 0.001 * 0.088) and close(t.net, t.pnl - t.cost)
    assert close(d.pl_short.sum(), eq.iloc[-1] - 1)


def test_short_stop_gap_and_intraday():
    M = paths(2); M[4][:, 0] = 1.0; M[4][:, 1] = 2.0                   # ticker 0 is the worst
    r = dict(SHORT, short_positions=1, short_list_size=1)
    bar(M, 2, 0, 125, 126, 120, 122)                                   # gap above the 120 stop: bought back at the 125 open
    eq, tr, info, d = run(M, r, end=dates[2])
    t = tr.iloc[0]
    assert t.side == -1 and t.why == 'gap_stop' and close(t.exit, 125) and t.exit_date == dates[2]
    assert close(eq.iloc[-1], 1 - 0.08 * 0.25) and close(t.stop_at_exit, 120)
    M = paths(2); M[4][:, 0] = 1.0; M[4][:, 1] = 2.0
    bar(M, 2, 0, 105, 121, 104, 110)                                   # opens below, touches 121 intraday: bought back at 120
    eq, tr, info, d = run(M, r, end=dates[2])
    t = tr.iloc[0]
    assert t.why == 'stop' and close(t.exit, 120) and close(eq.iloc[-1], 1 - 0.08 * 0.20)
    bar(M, 2, 0, 105, 119.99, 60, 110)                                 # a high just below the stop: nothing; a low does nothing
    eq, tr, info, d = run(M, r, end=dates[2])
    assert tr.empty and close(eq.iloc[-1], 1 - 0.08 * 0.10)
    # same-day stop of a position sold short at that open
    M = paths(2); M[4][:, 0] = 1.0; M[4][:, 1] = 2.0
    bar(M, 1, 0, 100, 121, 99, 105)
    eq, tr, info, d = run(M, r, end=dates[1])
    assert tr.iloc[0].why == 'stop' and tr.iloc[0].sessions == 0 and close(tr.iloc[0].exit, 120)
    # its own stop distance; None = no stop
    M = paths(2); M[4][:, 0] = 1.0; M[4][:, 1] = 2.0
    bar(M, 2, 0, 105, 111, 104, 105)
    eq, tr, info, d = run(M, dict(r, short_stop=0.10), end=dates[2])
    assert tr.iloc[0].why == 'stop' and close(tr.iloc[0].exit, 110)
    bar(M, 2, 0, 300, 300, 300, 300)
    eq, tr, info, d = run(M, dict(r, short_stop=None, risk_cap=None), end=dates[2])
    assert tr.empty and close(eq.iloc[-1], 1 - 0.08 * 2.0)
    # a session that touches both an exit at the open (off the bottom list, or the holding limit) and the stop: the stop first
    M = paths(2); M[4][:, 0] = 1.0; M[4][:, 1] = 2.0; M[4][1:, 0] = 3.0   # ticker 0 leaves the bottom at the close of 1
    bar(M, 2, 0, 130, 131, 129, 130)
    eq, tr, info, d = run(M, r, end=dates[2])
    assert tr[tr.ticker == 0].iloc[0].why == 'gap_stop'
    bar(M, 2, 0, 110, 125, 109, 110)                                   # open below the stop: off the list at the open, at 110
    eq, tr, info, d = run(M, r, end=dates[2])
    t = tr[tr.ticker == 0].iloc[0]
    assert t.why == 'off_list' and close(t.exit, 110)


def test_short_financing_sign():
    # the short receives rf - markup on its notional, per calendar day, marked at the previous close
    M = paths(1); M[4][:, 0] = 1.0
    r = dict(SHORT, fin_markup=0.03, short_fin_markup=0.03)
    rf = np.full(30, 0.05)                                             # rf above the markup: the short receives 2% a year
    eq, tr, info, d = run(M, r, end=dates[6], rf=rf)
    # sold Tue 2024-01-02; Wed, Thu, Fri 1 day each, Mon 3 days, Tue 1 day = 7 days on 0.08
    assert close(eq.iloc[-1] - 1, 0.02 / 365 * 7 * 0.08) and close(info['financing_short'], -0.02 / 365 * 7 * 0.08)
    assert close(eq.iloc[4] - eq.iloc[3], 0.02 / 365 * 3 * 0.08) and info['financing_long'] == 0
    rf = np.full(30, 0.01)                                             # rf below the markup: the short pays 2% a year
    eq, tr, info, d = run(M, r, end=dates[6], rf=rf)
    assert close(1 - eq.iloc[-1], 0.02 / 365 * 7 * 0.08) and close(info['financing_short'], 0.02 / 365 * 7 * 0.08)
    rf = np.full(30, 0.03)
    eq, tr, info, d = run(M, r, end=dates[6], rf=rf)
    assert close(eq.iloc[-1], 1.0)
    # the rate is the one of the previous session, and the notional is marked at the previous close
    rf = 0.01 * np.arange(30.0)
    for i in range(2, 30): bar(M, i, 0, 90, 90, 90, 90)
    eq, tr, info, d = run(M, r, end=dates[3], rf=rf)
    exp = (rf[1] - 0.03) / 365 * 0.08 + (rf[2] - 0.03) / 365 * 0.08 * 0.9
    assert close(eq.iloc[-1], 1 + 0.08 * 0.10 + exp)
    # short_fin_markup defaults to fin_markup; a long pays rf + markup with the same numbers
    eq2, _, info2, _ = run(M, dict(SHORT, fin_markup=0.03), end=dates[3], rf=rf)
    assert close(eq2.iloc[-1], eq.iloc[-1])
    M = paths(1); M[4][:, 0] = 1.0
    eq, tr, info, d = run(M, dict(hold_days=None, fin_markup=0.03), end=dates[6], rf=np.full(30, 0.05))
    assert close(1 - eq.iloc[-1], 0.08 / 365 * 7 * 0.08) and close(info['financing_long'], 0.08 / 365 * 7 * 0.08)
    # different markups by side; the trade keeps its own financing
    M[4][6:, 0] = np.nan
    eq, tr, info, d = run(M, dict(SHORT, fin_markup=0.03, short_fin_markup=0.055), end=dates[8], rf=np.full(30, 0.05))
    assert close(1 - eq.iloc[-1], 0.005 / 365 * 8 * 0.08) and close(tr.iloc[0].fund, 0.005 / 365 * 8 * 0.08)
    # the flat rate: a short pays short_fin (default 0)
    M = paths(1); M[4][:, 0] = 1.0
    eq, tr, info, d = run(M, SHORT, end=dates[6], fin=0.05)
    assert close(eq.iloc[-1], 1.0)
    eq, tr, info, d = run(M, dict(SHORT, short_fin=0.0365), end=dates[6], fin=0.05)
    assert close(1 - eq.iloc[-1], 0.0001 * 7 * 0.08)


def test_borrow_fee():
    M = paths(2); M[4][:, 0] = 1.0; M[4][:, 1] = 2.0
    r = dict(max_positions=1, list_size=1, short_positions=1, short_list_size=1, hold_days=None, fin_markup=0.03, borrow=0.0365)
    rf = np.full(30, 0.03)                                             # the short's financing is zero: only the borrow is left
    eq, tr, info, d = run(M, r, end=dates[6], rf=rf)
    assert d.npos.iloc[0] == 2 and close(info['borrow_paid'], 0.0001 * 7 * 0.08)
    assert close(info['financing_long'], 0.06 / 365 * 7 * 0.08) and close(info['financing_short'], 0.0)
    assert close(1 - eq.iloc[-1], 0.0001 * 7 * 0.08 + 0.06 / 365 * 7 * 0.08)
    assert close(d.pl_short.sum(), -0.0001 * 7 * 0.08) and close(d.pl_long.sum(), -0.06 / 365 * 7 * 0.08)
    # the borrow follows the notional at the previous close and is recorded on the trade
    for i in range(2, 30): bar(M, i, 0, 110, 110, 110, 110)
    M[4][5:, 0] = np.nan
    eq, tr, info, d = run(M, r, end=dates[6], rf=rf)
    t = tr[tr.side == -1].iloc[0]                                      # sold on session 1, bought back at the open of 6
    # charged at the start of sessions 2..6 (the last one before the buy-back): 1 day at 100, then 1, 1, 3 and 1 days at 110
    exp = 0.0001 * 0.08 * (1 + 1.1 + 1.1 + 3 * 1.1 + 1.1)
    assert close(t.borrow, exp) and close(info['borrow_paid'], exp) and close(t.net, t.pnl - t.cost - t.fund - t.borrow)


def test_bottom_list_exit():
    # 6 tickers with scores 6..1: the bottom 2 are tickers 5 and 4
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1)
    r = dict(SHORT, short_positions=2, short_list_size=2)
    eq, tr, info, d = run(M, r, end=dates[2])
    assert d.npos.iloc[0] == 2 and tr.empty
    M[4][2:, 4] = 3.5                                                  # at the close of 2, ticker 4 is third from the bottom
    eq, tr, info, d = run(M, r, end=dates[4])
    t = tr.iloc[0]
    assert len(tr) == 1 and t.ticker == 4 and t.why == 'off_list' and t.exit_date == dates[3] and t.side == -1
    assert d.npos.iloc[2] == 2                                         # ticker 3, now in the bottom 2, is sold short at the same open
    # a wider buy-back rank keeps it; no score buys it back
    eq, tr, info, d = run(M, dict(r, short_sell_rank=3), end=dates[4])
    assert tr.empty
    M[4][3:, 5] = np.nan
    eq, tr, info, d = run(M, dict(r, short_sell_rank=3), end=dates[5])
    assert len(tr) == 1 and tr.iloc[0].ticker == 5 and tr.iloc[0].exit_date == dates[4]
    eq, tr, info, d = run(M, dict(r, short_exit_off_list=False), end=dates[5])
    assert tr.empty
    # the bottom rank counts only shares with a score: with 3 scored, the bottom 2 are the two lowest of those
    M = paths(6); M[4][:, :3] = [3, 2, 1]
    eq, tr, info, d = run(M, r, end=dates[2])
    assert d.npos.iloc[0] == 2 and tr.empty
    # the holding limit of the short side, in calendar days; the long side keeps its own
    M = paths(2); M[4][:, :] = [2, 1]
    r = dict(max_positions=1, list_size=1, short_positions=1, short_list_size=1, hold_days=None, short_hold_days=10)
    eq, tr, info, d = run(M, r, end=dates[9])
    t = tr.iloc[0]
    assert len(tr) == 1 and t.side == -1 and t.why == 'term' and t.exit_date == pd.Timestamp('2024-01-12') and t.cal_days == 10
    eq, tr, info, d = run(M, dict(r, hold_days=10, short_hold_days='same'), end=dates[9])
    assert len(tr) == 2 and set(tr.why) == {'term'}


def test_no_reshort_on_the_same_session():
    M = paths(2); M[4][:, :] = [2, 1]                                  # ticker 1 stays the worst the whole time
    r = dict(SHORT, short_positions=1, short_list_size=1)
    bar(M, 2, 1, 125, 125, 125, 125); bar(M, 3, 1, 125, 125, 125, 125)
    eq, tr, info, d = run(M, r, end=dates[3])
    assert tr.iloc[0].why == 'gap_stop' and d.npos.iloc[1] == 0 and d.buys.iloc[1] == 0     # not sold short again on session 2
    assert d.npos.iloc[2] == 1 and d.buys.iloc[2] == 1                                      # but on session 3 it is
    # the same after the holding limit
    M = paths(2); M[4][:, :] = [2, 1]
    eq, tr, info, d = run(M, dict(r, short_hold_days=10), end=dates[10])
    assert tr.iloc[0].why == 'term' and d.npos.loc[dates[9]] == 0 and d.npos.loc[dates[10]] == 1
    # and a share sold from the long side is not sold short on that session, nor the other way round
    M = paths(2); M[4][:, :] = [2, 1]; M[4][1:, :] = [1, 2]            # the order turns at the close of session 1
    r = dict(max_positions=1, list_size=1, short_positions=1, short_list_size=1, hold_days=None)
    eq, tr, info, d = run(M, r, end=dates[3])
    assert len(tr) == 2 and (tr.exit_date == dates[2]).all() and d.npos.loc[dates[2]] == 0
    assert d.npos.loc[dates[3]] == 2 and d.buys.loc[dates[3]] == 2


def test_lots_for_shorts():
    M = paths(3); M[4][:, :] = [3, 2, 1]
    NO = np.array([[30.0, 30.0, 900.0]] * 30)
    r = dict(SHORT, short_positions=1, short_list_size=2, lot_step=0.1)
    eq, tr, info, d = run(M, r, end=dates[1], NO=NO)
    # ticker 2 (the worst): 80 / 900 = 0.089 share -> 0: skipped; ticker 1: 80 / 30 = 2.67 -> 2.6 shares = USD 78
    assert info['skips']['short_lot_too_small'] == 1 and info['skips']['lot_too_small'] == 0
    assert d.npos.iloc[0] == 1 and close(d.short_notional.iloc[0], 0.078)
    for i in range(2, 30): bar(M, i, 1, 90, 90, 90, 90)
    M[4][2:, 1] = np.nan
    eq, tr, info, d = run(M, r, end=dates[3], NO=NO)
    t = tr.iloc[0]
    assert close(t.shares, 2.6) and close(t.notional, 0.078) and close(eq.iloc[-1], 1 + 0.078 * 0.10)
    # the account size matters as for longs: with USD 20,000 the 900 share fits (1600 / 900 = 1.77 -> 1.7 shares)
    eq, tr, info, d = run(M, dict(r, account_start=20000.0), end=dates[1], NO=NO)
    assert info['skips']['short_lot_too_small'] == 0 and close(d.short_notional.iloc[0], 1.7 * 900 / 20000)
    # buyable: a share that cannot be sold short is skipped and keeps its rank
    B = np.ones((30, 3), bool); B[:, 2] = False
    eq, tr, info, d = run(M, dict(SHORT, short_positions=1, short_list_size=2), end=dates[1], buyable=B)
    assert info['skips']['short_not_buyable'] == 1 and d.npos.iloc[0] == 1 and close(d.short_notional.iloc[0], 0.08)
    eq, tr, info, d = run(M, dict(SHORT, short_positions=1, short_list_size=1), end=dates[3], buyable=B)
    assert d.npos.max() == 0 and info['skips']['short_not_buyable'] == 3


def test_both_sides_and_caps():
    # 12 tickers, scores 12..1; long the best, short the worst, taken in turn: L0, S11, L1, S10, ...
    M = paths(12); M[4][:, :] = np.arange(12, 0, -1)
    r = dict(max_positions=5, list_size=6, short_positions=5, short_list_size=6, hold_days=None, risk_cap=0.16, cap_mode='skip')
    eq, tr, info, d = run(M, r, end=dates[2])
    assert d.npos.iloc[0] == 10 and d.buys.iloc[0] == 10 and close(d.long_notional.iloc[0], 0.40) and close(d.short_notional.iloc[0], 0.40)
    assert close(d.notional.iloc[0], 0.80) and close(d.invested.iloc[0], 0.80)
    # max_buys counts both sides together
    eq, tr, info, d = run(M, dict(r, max_buys=5), end=dates[1])
    assert d.buys.iloc[0] == 5 and close(d.long_notional.iloc[0], 0.24) and close(d.short_notional.iloc[0], 0.16)
    eq, tr, info, d = run(M, dict(r, max_buys=5), end=dates[2])
    assert d.npos.iloc[1] == 10
    # the risk cap adds both sides: 8% leaves room for five positions of 1.6% risk, three long and two short
    eq, tr, info, d = run(M, dict(r, risk_cap=0.08), end=dates[1])
    assert d.npos.iloc[0] == 5 and close(d.long_notional.iloc[0], 0.24) and close(d.short_notional.iloc[0], 0.16)
    assert info['skips']['risk_cap'] == 3 and info['skips']['short_risk_cap'] == 4
    # the margin cap uses the gross notional: 6% of equity with leverage 5 = 30% gross = three positions
    eq, tr, info, d = run(M, dict(r, margin_cap=0.06), end=dates[1])
    assert d.npos.iloc[0] == 3 and close(d.long_notional.iloc[0], 0.16) and close(d.short_notional.iloc[0], 0.08)
    # one side full: the other goes on filling
    eq, tr, info, d = run(M, dict(r, max_positions=1), end=dates[1])
    assert d.npos.iloc[0] == 6 and close(d.long_notional.iloc[0], 0.08) and close(d.short_notional.iloc[0], 0.40)
    # equal moves on both sides cancel; the parts add up to the equity
    for i in range(2, 30):
        for j in range(12): bar(M, i, j, 110, 110, 110, 110)
    eq, tr, info, d = run(M, r, end=dates[3])
    assert close(eq.iloc[-1], 1.0) and close(d.pl_long.sum(), 0.04) and close(d.pl_short.sum(), -0.04)
    # a share is never held on both sides: 3 tickers, lists of 3 on each side
    M = paths(3); M[4][:, :] = [3, 2, 1]
    eq, tr, info, d = run(M, dict(max_positions=3, list_size=3, short_positions=3, short_list_size=3, hold_days=None, risk_cap=None), end=dates[2])
    assert d.npos.iloc[0] == 3 and close(d.long_notional.iloc[0], 0.16) and close(d.short_notional.iloc[0], 0.08)
    # the locks block both sides (scenario B, a 5% fall of the equity at the open)
    M = paths(4); M[4][:, :] = [4, 3, 2, 1]
    r = dict(max_positions=1, list_size=1, short_positions=1, short_list_size=1, hold_days=None, notional_pct=1.0,
             short_notional_pct=0.08, risk_cap=None, margin_cap=None, stop=None, short_stop=None)
    for i in range(2, 30): bar(M, i, 0, 94, 94, 94, 94)
    M[4][1:, :] = [4, 1, 2, 3]                                         # the worst becomes ticker 1: ticker 3 is bought back on 2
    eq, tr, info, d = run(M, r, end=dates[2], scen='B')
    assert d.daily_lock.iloc[1] and d.buys.iloc[1] == 0 and len(tr) == 1 and d.npos.iloc[1] == 1


def test_parts_add_up_on_a_random_panel():
    T, N, d_, P = random_panel(11)
    r = dict(max_positions=5, short_positions=5, risk_cap=0.16, cap_mode='skip', hold_days=None, short_hold_days=10, lot_step=0.1,
             fin_markup=0.03, short_fin_markup=0.03, borrow=0.005, stale_exit_sessions=5)
    spy = 100 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, T)))
    hedge = dict(on=P['regime'] == 0, O=spy * 0.999, C=spy, round_trip=0.0005, short_markup=0.005)
    for hg in (None, hedge):
        eq, tr, info, d = sim(d_, P['O'], P['H'], P['L'], P['C'], P['S'], 'A', 0.0015, 0.0, start=d_[5], rules=r, NO=P['NO'], rf=P['rf'], hedge=hg)
        chg = eq.diff(); chg.iloc[0] = eq.iloc[0] - 1
        assert float((d.pl_long + d.pl_short + d.pl_hedge - chg).abs().max()) < 1e-12
        assert (tr.side == -1).sum() > 50 and (tr.side == 1).sum() > 50 and d.short_notional.max() > 0.2
        assert float((d.long_notional + d.short_notional - d.notional).abs().max()) < 1e-12
        assert set(tr[tr.side == -1].why) >= {'term', 'off_list'}
        # every short trade: pnl = notional x (1 - exit / entry)
        s = tr[tr.side == -1]
        assert float((s.pnl - s.notional * (1 - s.exit / s.entry)).abs().max()) < 1e-12
        if hg is not None: assert d.hedge_notional.max() > 0 and info['hedge_trades'] > 10 and abs(d.pl_hedge.sum()) > 0
    # with a prepared ranking the result is the same
    a = sim(d_, P['O'], P['H'], P['L'], P['C'], P['S'], 'A', 0.0015, 0.0, start=d_[5], rules=r, NO=P['NO'], rf=P['rf'])
    b = sim(d_, P['O'], P['H'], P['L'], P['C'], P['S'], 'A', 0.0015, 0.0, start=d_[5], rules=r, NO=P['NO'], rf=P['rf'], pre=prep(P['S']))
    assert (a[0] == b[0]).all()


def test_regime_hedge():
    # HEDGE_MOM: the long-only robot plus a short index position while the regime is off
    M = paths(5); M[4][:, :] = 1.0
    T = 30; hO = np.full(T, 400.0); hC = hO.copy()
    on = np.zeros(T, bool); on[3:8] = True                             # off-regime at the closes of 3..7 -> hedged on sessions 4..8
    hg = dict(on=on, O=hO, C=hC, round_trip=0.0, short_markup=0.0)
    r = dict(hold_days=None)
    rf = np.zeros(T)
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=hg)
    assert (d.hedge_notional.iloc[:3] == 0).all() and all(close(x, 0.40) for x in d.hedge_notional.iloc[3:8])
    assert (d.hedge_notional.iloc[8:] == 0).all() and info['hedge_trades'] == 2 and close(eq.iloc[-1], 1.0)
    assert close(d.long_notional.iloc[5], 0.40) and close(d.short_notional.iloc[5], 0.0)   # the hedge is not a robot position
    # the index falls 10% while hedged: the hedge gains 10% of its notional; it is closed at the open after the regime turns on
    hO2 = hO.copy(); hC2 = hC.copy(); hC2[5:] = 360.0; hO2[6:] = 360.0
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=dict(hg, O=hO2, C=hC2))
    assert close(eq.loc[dates[5]], 1.04) and close(d.pl_hedge.loc[dates[5]], 0.04) and close(d.pl_hedge.sum(), 0.04)
    # adjusted at each open to the robot's long notional (0.40): on session 6 the hedge is worth 0.36 and is topped up
    assert close(d.hedge_notional.loc[dates[5]], 0.36) and close(d.hedge_notional.loc[dates[6]], 0.40) and info['hedge_trades'] == 3
    # an index rise loses; the shares' own move is not hedged away unless they move together
    hO3 = hO.copy(); hC3 = hC.copy(); hC3[5:] = 440.0; hO3[6:] = 440.0
    for i in range(5, 30):
        for j in range(5): bar(M, i, j, 100, 110, 100, 110) if i == 5 else bar(M, i, j, 110, 110, 110, 110)
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=dict(hg, O=hO3, C=hC3))
    assert close(eq.loc[dates[5]], 1.0) and close(d.pl_long.loc[dates[5]], 0.04) and close(d.pl_hedge.loc[dates[5]], -0.04)
    assert close(d.hedge_notional.loc[dates[6]], 0.44)                 # the long notional at the open of 6 is 0.44
    # the hedge follows the long notional after the day's exits and buys: a position sold at the open lowers it
    M = paths(5); M[4][:, :] = 1.0; M[4][4:, 0] = np.nan               # ticker 0 leaves the list at the close of 4
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=hg)
    assert close(d.hedge_notional.loc[dates[4]], 0.40) and close(d.hedge_notional.loc[dates[5]], 0.32)
    # no long position: no hedge
    M = paths(5)
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=hg)
    assert (d.hedge_notional == 0).all() and info['hedge_trades'] == 0
    # costs: round_trip / 2 on every change of the hedge; financing: the short receives rf - markup, per calendar day
    M = paths(5); M[4][:, :] = 1.0
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=dict(hg, round_trip=0.001))
    assert close(info['hedge_cost'], 0.0005 * 0.40 * 2) and close(1 - eq.iloc[-1], 0.0005 * 0.80)
    rf5 = np.full(T, 0.05)
    eq0, _, _, _ = run(M, dict(r, fin_markup=0.0), end=dates[12], rf=rf5)
    eq, tr, info, d = run(M, dict(r, fin_markup=0.0), end=dates[12], rf=rf5, hedge=dict(hg, short_markup=0.005, borrow=0.001))
    # hedged from the open of session 4 (Fri) to the open of 9 (Fri): charged on sessions 5..9 = 3 + 1 + 1 + 1 + 1 = 7 days
    assert close(info['hedge_financing'], -(0.05 - 0.005 - 0.001) / 365 * 7 * 0.40)
    assert close(eq.iloc[-1] - eq0.iloc[-1], (0.05 - 0.005 - 0.001) / 365 * 7 * 0.40)
    eq, tr, info, d = run(M, dict(r, fin_markup=0.0), end=dates[12], rf=np.zeros(T), hedge=dict(hg, short_markup=0.02))
    assert close(info['hedge_financing'], 0.02 / 365 * 7 * 0.40)       # rf below the markup: the hedge pays
    # the equity with the hedge sizes the robot's next buys; whole index shares when asked
    hNO = np.full(T, 400.0)
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=dict(hg, NO=hNO, min_units=1.0))
    assert close(d.hedge_notional.loc[dates[5]], 0.40)                 # USD 400 = 1 share of 400
    eq, tr, info, d = run(M, r, end=dates[12], rf=rf, hedge=dict(hg, NO=hNO + 1, min_units=1.0))
    assert (d.hedge_notional == 0).all()                               # USD 400 buys no share of 401


def test_alloc_negative_weights():
    d5 = dates
    O = np.full((30, 1), 100.0); C = O.copy(); W = np.full((30, 1), np.nan); W[0] = [-1.0]
    C[2:] = 90; O[3:] = 90                                             # -10% from the close of session 2
    eq, tr, info, d = alloc(d5, O, C, W, start=d5[1], end=d5[5])
    assert close(tr.delta_notional.iloc[0], -1.0) and close(eq.iloc[0], 1.0) and close(eq.iloc[1], 1.10)
    assert close(info['final_weights'][0], -0.9 / 1.1) and close(d.notional.iloc[1], 0.9) and close(d.net_notional.iloc[1], -0.9)
    C[2:] = 110; O[3:] = 110
    eq, tr, info, d = alloc(d5, O, C, W, start=d5[1], end=d5[5])
    assert close(eq.iloc[-1], 0.90) and close(info['final_weights'][0], -1.1 / 0.9)
    # a flip from +1 to -1 trades twice the equity and pays the cost on it; a zero target closes the short whole
    O = np.full((30, 1), 100.0); C = O.copy(); W = np.full((30, 1), np.nan); W[0] = [1.0]; W[2] = [-1.0]; W[5] = [0.0]
    eq, tr, info, d = alloc(d5, O, C, W, round_trip=0.002, start=d5[1], end=d5[8])
    E1 = 1 - 0.001                                                     # equity after the first cost; the long is worth 1.0
    assert close(tr.delta_notional.iloc[1], -(1.0 + E1)) and close(tr.cost.iloc[1], 0.001 * (1.0 + E1)) and info['sign_flips'] == 1
    assert len(tr) == 3 and close(tr.delta_notional.iloc[2], E1) and close(info['final_weights'][0], 0.0)
    assert close(eq.iloc[-1], 1 - 0.001 * (1.0 + (1.0 + E1) + E1))
    # the band: a short that drifts less than the band is left alone, more is rebalanced
    O = np.full((30, 1), 100.0); C = O.copy(); W = np.full((30, 1), -1.0)
    C[2:] = 97; O[3:] = 97                                             # weight -0.97 / 1.03 = -0.942: 0.058 from the target
    eq, tr, info, d = alloc(d5, O, C, W, rebalance_band=0.06, start=d5[1], end=d5[5])
    assert len(tr) == 1
    eq, tr, info, d = alloc(d5, O, C, W, rebalance_band=0.05, start=d5[1], end=d5[5])
    assert len(tr) == 2 and close(tr.delta_notional.iloc[1], -(1.03 - 0.97)) and close(info['final_weights'][0], -1.0)
    # financing: the short receives rf - markup and pays the borrow; a long pays rf + markup
    O = np.full((30, 1), 100.0); C = O.copy(); W = np.full((30, 1), np.nan); W[0] = [-0.5]
    eq, tr, info, d = alloc(d5, O, C, W, fin_markup=0.005, rf=np.full(30, 0.04), start=d5[1], end=d5[6])
    assert close(eq.iloc[-1] - 1, 0.035 / 365 * 7 * 0.5) and close(info['financing_short'], -0.035 / 365 * 7 * 0.5)
    eq, tr, info, d = alloc(d5, O, C, W, fin_markup=0.005, short_markup=0.02, rf=np.full(30, 0.01), borrow=0.0365, start=d5[1], end=d5[6])
    assert close(1 - eq.iloc[-1], (0.01 + 0.0365) / 365 * 7 * 0.5) and close(info['borrow_paid'], 0.0001 * 7 * 0.5)
    assert close(d.financing.iloc[4], (0.01 + 0.0365) / 365 * 3 * 0.5)
    eq, tr, info, d = alloc(d5, O, C, -W, fin_markup=0.005, rf=np.full(30, 0.04), start=d5[1], end=d5[6])
    assert close(1 - eq.iloc[-1], 0.045 / 365 * 7 * 0.5) and close(info['financing_long'], 0.045 / 365 * 7 * 0.5)
    eq, tr, info, d = alloc(d5, O, C, W, fin=0.05, start=d5[1], end=d5[6])                       # flat rate: short_fin, default 0
    assert close(eq.iloc[-1], 1.0)
    # lots round the size towards zero on both sides
    NO = np.full((30, 1), 70.0); W = np.full((30, 1), np.nan); W[0] = [-1.0]
    eq, tr, info, d = alloc(d5, O, C, W, NO=NO, min_units=1.0, account_start=1000, start=d5[1], end=d5[2])
    assert close(tr.shares_after.iloc[0], -14.0) and close(tr.notional_after.iloc[0], -0.98)
    # long and short together: P&L of each on the adjusted price
    O = np.full((30, 2), 100.0); C = O.copy(); W = np.full((30, 2), np.nan); W[0] = [1.0, -1.0]
    C[2:, 0] = 105; C[2:, 1] = 98
    eq, tr, info, d = alloc(d5, O, C, W, start=d5[1], end=d5[2])
    assert close(eq.iloc[-1], 1 + 0.05 + 0.02) and close(d.notional.iloc[-1], 2.03) and close(d.net_notional.iloc[-1], 0.07)
    # same as the robot for one short position, costs, financing and borrow in
    g = np.random.default_rng(3)
    C = 100 * np.exp(np.cumsum(g.normal(0, 0.01, (30, 1)), 0)); O = C * np.exp(g.normal(0, 0.005, (30, 1)))
    W = np.full((30, 1), np.nan); W[0] = [-0.08]; rf = np.full(30, 0.04)
    a = alloc(d5, O, C, W, round_trip=0.0015, fin_markup=0.03, rf=rf, borrow=0.005, start=d5[1])
    S = np.ones((30, 1))
    b = sim(d5, O, np.maximum(O, C), np.minimum(O, C), C, S, 'A', 0.0015, 0.0, start=d5[1], rf=rf,
            rules=dict(SHORT, short_stop=None, risk_cap=None, fin_markup=0.03, borrow=0.005))
    assert float((a[0] - b[0]).abs().max()) < 1e-12


def random_panel(seed, T=500, N=40):
    g = np.random.default_rng(seed)
    d_ = pd.bdate_range('2015-01-01', periods=T)
    C = 50 * np.exp(np.cumsum(g.normal(0.0002, 0.03, (T, N)), 0)) * g.uniform(0.2, 8, N)
    O = C * np.exp(g.normal(0, 0.012, (T, N))); O[1:] = np.roll(C, 1, 0)[1:] * np.exp(g.normal(0, 0.012, (T - 1, N)))
    H = np.maximum(O, C) * np.exp(np.abs(g.normal(0, 0.01, (T, N)))); L = np.minimum(O, C) * np.exp(-np.abs(g.normal(0, 0.01, (T, N))))
    for j in range(0, N, 7):                                           # gaps without bars, and series that end
        a = int(g.integers(50, T - 60)); b = a + int(g.integers(2, 12))
        for X in (O, H, L, C): X[a:b, j] = np.nan
    for j in (3, 17 % N):
        for X in (O, H, L, C): X[T - 120:, j] = np.nan
    S = g.normal(0, 1, (T, N)); S[g.random((T, N)) < 0.08] = np.nan
    for i in range(1, T):                                              # persistent scores, so holdings last
        keep = g.random(N) < 0.8; S[i] = np.where(keep & ~np.isnan(S[i - 1]) & ~np.isnan(S[i]), S[i - 1], S[i])
    NO = O * g.uniform(0.5, 30, N)
    rf = np.abs(np.cumsum(g.normal(0, 0.002, T))) + 0.001
    regime = (np.cumsum(g.normal(0, 1, T)) > -2)
    buyable = g.random((T, N)) < 0.85
    return T, N, d_, dict(O=O, H=H, L=L, C=C, S=S, NO=NO, rf=rf, regime=regime, buyable=buyable)


def test_short_side_off_equals_the_long_only_sim():
    old = original('sim')
    T, N, d_, P = random_panel(7)
    cases = [
        (dict(), 'A', dict()),
        (dict(), 'B', dict()), (dict(), 'C', dict()),
        (dict(hold_days=None, cap_mode='skip', stale_exit_sessions=5, lot_step=0.1, fin_markup=0.03), 'A', dict(rf=1)),
        (dict(hold_days=None, cap_mode='skip', stale_exit_sessions=5, lot_step=0.1, fin_markup=0.03), 'C', dict(rf=1, buyable=1)),
        (dict(hold_days=None, sell_rank=12, list_size=6, max_positions=4, lot_step=0.1, fin_markup=0.055, cap_mode='skip'), 'A', dict(rf=1, pre=1)),
        (dict(hold_days=10, max_positions=10, notional_pct=0.04, lot_step=0.1, fin_markup=0.03, cap_mode='skip', stale_exit_sessions=5,
              regime_mode='flat'), 'A', dict(rf=1, regime=1)),
        (dict(regime_mode='no_new_buys', signal_lag=2, risk_cap=0.16, max_positions=10), 'C', dict(regime=1, pre=1)),
        (dict(target=0.10, trail_trigger=0.05, trail=0.05), 'A', dict()),
        (dict(be_trigger=0.05, target=0.08, stop=None, risk_cap=None, hold_sessions=7, hold_days=None), 'A', dict()),
    ]
    n_tr = 0
    for rules, scen, opt in cases:
        kw = dict(start=d_[5], rules=rules, NO=P['NO'])
        if opt.get('rf'): kw['rf'] = P['rf']
        if opt.get('regime'): kw['regime'] = P['regime']
        if opt.get('buyable'): kw['buyable'] = P['buyable']
        ka = dict(kw); kb = dict(kw)
        if opt.get('pre'): ka['pre'] = old.prep(P['S']); kb['pre'] = prep(P['S'])
        a = old.sim(d_, P['O'], P['H'], P['L'], P['C'], P['S'], scen, 0.0015, 0.05, **ka)
        b = sim(d_, P['O'], P['H'], P['L'], P['C'], P['S'], scen, 0.0015, 0.05, **kb)
        assert len(a[0]) == len(b[0]) and float((a[0] - b[0]).abs().max()) < 1e-9, (rules, scen)
        assert len(a[1]) == len(b[1]) and len(a[1]) > 30, (rules, len(a[1]))
        for c in ('pnl', 'cost', 'fund', 'net', 'exit', 'notional'): assert float((a[1][c] - b[1][c]).abs().max()) < 1e-9
        assert (a[1].why == b[1].why).all() and (a[1].ticker == b[1].ticker).all() and (b[1].side == 1).all()
        assert a[2]['skips'] == b[2]['skips'] and a[2]['lock_events'] == b[2]['lock_events'] and a[2]['stale_exits'] == b[2]['stale_exits']
        assert abs(a[2]['financing_paid'] - b[2]['financing_paid']) < 1e-9 and abs(b[2]['financing_long'] - b[2]['financing_paid']) < 1e-12
        for c in ('equity_open', 'cash', 'notional', 'npos', 'buys'): assert float((a[3][c] - b[3][c]).abs().max()) < 1e-9
        ma = old.metrics(*a[:2], a[3], a[2]); mb = metrics(*b[:2], b[3], b[2])
        assert abs(ma['sharpe'] - mb['sharpe']) < 1e-9 and abs(ma['cagr'] - mb['cagr']) < 1e-9 and ma['exits_by_reason'] == mb['exits_by_reason']
        assert (b[3].short_notional == 0).all() and (b[3].pl_short == 0).all() and (b[3].pl_hedge == 0).all()
        n_tr += len(a[1])
    assert n_tr > 2000


def test_no_negative_weight_equals_the_long_only_alloc():
    old = original('alloc')
    T, N, d_, P = random_panel(9, N=6)
    g = np.random.default_rng(1)
    W = g.dirichlet(np.ones(6), T) * g.uniform(0.3, 1.5, (T, 1)); W[g.random((T, 6)) < 0.2] = 0.0
    W[g.random(T) < 0.6] = np.nan; W[g.random((T, 6)) < 0.02] = np.nan
    cases = [dict(), dict(round_trip=0.0015, fin=0.05), dict(round_trip=0.0005, fin_markup=0.005, rf=P['rf'], rebalance_band=0.05),
             dict(round_trip=[0.001, 0.002, 0.0, 0.004, 0.001, 0.0005], fin_markup=0.03, rf=P['rf'], NO=P['NO'][:, :6], min_units=1.0,
                  account_start=5000.0, rebalance_band=0.02),
             dict(round_trip=0.0015, fin_markup=0.03, rf=P['rf'], NO=P['NO'][:, :6], min_units=[1, 0.1, 0.1, 1, 5, 0.01], rebalance_band=0.05)]
    for kw in cases:
        a = old.alloc(d_, P['O'][:, :6], P['C'][:, :6], W, start=d_[3], **kw)
        b = alloc(d_, P['O'][:, :6], P['C'][:, :6], W, start=d_[3], **kw)
        assert float((a[0] - b[0]).abs().max()) < 1e-9 and len(a[1]) == len(b[1]) and len(a[1]) > 50
        assert float((a[1].delta_notional - b[1].delta_notional).abs().max()) < 1e-9
        for k in ('financing_paid', 'costs_paid', 'trades', 'held_back_by_band', 'targets_rounded_to_zero'): assert abs(a[2][k] - b[2][k]) < 1e-9
        for c in ('equity_open', 'notional', 'npos', 'turnover', 'cost', 'financing'): assert float((a[3][c] - b[3][c]).abs().max()) < 1e-9
        assert float((b[3].net_notional - b[3].notional).abs().max()) < 1e-12 and b[2]['sign_flips'] == 0 and b[2]['borrow_paid'] == 0


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
