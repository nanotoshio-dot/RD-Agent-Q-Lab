# diagnostic only: reproduce rdcal_china primary China predictions with today's S&P data and this environment
import glob
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0,'/home/user/RD-Agent-Q-Lab/experiments/rdcal_china/scripts')
from common import *

CN=sorted(PRE['china_universe'])
p1=int(pd.Timestamp('2009-01-01').timestamp()); p2=int(pd.Timestamp('2026-11-28').timestamp())
for t in CN:
    f=f'/tmp/rdcal_travas/diag/raw_cn/{t}.json'
    if os.path.exists(f): continue
    url=f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={p1}&period2={p2}&interval=1d&events=div,split&includeAdjustedClose=true'
    open(f,'wb').write(urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read()); time.sleep(0.6)
A=pd.read_pickle('/tmp/rdcal_travas/panels.pkl'); U=pd.read_pickle('/tmp/rdcal_travas/universe.pkl'); cal=A['close'].index
out={}
for f in glob.glob('/tmp/rdcal_travas/diag/raw_cn/*.json'):
    t=os.path.basename(f)[:-5]; j=json.load(open(f))['chart']['result'][0]
    idx=pd.to_datetime(np.array(j['timestamp'])+j['meta'].get('gmtoffset',0),unit='s').normalize()
    q=j['indicators']['quote'][0]; adj=j['indicators']['adjclose'][0]['adjclose']
    df=pd.DataFrame({'open':q['open'],'high':q['high'],'low':q['low'],'close':q['close'],'volume':q['volume'],'adjclose':adj},index=idx)
    df=df[~df.index.duplicated(keep='last')].dropna(subset=['close','adjclose']); df=df[(df.index>='2009-01-01')&(df.index<='2026-11-27')]
    out[t]=df.reindex(cal)
for t,df in out.items():
    f=df.adjclose/df.close
    for k,src in [('open','open'),('high','high'),('low','low'),('close','adjclose')]: A[k][t]=df[src]*(f if k!='close' else 1)
    A['volume'][t]=df.volume/f
X,y=panel(A,U+CN); isc=X.index.get_level_values('ticker').isin(CN); y[isc]=np.nan
p=walk_forward(X,y,cal); p=p[p.index.get_level_values('ticker').isin(CN)]
old=pd.read_csv('/home/user/RD-Agent-Q-Lab/experiments/rdcal_china/resultados/china_predictions.csv',parse_dates=['date']).set_index(['date','ticker'])['primary'].dropna()
d=pd.DataFrame({'new':p,'old':old}).dropna()
print('n',len(d),'corr',d.new.corr(d.old),'max abs diff',(d.new-d.old).abs().max(),'median abs diff',(d.new-d.old).abs().median(), 'old std',d.old.std())
print(d.assign(df=(d.new-d.old).abs()).groupby(level=0).df.max().resample('YE').max())
