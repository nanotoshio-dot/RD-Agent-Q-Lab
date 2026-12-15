# Build adjusted panels from Yahoo v8 JSON
import glob
import json
import os

import numpy as np
import pandas as pd

out={}
for f in sorted(glob.glob('/tmp/rdcal/raw/*.json')):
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
keep=[t for t in A['close'].columns if n[t]>=750 and t!='SPY']
print('tickers',len(out)-1,'kept (>=750)',len(keep), 'dropped', [t for t in A['close'].columns if n[t]<750])
pd.to_pickle({k:v for k,v in A.items()},'/tmp/rdcal/panels.pkl')
pd.to_pickle(keep,'/tmp/rdcal/universe.pkl')
print(cal[0],cal[-1],len(cal))
