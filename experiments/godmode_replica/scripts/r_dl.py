# Independent replication: plain Yahoo v8 downloader (same request as godmode/scripts/dl.py), own ticker list.
import os, sys, time, threading, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from r_names import SUCCESSOR, REPO
RAW = '/tmp/replica/raw'; os.makedirs(RAW, exist_ok=True)


def tickers():
    m = pd.read_csv(f'{REPO}/experiments/godmode/dados/sp500_ticker_start_end.csv')
    m = m[m.end_date.isna() | (m.end_date >= '2005-01-01')]
    t = set(m.ticker) | set(SUCCESSOR.values()) | set(SUCCESSOR)
    t |= set(open(f'{REPO}/experiments/rdcal_china/dados/sp500_atual.txt').read().split())
    return sorted(t) + ['SPY']


P1 = int(pd.Timestamp('1999-01-01').timestamp()); P2 = int(pd.Timestamp('2026-11-28').timestamp())
lock = threading.Lock(); pause_until = [0.0]


def get(t):
    f = f'{RAW}/{t}.json'
    if os.path.exists(f): return t, 'cached'
    y = t.replace('.', '-')
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{y}?period1={P1}&period2={P2}'
           f'&interval=1d&events=div,split&includeAdjustedClose=true')
    for k in range(8):
        w = pause_until[0] - time.time()
        if w > 0: time.sleep(w)
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40).read()
            open(f, 'wb').write(r); time.sleep(0.5); return t, 'ok'
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):
                with lock: open(f'{RAW}/_missing.txt', 'a').write(f'{t} {e.code}\n')
                time.sleep(0.5); return t, str(e.code)
            if e.code == 429:
                with lock: pause_until[0] = time.time() + 30 * (k + 1)
            else: time.sleep(5 * (k + 1))
        except Exception:
            time.sleep(5 * (k + 1))
    return t, 'failed'


if __name__ == '__main__':
    tk = tickers(); done = set()
    if os.path.exists(f'{RAW}/_missing.txt'): done = {l.split()[0] for l in open(f'{RAW}/_missing.txt')}
    tk = [t for t in tk if t not in done]
    res = {}
    with ThreadPoolExecutor(4) as ex:
        for n, (t, s) in enumerate(ex.map(get, tk)):
            res[s] = res.get(s, 0) + 1
            if n % 100 == 0: print(n, len(tk), res, flush=True)
    print('done', len(tk), res, flush=True)
