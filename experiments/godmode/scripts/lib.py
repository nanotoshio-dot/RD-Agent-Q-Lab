# Copy of experiments/rdcal_alvo8/scripts/lib.py, unchanged below this line (features, model fit, the simple simulator)
import numpy as np, pandas as pd, lightgbm as lgb
from scipy.stats import spearmanr

def load():
    A=pd.read_pickle('/tmp/rdcal_china/panels.pkl'); U=pd.read_pickle('/tmp/rdcal_china/universe.pkl')
    return A,U

def _lin(x,N):
    i=pd.DataFrame(np.repeat(np.arange(len(x),dtype=float)[:,None],x.shape[1],1),index=x.index,columns=x.columns)
    i=i.where(x.notna())
    r=lambda d:d.rolling(N,min_periods=N).mean()
    mx=r(x); mi=r(i); cov=r(x*i)-mx*mi; vi=(N*N-1)/12.0
    slope=cov/vi
    resi=x-(mx+slope*(N-1)/2.0)
    vx=x.rolling(N,min_periods=N).var(ddof=0)
    rsq=(cov**2)/(vi*vx)
    return resi,rsq.where(vx>1e-12)

def features(A,U,extra=False):
    o,h,l,c,v=[A[k][U] for k in ['open','high','low','close','volume']]
    R=lambda d,N:d.rolling(N,min_periods=N)
    F={}
    ret=c/c.shift(1)-1
    av=ret.abs()*v
    lv=np.log(v+1); lvr=np.log(v/v.shift(1)+1)
    for N in [5,10,20,60]:
        resi,rsq=_lin(c,N)
        if N in (5,10): F[f'RESI{N}']=resi/c
        F[f'RSQR{N}']=rsq
        F[f'CORR{N}']=R(c,N).corr(lv)
        if N in (5,10,60): F[f'CORD{N}']=R(ret,N).corr(lvr)
    for N in (5,60): F[f'WVMA{N}']=R(av,N).std()/(R(av,N).mean()+1e-12)
    F['KLEN']=(h-l)/o
    F['ROC60']=c.shift(60)/c
    F['VSTD5']=R(v,5).std()/(v+1e-12)
    F['STD5']=R(c,5).std()/c
    F['KLOW']=(np.minimum(o,c)-l)/o
    if extra:
        for N in (5,10,20,60,120): F[f'RET{N}']=c/c.shift(N)-1
        for N in (20,60): F[f'VOL{N}']=R(ret,N).std()
        F['DH52']=c/R(c,252).max()-1  # 252 full window
        F['VZ20']=(v-R(v,20).mean())/(R(v,20).std()+1e-12)
    for k in F: F[k]=F[k].replace([np.inf,-np.inf],np.nan)
    return F

def label(A,U,hz):
    c=A['close'][U]
    return c.shift(-(1+hz))/c.shift(-1)-1

def stack(F,cols=None):
    cols=cols or list(F)
    X=pd.concat({k:F[k].stack(future_stack=True) for k in cols},axis=1).astype('float32')
    X.index.names=['date','ticker']
    return X

class RZ:
    def fit(self,X):
        self.med=X.median(); self.mad=(X-self.med).abs().median()*1.4826+1e-12; return self
    def tr(self,X):
        return ((X-self.med)/self.mad).clip(-3,3).fillna(0).astype('float32')

def norm_label(y,kind):
    g=y.groupby(level='date')
    if kind=='z': return (y-g.transform('mean'))/(g.transform('std')+1e-12)
    return g.rank(pct=True)-0.5

def rank_ic(pred,raw):
    d=pd.DataFrame({'p':pred,'y':raw}).dropna()
    s=d.groupby(level='date').apply(lambda x: x['p'].rank().corr(x['y'].rank()) if len(x)>10 else np.nan)
    return s.dropna()

