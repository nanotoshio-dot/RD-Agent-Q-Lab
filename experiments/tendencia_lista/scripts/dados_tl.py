# Step 1 of plano.json: clean the downloaded series, put them on the weekday calendar, write resultados/cobertura_tl.json
# and the working panel /tmp/tendencia_lista/painel.pkl (not committed).
import os, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE)
PLAN = json.load(open(f'{EXP}/plano.json'))
WORK = '/tmp/tendencia_lista'; RAW = f'{WORK}/raw'
END = pd.Timestamp(PLAN['periods']['P2'][1]); CAL0 = pd.Timestamp('2002-01-01')
FUNDS = ['USOIL', 'UKOIL', 'NGAS', 'XAGUSD', 'COPPER']; CRYPTO = ['BTCUSD', 'ETHUSD']
# Outside the plan's cleaning rule (which is for the pairs only): two closes of the copper fund that Yahoo shows about 30% below
# the days around them while the copper future (HG=F) barely moved. Each is replaced by the previous close, and counted in the coverage file.
MANUAL_BAD = {'COPPER': ['2014-12-04', '2015-02-02']}
LOT_PRICE = {'USOIL': 'CL=F', 'UKOIL': 'BZ=F', 'NGAS': 'NG=F', 'XAGUSD': 'SI=F', 'COPPER': 'HG=F'}


def load(t, adjusted=False):
    """Daily closes of one Yahoo file, dated in the exchange's own time zone (Yahoo stamps a currency bar at London
    midnight, which is 23:00 UTC of the day before during summer time). Returns the series and what was dropped."""
    j = json.load(open(f'{RAW}/{t}.json'))['chart']['result'][0]
    ts = pd.to_datetime(j['timestamp'], unit='s', utc=True).tz_convert(j['meta']['exchangeTimezoneName']).tz_localize(None).normalize()
    v = j['indicators']['adjclose'][0]['adjclose'] if adjusted else j['indicators']['quote'][0]['close']
    s = pd.Series(v, index=ts, dtype=float)
    info = dict(rows=int(len(s)), null_rows=int(s.isna().sum()))
    s = s.dropna(); info['duplicate_dates'] = int(s.index.duplicated().sum()); s = s[~s.index.duplicated(keep='last')]
    info['weekend_rows_dropped'] = int((s.index.dayofweek >= 5).sum()); s = s[s.index.dayofweek < 5]
    s = s[s.index <= END]; info['nonpositive_rows'] = int((s <= 0).sum())
    return s, info


def clean_fx(s, second=None):
    """The plan's bad-tick rule on a pair's own closes. `second`: closes of the second source, or None when there is none.
    Returns the cleaned series and the list of replaced dates."""
    v = s.values.copy(); bad = []; kept = 0; swapped = 0
    if second is not None:                                   # closes differing by more than 1%: use the second source
        b = second.reindex(s.index); m = (b.notna() & ((s / b - 1).abs() > 0.01)).values
        v[m] = b.values[m]; swapped = int(m.sum())
    for i in range(1, len(v) - 1):
        r = v[i] / v[i - 1] - 1
        if abs(r) > 0.03 and (v[i + 1] - v[i]) * (v[i - 1] - v[i]) > 0 and (v[i + 1] - v[i]) / (v[i - 1] - v[i]) >= 0.8:
            if second is not None:
                d = s.index[i]; p = second[:d]
                if len(p) >= 2 and p.index[-1] == d:
                    r2 = p.iloc[-1] / p.iloc[-2] - 1
                    if r2 * r > 0 and abs(r2) >= 0.5 * abs(r): kept += 1; continue
            bad.append(str(s.index[i].date())); v[i] = v[i - 1]
    return pd.Series(v, index=s.index), bad, kept, swapped


