# Independent replication: panels from the raw Yahoo JSON, membership with renames, universe masks.
import os, sys, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from r_names import SUCCESSOR, DATED, FOREIGN, REPO
RAW = '/tmp/replica/raw'; OUT = '/tmp/replica'
CAL0, CAL1 = '2000-01-03', '2026-11-27'


def read(t):
    f = f'{RAW}/{t}.json'
    if not os.path.exists(f): return None
    try:
        r = json.load(open(f))['chart']['result'][0]
        ts = r.get('timestamp')
        if not ts: return None
        q = r['indicators']['quote'][0]; adj = r['indicators']['adjclose'][0]['adjclose']
    except Exception:
        return None
    off = r['meta'].get('gmtoffset', -18000)
    d = pd.to_datetime(np.array(ts) + off, unit='s').normalize()
    df = pd.DataFrame({k: pd.to_numeric(pd.Series(q[k]), errors='coerce').values for k in ['open', 'high', 'low', 'close', 'volume']}, index=d)
    df['adj'] = pd.to_numeric(pd.Series(adj), errors='coerce').values
    df = df[~df.index.duplicated(keep='last')]
    df = df[(df.close > 0) & (df.adj > 0)]
    f_ = df.adj / df.close
    for k in ['open', 'high', 'low', 'close']: df[k] = df[k] * f_
    df.loc[~(df.open > 0), 'open'] = np.nan
    return df[['open', 'high', 'low', 'close', 'volume']]


def main():
    spy = read('SPY'); cal = spy.index[(spy.index >= CAL0) & (spy.index <= CAL1)]
    M = pd.read_csv(f'{REPO}/experiments/godmode/dados/sp500_ticker_start_end.csv')
    M['start_date'] = pd.to_datetime(M.start_date); M['end_date'] = pd.to_datetime(M.end_date)
    M = M[M.end_date.isna() | (M.end_date >= '2005-01-01')].reset_index(drop=True)
    today = open(f'{REPO}/experiments/rdcal_china/dados/sp500_atual.txt').read().split()
    series = {}
    def S(t):
        if t not in series: series[t] = None if t in FOREIGN else read(t)
        return series[t]
    def ncl(t, a, b):
        s = S(t)
        if s is None: return 0
        return int(s.close[(s.index >= a) & (s.index <= b)].notna().sum())
    # membership rows -> (code, first member day, last member day)
    rows = []; log = []
    for tk, a, e in M.itertuples(index=False):
        last = cal[cal < e][-1] if pd.notna(e) else cal[-1]      # last member day = session before the end date
        first = max(a, cal[0])
        if first > last: continue
        pieces = [(tk, first, last)]
        if tk in DATED:
            cut, before, after = DATED[tk]; cut = pd.Timestamp(cut); pieces = []
            if first < cut: pieces.append((before, first, min(last, cal[cal < cut][-1])))
            if last >= cut: pieces.append((after, max(first, cut), last))
        for code, f1, l1 in pieces:
            nsess = int(((cal >= f1) & (cal <= l1)).sum()); how = 'own'
            if code is None: how = 'no_prices'
            elif code != tk: how = 'dated_rule'
            elif tk in SUCCESSOR and ncl(tk, f1, l1) == 0:
                suc = SUCCESSOR[tk]
                if ncl(suc, f1, l1) >= 0.9 * nsess: code, how = suc, 'rename'
            have = ncl(code, f1, l1) if code else 0
            if have == 0: how = 'no_data'; 
            rows.append(dict(ticker=tk, code=code if have else None, first=f1, last=l1, end_date=e, sessions=nsess, closes=have, how=how))
    R = pd.DataFrame(rows); R.to_csv(f'{OUT}/membership_resolved.csv', index=False)
    codes = sorted(set(R.code.dropna()) | {t for t in today if S(t) is not None})
    A = {k: pd.DataFrame({c: S(c)[k].reindex(cal) for c in codes}) for k in ['open', 'high', 'low', 'close', 'volume']}
    C = A['close']; ncum = C.notna().cumsum(); elig = C.notna() & (ncum >= 252)
    mem = pd.DataFrame(False, index=cal, columns=codes)
    for r in R.dropna(subset=['code']).itertuples():
        mem.loc[r.first:r.last, r.code] = True
    PIT = mem & elig
    n09 = C.loc['2009-01-01':].notna().sum()
    tcols = [t for t in today if t in codes and n09[t] >= 750]
    TODAY = elig.copy(); TODAY.loc[:, [c for c in codes if c not in tcols]] = False
    # the day each company left the index (empty = still a member)
    left = {}
    for code, g in R.dropna(subset=['code']).groupby('code'):
        left[code] = '' if g.end_date.isna().any() else str(g.end_date.max().date())
    pd.to_pickle(dict(A=A, PIT=PIT, TODAY=TODAY, mem=mem, cal=cal, left=left, today_cols=tcols), f'{OUT}/panel.pkl')
    cov = {}
    for y in range(2005, 2027):
        d = cal[cal <= f'{y}-06-30'][-1]
        inm = R[(R['first'] <= d) & (R['last'] >= d)]
        cov[y] = dict(members_in_file=int(len(inm)), with_close=int((mem.loc[d] & C.loc[d].notna()).sum()), pit=int(PIT.loc[d].sum()))
    rep = dict(codes=len(codes), today_tickers=len(tcols), today_missing=[t for t in today if t not in tcols],
               renames=R[R.how.isin(['rename', 'dated_rule'])][['ticker', 'code', 'first', 'last']].astype(str).values.tolist(),
               no_data=sorted(set(R.ticker) - set(R[R.code.notna()].ticker)), partly_no_data=sorted(set(R[R.code.isna()].ticker) & set(R[R.code.notna()].ticker)), coverage_june30=cov)
    json.dump(rep, open(f'{REPO}/experiments/godmode_replica/resultados/cobertura_replica.json', 'w'), indent=1)
    print({k: v for k, v in rep.items() if k not in ('no_data', 'coverage_june30')}); print('no_data', len(rep['no_data']), rep['no_data'])


if __name__ == '__main__': main()
