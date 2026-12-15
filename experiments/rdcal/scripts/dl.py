import json
import os
import sys
import time
import urllib.request

import pandas as pd

d=pd.read_csv('/tmp/rdcal/sp500.csv'); tick=sorted(d[d.end_date.isna()].ticker.unique().tolist())+['SPY']
p1=int(pd.Timestamp('2009-01-01').timestamp()); p2=int(pd.Timestamp('2026-11-28').timestamp())
for t in tick:
    f=f'/tmp/rdcal/raw/{t}.json'
    if os.path.exists(f): continue
    y=t.replace('.','-')
    url=f'https://query1.finance.yahoo.com/v8/finance/chart/{y}?period1={p1}&period2={p2}&interval=1d&events=div,split&includeAdjustedClose=true'
    for k in range(8):
        try:
            r=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read()
            open(f,'wb').write(r); break
        except urllib.error.HTTPError as e:
            print(t,e.code,flush=True)
            if e.code==404: break
            time.sleep(30*(k+1))
        except Exception as e:
            print(t,e,flush=True); time.sleep(10)
    time.sleep(0.6)
print('done',flush=True)
