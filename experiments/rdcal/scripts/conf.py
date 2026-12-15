# Step 0: reproduce current robot
import sys; sys.path.insert(0,'/tmp/rdcal/scripts')
from lib import *

A,U=load()
cal=A['close'].index
F=features(A,U); X=stack(F)
X=X[A['close'][U].stack(future_stack=True).reindex(X.index).notna().values]
y=label(A,U,1).stack(future_stack=True).reindex(X.index)
pred,bi=fit_predict(X,y,'z',BASE,('2010-01-01','2017-12-31'),('2018-01-01','2019-12-31'),('2019-12-01','2026-11-27'),cal=None)
print('best iter',bi)
pd.to_pickle(pred,'/tmp/rdcal/pred_current.pkl')
S=pred.unstack()
ic=rank_ic(pred,y); print('IC 2021+',ic[ic.index>='2021-01-01'].mean())
for cost in (0.0015,0.004):
    eq,tr=simulate(S,A,20,5,10,0.10,cost,pd.Timestamp('2021-01-04'),pd.Timestamp('2026-11-27'))
    print(cost,stats(eq,tr)[0])
spy=A['rawclose']['SPY']; spa=A['close']['SPY']
m=(cal>=pd.Timestamp('2021-01-04'))
for s in (spy,spa):
    s=s[m]; print('SPY',(s.iloc[-1]/s.iloc[0])**(252/(len(s)-1))-1)
