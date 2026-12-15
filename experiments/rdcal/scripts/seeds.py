import sys; sys.path.insert(0,'/tmp/rdcal/scripts')
from lib import *

A,U=load(); F=features(A,U); X=stack(F)
X=X[A['close'][U].stack(future_stack=True).reindex(X.index).notna().values]
y=label(A,U,1).stack(future_stack=True).reindex(X.index)
X.to_pickle('/tmp/rdcal/X20.pkl')
for sd in (1,2,3,4):
    p=dict(BASE,seed=sd)
    pred,bi=fit_predict(X,y,'z',p,('2010-01-01','2017-12-31'),('2018-01-01','2019-12-31'),('2020-12-01','2026-11-27'))
    eq,tr=simulate(pred.unstack(),A,20,5,10,0.10,0.0015,pd.Timestamp('2021-01-04'),pd.Timestamp('2026-11-27'))
    st=stats(eq,tr)[0]; print(sd,bi,f"cagr {st['cagr']:.3f} mdd {st['mdd']:.2f} trades {st['trades']} hit {st['hit']:.2f} hold {st['hold']:.2f}")
