# Step 3: the pre-registered China test (preregistro.json)
from common import *

A=pd.read_pickle('/tmp/rdcal_china/panels.pkl'); U=pd.read_pickle('/tmp/rdcal_china/universe.pkl'); CN=pd.read_pickle('/tmp/rdcal_china/china.pkl')
cal=A['close'].index; R=PRE['rules']
assert sorted(CN)==sorted(PRE['china_universe'])
C=A['close'][CN]
elig=C.notna()&(C.notna().cumsum()>=252)          # close on t and >=252 closes up to t
X,y=panel(A,U+CN)
isc=X.index.get_level_values('ticker').isin(CN)
y_pri=y.copy(); y_pri[isc]=np.nan                     # primary: China labels hidden -> train and scaler on S&P only
pred={}
for name,yy in (('primary',y_pri),('informational',y)):
    print('variant',name,flush=True)
    p=walk_forward(X,yy,cal); p=p[p.index.get_level_values('ticker').isin(CN)]
    pred[name]=p
raw=label(A,CN,HZ)                                    # raw 10-day label, date x ticker
def scores(p): return p.unstack().reindex(index=cal,columns=CN).where(elig)
S={k:scores(v) for k,v in pred.items()}
pd.DataFrame({'primary':S['primary'].stack(),'informational':S['informational'].stack()}).rename_axis(['date','ticker']).dropna(how='all').to_csv(f'{REPO}/resultados/china_predictions.csv',float_format='%.6g')

mm=(cal>=T0)&(cal<=T1)
ret=C.pct_change()
ew=ret.where(elig.shift(1).fillna(False).astype(bool)).mean(axis=1)
bench={'ew':ew[mm].fillna(0)}
def bstats(r):
    eq=(1+r).cumprod(); o,_=stats(eq,None,bench); return o
sim=lambda Sc,cost,**kw: simulate(Sc,A,R['list_size'],R['max_positions'],R['holding_calendar_days'],R['stop'],cost,T0,T1,maxbuys=R['max_buys_per_day'],**kw)

# persistent random scores: uniform draw per block of 10 sessions from the first test day, masked by eligibility
tdays=np.where(mm)[0]; i0=tdays[0]
def rand_scores(seed):
    rng=np.random.default_rng(seed); Z=np.full(C.shape,np.nan)
    nb=(tdays[-1]-i0)//10+1; draws=rng.random((nb,len(CN)))
    for i in tdays:                                   # trade day i uses the signal of day i-1
        Z[i-1]=draws[(i-i0)//10]
    return pd.DataFrame(Z,index=cal,columns=CN).where(elig)

def ic_of(Sc):
    a=Sc.stack(); b=raw.reindex(index=cal,columns=CN).stack(); a.index.names=b.index.names=['date','ticker']
    s=ic_daily(a,b,8)
    return s[(s.index>=cal[i0-1])&(s.index<T1)].mean(), len(s[(s.index>=cal[i0-1])&(s.index<T1)])

res={}; extra={}
for cost in (PRE['costs_round_trip']['base'],PRE['costs_round_trip']['stress']):
    c=f'{cost*100:.2f}%'
    for name in ('primary','informational'):
        eq,tr=sim(S[name],cost); o,_=stats(eq,tr,bench); o['ic'],o['ic_days']=ic_of(S[name]); res[(name,c)]=o
        if name=='primary':
            dd=eq/eq.cummax()-1; hit=dd[dd<=-0.15]
            extra[f'first_dd15_{c}']=str(hit.index[0].date()) if len(hit) else None
            eq.to_csv(f'/tmp/rdcal_china/eq_primary_{c}.csv')
    rp=[]; rdy=[]
    for s in range(1000,1100):
        eq,tr=sim(rand_scores(s),cost); rp.append(stats(eq,tr,bench)[0])
        eq,tr=sim(S['primary'],cost,rng=np.random.default_rng(s)); rdy.append(stats(eq,tr,bench)[0])
    rp=pd.DataFrame(rp,index=range(1000,1100)); rdy=pd.DataFrame(rdy,index=range(1000,1100))
    rp.to_csv(f'{REPO}/resultados/random_persistent_{c}.csv',index_label='seed'); rdy.to_csv(f'{REPO}/resultados/random_daily_{c}.csv',index_label='seed')
    res[('random_persistent_median',c)]=rp.median().to_dict(); res[('random_daily_median',c)]=rdy.median().to_dict()
    for name in ('primary','informational'):
        res[(name,c)]['wins_vs_random']=int((rp.cagr<res[(name,c)]['cagr']).sum())
        res[(name,c)]['wins_vs_random_daily']=int((rdy.cagr<res[(name,c)]['cagr']).sum())
res[('ew_china','-')]=bstats(ew[mm].fillna(0)); res[('ew_china','-')]['t_ew']=np.nan  # vs itself: rounding noise
for t in ('MCHI','FXI','SPY'): res[(t,'-')]=bstats(A['close'][t].pct_change()[mm].fillna(0))
T=pd.DataFrame(res).T; pd.set_option('display.width',250); print(T.round(4).to_string())
T.to_csv(f'{REPO}/resultados/test_results.csv')
p=res[('primary','0.15%')]; e=res[('ew_china','-')]
checks=dict(t_ew_ge_2=p['t_ew']>=2.0, cagr_gt_ew_and_0=(p['cagr']>e['cagr']) and (p['cagr']>0),
            mdd_not_worse_than_ew=p['mdd']>=e['mdd'], wins_ge_95_of_100_random=p['wins_vs_random']>=95)
verdict='PASSOU' if all(checks.values()) else 'NAO PASSOU'
print(checks,verdict,extra)
n_elig=elig[mm].sum(axis=1)
extra.update(eligible_min=int(n_elig.min()),eligible_max=int(n_elig.max()),eligible_first_day=int(n_elig.iloc[0]))
json.dump({'checks':{k:bool(v) for k,v in checks.items()},'verdict':verdict,'extra':extra,
           'results':{f'{a}|{b}':{k:float(v) for k,v in d.items()} for (a,b),d in res.items()},'rounds':ROUNDS},
          open(f'{REPO}/resultados/final.json','w'),indent=1)
