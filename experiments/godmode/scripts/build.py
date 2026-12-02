# Panels, point-in-time membership, universes, risk-free rate and the coverage report (FUNDACAO.md, Data 4-6 and
# Universes), from the raw Yahoo JSON in /tmp/godmode/raw. Adjusted panels exactly as rdcal_alvo8/scripts/build.py
# (factor = adjclose / close). No return or performance statistic is computed here.
# CORRECAO.md: the series of renames.FOREIGN are dropped, every member span is screened (triagem.py), BK and MMC are merged.
import json, glob, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); sys.path.insert(0, HERE)
from renames import RENAMES, FROM_REPO, FROM_SPEC, EXTRA_RENAMES, SPLIT_BEFORE, FOREIGN, chain
from triagem import screen_span, drops, suspect, MIN_MEDIAN_DOLLAR_VOLUME
W = '/tmp/godmode'; C0, C1 = pd.Timestamp('2000-01-03'), pd.Timestamp('2026-11-27')

# ---- raw series
out = {}; splits = {}; meta = {}
for f in sorted(glob.glob(f'{W}/raw/*.json')):
    t = os.path.basename(f)[:-5]
    j = json.load(open(f))['chart']['result']
    if not j or 'timestamp' not in j[0]: continue
    j = j[0]; gmt = j['meta'].get('gmtoffset', 0)
    idx = pd.to_datetime(np.array(j['timestamp']) + gmt, unit='s').normalize()
    q = j['indicators']['quote'][0]; adj = j['indicators']['adjclose'][0]['adjclose']
    df = pd.DataFrame({'open': q['open'], 'high': q['high'], 'low': q['low'], 'close': q['close'],
                       'volume': q['volume'], 'adjclose': adj}, index=idx)
    df = df[~df.index.duplicated(keep='last')].dropna(subset=['close', 'adjclose'])
    if not len(df): continue
    out[t] = df
    mt = j['meta']; ft = mt.get('firstTradeDate')
    meta[t] = dict(name=mt.get('longName') or mt.get('shortName') or '',
                   first_trade=str(pd.to_datetime(int(ft) + gmt, unit='s').date()) if ft is not None else '')
    sp = (j.get('events') or {}).get('splits') or {}
    splits[t] = sorted((pd.to_datetime(int(v['date']) + gmt, unit='s').normalize(), v['numerator'] / v['denominator'])
                       for v in sp.values() if v.get('denominator'))
# FOREIGN_BARS of us_market_data: UA's bars before 2016-04-08 are when-issued prints of the class C shares
foreign = {}
for t, first in (('UA', '2016-04-08'),):
    if t in out:
        foreign[t] = int((out[t].index < pd.Timestamp(first)).sum()); out[t] = out[t][out[t].index >= pd.Timestamp(first)]
cal = out['SPY'].index; cal = cal[(cal >= C0) & (cal <= C1)]
P = {k: pd.DataFrame({t: d[k] for t, d in out.items()}).reindex(cal) for k in ('open', 'high', 'low', 'close', 'volume', 'adjclose')}
P = {k: v.astype('float64') for k, v in P.items()}
fac = P['adjclose'] / P['close']
A = {'open': P['open'] * fac, 'high': P['high'] * fac, 'low': P['low'] * fac, 'close': P['adjclose'],
     'volume': P['volume'] / fac, 'rawclose': P['close']}
# nominal prices: Yahoo's open and close are split-adjusted, so multiply by the ratios of all later splits
mult = pd.DataFrame(1.0, index=cal, columns=P['close'].columns)
for t, ev in splits.items():
    for d, r in ev:
        if r > 0: mult.loc[cal < d, t] *= r
A['nominal_open'] = P['open'] * mult; A['nominal_close'] = P['close'] * mult
known = {('NVDA', '2024-06-07'): 1208.88, ('AAPL', '2020-08-28'): 499.23, ('AMZN', '2022-06-03'): 2447.0,
         ('GOOGL', '2022-07-15'): 2235.55, ('TSLA', '2022-08-24'): 891.29, ('NVDA', '2024-06-10'): 121.79,
         ('AAPL', '2020-08-31'): 129.04}
