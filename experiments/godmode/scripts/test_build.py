# Tests of CORRECAO.md, "What to fix", item 4. Plain asserts. Run after build.py: python test_build.py
import os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); sys.path.insert(0, HERE)
from renames import FOREIGN, chain
from triagem import screen_span, drops, suspect, MIN_MEDIAN_DOLLAR_VOLUME
W = '/tmp/godmode'
NINE = ['PARA', 'BBT', 'EP', 'CPWR', 'GENZ', 'KG', 'SII', 'SUN', 'CCU']


def foreign_prices(A, U, membership):
    """The (ticker, start) of every member span of the nine tickers that still has a price or a universe day under
    that ticker. Empty when the data are right."""
    bad = []; cal = A['close'].index
    for r in membership.itertuples():
        if r.ticker not in NINE: continue
        end = pd.to_datetime(r.end_date) if isinstance(r.end_date, str) else None
        days = (cal >= pd.to_datetime(r.start_date)) & ((cal < end) if end is not None else True)
        for k, v in A.items():
            if r.ticker in v.columns and v[r.ticker][days].notna().any(): bad.append((r.ticker, r.start_date, k))
        for k in ('PIT', 'ATUAL', 'NEGOCIAVEL', 'member'):
            if r.ticker in U[k].columns and U[k][r.ticker][days].any(): bad.append((r.ticker, r.start_date, k))
    return bad


def test_the_nine_have_no_price_in_their_old_spans():
    assert sorted(FOREIGN) == sorted(NINE)
    A = pd.read_pickle(f'{W}/panels.pkl'); U = pd.read_pickle(f'{W}/universes.pkl')
    m = pd.read_csv(f'{EXP}/dados/sp500_ticker_start_end.csv')
    assert foreign_prices(A, U, m) == []
    assert not set(NINE) & set(U['stock_cols'])
    # BB&T's member days are under TFC, and the two 2026 renames are merged
    assert chain('BBT')[-1] == 'TFC' and U['member']['TFC'].loc['2010-06-30'] and U['PIT']['TFC'].loc['2010-06-30']
    for old, new in (('BK', 'BNY'), ('MMC', 'MRSH')):
        assert chain(old)[-1] == new and U['member'][new].loc['2020-06-30'] and U['PIT'][new].loc['2020-06-30']
    # the signals, when built, score none of the nine
    if os.path.exists(f'{W}/signals.pkl'):
        S = pd.read_pickle(f'{W}/signals.pkl')
        for k, v in S.items(): assert not set(NINE) & set(v.columns[v.notna().any()]), k


def test_the_test_can_fail():
    # a hand-made panel in which PARA has prices inside its member span must be caught
    cal = pd.bdate_range('2022-01-03', '2022-12-30')
    A = {'close': pd.DataFrame({'PARA': 2.0, 'XYZ': 50.0}, index=cal)}
    U = {k: pd.DataFrame(False, index=cal, columns=['PARA', 'XYZ']) for k in ('PIT', 'ATUAL', 'NEGOCIAVEL', 'member')}
    m = pd.DataFrame(dict(ticker=['PARA', 'XYZ'], start_date=['2022-02-17', '2000-01-03'], end_date=['2025-08-08', np.nan]))
    assert foreign_prices(A, U, m) == [('PARA', '2022-02-17', 'close')]
    A['close'].loc[cal >= '2022-02-17', 'PARA'] = np.nan                  # prices only before the span: fine
    assert foreign_prices(A, U, m) == []
    U['PIT'].loc['2022-03-01', 'PARA'] = True
    assert foreign_prices(A, U, m) == [('PARA', '2022-02-17', 'PIT')]


def test_dollar_volume_rule():
    n = 40; days = np.zeros(n, bool); days[10:30] = True
    close = np.full(n, 20.0); vol = np.full(n, 1e6); nom = np.full(n, 20.0)       # USD 20 million a day
    s = screen_span(close, vol, nom, days)
    assert s['days_with_close'] == 20 and s['median_dollar_volume'] == 20e6 and not drops(s) and not suspect(s)
    # a thin series: USD 0.2 million a day inside the span, however liquid it is outside
    v2 = vol.copy(); v2[10:30] = 1e4
    s = screen_span(close, v2, nom, days)
    assert s['median_dollar_volume'] == 2e5 and drops(s)
    v3 = np.full(n, 1e4); v3[10:30] = 1e6                                         # liquid inside, thin outside: kept
    assert not drops(screen_span(close, v3, nom, days))
    # the median, not the mean: 11 thin days of 20 drop it, 9 do not
    v4 = vol.copy(); v4[10:21] = 1e4; assert drops(screen_span(close, v4, nom, days))
    v5 = vol.copy(); v5[10:19] = 1e4; assert not drops(screen_span(close, v5, nom, days))
    # the threshold itself: exactly USD 5 million is kept, just below is dropped
    assert MIN_MEDIAN_DOLLAR_VOLUME == 5e6
    assert not drops(screen_span(close, np.full(n, 250000.0), nom, days))
    assert drops(screen_span(close, np.full(n, 249999.0), nom, days))
    # big moves and prices below USD 1 only mark a suspect
    c6 = close.copy(); c6[15] = 30.0                                              # +50% and then -33%
    n6 = nom.copy(); n6[20:23] = 0.5
    s = screen_span(c6, vol, n6, days)
    assert s['n_abs_ret_over_40pct'] == 1 and s['n_nominal_close_below_1'] == 3 and suspect(s) and not drops(s)
    # a move outside the span is not counted; days without a bar are skipped, and the return bridges them
    c7 = close.copy(); c7[5] = 40.0
    assert screen_span(c7, vol, nom, days)['n_abs_ret_over_40pct'] == 0
    c8 = close.copy(); c8[12:15] = np.nan; c8[15:] = 30.0
    s = screen_span(c8, vol, nom, days)
    assert s['days_with_close'] == 17 and s['n_abs_ret_over_40pct'] == 1
    # no price in the span: nothing to drop
    s = screen_span(np.full(n, np.nan), vol, nom, days)
    assert s['days_with_close'] == 0 and not drops(s)


if __name__ == '__main__':
    for k, f in sorted(globals().items()):
        if k.startswith('test_') and callable(f): f(); print('ok', k)
    print('ALL PASS')
