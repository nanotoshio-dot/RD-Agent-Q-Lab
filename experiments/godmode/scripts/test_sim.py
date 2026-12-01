# Hand-made price paths for the new features of sim.py, plain asserts, plus the equality with rdcal_alvo8's ea_sim
# on a random synthetic panel. Run: python test_sim.py   (the copied old tests are old_test_*.py)
import numpy as np, pandas as pd
import ea_sim
from sim import sim, prep, metrics, VARIANTS, COSTS
from old_test_ea_sim import dates, paths, bar, close


def run(M, rules=None, end=None, scen='A', rt=0.0, fin=0.0, **kw):
    O, H, L, C, S = M
    return sim(dates, O, H, L, C, S, scen, rt, fin, start=dates[1], end=end or dates[-1], rules=rules, **kw)


def test_list_and_hysteresis():
    base = dict(list_size=1, max_positions=1, hold_days=None)
    M = paths(3); S = M[4]
    S[0] = [3, 2, 1]                  # ticker 0 is the top 1: bought at session 1
    S[1:3] = [[2, 3, 1]] * 2          # ticker 0 falls to rank 2
    S[3:] = [1, 3, 2]                 # and to rank 3 from the close of session 3
    eq, tr, info, d = run(M, dict(base, sell_rank=2), end=dates[6])
    t = tr[tr.ticker == 0].iloc[0]
    assert t.why == 'off_list' and t.exit_date == dates[4], t       # rank 2 is kept, rank 3 is sold
    assert tr[tr.ticker == 1].empty and d.npos.iloc[1] == 1         # rank 2 held: no slot for the new top 1
    eq, tr, info, d = run(M, base, end=dates[6])                    # default S = L = 1: sold as soon as rank 2
    t = tr[tr.ticker == 0].iloc[0]
    assert t.exit_date == dates[2] and t.why == 'off_list', t
    # buys come only from the top L, even when the sell rank is wider
    M = paths(3); M[4][:] = [3, 2, 1]
    eq, tr, info, d = run(M, dict(list_size=1, sell_rank=3, max_positions=3, hold_days=None), end=dates[4])
    assert (d.npos == 1).all()
    # ranks count only the shares with a score: ticker 1 loses its score, ticker 0 is then rank 2 of 2
    M = paths(4); S = M[4]
    S[0] = [1, 2, 3, 4]               # ticker 3 bought (list 1); ticker 0 is rank 4
    S[1:] = [5, np.nan, np.nan, 4]    # ticker 3 is rank 2 among the two scored shares
    eq, tr, info, d = run(M, dict(base, sell_rank=2), end=dates[5])
    assert tr.empty and d.npos.iloc[-1] == 1
    S[3:, 3] = np.nan                 # no score at all: sold
    eq, tr, info, d = run(M, dict(base, sell_rank=2), end=dates[5])
    assert tr.iloc[0].why == 'off_list' and tr.iloc[0].exit_date == dates[4]
    # exit_off_list=False: never sold for its rank
    eq, tr, info, d = run(M, dict(base, sell_rank=2, exit_off_list=False), end=dates[8])
    assert tr.empty and d.npos.iloc[-1] == 1


def test_sizing_and_caps():
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1)
    r = dict(risk_cap=None, margin_cap=None, hold_days=None)
    eq, tr, info, d = run(M, dict(r, notional_pct=0.20, max_buys=2), end=dates[3])
    assert d.buys.tolist() == [2, 2, 1] and close(d.notional.iloc[0], 0.40) and close(d.notional.iloc[2], 1.0)
    assert close(d.invested.iloc[2], 1.0)
    eq, tr, info, d = run(M, dict(r, notional_pct=0.50, max_positions=6), end=dates[1])
    assert d.npos.iloc[0] == 6 and close(d.notional.iloc[0], 3.0)        # both caps off
    eq, tr, info, d = run(M, dict(r, notional_pct=0.50, max_positions=6, margin_cap=0.30), end=dates[1])
    assert d.npos.iloc[0] == 3 and info['skips']['margin_cap'] == 1      # 3 x 0.5 / 5 = 0.30
    # risk cap as a fraction of equity: notional 10%, stop 20% -> 2% each; cap 5% allows 2
    eq, tr, info, d = run(M, dict(notional_pct=0.10, risk_cap=0.05, hold_days=None), end=dates[1])
    assert d.npos.iloc[0] == 2 and info['skips']['risk_cap'] == 1
    eq, tr, info, d = run(M, dict(notional_pct=0.10, risk_cap=0.061, hold_days=None), end=dates[1])
    assert d.npos.iloc[0] == 3


