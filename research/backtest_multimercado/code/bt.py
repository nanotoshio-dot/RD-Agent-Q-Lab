import numpy as np,pandas as pd,json,sys,time
raw=pd.read_pickle('/tmp/rdmulti/data/clean.pkl')
COST={'moedas_usd':1e-4,'moedas_cruzadas':2e-4,'indices_eua':2e-4,'indices_europa':2e-4,'indices_asia':2e-4,'energia':5e-4,'metais':8e-4,'cripto':25e-4,'acoes_tec':1e-3,'acoes_outras':1e-3}
FIN={'moedas_usd':.01,'moedas_cruzadas':.01,'indices_eua':.05,'indices_europa':.05,'indices_asia':.05,'energia':.05,'metais':.05,'cripto':.20,'acoes_tec':.05,'acoes_outras':.05}
LEV={'moedas_usd':30,'moedas_cruzadas':20,'indices_eua':20,'indices_europa':20,'indices_asia':20,'energia':10,'metais':10,'cripto':2,'acoes_tec':5,'acoes_outras':5}
assets=[t for t in raw if raw[t][0]!='ref']; GRP=[raw[t][0] for t in assets]
cal=sorted(set().union(*[raw[t][1].index for t in assets])); cal=pd.DatetimeIndex(cal); T=len(cal); N=len(assets)
def A(col): 
  M=np.full((T,N),np.nan)
  for j,t in enumerate(assets): M[cal.get_indexer(raw[t][1].index),j]=raw[t][1][col].values
  return M
O,H,L,C=A('open'),A('high'),A('low'),A('close')
def wilder(x,n):
  out=np.full(len(x),np.nan); v=x[~np.isnan(x)]
  if len(v)<n: return out
  idx=np.where(~np.isnan(x))[0]; a=np.nanmean(x[idx[:n]]); out[idx[n-1]]=a
  for i in idx[n:]: a=a+(x[i]-a)/n; out[i]=a
  return out
ATR=np.full((T,N),np.nan); R1S=np.zeros((T,N)); R1F=np.zeros((T,N)); R2S=np.zeros((T,N)); R2F=np.zeros((T,N)); VALID=np.zeros((T,N),bool)
for j,t in enumerate(assets):
  df=raw[t][1]; ix=cal.get_indexer(df.index); c,h,l=df.close,df.high,df.low
  tr=np.maximum(h-l,np.maximum((h-c.shift()).abs(),(l-c.shift()).abs())).to_numpy(copy=True); tr[0]=np.nan
  atr=wilder(tr,14); s50=c.rolling(50).mean().values; s200=c.rolling(200).mean().values
  hh=h.shift().rolling(20).max().values; ll=l.shift().rolling(20).min().values
  d=c.diff().to_numpy(copy=True); up=wilder(np.where(np.isnan(d),np.nan,np.maximum(d,0)),2); dn=wilder(np.where(np.isnan(d),np.nan,np.maximum(-d,0)),2)
  rsi=100-100/(1+up/np.where(dn==0,1e-12,dn)); cv=c.values
  ok=~np.isnan(atr)&~np.isnan(s200)&(atr>0); VALID[ix,j]=ok
  b=ok&(cv>hh)&(s50>s200); s=ok&(cv<ll)&(s50<s200)
  R1S[ix,j]=np.where(b,1,np.where(s,-1,0)); R1F[ix,j]=np.where(b,(cv-hh)/atr,np.where(s,(ll-cv)/atr,0))
  b=ok&(rsi<10)&(cv>s200); s=ok&(rsi>90)&(cv<s200)
  R2S[ix,j]=np.where(b,1,np.where(s,-1,0)); R2F[ix,j]=np.abs(rsi-50)*(b|s)
  ATR[ix,j]=atr
nextbar=np.full((T,N),-1)
for j in range(N):
  idx=np.where(~np.isnan(C[:,j]))[0]; nextbar[idx[:-1],j]=idx[1:]
gid={g:i for i,g in enumerate(dict.fromkeys(GRP))}; G=np.array([gid[g] for g in GRP])
CO=np.array([COST[g] for g in GRP]); FI=np.array([FIN[g] for g in GRP]); LV=np.array([LEV[g] for g in GRP])
days=np.diff(cal.values).astype('timedelta64[D]').astype(int)