# ---------------- robot simulator ----------------
def simulate(scores,A,topk,maxpos,maxdays,stop,cost,start,end,maxbuys=10,rng=None,ex='open',lag=1,tdays=False):
    """scores: DataFrame date x ticker (signal known at close of date). Trading on next day.
    Conventions: list from close t; at open t+1 sell (prazo / saiu da lista), buy in rank order at open,
    stop intraday (gap: fill at open), mark at close. Cost half per side."""
    O=A['open'] if ex=='open' else A['close']; H=A['high']; L=A['low']; C=A['close']
    cols=list(scores.columns)
    O=O[cols].values; H=H[cols].values; L=L[cols].values; C=C[cols].ffill().values
    dates=A['close'].index; di={d:i for i,d in enumerate(dates)}
    S=scores.reindex(dates).values
    days=[i for i,d in enumerate(dates) if start<=d<=end]
    side=cost/2
    cash=1.0; pos={}  # j -> dict(sh, px, i0, d0, stop)
    eq=[]; trades=[]
    for i in days:
        s=S[i-lag]
        ok=~np.isnan(s)
        if rng is not None:
            s=np.where(ok,rng.random(len(s)),np.nan)
        idx=np.where(ok)[0]
        # stable: sort by ticker name asc then score desc -> columns are sorted, use stable sort on -s
        order=idx[np.argsort(-s[idx],kind='stable')][:topk]
        top=set(order.tolist())
        used=set()
        # opening: exits
        for j in list(pos):
            p=pos[j]; o=O[i,j]
            if np.isnan(o): continue
            cal=(i-p['i0']) if tdays else (dates[i]-dates[p['i0']]).days
            if cal>=maxdays or j not in top:
                cash+=p['sh']*o*(1-side); trades.append((p['px'],o,i-p['i0'],'exit')); used.add(j); del pos[j]
        # buys
        eqo=cash+sum(p['sh']*(O[i,j] if not np.isnan(O[i,j]) else C[i-1,j]) for j,p in pos.items())
        nb=0
        for j in order:
            if len(pos)>=maxpos or nb>=maxbuys: break
            if j in pos or j in used: continue
            o=O[i,j]
            if np.isnan(o) or o<=0: continue
            alloc=min(cash,eqo/maxpos)
            if alloc<=1e-9: break
            sh=alloc/(o*(1+side)); cash-=alloc
            pos[j]=dict(sh=sh,px=o,i0=i,stop=o*(1-stop)); nb+=1
        # stops intraday
        for j in list(pos):
            p=pos[j]; lo=L[i,j]
            if np.isnan(lo): continue
            if ex=='close' and p['i0']==i: continue
            if lo<=p['stop']:
                o=O[i,j]; fill=min(o,p['stop']) if p['i0']!=i else p['stop']
                cash+=p['sh']*fill*(1-side); trades.append((p['px'],fill,i-p['i0'],'stop')); del pos[j]
        eq.append(cash+sum(p['sh']*C[i,j] for j,p in pos.items()))
    eq=pd.Series(eq,index=dates[days])
    tr=pd.DataFrame(trades,columns=['buy','sell','days','why'])
    if len(tr): tr['net']=tr.sell*(1-side)/(tr.buy*(1+side))-1
    return eq,tr

def stats(eq,tr=None,bench=None):
    r=eq.pct_change().fillna(eq.iloc[0]-1)
    yrs=len(r)/252
    out=dict(cagr=eq.iloc[-1]**(1/yrs)-1, sharpe=r.mean()/r.std()*np.sqrt(252), mdd=(eq/eq.cummax()-1).min())
    if tr is not None and len(tr):
        out.update(trades=len(tr),trades_day=len(tr)/len(r),hit=(tr.net>0).mean(),hold=tr.days.mean())
    if bench is not None:
        for k,b in bench.items():
            x=(r-b.reindex(r.index)).dropna(); out['t_'+k]=x.mean()/x.std()*np.sqrt(len(x))
    return out,r

BASE=dict(objective='regression',colsample_bytree=0.8879,learning_rate=0.2,subsample=0.8789,lambda_l1=205.6999,
          lambda_l2=580.9768,max_depth=8,num_leaves=210,num_threads=4,verbosity=-1,seed=42,deterministic=True,force_col_wise=True)

def dsel(X,a,b):
    d=X.index.get_level_values('date'); return (d>=pd.Timestamp(a))&(d<=pd.Timestamp(b))

def fit_predict(X,yraw,ynorm_kind,params,tr,va,pred_range,rounds=1000,es=50,cal=None,hz=1,fixed_rounds=None):
    """tr,va: (start,end). Train dates purged: last 1+hz trading days before end of train dropped."""
    def purge(a,b):
        m=dsel(X,a,b)
        if cal is not None:
            ci=cal[cal<=pd.Timestamp(b)]
            m&=X.index.get_level_values('date')<=ci[-(1+hz)]
        return m
    mt=purge(*tr)&yraw.notna().values
    rz=RZ().fit(X[mt])
    Xt=rz.tr(X[mt]); yt=norm_label(yraw[mt],ynorm_kind)
    dt=lgb.Dataset(Xt.values,yt.values,free_raw_data=False)
    if fixed_rounds is None:
        mv=purge(*va)&yraw.notna().values
        Xv=rz.tr(X[mv]); yv=norm_label(yraw[mv],ynorm_kind)
        dv=lgb.Dataset(Xv.values,yv.values,reference=dt)
        m=lgb.train(params,dt,num_boost_round=rounds,valid_sets=[dv],valid_names=['valid'],
                    callbacks=[lgb.early_stopping(es,verbose=False)])
        bi=m.best_iteration
    else:
        m=lgb.train(params,dt,num_boost_round=fixed_rounds); bi=fixed_rounds
    mp=dsel(X,*pred_range)
    Xp=rz.tr(X[mp])
    pred=pd.Series(m.predict(Xp.values,num_iteration=bi),index=Xp.index)
    return pred,bi