def test_no_stop():
    M = paths(2); M[4][:, 0] = 1.0
    for i in range(2, 30): bar(M, i, 0, 40, 40, 30, 40)                  # -60%, low -70%
    eq, tr, info, d = run(M, dict(stop=None, hold_days=None, risk_cap=None), end=dates[5])
    assert tr.empty and close(eq.iloc[-1], 1 - 0.08 * 0.6)
    eq, tr, info, d = run(M, dict(hold_days=None), end=dates[5])         # control: the 20% stop sells at the gap
    assert tr.iloc[0].why == 'gap_stop'
    # without a stop the open risk of a position is its notional: the default 8% cap allows one position
    M = paths(4); M[4][:, :] = np.arange(4, 0, -1)
    eq, tr, info, d = run(M, dict(stop=None), end=dates[1])
    assert d.npos.iloc[0] == 1 and info['skips']['risk_cap'] == 1
    eq, tr, info, d = run(M, dict(stop=None, risk_cap=None), end=dates[1])
    assert d.npos.iloc[0] == 4


def test_exit_options():
    M = paths(2); M[4][0, 0] = 1.0                                       # on the list only for session 1
    eq, tr, info, d = run(M, dict(hold_days=None, exit_off_list=False))
    assert tr.empty and (d.npos == 1).all()
    eq, tr, info, d = run(M, dict(hold_days=None, exit_off_list=False, hold_sessions=3))
    assert tr.iloc[0].why == 'term' and tr.iloc[0].exit_date == dates[4] and tr.iloc[0].sessions == 3
    eq, tr, info, d = run(M, dict(hold_days=10, exit_off_list=False))
    assert tr.iloc[0].why == 'term' and tr.iloc[0].cal_days >= 10 and tr.iloc[0].exit_date == dates[9]
    eq, tr, info, d = run(M, dict(hold_days=None))
    assert tr.iloc[0].why == 'off_list' and tr.iloc[0].exit_date == dates[2]
    # target, break-even and rising stop still work together with the new options
    M = paths(2); M[4][:, 0] = 1.0; bar(M, 3, 0, 100, 109, 100, 105)
    eq, tr, info, d = run(M, dict(hold_days=None, exit_off_list=False, target=0.08), end=dates[5])
    assert tr.iloc[0].why == 'target' and close(tr.iloc[0].exit, 108)


def test_regime():
    M = paths(2); M[4][:, 0] = 1.0
    reg = np.ones(30, bool); reg[:3] = False                             # off at the closes of sessions 0, 1, 2
    eq, tr, info, d = run(M, dict(hold_days=None), end=dates[6], regime=reg)
    assert d.buys.tolist() == [0, 0, 0, 1, 0, 0] and info['skips']['regime'] == 3
    assert d.regime_on.tolist() == [False, False, False, True, True, True]
    # no_new_buys: a position opened before keeps its exits (here the 10-day limit); no re-entry while off
    reg = np.ones(30, bool); reg[3:] = False
    eq, tr, info, d = run(M, None, regime=reg)
    assert len(tr) == 1 and tr.iloc[0].why == 'term' and tr.iloc[0].exit_date == dates[9] and d.npos.iloc[-1] == 0
    assert d.npos.iloc[5] == 1
    # flat: everything is sold at the open of the first session the regime is off
    for i in range(4, 30): bar(M, i, 0, 110, 110, 110, 110)
    eq, tr, info, d = run(M, dict(regime_mode='flat'), regime=reg)
    t = tr.iloc[0]
    assert len(tr) == 1 and t.why == 'regime' and t.exit_date == dates[4] and close(t.exit, 110)
    assert close(eq.iloc[-1], 1.008) and d.npos.iloc[3] == 0
    # and it buys again when the regime is back on
    reg[10:] = True
    eq, tr, info, d = run(M, dict(regime_mode='flat', hold_days=None), regime=reg)
    assert d.buys.iloc[10] == 1 and d.npos.iloc[-1] == 1
    assert metrics(eq, tr, d, info)['exits_by_reason']['regime'] == 1


