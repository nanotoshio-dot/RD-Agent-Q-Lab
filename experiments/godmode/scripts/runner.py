# Run a list of configurations of sim.py (or alloc.py) in parallel processes and save one tidy CSV.
#   from runner import load_env, run_configs
#   rows = run_configs(configs, 'out.csv', procs=4, curves_dir=None)
# A configuration is a dict:
#   id          any label (kept as a column)
#   signal      a name in /tmp/godmode/signals.pkl (ML, ML_ENS, ML_ATUAL, MOM_12_1), a block name of signals.block
#               (RET63, VOL20, MOM_126_21, ...), or dict(weights={...}, how='z'|'rank'|'raw') for signals.make_score
#   universe    None (the signal as it is), 'PIT', 'ATUAL' or 'NEGOCIAVEL': scores outside the mask become NaN,
#               so ranks count only the shares of that universe
#   start, end  first and last session of the run
#   scenario    'A', 'B' or 'C' (default 'A')
#   round_trip, fin      costs (fin is the flat yearly rate; rules['fin_markup'] switches to rf + markup)
#   rules       the rules dict of sim.sim
#   regime      None, 'SMA200_ON' or 'SMA10M_ON' (rules['regime_mode'] says what happens when it is off)
#   lots        True to pass the nominal opens (needed when rules['lot_step'] is set; set automatically)
# For alloc.py: kind='alloc', assets=[...], weights=DataFrame (date x asset, decided at the close), plus round_trip,
# fin, fin_markup, min_units, account_start, rebalance_band, start, end.
# Each row of the CSV holds the configuration (rules flattened as rule_<name>) and the metrics.
import os, sys, json, time
import numpy as np, pandas as pd
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sim as SIM, alloc as ALLOC, signals as SG
ENV = {}; CACHE = {}


def load_env(extra_signals=None):
    """Load panels, universes, signals, regimes and the risk-free rate once (before the pool forks)."""
    if ENV: return ENV
    A, U, rf = SG.load(); cols = U['stock_cols']; W = SG.W
    ENV.update(A=A, U=U, cols=cols, dates=A['close'].index, rf=rf.values.astype(float),
               O=A['open'][cols].values, H=A['high'][cols].values, L=A['low'][cols].values, C=A['close'][cols].values,
               NO=A['nominal_open'][cols].values,
               signals=pd.read_pickle(f'{W}/signals.pkl') if os.path.exists(f'{W}/signals.pkl') else {},
               regimes=pd.read_pickle(f'{W}/regimes.pkl') if os.path.exists(f'{W}/regimes.pkl') else SG.regimes(A))
    if extra_signals: ENV['signals'].update(extra_signals)
    return ENV


def scores(signal, universe):
    """(S array, prep(S)) for a signal and a universe, cached in each process."""
    key = json.dumps([signal, universe], sort_keys=True, default=str)
    if key not in CACHE:
        E = ENV; mask = None if universe is None else E['U'][universe]
        if isinstance(signal, dict):
            x = SG.make_score(E['A'], signal['weights'], mask if mask is not None else None, signal.get('how', 'z'), extra=E['signals'])
            x = x.reindex(columns=E['cols'])
        else:
            x = E['signals'][signal] if signal in E['signals'] else SG.block(E['A'], signal, E['cols'])
            x = x.reindex(index=E['dates'], columns=E['cols'])
            if mask is not None: x = x.where(mask)
        S = x.values.astype(float)
        CACHE[key] = (S, SIM.prep(S))
    return CACHE[key]


def flat(cfg):
    row = {k: (json.dumps(v, sort_keys=True) if isinstance(v, (dict, list)) else v) for k, v in cfg.items()
           if k not in ('rules', 'weights', 'save_curve')}
    row.update({'rule_' + k: v for k, v in (cfg.get('rules') or {}).items()})
    return row


def run_one(cfg):
    E = ENV; t0 = time.time()
    if cfg.get('kind') == 'alloc':
        a = cfg['assets']; A = E['A']; Wt = cfg['weights'].reindex(index=E['dates'], columns=a).values.astype(float)
        eq, tr, info, d = ALLOC.alloc(E['dates'], A['open'][a].values, A['close'][a].values, Wt,
                                      round_trip=cfg.get('round_trip', 0.0), fin=cfg.get('fin', 0.0), start=cfg['start'],
                                      end=cfg['end'], NO=A['nominal_open'][a].values, min_units=cfg.get('min_units'),
                                      account_start=cfg.get('account_start', 1000.0), rebalance_band=cfg.get('rebalance_band', 0.0),
                                      fin_markup=cfg.get('fin_markup'), rf=E['rf'])
        m = ALLOC.stats(eq); m.update(financing_paid=info['financing_paid'], costs_paid=info['costs_paid'], trades=info['trades'],
                                      mean_invested_fraction=float(d.invested.mean()), turnover=float(d.turnover.sum()))
    else:
        S, pre = scores(cfg['signal'], cfg.get('universe'))
        rules = cfg.get('rules') or {}
        reg = E['regimes'][cfg['regime']].values if cfg.get('regime') else None
        eq, tr, info, d = SIM.sim(E['dates'], E['O'], E['H'], E['L'], E['C'], S, cfg.get('scenario', 'A'),
                                  cfg.get('round_trip', 0.0), cfg.get('fin', 0.0), start=cfg['start'], end=cfg['end'],
                                  rules=rules, NO=E['NO'], regime=reg, rf=E['rf'], pre=pre)
        m = SIM.metrics(eq, tr, d, info)
    row = flat(cfg)
    for k, v in m.items():
        if isinstance(v, dict):
            row.update({f'{k}_{kk}': vv for kk, vv in v.items()})
        elif isinstance(v, list): row[k] = '; '.join(map(str, v))
        else: row[k] = v
    row['seconds'] = round(time.time() - t0, 3)
    return row, (eq if cfg.get('save_curve') else None)


def run_configs(configs, out_csv=None, procs=4, curves_dir=None, chunksize=4):
    load_env()
    if procs > 1 and len(configs) > 1:
        with Pool(procs) as p: res = p.map(run_one, configs, chunksize=chunksize)
    else:
        res = [run_one(c) for c in configs]
    rows = pd.DataFrame([r for r, _ in res])
    if out_csv: rows.to_csv(out_csv, index=False)
    if curves_dir:
        os.makedirs(curves_dir, exist_ok=True)
        cv = {str(c['id']): e for c, (_, e) in zip(configs, res) if e is not None}
        if cv: pd.DataFrame(cv).to_csv(f'{curves_dir}/curvas.csv', float_format='%.6f', index_label='date')
    return rows
