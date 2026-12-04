# Copied from experiments/godmode/scripts/dl.py (branch claude/godmode). Changed here only: the work folder
# (RDCICLO_TRABALHO, default /tmp/rdagent_ciclo) and the extra series (SPY only; no indices or ETFs).
# Download daily Yahoo v8 chart data (1999-01-01 to 2026-11-28, events=div,split) into <work folder>/raw:
# every membership ticker whose span reaches 2005-01-01 or later, the rename successors and SPY.
# The range goes past the 2019-12-31 cut on purpose: the later splits are needed to recover the prices quoted
# before the cut. montar_dados.py writes nothing after the cut into the provider.
# At most 4 requests at a time, back-off on HTTP 429, raw JSON kept. A 404 is recorded in raw/_missing.txt.
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from renames import RENAMES, SPLIT_BEFORE, chain

RAW = os.path.join(os.environ.get("RDCICLO_TRABALHO", "/tmp/rdagent_ciclo"), "raw")
EXTRA = ["SPY"]
ETFS = []


def tickers():
    m = pd.read_csv(f"{EXP}/dados/sp500_ticker_start_end.csv")
    m = m[m.end_date.isna() | (m.end_date >= "2005-01-01")]
    t = set()
    for x in m.ticker.unique():
        t.update(chain(x))
    t.update(v[1] for v in SPLIT_BEFORE.values())
    return sorted(t) + EXTRA + ETFS


P1 = int(pd.Timestamp("1999-01-01").timestamp())
P2 = int(pd.Timestamp("2026-11-28").timestamp())
lock = threading.Lock()
pause_until = [0.0]


def get(t):
    f = f"{RAW}/{t}.json"
    if os.path.exists(f):
        return t, "cached"
    y = t.replace(".", "-")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{y}?period1={P1}&period2={P2}"
        f"&interval=1d&events=div,split&includeAdjustedClose=true"
    )
    for k in range(8):
        w = pause_until[0] - time.time()
        if w > 0:
            time.sleep(w)
        try:
            r = urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=40
            ).read()
            open(f, "wb").write(r)
            time.sleep(0.5)
            return t, "ok"
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):
                with lock:
                    open(f"{RAW}/_missing.txt", "a").write(f"{t} {e.code}\n")
                time.sleep(0.5)
                return t, str(e.code)
            if e.code == 429:
                with lock:
                    pause_until[0] = time.time() + 30 * (k + 1)
            else:
                time.sleep(5 * (k + 1))
        except Exception as e:
            time.sleep(5 * (k + 1))
    return t, "failed"


def main():
    os.makedirs(RAW, exist_ok=True)
    tk = tickers()
    done = set()
    if os.path.exists(f"{RAW}/_missing.txt"):
        done = {l.split()[0] for l in open(f"{RAW}/_missing.txt")}
    tk = [t for t in tk if t not in done]
    res = {}
    with ThreadPoolExecutor(4) as ex:
        for n, (t, s) in enumerate(ex.map(get, tk)):
            res[s] = res.get(s, 0) + 1
            if n % 100 == 0:
                print(n, len(tk), res, flush=True)
    print("done", len(tk), res, flush=True)
    return res


if __name__ == "__main__":
    main()