nominal_check = {}
for (t, d), v in known.items():
    got = float(A['nominal_close'].loc[d, t]); nominal_check[f'{t} {d}'] = dict(expected=v, got=round(got, 2))
    assert abs(got / v - 1) < 0.005, (t, d, got, v)

# ---- risk-free: ^IRX close / 100, forward-filled, floored at zero
rf = (P['close']['^IRX'] / 100).ffill().bfill().clip(lower=0)

# ---- membership by data code
m = pd.read_csv(f'{EXP}/dados/sp500_ticker_start_end.csv')
m['start'] = pd.to_datetime(m.start_date); m['end'] = pd.to_datetime(m.end_date)
# CORRECAO.md item 1: the nine series of another security are dropped from every panel. They are kept aside only to
# list them in the screen.
FOR = {t: {k: A[k][t].copy() for k in ('close', 'volume', 'nominal_close')} for t in FOREIGN if t in A['close'].columns}
A = {k: v.drop(columns=list(FOR)) for k, v in A.items()}
have = lambda t: t in out and t not in FOREIGN
closes = A['close'].notna()
member = pd.DataFrame(False, index=cal, columns=sorted(c for c in closes.columns))
raw_member = {}                      # (ticker, start) -> boolean array, as the file says
applied = []; nodata = []; spans = []; cand = []; triagem = []
for r in m.itertuples():
    days = (cal >= r.start) & ((cal < r.end) if pd.notna(r.end) else True)
    if pd.notna(r.end) and r.end < pd.Timestamp('2005-01-01'): continue
    raw_member[(r.ticker, r.start_date)] = days
    parts = [(r.ticker, days)]
    if r.ticker in SPLIT_BEFORE:
        cut, other = SPLIT_BEFORE[r.ticker]; before = days & (cal < pd.Timestamp(cut))
        parts = [(other, before), (r.ticker, days & ~before)]
        if before.any():
            applied.append(dict(old=r.ticker, to=other, span=[r.start_date, min(cut, r.end_date) if pd.notna(r.end) else cut], why='SPLIT_BEFORE (us_market_data OLD_SPAN_FIRST_DAYS / RENAMED_FROM)',
                                member_days=int(before.sum()), days_with_close=int((closes[other].values & before).sum())))
    for t, dd in parts:
        if not dd.any(): continue
        code = t
        # no series of its own: no Yahoo series, or one with no close in the span (the ticker now names another company)
        if not have(t) or (len(chain(t)) > 1 and not (closes[t].values & dd).any()):
            ch = chain(t)[1:]
            code = next((c for c in ch if have(c) and (closes[c].values & dd).any()), None)
            if code is not None:
                cover = float((closes[code].values & dd).sum() / dd.sum())
                src = 'us_market_data' if t in FROM_REPO else 'FUNDACAO.md' if t in FROM_SPEC else 'extra'
                if cover >= 0.9:
                    applied.append(dict(old=t, to=code, span=[r.start_date, r.end_date if pd.notna(r.end) else ''],
                                        why=f'rename ({src})', member_days=int(dd.sum()),
                                        days_with_close=int((closes[code].values & dd).sum())))
                else:
                    nodata.append(dict(ticker=t, span=[r.start_date, r.end_date if pd.notna(r.end) else ''],
                                       member_days=int(dd.sum()), days_with_close=0,
                                       note=f'successor {code} covers only {cover:.0%} of the span: rename not applied'))
                    code = None
            elif not ch:
                pass
        if code is None:
            if not any(n['ticker'] == t and n['span'][0] == r.start_date for n in nodata):
                nodata.append(dict(ticker=t, span=[r.start_date, r.end_date if pd.notna(r.end) else ''],
                                   member_days=int(dd.sum()), days_with_close=0, note='no Yahoo series'))
            continue
        n = int((closes[code].values & dd).sum())
        if n == 0:
            nodata.append(dict(ticker=t, span=[r.start_date, r.end_date if pd.notna(r.end) else ''], member_days=int(dd.sum()),
                               days_with_close=0, note=f'the Yahoo series {code} has no close in the span'))
        elif n < 0.9 * dd.sum():
            nodata.append(dict(ticker=t, span=[r.start_date, r.end_date if pd.notna(r.end) else ''], member_days=int(dd.sum()),
                               days_with_close=n, note=f'the Yahoo series {code} covers only part of the span'))
        cand.append((t, code, dd, r.start_date, r.end_date if pd.notna(r.end) else ''))
