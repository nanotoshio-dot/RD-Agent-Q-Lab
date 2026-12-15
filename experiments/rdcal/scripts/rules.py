import sys, itertools, json; sys.path.insert(0,'/tmp/rdcal/scripts')
from lib import *

A,U=load()
ms=pd.read_csv('/tmp/rdcal/model_selection.csv').sort_values('ic',ascending=False)
best=ms.iloc[0]; print('chosen model',best.to_dict())
S=pd.read_pickle(f'/tmp/rdcal/oos/{best["name"]}.pkl').unstack()
rows=[]
for tk,mp,md,sp in itertools.product((5,10,20,50,100),(5,10),(5,10,20),(0.10,0.20)):
    eq,tr=simulate(S,A,tk,mp,md,sp,0.0015,pd.Timestamp('2016-01-05'),pd.Timestamp('2019-12-31'))
    st=stats(eq,tr)[0]; rows.append(dict(topk=tk,maxpos=mp,maxdays=md,stop=sp,**{k:float(v) for k,v in st.items()}))
R=pd.DataFrame(rows).sort_values('sharpe',ascending=False)
R.to_csv('/tmp/rdcal/rules_grid.csv',index=False)
print(R.head(5).to_string())
json.dump(dict(model=best.to_dict(),rules=R.iloc[0][['topk','maxpos','maxdays','stop']].to_dict()),open('/tmp/rdcal/preregistered.json','w'),indent=1,default=float)