def build():
    cal = pd.bdate_range(CAL0, END); mk = {}; cov = {}
    for tab in ('FX', 'IDX', 'OUT'):
        for name, y in PLAN['markets'][tab]['yahoo'].items():
            kind = tab if tab != 'OUT' else ('OUT_crypto' if name in CRYPTO else 'OUT_fund')
            s, info = load(y, adjusted=(kind == 'OUT_fund'))
            if tab == 'FX':
                raw = s; s, bad, kept, swapped = clean_fx(s)
                info.update(bad_ticks_replaced=len(bad), bad_tick_dates=bad, kept_because_second_source_agreed=kept,
                            replaced_by_second_source=swapped, second_source='none (stooq refused the download)')
                info['returns_above_3pct_before'] = int((raw.pct_change().abs() > 0.03).sum())
            if name in MANUAL_BAD:
                for d in MANUAL_BAD[name]:
                    k = s.index.get_loc(pd.Timestamp(d)); assert abs(s.iloc[k] / s.iloc[k - 1] - 1) > 0.25 and abs(s.iloc[k + 1] / s.iloc[k - 1] - 1) < 0.05
                    s.iloc[k] = s.iloc[k - 1]
                info.update(bad_ticks_replaced=len(MANUAL_BAD[name]), bad_tick_dates=MANUAL_BAD[name],
                            note='replaced by hand, outside the plan rule: the copper future did not move on those dates')
            r = s.pct_change()
            info.update(yahoo=y, tab=tab, first=str(s.index[0].date()), last=str(s.index[-1].date()), closes=int(len(s)),
                        missing_weekdays=int(len(pd.bdate_range(s.index[0], s.index[-1]).difference(s.index))),
                        returns_above_3pct=int((r.abs() > 0.03).sum()), largest_return=float(r.abs().max()),
                        largest_return_date=str(r.abs().idxmax().date()))
            own = pd.Series(True, index=s.index).reindex(cal, fill_value=False)
            nb = own.cumsum().shift(1, fill_value=0)                        # closes of its own before each session
            info['ready_from'] = str(cal[(nb >= 260).values][0].date())
            mk[name] = dict(tab=tab, kind=kind, px=s.reindex(cal).ffill(), own=own, before=nb)
            cov[name] = info
    lots = {}
    for name, y in LOT_PRICE.items():
        s, info = load(y); info.update(yahoo=y, use='price for the minimum lot only', first=str(s.index[0].date()), last=str(s.index[-1].date()),
                                       closes=int(len(s)), missing_weekdays=int(len(pd.bdate_range(s.index[0], s.index[-1]).difference(s.index))))
        lots[name] = s.reindex(cal).ffill(); cov[y] = info
    irx, info = load('^IRX'); info.update(yahoo='^IRX', use='check of the USD rate only', first=str(irx.index[0].date()), last=str(irx.index[-1].date()),
                                          closes=int(len(irx))); cov['^IRX'] = info
    return cal, mk, lots, irx, cov


if __name__ == '__main__':
    cal, mk, lots, irx, cov = build()
    tx = pd.read_csv(f'{EXP}/dados/taxas.csv', index_col=0)
    m = irx.groupby(irx.index.strftime('%Y-%m')).mean()
    chk = {k: dict(table_USD=float(tx.USD[k]), irx_month_mean=round(float(m[k]), 3)) for k in ['2007-06', '2012-06', '2019-06', '2023-06', '2026-11']}
    d = (tx.USD.reindex(m.index).dropna() - m).dropna()
    out = dict(calendar=dict(first=str(cal[0].date()), last=str(cal[-1].date()), sessions=len(cal), kind='weekdays, Monday to Friday'),
               stooq='refused on 2026-12-02: a browser-verification page instead of data, for a pair (eurusd) and for a rate series (inrtus.m). '
                     'No second source for the pairs; the rates are the typed table of scripts/taxas.py',
               usd_rate_check=dict(months=chk, mean_table_minus_irx=round(float(d.mean()), 3), mean_abs_difference=round(float(d.abs().mean()), 3),
                                   largest_abs_difference=round(float(d.abs().max()), 3), month_of_largest=str(d.abs().idxmax())),
               series=cov)
    json.dump(out, open(f'{EXP}/resultados/cobertura_tl.json', 'w'), indent=1)
    pd.to_pickle(dict(cal=cal, mk=mk, lots=lots, irx=irx), f'{WORK}/painel.pkl')
    for k, v in cov.items():
        print(f"{k:9s} {v['first']} {v['last']} n={v['closes']} miss={v.get('missing_weekdays')} wk={v['weekend_rows_dropped']} "
              f"bad={v.get('bad_ticks_replaced', '')} >3%={v.get('returns_above_3pct', '')} max={v.get('largest_return', 0):.3f} {v.get('largest_return_date', '')} ready={v.get('ready_from', '')}")
    print(json.dumps(out['usd_rate_check'], indent=1))
    for k in mk:
        if mk[k]['tab'] == 'FX': print(k, cov[k]['bad_tick_dates'])
