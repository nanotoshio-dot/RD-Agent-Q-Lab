import sys, itertools, json, time; sys.path.insert(0,'/tmp/rdcal/scripts')
from lib import *

A,U=load(); cal=A['close'].index
mask=None
XS={}
for fs,extra in (('a',False),('b',True)):
    F=features(A,U,extra); X=stack(F)
    if mask is None: mask=A['close'][U].stack(future_stack=True).reindex(X.index).notna().values
    XS[fs]=X[mask]
idx=XS['a'].index
Y={hz:label(A,U,hz).stack(future_stack=True).reindex(idx) for hz in (1,5,10)}
def vpurge(y,hz,end):
    ci=cal[cal<=pd.Timestamp(end)]; d=y.index.get_level_values('date')
    return y.where(d<=ci[-(1+hz)])
folds=[(('2010-01-01','2015-12-31'),('2016-01-01','2017-12-31')),(('2010-01-01','2017-12-31'),('2018-01-01','2019-12-31'))]
rows=[]; preds={}
grid=list(itertools.product((1,5,10),('rank','z'),('a','b'),(0.02,0.05),(31,127),(500,2000)))
for k,(hz,nk,fs,lr,nl,md) in enumerate(grid):
    t0=time.time()
    P=dict(objective='regression',learning_rate=lr,num_leaves=nl,min_data_in_leaf=md,lambda_l2=10,feature_fraction=0.8,
           bagging_fraction=0.8,bagging_freq=1,seed=42,deterministic=True,num_threads=4,verbosity=-1,force_col_wise=True)
    ics=[];bis=[];pp=[]
    for tr,va in folds:
        y=vpurge(Y[hz],hz,va[1])
        pred,bi=fit_predict(XS[fs],y,nk,P,tr,va,va,rounds=2000,es=100,cal=cal,hz=hz)
        ic=rank_ic(pred,y); ics.append(ic.mean()); bis.append(bi); pp.append(pred)
    name=f'h{hz}_{nk}_{fs}_lr{lr}_nl{nl}_md{md}'
    rows.append(dict(name=name,hz=hz,norm=nk,feat=fs,lr=lr,nl=nl,md=md,ic_f1=ics[0],ic_f2=ics[1],ic=np.mean(ics),it_f1=bis[0],it_f2=bis[1]))
    pd.concat(pp).to_pickle(f'/tmp/rdcal/oos/{name}.pkl')
    print(k,name,f'{ics[0]:.4f} {ics[1]:.4f} {np.mean(ics):.4f}',bis,f'{time.time()-t0:.0f}s',flush=True)
    pd.DataFrame(rows).to_csv('/tmp/rdcal/model_selection.csv',index=False)
