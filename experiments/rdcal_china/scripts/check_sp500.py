# Step 2: reproduce the S&P 500 calibrated result of experiments/rdcal before the China test
from common import *

A=pd.read_pickle('/tmp/rdcal_china/panels.pkl'); U=pd.read_pickle('/tmp/rdcal_china/universe.pkl'); cal=A['close'].index
X,y=panel(A,U)
pw=walk_forward(X,y,cal); pw.to_pickle('/tmp/rdcal_china/pred_sp500.pkl')
mm=(cal>=T0)&(cal<=T1)
spy=A['close']['SPY'].pct_change(); ew=A['close'][U].pct_change().mean(axis=1)
bench={'spy':spy[mm],'ew':ew[mm]}
eq,tr=simulate(pw.unstack(),A,20,5,10,0.20,0.0015,T0,T1); o,_=stats(eq,tr,bench)
ic=rank_ic(pw[pw.index.get_level_values(0)>=T0-pd.Timedelta(days=5)],y); o['ic']=ic[ic.index>=cal[cal<T0][-1]].mean()
ref=dict(cagr=0.3008981369975392,sharpe=0.7876230639265415,mdd=-0.6610077534092197,ic=0.015924209298103443,t_spy=1.5895634044359206,trades=1574)
out=dict(universe=len(U),this_run={k:float(v) for k,v in o.items()},earlier_run=ref,
         setup='plan model, walk-forward 2020-2026, simulate(topk=20,maxpos=5,maxdays=10,stop=0.20), cost 0.15%, 2020-01-02..2026-11-27')
print(json.dumps(out,indent=1))
json.dump(out,open(f'{REPO}/resultados/check_sp500.json','w'),indent=1)