# CORRECAO.md item 2: screen every member span with prices; a span with a median daily dollar volume below USD 5 million
# is dropped
dropped_spans = []
for t, code, dd, s0, e0 in cand:
    st = screen_span(A['close'][code].values, A['volume'][code].values, A['nominal_close'][code].values, dd)
    drop = drops(st)
    triagem.append(dict(ticker=t, yahoo_series=code, start=s0, end=e0, member_days=int(dd.sum()), **st,
                        yahoo_name=meta[code]['name'], yahoo_first_trade=meta[code]['first_trade'],
                        suspect=suspect(st), action='dropped: median daily dollar volume below USD 5 million' if drop else 'kept'))
    if drop:
        dropped_spans.append(dict(ticker=t, yahoo_series=code, span=[s0, e0], median_dollar_volume=st['median_dollar_volume']))
        nodata.append(dict(ticker=t, span=[s0, e0], member_days=int(dd.sum()), days_with_close=0,
                           note=f'the Yahoo series {code} was dropped by the screen: median daily dollar volume below USD 5 million'))
        continue
    member[code] = member[code].values | dd
    spans.append((t, code, s0, e0))
applied = [a for a in applied if not any(d['ticker'] == a['old'] and d['span'][0] == a['span'][0] for d in dropped_spans)]
for r in m.itertuples():                                      # the nine foreign series, listed with the same statistics
    if r.ticker not in FOR or (pd.notna(r.end) and r.end < pd.Timestamp('2005-01-01')): continue
    dd = (cal >= r.start) & ((cal < r.end) if pd.notna(r.end) else True); f = FOR[r.ticker]
    st = screen_span(f['close'].values, f['volume'].values, f['nominal_close'].values, dd)
    triagem.append(dict(ticker=r.ticker, yahoo_series=r.ticker, start=r.start_date, end=r.end_date if pd.notna(r.end) else '',
                        member_days=int(dd.sum()), **st, yahoo_name=meta[r.ticker]['name'], yahoo_first_trade=meta[r.ticker]['first_trade'],
                        suspect=suspect(st), action='dropped: series of another security (CORRECAO.md item 1): ' + FOREIGN[r.ticker]))
tri = pd.DataFrame(triagem).sort_values(['ticker', 'start'])
os.makedirs(f'{EXP}/resultados', exist_ok=True)
tri.to_csv(f'{EXP}/resultados/triagem_series.csv', index=False, float_format='%.0f')
current = sorted({code for t, code, s, e in spans if e == ''})
ua_first = str(out['UA'].index[0].date()) if 'UA' in out else None

# ---- universes
n_closes = closes.cumsum()
enough = n_closes >= 252
stock_cols = list(member.columns[member.any()])
PIT = (member & closes & enough)[stock_cols]
cur_cols = [c for c in current]
ATUAL = pd.DataFrame(False, index=cal, columns=stock_cols)
ATUAL[cur_cols] = (closes & enough)[cur_cols]
neg = [l.strip() for l in open(f'{EXP}/dados/negociaveis.txt') if l.strip()]
neg_code = {}
for t in neg:
    c = next((x for x in chain(t) if have(x)), None)
    neg_code[t] = c
neg_cols = sorted({c for c in neg_code.values() if c in stock_cols})
NEG = pd.DataFrame(False, index=cal, columns=stock_cols); NEG[neg_cols] = PIT[neg_cols]

# ---- coverage report
years = {}
for y in range(2005, 2027):
    d = cal[cal <= pd.Timestamp(f'{y}-06-30')][-1]; i = cal.get_loc(d)
    in_file = sum(bool(v[i]) for v in raw_member.values())
    years[y] = dict(date=str(d.date()), members_in_file=int(in_file), members_with_close=int((member.loc[d] & closes.loc[d][member.columns]).sum()),
                    pit=int(PIT.loc[d].sum()), negociavel=int(NEG.loc[d].sum()), atual=int(ATUAL.loc[d].sum()))
