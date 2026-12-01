# Hand-made price paths for V7 of experiments/rdcal_alvo8/plano.json, plain asserts. Run: python test_alvo8.py
# (test_ea_sim.py and test_saidas.py, copied from rdcal_saidas, still pass with this ea_sim.py)
import numpy as np, pandas as pd
from sim import sim, VARIANTS
from old_test_ea_sim import dates, paths, bar, close

V7 = 'V7_zero5_alvo8'


def run(M, variant, end, scen='A'):
    O, H, L, C, S = M
    return sim(dates, O, H, L, C, S, scen, 0.0, 0.0, start=dates[1], end=end, rules=VARIANTS[variant])


def one():                       # ticker 0 always on the list, bought at the open of session 1 at 100
    M = paths(1); M[4][:, 0] = 1.0
    return M


def test_breakeven_from_next_session():
    M = one()
    bar(M, 2, 0, 100, 104.9, 97, 103)    # high +4.9%: not armed
    bar(M, 3, 0, 103, 105, 99, 104)      # high exactly +5%: armed at this close; low 99 is below the entry,
                                         # but the new stop applies from the next session only -> no sale
    bar(M, 4, 0, 104, 107, 100.5, 106)   # stop 100; low 100.5 holds
    bar(M, 5, 0, 106, 106, 99.9, 101)    # low 99.9 <= 100: sold at the entry price
    eq, tr, info, d = run(M, V7, dates[4])
    assert len(tr) == 0 and d.npos.iloc[-1] == 1
    eq, tr, info, d = run(M, V7, dates[5])
    t = tr.iloc[0]
    assert t.why == 'breakeven' and close(t.exit, 100) and t.exit_date == dates[5] and t.be, t
    assert close(eq.iloc[-1], 1.0)       # no costs in the test: break-even is flat
    # the same path under V1 is never sold (20% stop at 80, no target)
    eq, tr, info, d = run(M, 'V1_atual', dates[5])
    assert len(tr) == 0
    # a low of 104.9% never arms: a later dip to 99 does not sell
    M = one(); bar(M, 2, 0, 100, 104.9, 97, 103); bar(M, 3, 0, 103, 104, 99, 100)
    eq, tr, info, d = run(M, V7, dates[3])
    assert len(tr) == 0


def test_breakeven_armed_on_the_day_of_the_buy():
    M = one(); bar(M, 1, 0, 100, 106, 99, 104)          # bought at 100, high +6% the same day, low 99: no sale
    bar(M, 2, 0, 104, 105, 99.5, 103)                   # stop is the entry from session 2: sold at 100
    eq, tr, info, d = run(M, V7, dates[1])
    assert len(tr) == 0
    eq, tr, info, d = run(M, V7, dates[2])
    assert tr.iloc[0].why == 'breakeven' and close(tr.iloc[0].exit, 100) and tr.iloc[0].sessions == 1


def test_breakeven_never_lower():
    M = one(); bar(M, 2, 0, 100, 107, 100, 106)         # armed, stop 100
    bar(M, 3, 0, 106, 106, 101, 102)                    # holds
    bar(M, 4, 0, 102, 103, 85, 90)                      # deep low: sold at 100, not at the old 80 stop
    eq, tr, info, d = run(M, V7, dates[4])
    t = tr.iloc[0]
    assert t.why == 'breakeven' and close(t.exit, 100) and close(t.stop_at_exit, 100)
    # a gap below the entry after arming sells at the open, not at the entry
    M = one(); bar(M, 2, 0, 100, 106, 100, 104); bar(M, 3, 0, 95, 96, 90, 92)
    eq, tr, info, d = run(M, V7, dates[3])
    t = tr.iloc[0]
    assert t.why == 'gap_breakeven' and close(t.exit, 95) and close(t.stop_at_exit, 100)
    # before arming the 20% stop still holds
    M = one(); bar(M, 2, 0, 100, 103, 79, 85)
    eq, tr, info, d = run(M, V7, dates[2])
    assert tr.iloc[0].why == 'stop' and close(tr.iloc[0].exit, 80) and not tr.iloc[0].be


def test_target_8_intraday_and_at_open():
    M = one(); bar(M, 2, 0, 102, 108.5, 101, 107)       # high crosses 108: sold at 108
    eq, tr, info, d = run(M, V7, dates[2])
    t = tr.iloc[0]
    assert t.why == 'target' and close(t.exit, 108) and close(eq.iloc[-1], 1 + 0.08 * 0.08)
    M = one(); bar(M, 2, 0, 109, 111, 107, 110)         # opens above 108: sold at the 109 open
    eq, tr, info, d = run(M, V7, dates[2])
    t = tr.iloc[0]
    assert t.why == 'gap_target' and close(t.exit, 109) and close(eq.iloc[-1], 1 + 0.08 * 0.09)
    assert d.buys.iloc[1] == 0                          # not rebought on the day it was sold
    M = one(); bar(M, 1, 0, 100, 109, 99, 105)          # target hit on the day of the buy
    eq, tr, info, d = run(M, V7, dates[1])
    assert tr.iloc[0].why == 'target' and tr.iloc[0].sessions == 0 and close(tr.iloc[0].exit, 108)
    # after arming, a later session that reaches +8% is still sold at the target
    M = one(); bar(M, 2, 0, 100, 106, 101, 105); bar(M, 3, 0, 105, 110, 104, 109)
    eq, tr, info, d = run(M, V7, dates[3])
    assert tr.iloc[0].why == 'target' and close(tr.iloc[0].exit, 108) and tr.iloc[0].be


def test_breakeven_and_target_same_session_stop_first():
    M = one(); bar(M, 2, 0, 100, 106, 100, 105)         # armed, stop 100
    bar(M, 3, 0, 102, 109, 99.5, 108)                   # both 100 and 108 touched: the stop is assumed first
    eq, tr, info, d = run(M, V7, dates[3])
    t = tr.iloc[0]
    assert len(tr) == 1 and t.why == 'breakeven' and close(t.exit, 100) and close(eq.iloc[-1], 1.0), t
    # the 20% stop and the target in one session (not armed yet): the stop first
    M = one(); bar(M, 2, 0, 100, 110, 79, 100)
    eq, tr, info, d = run(M, V7, dates[2])
    assert tr.iloc[0].why == 'stop' and close(tr.iloc[0].exit, 80)


def test_term_and_off_list_still_apply():
    M = one(); bar(M, 2, 0, 100, 106, 100, 104)         # armed, never reaches 100 or 108 again
    for i in range(3, 30): bar(M, i, 0, 104, 105, 103, 104)
    eq, tr, info, d = run(M, V7, dates[9])
    assert tr.iloc[0].why == 'term' and tr.iloc[0].exit_date == pd.Timestamp('2024-01-12')
    M = one(); M[4][2, 0] = np.nan                      # off the list for session 3
    eq, tr, info, d = run(M, V7, dates[3])
    assert tr.iloc[0].why == 'off_list' and tr.iloc[0].exit_date == dates[3]


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
