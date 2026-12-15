# Cross-check: ea_sim with 20% slots, no caps, no locks, no financing should land near lib.simulate (the check)
import json
import os
import sys

import numpy as np
import pandas as pd
from ea_sim import metrics, sim

A=pd.read_pickle('/tmp/rdcal_travas/panels.pkl'); pw=pd.read_pickle('/tmp/rdcal_travas/pred_sp500.pkl')
dates=A['close'].index; S=pw.unstack().reindex(dates); cols=list(S.columns)
O,H,L,C=[A[k][cols].values for k in ('open','high','low','close')]
eq,tr,info,d=sim(dates,O,H,L,C,S.values,'A',0.0015,0.0,start='2020-01-02',end='2026-11-27',
                 rules=dict(risk_pct=0.05,risk_cap=1e9,margin_cap=1e9))
m=metrics(eq,tr,d,info); chk=pd.read_pickle('/tmp/rdcal_travas/check_eq.pkl')
r=dict(ea_sim_20pct_slots=dict(cagr=float(m['cagr']),mdd=m['mdd'],trades=m['trades'],hit=m['hit']),
       lib_check_cagr=float(chk.iloc[-1]**(252/len(chk))-1),corr_daily_returns=float(eq.pct_change().corr(chk.pct_change())))
print(json.dumps(r,indent=1))
