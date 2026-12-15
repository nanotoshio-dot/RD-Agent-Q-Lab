# Shared pieces: the plan's model and the 2020-2026 walk-forward of experiments/rdcal/scripts/test.py
import json
import os
import sys

sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from lib import *

REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRE=json.load(open(f'{REPO}/preregistro.json'))
M=PRE['model']; HZ=10; ROUNDS=M['rounds']
P=dict(M['lightgbm'])
T0,T1=pd.Timestamp(PRE['test_period'][0]),pd.Timestamp(PRE['test_period'][1])

def panel(A,cols):
    F=features(A,cols,extra=True); X=stack(F)
    X=X[A['close'][cols].stack(future_stack=True).reindex(X.index).notna().values]
    y=label(A,cols,HZ).stack(future_stack=True).reindex(X.index)
    return X,y

def walk_forward(X,y,cal):
    preds=[]
    for Y in range(2020,2027):
        prev=cal[cal<=pd.Timestamp(f'{Y-1}-12-31')][-1]; last=cal[cal<=pd.Timestamp(f'{Y}-12-31')][-1]
        endp=cal[cal<last][-1]
        p,_=fit_predict(X,y,'z',P,('2010-01-01',str(prev.date())),None,(prev,endp),cal=cal,hz=HZ,fixed_rounds=ROUNDS)
        preds.append(p); print('year',Y,'trained to',prev.date(),'rounds',ROUNDS,flush=True)
    return pd.concat(preds)

def ic_daily(pred,raw,minn):
    d=pd.DataFrame({'p':pred,'y':raw}).dropna()
    s=d.groupby(level='date').apply(lambda x: x['p'].rank().corr(x['y'].rank()) if len(x)>=minn else np.nan)
    return s.dropna()
