exec(open('/tmp/rdmulti/code/bt.py').read())
import json
def ix(a,b): return cal.searchsorted(pd.Timestamp(a)), cal.searchsorted(pd.Timestamp(b),'right')-1
P={'2010-2019':ix('2010-01-01','2019-12-31'),'2020-2026':ix('2020-01-01','2026-11-27'),'2010-2026':ix('2010-01-01','2026-11-27')}
GN=list(dict.fromkeys(GRP)); res={}
def fl(m): return {k:(None if v is None else (round(float(v),4) if not isinstance(v,str) else v)) for k,v in m.items()}
for nm,S,F,base_seed in [('R1_tendencia',R1S,R1F,1000),('R2_reversao',R2S,R2F,2000)]:
  res[nm]={}
  for lock in [True,False]:
    var='com_trava' if lock else 'sem_trava'; res[nm][var]={}
    for pn,(a,b) in P.items():
      e,tr,info=sim(S,F,a,b,lock=lock); m,d=metrics(e,tr,info)
      es,trs,infs=sim(S,F,a,b,stress=2,lock=lock); ms,_=metrics(es,trs,infs)
      m['cagr_estresse']=ms['cagr']; m['sharpe_estresse']=ms['sharpe']
      d['g']=[GRP[j] for j in d.j]; d['net']=d.pnl-d.cost-d.fund
      grp=d.groupby('g').agg(ops=('net','size'),lucro_liq_usd=('net','sum'),acerto=('net',lambda x:(x>0).mean())).reindex(GN).round(3)
      if pn!='2010-2026':
        rc=[]
        for i in range(100):
          Rr,Fr=rand_signals(S,base_seed+i,a,b); er,trr,ir=sim(Rr,Fr,a,b,lock=lock,keep_trades=True); rc.append(metrics(er,trr,ir)[0]['cagr'])
        rc=np.array(rc); m['aleat_vencidas']=int((m['cagr']>rc).sum()); m['aleat_cagr_mediana']=float(np.median(rc)); m['percentil']=float((rc<m['cagr']).mean()*100)
      res[nm][var][pn]=dict(m=fl(m),grupos=grp.reset_index().to_dict('records'))
      print(nm,var,pn,fl(m),flush=True)
spy=raw['SPY'][1]['adj']; ref={}
for pn,(a,b) in P.items():
  s=spy[(spy.index>=cal[a])&(spy.index<=cal[b])]; yrs=(s.index[-1]-s.index[0]).days/365.25; r=s.pct_change().dropna()
  ref[pn]=dict(cagr=round((s.iloc[-1]/s.iloc[0])**(1/yrs)-1,4),sharpe=round(r.mean()/r.std()*np.sqrt(252),3),mdd=round((s/s.cummax()-1).min(),4))
res['SPY']=ref; print(ref)
json.dump(res,open('/tmp/rdmulti/resultados.json','w'),indent=1,default=str)
