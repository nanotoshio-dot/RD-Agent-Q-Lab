# Build adjusted panels from Yahoo v8 JSON (as experiments/rdcal/scripts/build.py)
import glob
import json
import os

import numpy as np
import pandas as pd

REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pre=json.load(open(f'{REPO}/preregistro.json'))
sp=set(l.strip().replace('.','-') for l in open(f'{REPO}/dados/sp500_atual.txt') if l.strip())
sp={t.replace('-','.') for t in sp}
CN=sorted(pre['china_universe'])
out={}
for f in sorted(glob.glob('/tmp/rdcal_china/raw/*.json')):
    t=os.path.basename(f)[:-5]
    j=json.load(open(f))['chart']['result']
    if not j: continue
    j=j[0]
    if 'timestamp' not in j: continue
    gmt=j['meta'].get('gmtoffset',0)
    idx=pd.to_datetime(np.array(j['timestamp'])+gmt,unit='s').normalize()
    q=j['indicators']['quote'][0]; adj=j['indicators']['adjclose'][0]['adjclose']
    df=pd.DataFrame({'open':q['open'],'high':q['high'],'low':q['low'],'close':q['close'],'volume':q['volume'],'adjclose':adj},index=idx)
    df=df[~df.index.duplicated(keep='last')].dropna(subset=['close','adjclose'])
    df=df[(df.index>='2009-01-01')&(df.index<='2026-11-27')]
    out[t]=df
cal=out['SPY'].index
P={}
for k in ['open','high','low','close','volume','adjclose']:
    P[k]=pd.DataFrame({t:d[k] for t,d in out.items()}).reindex(cal)
f=P['adjclose']/P['close']
A={'open':P['open']*f,'high':P['high']*f,'low':P['low']*f,'close':P['adjclose'],'volume':P['volume']/f,'rawclose':P['close']}
n=A['close'].notna().sum()
spc=[t for t in A['close'].columns if t in sp]
keep=[t for t in spc if n[t]>=750]
missing=sorted(sp-set(spc))
cn=[t for t in CN if t in A['close'].columns]
print('sp500 downloaded',len(spc),'missing',missing,'kept (>=750)',len(keep),'dropped',[t for t in spc if n[t]<750])
print('china',len(cn),{t:int(n[t]) for t in cn})
pd.to_pickle(A,'/tmp/rdcal_china/panels.pkl')
pd.to_pickle(keep,'/tmp/rdcal_china/universe.pkl')
pd.to_pickle(cn,'/tmp/rdcal_china/china.pkl')
print(cal[0],cal[-1],len(cal))
