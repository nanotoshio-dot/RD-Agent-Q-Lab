# Hand-made price paths for the exit variants of plano.json, plain asserts. Run: python test_saidas.py
# (the rdcal_travas tests are in test_ea_sim.py and still pass with this ea_sim.py)
import numpy as np, pandas as pd
from sim import sim, VARIANTS
from old_test_ea_sim import dates, paths, bar, close


def run(M, variant, end, scen='A'):
    O, H, L, C, S = M
    return sim(dates, O, H, L, C, S, scen, 0.0, 0.0, start=dates[1], end=end, rules=VARIANTS[variant])


def one():                       # ticker 0 always on the list, bought at the open of session 1 at 100
    M = paths(1); M[4][:, 0] = 1.0
    return M


def test_target_intraday():
    M = one(); bar(M, 2, 0, 105, 121, 104, 110)          # high crosses 120: sold at 120
    eq, tr, info, d = run(M, 'V2_alvo_20', dates[2])
    t = tr.iloc[0]
    assert t.why == 'target' and close(t.exit, 120) and t.exit_date == dates[2]
    assert close(eq.iloc[-1], 1 + 0.08 * 0.20)
    eq, tr, info, d = run(M, 'V3_alvo_10', dates[2])     # +10% target: sold at 110
    assert tr.iloc[0].why == 'target' and close(tr.iloc[0].exit, 110)
    eq, tr, info, d = run(M, 'V1_atual', dates[2])       # no target: still open
    assert len(tr) == 0 and d.npos.iloc[-1] == 1
    M = one(); bar(M, 1, 0, 100, 112, 99, 105)           # target hit on the day of the buy
    eq, tr, info, d = run(M, 'V3_alvo_10', dates[1])
    assert tr.iloc[0].why == 'target' and tr.iloc[0].sessions == 0 and close(tr.iloc[0].exit, 110)


def test_target_gap_at_open():
    M = one(); bar(M, 2, 0, 125, 130, 118, 122)          # opens above 120: sold at the 125 open
    eq, tr, info, d = run(M, 'V2_alvo_20', dates[2])
    t = tr.iloc[0]
    assert t.why == 'gap_target' and close(t.exit, 125) and close(eq.iloc[-1], 1 + 0.08 * 0.25)
    assert d.buys.iloc[1] == 0                           # not rebought on the day it was sold


def test_stop_and_target_same_session():
    M = one(); bar(M, 2, 0, 100, 125, 79, 100)           # both 80 and 120 touched: the stop is assumed first
    for v in ('V2_alvo_20', 'V3_alvo_10'):
        eq, tr, info, d = run(M, v, dates[2])
        t = tr.iloc[0]
        assert t.why == 'stop' and close(t.exit, 80) and close(eq.iloc[-1], 1 - 0.08 * 0.20), (v, t)