def test_lots():
    # 1000 USD, 8% = 80 USD. Nominal open 30 -> floor(2.666 / 0.1) x 0.1 = 2.6 shares = 78 USD = 7.8% of equity
    M = paths(3); M[4][:, :] = [3, 2, 1]
    NO = np.full((30, 3), 30.0); NO[:, 0] = 900.0                        # ticker 0: 80 / 900 < 0.1 share -> skipped
    for i in range(2, 30): bar(M, i, 1, 110, 110, 110, 110)              # adjusted prices +10% for ticker 1
    r = dict(lot_step=0.1, hold_days=None, max_buys=1, max_positions=1)
    eq, tr, info, d = run(M, r, end=dates[3], NO=NO)
    assert d.npos.iloc[0] == 1 and close(d.notional.iloc[0], 0.078) and info['skips']['lot_too_small'] >= 1
    assert d.buys.iloc[0] == 1                                           # the skip did not use up the only buy
    assert close(eq.iloc[1], 1 + 0.078 * 0.10)                           # P&L on adjusted prices
    eq, tr, info, d = run(M, dict(r, lot_step=1.0), end=dates[3], NO=NO)
    assert close(d.notional.iloc[0], 0.060)                              # 2 whole shares
    eq, tr, info, d = run(M, dict(r, lot_step=1.0, account_start=300.0), end=dates[3], NO=NO)
    assert d.npos.iloc[0] == 0 and info['skips']['lot_too_small'] == 3 * 3   # 3 sessions x 3 shares; 24 USD < 1 share of 30: nothing bought
    eq, tr, info, d = run(M, dict(r, lot_step=1.0, account_start=100000.0), end=dates[1], NO=NO)
    assert close(d.notional.iloc[0], 8 * 900 / 100000.0)                 # ticker 0 fits now: 8 shares of 900
    # sizes follow the equity: after +10% on a 50% position the next target is 8% of the new equity
    M = paths(2); M[4][:, :] = [2, 1]
    NO = np.full((30, 2), 7.0)
    eq, tr, info, d = run(M, dict(lot_step=0.1, hold_days=None), end=dates[1], NO=NO)
    assert close(d.notional.iloc[0], 2 * 11.4 * 7 / 1000)                # floor(80 / 7 / 0.1) x 0.1 = 11.4


def test_financing_markup():
    M = paths(2); M[4][:, 0] = 1.0
    rf = 0.01 * np.arange(30)                                            # rf of session i-1 is used on session i
    eq, tr, info, d = run(M, dict(hold_days=None, fin_markup=0.03), end=dates[6], rf=rf, fin=0.99)
    # bought Tue 2024-01-02 (session 1); charged Wed, Thu, Fri (1 day each), Mon (3 days), Tue (1 day)
    exp = sum((rf[i - 1] + 0.03) / 365 * cd * 0.08 for i, cd in ((2, 1), (3, 1), (4, 1), (5, 3), (6, 1)))
    assert close(1 - eq.iloc[-1], exp) and close(info['financing_paid'], exp)
    assert (dates[5] - dates[4]).days == 3
    # the flat rate is used when fin_markup is None
    eq, tr, info, d = run(M, dict(hold_days=None), end=dates[6], rf=rf, fin=0.05)
    assert close(1 - eq.iloc[-1], 0.05 / 365 * 7 * 0.08)
    # the notional is marked at the previous close
    for i in range(2, 30): bar(M, i, 0, 150, 150, 150, 150)
    eq, tr, info, d = run(M, dict(hold_days=None, fin_markup=0.0), end=dates[3], rf=np.full(30, 0.0365))
    assert close(info['financing_paid'], 0.0001 * 0.08 * 1.0 + 0.0001 * 0.08 * 1.5)


