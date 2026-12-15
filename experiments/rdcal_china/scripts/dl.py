# Download daily Yahoo v8 chart data (same as experiments/rdcal/scripts/dl.py), new universe and folder
import json
import os
import sys
import time
import urllib.request

REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pre=json.load(open(f'{REPO}/preregistro.json'))
sp=[l.strip() for l in open(f'{REPO}/dados/sp500_atual.txt') if l.strip()]
tick=sorted(set(sp))+sorted(pre['china_universe'])+['MCHI','FXI','SPY']
p1=int(__import__('pandas').Timestamp('2009-01-01').timestamp()); p2=int(__import__('pandas').Timestamp('2026-11-28').timestamp())
os.makedirs('/tmp/rdcal_china/raw',exist_ok=True)
for t in tick:
    f=f'/tmp/rdcal_china/raw/{t}.json'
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
print('done',len(tick),flush=True)
