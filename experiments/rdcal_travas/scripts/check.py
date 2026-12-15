# Walk-forward S&P 500 predictions as experiments/rdcal_china/scripts/check_sp500.py, then the plan's check
import json
import os
import sys

HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0,f'{ROOT}/rdcal_china/scripts')
from common import *  # plan model (rdcal_china/preregistro.json), panel, walk_forward, simulate, stats

OUT=os.path.dirname(HERE)
A=pd.read_pickle('/tmp/rdcal_travas/panels.pkl'); U=pd.read_pickle('/tmp/rdcal_travas/universe.pkl'); cal=A['close'].index
X,y=panel(A,U)
pw=walk_forward(X,y,cal); pw.to_pickle('/tmp/rdcal_travas/pred_sp500.pkl')
mm=(cal>=T0)&(cal<=T1)
spy=A['close']['SPY'].pct_change(); ew=A['close'][U].pct_change().mean(axis=1)
bench={'spy':spy[mm],'ew':ew[mm]}
eq,tr=simulate(pw.unstack(),A,20,5,10,0.20,0.0015,T0,T1); o,_=stats(eq,tr,bench)
eq.to_pickle('/tmp/rdcal_travas/check_eq.pkl')
ic=rank_ic(pw[pw.index.get_level_values(0)>=T0-pd.Timedelta(days=5)],y); o['ic']=ic[ic.index>=cal[cal<T0][-1]].mean()
ref=json.load(open(f'{ROOT}/rdcal_china/resultados/check_sp500.json'))['this_run']
out=dict(universe=len(U),this_run={k:float(v) for k,v in o.items()},rdcal_china_run=ref,
         diff_cagr_points=100*(float(o['cagr'])-ref['cagr']),
         setup='plan model, walk-forward 2020-2026, simulate(topk=20,maxpos=5,maxdays=10,stop=0.20,cost=0.0015) from lib.py, 2020-01-02..2026-11-27')
print(json.dumps(out,indent=1))
json.dump(out,open(f'{OUT}/resultados/check.json','w'),indent=1)
