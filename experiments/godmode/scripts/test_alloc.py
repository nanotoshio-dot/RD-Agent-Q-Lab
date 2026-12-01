# Hand-made price paths for alloc.py, plain asserts. Run: python test_alloc.py
import numpy as np, pandas as pd
from alloc import alloc
from sim import sim

dates = pd.bdate_range('2024-01-01', periods=30)   # 2024-01-01 is a Monday


def flat(N, T=30, px=100.0):
    O = np.full((T, N), px); return O, O.copy(), np.full((T, N), np.nan)


def close(a, b, tol=1e-12): return abs(a - b) < tol


def test_weights_are_reached():
    O, C, W = flat(2); W[0] = [0.6, 0.4]            # decided at the close of session 0, traded at the open of 1
    O[2:, 0] = 110; C[2:, 0] = 110                  # asset 0 +10% from the open of session 2
    eq, tr, info, d = alloc(dates, O, C, W, start=dates[1], end=dates[5])
    assert len(tr) == 2 and (tr.date == dates[1]).all() and tr.delta_notional.tolist() == [0.6, 0.4]
    assert close(d.notional.iloc[0], 1.0) and close(eq.iloc[0], 1.0) and close(eq.iloc[1], 1.06)
    assert close(info['final_weights'][0], 0.66 / 1.06)            # no new decision: the weights drift
    # nothing is traded on the decision day itself
    W2 = np.full((30, 2), np.nan); W2[3] = [0.5, 0.5]
    eq, tr, info, d = alloc(dates, O, C, W2, start=dates[1], end=dates[5])
    assert d.npos.tolist() == [0, 0, 0, 2, 2] and (tr.date == dates[4]).all()
    # a new decision moves the weights to the new targets; a zero target sells the asset whole
    W[3] = [0.0, 1.0]
    eq, tr, info, d = alloc(dates, O, C, W, start=dates[1], end=dates[5])
    assert close(info['final_weights'][0], 0.0) and close(info['final_weights'][1], 1.0) and close(eq.iloc[-1], 1.06)
    # leverage: weights above 1 are taken as they are
    W = np.full((30, 2), np.nan); W[0] = [1.5, 0.5]
    eq, tr, info, d = alloc(dates, O, C, W, start=dates[1], end=dates[5])
    assert close(eq.iloc[1], 1.15) and close(d.invested.iloc[0], 2.0)


def test_costs():
    O, C, W = flat(2); W[0] = [0.6, 0.4]; W[2] = [0.0, 0.4]
    eq, tr, info, d = alloc(dates, O, C, W, round_trip=[0.002, 0.0], start=dates[1], end=dates[5])
    assert close(d.cost.iloc[0], 0.001 * 0.6) and close(eq.iloc[0], 1 - 0.0006)
    # asset 1: its weight moved from 0.4 to 0.4 / 0.9994, further than the zero band, so it is trimmed at no cost
    assert close(info['costs_paid'], 0.001 * 0.6 * 2) and close(eq.iloc[-1], 1 - 0.0012)
    eq, tr, info, d = alloc(dates, O, C, W, round_trip=0.004, start=dates[1], end=dates[1])
    assert close(eq.iloc[0], 1 - 0.002)


def test_financing_over_a_weekend():
    O, C, W = flat(1); W[0] = [0.5]
    eq, tr, info, d = alloc(dates, O, C, W, fin=0.0365, start=dates[1], end=dates[6])
    # bought Tue 2024-01-02; charged Wed, Thu, Fri (1 day), Mon (3 days), Tue (1 day) = 7 days on 0.5
    assert (dates[5] - dates[4]).days == 3 and close(d.financing.iloc[4], 0.0001 * 3 * 0.5)
    assert close(1 - eq.iloc[-1], 0.0001 * 7 * 0.5) and close(info['financing_paid'], 0.0001 * 7 * 0.5)
    rf = 0.01 * np.arange(30)
    eq, tr, info, d = alloc(dates, O, C, W, fin=0.9, fin_markup=0.02, rf=rf, start=dates[1], end=dates[6])
    exp = sum((rf[i - 1] + 0.02) / 365 * cd * 0.5 for i, cd in ((2, 1), (3, 1), (4, 1), (5, 3), (6, 1)))
    assert close(1 - eq.iloc[-1], exp)
    # marked at the previous close
    O, C, W = flat(1); W[0] = [0.5]; O[2:] = 120; C[2:] = 120
    eq, tr, info, d = alloc(dates, O, C, W, fin=0.0365, start=dates[1], end=dates[3])
    assert close(d.financing.iloc[1], 0.0001 * 0.5) and close(d.financing.iloc[2], 0.0001 * 0.6)