def sim(S,F,t0,t1,stress=1.0,lock=True,keep_trades=True):
  """S,F: sinais (T,N); simula datas de sinal em [t0,t1] (indices), fecha tudo em t1."""
  co=CO*stress; fi=FI*stress
  cash=10000.0; pos={}  # j -> dict
  eq=np.full(T,np.nan); peak=10000.0; prev_eq=10000.0; block=False; locked=None; trades=[]; pend={}  # tday -> list
  disc_days=0; sig_days=0
  sigt=np.where((S!=0).any(1))[0]; sigt=set(sigt[(sigt>=t0)&(sigt<=t1)])
  def close(j,p,px,t):
    nonlocal cash
    pnl=p['n']*p['d']*(px/p['e']-1); c=0.5*co[j]*p['n']*px/p['e']
    cash+=pnl-c; p['cost']+=c
    if keep_trades: trades.append((p['t'],t,j,p['d'],pnl,p['cost'],p['fund'],p['risk']))
  for t in range(t0,T):
    if t>t1 and not pos: break
    # financiamento sobre posicoes abertas no fechamento anterior
    if t>t0 and pos:
      dd=days[t-1]
      for j,p in pos.items():
        px=p['last']; f=fi[j]/365*dd*p['n']*px/p['e']; cash-=f; p['fund']+=f
    # gaps na abertura
    for j in list(pos):
      p=pos[j]
      if np.isnan(O[t,j]): continue
      o=O[t,j]
      if (p['d']>0 and o<=p['sl']) or (p['d']<0 and o>=p['sl']) or (p['d']>0 and o>=p['tp']) or (p['d']<0 and o<=p['tp']):
        close(j,p,o,t); del pos[j]
    # entradas
    cand=pend.pop(t,[])
    if cand: sig_days+=1
    if cand:
      if block or locked is not None or t>t1+1: disc=len(cand)>0
      else:
        disc=False; E=cash+sum(p['n']*p['d']*(p['last']/p['e']-1) for p in pos.values())
        base=0.8*E; cand.sort(key=lambda x:-x[2])
        for (j,d,f,atr) in cand:
          o=O[t,j]; dist=2*atr; risk=0.02*base; n=risk/(dist/o)
          openrisk=sum(p['risk'] for p in pos.values()); marg=sum(p['n']*p['last']/p['e']/LV[k] for k,p in pos.items())
          ng=sum(1 for k in pos if G[k]==G[j])
          if j in pos or ng>=2 or openrisk+risk>0.10*base+1e-9 or marg+n/LV[j]>0.30*E+1e-9: disc=True; continue
          c=0.5*co[j]*n; cash-=c
          pos[j]=dict(t=t,d=d,e=o,sl=o-d*dist,tp=o+d*dist,n=n,risk=risk,cost=c,fund=0.0,last=o)
      if disc: disc_days+=1
    # intrabar
    for j in list(pos):
      p=pos[j]
      if np.isnan(H[t,j]): continue
      if p['d']>0:
        if L[t,j]<=p['sl']: close(j,p,p['sl'],t); del pos[j]; continue
        if H[t,j]>=p['tp']: close(j,p,p['tp'],t); del pos[j]; continue
      else:
        if H[t,j]>=p['sl']: close(j,p,p['sl'],t); del pos[j]; continue
        if L[t,j]<=p['tp']: close(j,p,p['tp'],t); del pos[j]; continue
      p['last']=C[t,j]
    if t>=t1:  # fim do periodo: fecha no ultimo fechamento disponivel
      for j in list(pos): close(j,pos[j],pos[j]['last'],t); del pos[j]
    E=cash+sum(p['n']*p['d']*(p['last']/p['e']-1) for p in pos.values()); eq[t]=E
    block = E<=prev_eq*0.96; prev_eq=E; peak=max(peak,E)
    if lock and locked is None and E<=peak*0.85:
      locked=t
      for j in list(pos): close(j,pos[j],pos[j]['last'],t); del pos[j]
      eq[t]=cash
    # sinais de hoje -> proxima abertura do ativo
    if t in sigt and t<=t1:
      for j in np.where(S[t]!=0)[0]:
        nb=nextbar[t,j]
        if nb>0: pend.setdefault(nb,[]).append((j,int(S[t,j]),F[t,j],ATR[t,j]))
    if t>=t1 and not pos: eq[t]=cash; break
  e=pd.Series(eq[t0:t+1],cal[t0:t+1]).ffill()
  return e,trades,dict(locked=None if locked is None else str(cal[locked].date()),disc_days=disc_days,sig_days=sig_days)

def metrics(e,trades,info,stress=1):
  yrs=(e.index[-1]-e.index[0]).days/365.25; cagr=(e.iloc[-1]/e.iloc[0])**(1/yrs)-1
  w=e[e.index.dayofweek<5]; r=w.pct_change().dropna(); sh=r.mean()/r.std()*np.sqrt(252) if r.std()>0 else 0
  mdd=(e/e.cummax()-1).min()
  tr=pd.DataFrame(trades,columns=['ti','to','j','d','pnl','cost','fund','risk'])
  m=dict(cagr=cagr,sharpe=sh,mdd=mdd,final=e.iloc[-1],n=len(tr),locked=info['locked'])
  if len(tr):
    net=tr.pnl-tr.cost-tr.fund; m['ops_mes']=len(tr)/(yrs*12); m['acerto']=(net>0).mean()
    R=tr.pnl.abs().mean(); c=(tr.cost+tr.fund).mean(); m['acerto_empate']=0.5+c/(2*R)
    m['pf']=net[net>0].sum()/-net[net<0].sum() if (net<0).any() else np.inf
    m['dias_medio']=float(np.mean((cal[tr.to.values]-cal[tr.ti.values]).days))
    m['custo_total']=float((tr.cost+tr.fund).sum())
  m['pct_dias_desc']=info['disc_days']/max(1,info['sig_days'])
  m['pct_dias_desc_cal']=info['disc_days']/len(e)
  return m,tr

def rand_signals(S,seed,t0,t1):
  rng=np.random.default_rng(seed); R=np.zeros_like(S); Fr=np.zeros_like(S)
  yr=cal.year.values
  for j in range(N):
    for y in np.unique(yr[t0:t1+1]):
      m=(yr==y); m[:t0]=False; m[t1+1:]=False
      k=int((S[m,j]!=0).sum())
      if k==0: continue
      pool=np.where(m&VALID[:,j])[0]
      if len(pool)==0: continue
      pick=rng.choice(pool,size=min(k,len(pool)),replace=False)
      R[pick,j]=rng.choice([-1,1],size=len(pick)); Fr[pick,j]=rng.random(len(pick))
  return R,Fr