etfs = 'SPY ^GSPC ^IRX ^VIX SPYX ESGV QQQ IWM EFA EEM AGG BND TLT DBC GSG XLK XLF SMH EWJ EWZ INDA MCHI FXI USO'.split()
cov = dict(
    calendar=[str(cal[0].date()), str(cal[-1].date()), len(cal)],
    series_downloaded=len(out), panel_columns=len(closes.columns), stock_columns=len(stock_cols),
    by_year_june_30=years,
    renames_applied=applied,
    foreign_series_dropped={t: dict(why=FOREIGN[t], yahoo_name=meta[t]['name'], yahoo_first_trade=meta[t]['first_trade']) for t in FOR},
    screen=dict(rule=f'a member span is dropped when the median of adjusted close x adjusted volume inside it is below {MIN_MEDIAN_DOLLAR_VOLUME:.0f}',
                spans_screened=len(cand), dropped=dropped_spans,
                suspects_kept=tri[(tri.action == 'kept') & tri.suspect][['ticker', 'yahoo_series', 'start', 'end', 'n_abs_ret_over_40pct',
                                                                        'n_nominal_close_below_1', 'yahoo_name']].to_dict('records')),
    rename_tables=dict(us_market_data=FROM_REPO, fundacao=FROM_SPEC, extra=EXTRA_RENAMES, split_before=SPLIT_BEFORE),
    members_without_data=sorted(nodata, key=lambda n: (n['ticker'], n['span'][0])),
    members_without_data_count=len(nodata),
    current_members=dict(in_file=int(m.end_date.isna().sum()), with_series=len(current),
                         without=sorted(n['ticker'] for n in nodata if n['span'][1] == '' and n['days_with_close'] == 0)),
    negociaveis=dict(listed=len(neg), in_panel=len(neg_cols), not_in_panel=sorted(t for t, c in neg_code.items() if c not in stock_cols),
                     mapped={t: c for t, c in neg_code.items() if c and c != t}),
    other_series={t: ([str(out[t].index[0].date()), str(out[t].index[-1].date()), int(closes[t].sum())] if t in out else None) for t in etfs},
    nominal_price_check=nominal_check,
    checks=dict(UA_first_bar=ua_first, foreign_bars_blanked=foreign, GOOG_member_from=str(member.index[member['GOOG']][0].date()),
                GOOGL_member_from=str(member.index[member['GOOGL']][0].date())),
    risk_free=dict(source='^IRX close / 100, forward-filled, floored at 0', first=str(P['close']['^IRX'].first_valid_index().date()),
                   days_filled=int(P['close']['^IRX'].isna().sum()), min=float(rf.min()), max=float(rf.max())),
    notes=['a rename is applied only when the old ticker has no Yahoo series and the successor has a close on at least 90% of the old span',
           'Yahoo keeps no series for most delisted companies, so the point-in-time universe still misses them: see members_without_data',
           'the nine series of renames.FOREIGN belong to another security that reused the ticker and are dropped from every panel (CORRECAO.md)'])
os.makedirs(f'{EXP}/resultados', exist_ok=True)
json.dump(cov, open(f'{EXP}/resultados/cobertura.json', 'w'), indent=1)
pd.to_pickle(A, f'{W}/panels.pkl')
pd.to_pickle(dict(PIT=PIT, ATUAL=ATUAL, NEGOCIAVEL=NEG, member=member[stock_cols], stock_cols=stock_cols), f'{W}/universes.pkl')
pd.to_pickle(rf, f'{W}/rf.pkl')
print('calendar', cov['calendar'], 'series', len(out), 'stocks', len(stock_cols))
print('renames applied', len(applied), 'member spans without data', len(nodata))
print('foreign dropped', sorted(FOR), 'screen dropped', dropped_spans)
print(tri[tri.suspect | (tri.action != 'kept')].to_string())
print('current without series', cov['current_members'])
print('negociaveis', {k: v for k, v in cov['negociaveis'].items() if k != 'mapped'})
print(pd.DataFrame(years).T.to_string())
print(cov['nominal_price_check']); print(cov['checks'], cov['risk_free']); print(cov['other_series'])
