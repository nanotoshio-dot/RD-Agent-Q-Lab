# Step 1 of plano.json: download the daily Yahoo v8 chart data into /tmp/tendencia_lista/raw (raw JSON kept, not committed).
# The request loop is the one of experiments/godmode/scripts/dl.py (at most 4 at a time, back-off on HTTP 429).
# Stooq is not downloaded: on 2026-12-02 it answered a browser-verification page instead of data to the two plain
# requests tried by hand (eurusd daily, inrtus.m monthly), so there is no second source and the rates are a typed table.
import os, time, json, threading, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE)
PLAN = json.load(open(f'{EXP}/plano.json'))
WORK = '/tmp/tendencia_lista'; RAW = f'{WORK}/raw'
os.makedirs(RAW, exist_ok=True)
LOTS = ['CL=F', 'BZ=F', 'NG=F', 'SI=F', 'HG=F']          # prices for the minimum-lot sizes (information only)
P1 = int(pd.Timestamp('2002-01-01').timestamp()); P2 = int(pd.Timestamp('2026-11-28').timestamp())
lock = threading.Lock(); pause_until = [0.0]


def tickers():
    t = []
    for tab in ('FX', 'IDX', 'OUT'): t += list(PLAN['markets'][tab]['yahoo'].values())
    return t + ['^IRX'] + LOTS


def get(t):
    f = f'{RAW}/{t}.json'
    if os.path.exists(f) and os.path.getsize(f) > 1000: return t, 'cached'
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={P1}&period2={P2}'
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
    with ThreadPoolExecutor(4) as ex: res = dict(ex.map(get, tickers()))
    print(res, flush=True)
    json.dump(dict(yahoo=res, downloaded=time.strftime('%Y-%m-%d')), open(f'{WORK}/download_log.json', 'w'), indent=1)