def test_rising_stop():
    M = one()
    bar(M, 2, 0, 100, 109, 95, 105)      # high +9%: not armed
    bar(M, 3, 0, 105, 106, 85, 100)      # low 85 > 80: the 20% stop still holds, no sale
    bar(M, 4, 0, 100, 110, 99, 108)      # high exactly +10% -> armed at this close; low 99 below the entry, but
                                         # the new stop applies from the next session only
    bar(M, 5, 0, 108, 114, 100.5, 112)   # stop = max(100, 0.9 x 110 = 99) = 100; low 100.5 holds;
                                         # at the close hh = 114 -> stop 102.6
    bar(M, 6, 0, 112, 113, 103, 104)     # hh stays 114 -> stop stays 102.6 (never down)
    bar(M, 7, 0, 104, 104, 102, 103)     # low 102 <= 102.6: sold at 102.6
    eq, tr, info, d = run(M, 'V4_stop_sobe', dates[7])
    assert len(tr) == 1
    t = tr.iloc[0]
    assert t.why == 'trail' and close(t.exit, 0.9 * 114) and t.exit_date == dates[7] and t.armed, t
    eq, tr, info, d = run(M, 'V4_stop_sobe', dates[6])  # still open through session 6
    assert len(tr) == 0
    # the stop goes to the entry, not to 90% of the high, while 90% of the high is below the entry
    M = one(); bar(M, 2, 0, 100, 110, 100, 105); bar(M, 3, 0, 105, 106, 99.5, 101)
    eq, tr, info, d = run(M, 'V4_stop_sobe', dates[3])
    assert tr.iloc[0].why == 'trail' and close(tr.iloc[0].exit, 100)
    # a gap below the rising stop sells at the open; a lower later high never lowers the stop
    M = one(); bar(M, 2, 0, 100, 130, 100, 125)          # armed, stop = 117
    bar(M, 3, 0, 125, 126, 118, 120)                     # hh 130 kept, stop 117
    bar(M, 4, 0, 110, 112, 108, 109)                     # opens below 117: sold at 110
    eq, tr, info, d = run(M, 'V4_stop_sobe', dates[4])
    assert tr.iloc[0].why == 'gap_trail' and close(tr.iloc[0].exit, 110)
    # unchanged rule for V1: the same path is only stopped at 80
    eq, tr, info, d = run(M, 'V1_atual', dates[4])
    assert len(tr) == 0
    # the term exit still applies to V4
    M = one(); bar(M, 2, 0, 100, 115, 100, 110)
    for i in range(3, 30): bar(M, i, 0, 110, 111, 109, 110)
    eq, tr, info, d = run(M, 'V4_stop_sobe', dates[9])
    assert tr.iloc[0].why == 'term' and tr.iloc[0].exit_date == pd.Timestamp('2024-01-12')


def test_qlib_holds_past_10_days():
    M = one(); M[4][20:, 0] = np.nan                    # off the list for session 21
    eq, tr, info, d = run(M, 'V5_qlib', dates[20])
    assert len(tr) == 0 and (d.npos == 1).all()          # held 19 sessions, 27 calendar days
    eq, tr, info, d = run(M, 'V5_qlib', dates[25])
    t = tr.iloc[0]
    assert t.why == 'off_list' and t.exit_date == dates[21] and t.cal_days == 28
    eq, tr, info, d = run(M, 'V1_atual', dates[20])      # V1 sells at 10 days and rebuys
    assert tr.iloc[0].why == 'term' and tr.iloc[0].cal_days == 10
    M = one(); bar(M, 15, 0, 100, 100, 75, 90)           # V5 keeps the 20% stop
    eq, tr, info, d = run(M, 'V5_qlib', dates[16])
    assert tr.iloc[0].why == 'stop' and close(tr.iloc[0].exit, 80) and tr.iloc[0].cal_days == 20


def test_five_days():
    M = paths(1); M[4][1:, 0] = 1.0                      # list from session 1's close -> bought Wed 2024-01-03
    eq, tr, info, d = run(M, 'V6_5dias', dates[7])
    t = tr.iloc[0]
    assert t.entry_date == pd.Timestamp('2024-01-03') and t.why == 'term'
    assert t.exit_date == pd.Timestamp('2024-01-08') and t.cal_days == 5   # not on Fri 01-05 (2 days)
    assert d.loc['2024-01-08', 'buys'] == 0 and d.loc['2024-01-09', 'buys'] == 1
    eq, tr, info, d = run(M, 'V1_atual', dates[7])
    assert len(tr) == 0


def test_mfe_for_report():
    M = one(); bar(M, 2, 0, 100, 112, 99, 110); bar(M, 3, 0, 110, 110, 79, 85)   # up 10% at a close, then stopped
    eq, tr, info, d = run(M, 'V1_atual', dates[3])
    t = tr.iloc[0]
    assert close(t.max_close_ret, 0.10) and t.net < 0


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
    print('all tests passed')
