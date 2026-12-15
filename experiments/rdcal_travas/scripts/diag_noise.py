import sys; sys.path.insert(0,'/home/user/RD-Agent-Q-Lab/experiments/rdcal_china/scripts')
import numpy as np
import pandas as pd
from lib import *

A=pd.read_pickle('/tmp/rdcal_travas/panels.pkl'); pw=pd.read_pickle('/tmp/rdcal_travas/pred_sp500.pkl')
T0,T1=pd.Timestamp('2020-01-02'),pd.Timestamp('2026-11-27')
sd=pw.std(); print('pred std',sd)
for eps in [0.06]:
    out=[]
    for k in range(16):
        rng=np.random.default_rng(k); p=pw+rng.normal(0,eps*sd,len(pw))
        eq,tr=simulate(p.unstack(),A,20,5,10,0.20,0.0015,T0,T1); out.append(stats(eq,tr)[0]['cagr'])
    print(eps,np.round(out,3),np.mean(out),np.std(out),flush=True)