def test_band():
    O, C, W = flat(2); W[0] = [0.6, 0.4]; W[3] = [0.6, 0.4]
    O[2:, 0] = 110; C[2:, 0] = 110                  # weights drift to 0.6226 / 0.3774
    eq, tr, info, d = alloc(dates, O, C, W, rebalance_band=0.05, start=dates[1], end=dates[5])
    assert len(tr) == 2 and info['held_back_by_band'] == 2
    eq, tr, info, d = alloc(dates, O, C, W, rebalance_band=0.0227, start=dates[1], end=dates[5])
    assert len(tr) == 2                             # both are 0.02264 from the target: just inside
    eq, tr, info, d = alloc(dates, O, C, W, rebalance_band=0.01, start=dates[1], end=dates[5])
    assert len(tr) == 4 and close(info['final_weights'][0], 0.6) and close(info['final_weights'][1], 0.4)
    assert close(tr.delta_notional.iloc[2], 0.6 * 1.06 - 0.66)
    # a zero target is sold even inside the band
    W[3] = [0.6, 0.0]
    eq, tr, info, d = alloc(dates, O, C, W, rebalance_band=0.05, start=dates[1], end=dates[5])
    assert close(info['final_weights'][1], 0.0) and len(tr) == 3


def test_lots_round_down():
    O, C, W = flat(2); W[0] = [0.5, 0.5]
    NO = np.full((30, 2), 70.0); NO[:, 1] = 30.0
    eq, tr, info, d = alloc(dates, O, C, W, NO=NO, min_units=[1, 0.1], account_start=1000, start=dates[1], end=dates[2])
    # 500 / 70 = 7.14 -> 7 shares = 490 USD; 500 / 30 = 16.67 -> 16.6 shares = 498 USD
    assert tr.shares_after.round(9).tolist() == [7.0, 16.6] and close(tr.notional_after.iloc[0], 0.490)
    assert close(tr.notional_after.iloc[1], 0.498) and close(d.notional.iloc[0], 0.988)
    eq, tr, info, d = alloc(dates, O, C, W, NO=NO, min_units=10, account_start=1000, start=dates[1], end=dates[2])
    assert tr.shares_after.tolist() == [10.0] and info['targets_rounded_to_zero'] == 1   # 7.14 -> 0; 16.67 -> 10
    # P&L on the adjusted price, size from the nominal one
    O[2:, 0] = 110; C[2:, 0] = 110
    eq, tr, info, d = alloc(dates, O, C, W, NO=NO, min_units=[1, 0.1], account_start=1000, start=dates[1], end=dates[2])
    assert close(eq.iloc[-1], 1 + 0.49 * 0.10)


def test_same_as_sim_for_one_position():
    # one asset held from session 1 with 8% of equity: alloc and the ranking robot must agree, costs and financing in
    g = np.random.default_rng(3)
    C = 100 * np.exp(np.cumsum(g.normal(0, 0.01, (30, 1)), 0)); O = C * np.exp(g.normal(0, 0.005, (30, 1)))
    W = np.full((30, 1), np.nan); W[0] = [0.08]
    a = alloc(dates, O, C, W, round_trip=0.0015, fin=0.05, start=dates[1])
    S = np.ones((30, 1))
    b = sim(dates, O, np.maximum(O, C), np.minimum(O, C), C, S, 'A', 0.0015, 0.05, start=dates[1],
            rules=dict(hold_days=None, stop=None, risk_cap=None))
    assert float((a[0] - b[0]).abs().max()) < 1e-12


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
