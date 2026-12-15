import sys; sys.path.insert(0,'/tmp/rdcal/scripts')
from lib import *

A,U=load(); S=pd.read_pickle('/tmp/rdcal/pred_current.pkl').unstack()
for name,kw in [('open t+1, cal days',{}),('open t+1, trade days',dict(tdays=True)),('close t+1',dict(ex='close')),('close t (same bar)',dict(ex='close',lag=0)),('open t+1 topk tie',{})][:4]:
    eq,tr=simulate(S,A,20,5,10,0.10,0.0015,pd.Timestamp('2021-01-04'),pd.Timestamp('2026-11-27'),**kw)
    st=stats(eq,tr)[0]; print(f"{name:25s} cagr {st['cagr']:.3f} mdd {st['mdd']:.2f} trades {st['trades']} hit {st['hit']:.2f} hold {st['hold']:.2f}")
p=pd.read_pickle('/tmp/rdcal/pred_current.pkl'); print('distinct scores/day',p.groupby(level=0).nunique().median())
