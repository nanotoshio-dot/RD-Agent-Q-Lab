import sys, json; sys.path.insert(0,'/tmp/rdcal/scripts')
from lib import *

A,U=load(); cal=A['close'].index
pre=json.load(open('/tmp/rdcal/preregistered.json')); m=pre['model']; r=pre['rules']
hz=int(m['hz']); nrounds=int(round((m['it_f1']+m['it_f2'])/2))
F=features(A,U,m['feat']=='b'); X=stack(F)
X=X[A['close'][U].stack(future_stack=True).reindex(X.index).notna().values]
y=label(A,U,hz).stack(future_stack=True).reindex(X.index)
y1=label(A,U,1).stack(future_stack=True).reindex(X.index)
P=dict(objective='regression',learning_rate=m['lr'],num_leaves=int(m['nl']),min_data_in_leaf=int(m['md']),lambda_l2=10,feature_fraction=0.8,
       bagging_fraction=0.8,bagging_freq=1,seed=42,deterministic=True,num_threads=4,verbosity=-1,force_col_wise=True)
preds=[]
for Y in range(2020,2027):
    prev=cal[cal<=pd.Timestamp(f'{Y-1}-12-31')][-1]; last=cal[cal<=pd.Timestamp(f'{Y}-12-31')][-1]
    endp=cal[cal<last][-1]
    p,_=fit_predict(X,y,m['norm'],P,('2010-01-01',str(prev.date())),None,(prev,endp),cal=cal,hz=hz,fixed_rounds=nrounds)
    preds.append(p); print('year',Y,'trained to',prev.date(),'rounds',nrounds,flush=True)
pw=pd.concat(preds); pw.to_pickle('/tmp/rdcal/pred_wf.pkl')
pc=pd.read_pickle('/tmp/rdcal/pred_current.pkl')
t0,t1=pd.Timestamp('2020-01-02'),pd.Timestamp('2026-11-27')
spy=A['close']['SPY'].pct_change(); ew=A['close'][U].pct_change().mean(axis=1)
mm=(cal>=t0)&(cal<=t1); bench={'spy':spy[mm],'ew':ew[mm]}
def bstats(r):
    eq=(1+r).cumprod(); o,_=stats(eq,None,bench); return o
res={}
tk,mp,md,sp=int(r['topk']),int(r['maxpos']),int(r['maxdays']),float(r['stop'])
icw=rank_ic(pw[pw.index.get_level_values(0)>=t0-pd.Timedelta(days=5)],y); icc=rank_ic(pc,y1)
icw=icw[(icw.index>=cal[cal<t0][-1])].mean(); icc=icc[(icc.index>=cal[cal<t0][-1])].mean()
for cost in (0.0015,0.004):
    c=f'{cost*100:.2f}%'
    eq,tr=simulate(pw.unstack(),A,tk,mp,md,sp,cost,t0,t1); o,rc=stats(eq,tr,bench); o['ic']=icw; res[('calibrado',c)]=o
    eq,tr=simulate(pc.unstack(),A,20,5,10,0.10,cost,t0,t1); o,_=stats(eq,tr,bench); o['ic']=icc; res[('atual',c)]=o
    rnd=[]
    Sw=pw.unstack()
    for s in range(100):
        eq,tr=simulate(Sw,A,tk,mp,md,sp,cost,t0,t1,rng=np.random.default_rng(1000+s)); rnd.append(stats(eq,tr,bench)[0])
    rd=pd.DataFrame(rnd); rd.to_csv(f'/tmp/rdcal/random_{c}.csv',index=False)
    res[('aleatorias_mediana',c)]=rd.median().to_dict()
    res[('calibrado',c)]['wins_vs_random']=int((rd.cagr<res[('calibrado',c)]['cagr']).sum())
    res[('atual',c)]['wins_vs_random']=int((rd.cagr<res[('atual',c)]['cagr']).sum())
res[('spy_div','-')]=bstats(spy[mm].fillna(0)); res[('equal_weight','-')]=bstats(ew[mm].fillna(0))
spr=A['rawclose']['SPY'].pct_change()[mm].fillna(0); res[('spy_preco','-')]=bstats(spr)
T=pd.DataFrame(res).T; pd.set_option('display.width',250); print(T.round(4).to_string())
T.to_csv('/tmp/rdcal/test_results.csv')
cb=res[('calibrado','0.15%')]; sb=res[('spy_div','-')]
checks=dict(ret_gt_spy=cb['cagr']>sb['cagr'],wins95=cb['wins_vs_random']>=95,t_spy=cb['t_spy']>=2.0,mdd=cb['mdd']>=1.5*sb['mdd'])
print(checks,'PASSOU' if all(checks.values()) else 'NAO PASSOU')
json.dump({'checks':{k:bool(v) for k,v in checks.items()},'results':{f'{a}|{b}':{k:float(v) for k,v in d.items()} for (a,b),d in res.items()},'prereg':pre,'rounds':nrounds},open('/tmp/rdcal/final.json','w'),indent=1)