def test_outputs_and_prep():
    M = paths(6); M[4][:, :] = np.arange(6, 0, -1)
    eq, tr, info, d = run(M, None, end=dates[3])
    assert close(d.invested.iloc[0], 0.40) and set(info['skips']) == {'lot_too_small', 'risk_cap', 'margin_cap',
                                                                     'regime', 'daily_lock', 'dd_lock'}
    order, rank = prep(M[4])
    assert order[0].tolist() == [0, 1, 2, 3, 4, 5] and rank[0].tolist() == [1, 2, 3, 4, 5, 6]
    S = np.array([[np.nan, 2.0, 2.0, 5.0]]); order, rank = prep(S)
    assert order[0].tolist() == [3, 1, 2] and rank[0].tolist() == [0, 2, 3, 1]


def synthetic(seed=7, T=700, N=60):
    g = np.random.default_rng(seed)
    dts = pd.bdate_range('2015-01-01', periods=T)
    mkt = g.normal(0.0002, 0.012, T)[:, None]
    mkt[300:330] -= 0.02; mkt[500:505] -= 0.05                             # crashes, so the locks fire in C
    r = mkt + g.normal(0, 0.03, (T, N))
    C = 50 * np.exp(np.cumsum(r, 0))
    O = np.vstack([C[:1], C[:-1]]) * np.exp(g.normal(0, 0.015, (T, N)))
    H = np.maximum(O, C) * np.exp(np.abs(g.normal(0, 0.012, (T, N))))
    L = np.minimum(O, C) * np.exp(-np.abs(g.normal(0, 0.012, (T, N))))
    S = g.normal(0, 1, (T, N)) + 0.3 * np.roll(S0 := g.normal(0, 1, (T, N)), 1, 0)
    miss = g.random((T, N)) < 0.01
    for X in (O, H, L, C): X[miss] = np.nan
    S[g.random((T, N)) < 0.05] = np.nan
    late = g.integers(0, 200, N); late[: N // 2] = 0
    for j in range(N):
        for X in (O, H, L, C, S): X[: late[j], j] = np.nan
    return dts, O, H, L, C, S


def test_equal_to_ea_sim():
    dts, O, H, L, C, S = synthetic()
    pre = prep(S)
    worst = 0.0; fired = 0
    for v in ('V1_atual', 'V5_qlib', 'V7_zero5_alvo8'):
        for sc in 'AC':
            for ck, cv in COSTS.items():
                a = ea_sim.sim(dts, O, H, L, C, S, sc, cv['round_trip'], cv['fin'], start=dts[5], end=dts[-1],
                               rules=ea_sim.VARIANTS[v])
                for p in (None, pre):
                    b = sim(dts, O, H, L, C, S, sc, cv['round_trip'], cv['fin'], start=dts[5], end=dts[-1],
                            rules=VARIANTS[v], pre=p)
                    worst = max(worst, float((a[0] - b[0]).abs().max()),
                                float((a[3].notional - b[3].notional).abs().max()))
                    assert len(a[1]) == len(b[1]) and (a[1].why.values == b[1].why.values).all()
                    assert len(a[2]['lock_events']) == len(b[2]['lock_events'])
                fired += len(a[2]['lock_events']) if sc == 'C' else 0
                assert len(a[1]) > 100
    assert fired > 0, 'the synthetic panel must make the drawdown lock fire in C'
    assert worst < 1e-9, worst


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
