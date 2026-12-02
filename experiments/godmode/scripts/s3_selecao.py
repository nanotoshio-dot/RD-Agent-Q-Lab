# Step 3 of plano.json: the development cells and the selection. Uses only DEV_ML and DEV_MOM (and DEV_MOM_AFTER_2008
# as a sub-period of the DEV_MOM runs). Writes resultados/fatorial_dev.csv and resultados/selecao.json.
# No HOLDOUT number is computed here.
import itertools, json
import numpy as np, pandas as pd
from p_lib import *
SEL = PLAN['factors']['selectable_sizing']; DRAWS = list(range(1, 21))
FAM = {'ML': dict(signals=['ML', 'ML_ENS'], period='DEV_ML', default=dict(signal='ML', sizing='P5x8', exit='X1')),
       'MOM': dict(signals=['MOM_12_1'], period='DEV_MOM', default=dict(signal='MOM_12_1', sizing='P5x8', exit='X1'))}
VARS = {'base': dict(cost='base'), 'stress': dict(cost='stress'), 'base_nolot': dict(cost='base', lot_step=None)}

if __name__ == '__main__':
    load_env()
    for p in ('DEV_ML', 'DEV_MOM'): assert PERIODS[p][1] < PERIODS['HOLDOUT'][0]
    # ---- the family cells: every selectable cell x draws 1..20 x (base, stress, base without lots)
    tasks = []
    for fam, f in FAM.items():
        for sig in f['signals']:
            for d in DRAWS:
                runs = [run_spec(sz, ex, 'R0', tag=v, **kw) for sz in SEL for ex in EXIT for v, kw in VARS.items()]
                tasks.append(dict(signal=sig, universe='PIT', draw=d, period=f['period'], runs=runs, meta=dict(family=fam, step='cells')))
    cells, _ = run_tasks(tasks, label='family cells')

    def level_rule(fam):
        f = FAM[fam]; c = cells[cells.family == fam]
        fac = dict(signal=f['signals'], sizing=SEL, exit=list(EXIT))
        chosen = {}; detail = {}
        for k, levels in fac.items():
            others = [x for x in fac if x != k]; dflt = f['default'][k]
            det = dict(default=dflt, levels={})
            for tag in VARS:
                ct = c[c.tag == tag]
                det[f'marginal_sharpe_{tag}'] = {l: float(ct[ct[k] == l].sharpe.mean()) for l in levels}
            qual = []
            for l in levels:
                if l == dflt: continue
                d = {}
                for tag in VARS:
                    ct = c[c.tag == tag]
                    a = ct[ct[k] == l].set_index(others + ['draw']).sharpe; b = ct[ct[k] == dflt].set_index(others + ['draw']).sharpe
                    assert len(a) == len(b) and a.index.sort_values().equals(b.index.sort_values())
                    d[f'pairs_{tag}'] = int(len(a)); d[f'win_share_{tag}'] = float((a > b.reindex(a.index)).mean())
                    d[f'gain_{tag}'] = float(a.mean() - b.mean())
                d['a_gain_at_least_0.10'] = bool(d['gain_base'] >= 0.10)
                d['b_wins_at_least_70pct'] = bool(d['win_share_base'] >= 0.70)
                d['c_stress_not_below'] = bool(d['gain_stress'] >= 0)
                ok = d['a_gain_at_least_0.10'] and d['b_wins_at_least_70pct'] and d['c_stress_not_below']
                if k == 'sizing':
                    d['a_without_lots'] = bool(d['gain_base_nolot'] >= 0.10); d['b_without_lots'] = bool(d['win_share_base_nolot'] >= 0.70)
                    ok = ok and d['a_without_lots'] and d['b_without_lots']
                # CORRECAO.md, addition 4: how close each threshold was (less than 0.02 of Sharpe, or one matched pair)
                near = []
                for nm, tag in (('a', 'base'), ('b', 'base')) + ((('a_without_lots', 'base_nolot'), ('b_without_lots', 'base_nolot')) if k == 'sizing' else ()):
                    if nm.startswith('a'):
                        if abs(d[f'gain_{tag}'] - 0.10) < 0.02: near.append(dict(test=nm, value=d[f'gain_{tag}'], threshold=0.10, margin=d[f'gain_{tag}'] - 0.10))
                    else:
                        wins = int(round(d[f'win_share_{tag}'] * d[f'pairs_{tag}'])); need = int(np.ceil(0.70 * d[f'pairs_{tag}'] - 1e-9))
                        d[f'pairs_won_{tag}'] = wins; d[f'pairs_needed_{tag}'] = need
                        if abs(wins - need) <= 1: near.append(dict(test=nm, pairs_won=wins, pairs_needed=need, margin_pairs=wins - need))
                if abs(d['gain_stress']) < 0.02: near.append(dict(test='c', value=d['gain_stress'], threshold=0.0, margin=d['gain_stress']))
                d['close_calls'] = near
                d['qualifies'] = bool(ok); det['levels'][l] = d
                if ok: qual.append(l)
            chosen[k] = max(qual, key=lambda l: det['marginal_sharpe_base'][l]) if qual else dflt
            det['chosen'] = chosen[k]; detail[k] = det
        return chosen, detail

    out = dict(plan_sha256=__import__('hashlib').sha256(open(f'{EXP}/plano.json', 'rb').read()).hexdigest(),
               periods={k: PERIODS[k] for k in ('DEV_ML', 'DEV_MOM', 'DEV_MOM_AFTER_2008')}, draws='1..20', families={})
    P = {}
    for fam in FAM:
        P[fam], det = level_rule(fam)
        c = cells[(cells.family == fam)]
        tab = c.groupby(['signal', 'sizing', 'exit', 'tag'])[['sharpe', 'cagr', 'mdd']].mean().reset_index()
        out['families'][fam] = dict(period=FAM[fam]['period'], factors=det, cell=P[fam],
                                    cells_draw_averaged=tab.to_dict('records'))
        print(fam, 'cell:', P[fam], flush=True)

    # ---- regime overlay on P_MOM over DEV_MOM
    tasks = [dict(signal='MOM_12_1', universe='PIT', draw=d, period='DEV_MOM', meta=dict(family='MOM', step='regime_overlay'),
                  runs=[run_spec(P['MOM']['sizing'], P['MOM']['exit'], r, keep=True, tag='base') for r in REGIME]) for d in DRAWS]
    ov, eqs = run_tasks(tasks, label='regime overlay MOM')
    a0, a1 = PERIODS['DEV_MOM_AFTER_2008']
    ov['sharpe_after_2008'] = [sharpe(returns(e).loc[a0:a1]) for e in eqs]
    g = ov.groupby('regime')[['sharpe', 'mdd', 'cagr', 'sharpe_after_2008']].mean()
    reg = dict(on=dict(signal='MOM_12_1', **{k: P['MOM'][k] for k in ('sizing', 'exit')}), draw_averaged=g.to_dict('index'), levels={})
    qual = []
    for r in ('R1', 'R2'):
        d = dict(i_mdd_ratio=float(abs(g.mdd[r]) / abs(g.mdd['R0'])), ii_sharpe_gap=float(g.sharpe[r] - g.sharpe['R0']),
                 iii_sharpe_gap_after_2008=float(g.sharpe_after_2008[r] - g.sharpe_after_2008['R0']))
        d['i_ok'] = bool(d['i_mdd_ratio'] <= 0.80); d['ii_ok'] = bool(d['ii_sharpe_gap'] >= -0.05); d['iii_ok'] = bool(d['iii_sharpe_gap_after_2008'] >= -0.10)
        d['close_calls'] = [dict(test=nm, value=d[kk], threshold=th, margin=d[kk] - th) for nm, kk, th in
                            (('i', 'i_mdd_ratio', 0.80), ('ii', 'ii_sharpe_gap', -0.05), ('iii', 'iii_sharpe_gap_after_2008', -0.10)) if abs(d[kk] - th) < 0.02]
        d['qualifies'] = bool(d['i_ok'] and d['ii_ok'] and d['iii_ok']); reg['levels'][r] = d
        if d['qualifies']: qual.append(r)
    Rstar = max(qual, key=lambda r: g.sharpe[r]) if qual else None
    reg['R_star'] = Rstar; out['regime_overlay'] = reg
    F_MOM = dict(signal='MOM_12_1', sizing=P['MOM']['sizing'], exit=P['MOM']['exit'], regime=Rstar or 'R0')
    F_ML = dict(P['ML'], regime='R0')
    rows = [cells, ov.drop(columns=['sharpe_after_2008']).assign(sharpe_after_2008=ov.sharpe_after_2008)]
    if Rstar:
        tasks = [dict(signal=P['ML']['signal'], universe='PIT', draw=d, period='DEV_ML', meta=dict(family='ML', step='regime_overlay'),
                      runs=[run_spec(P['ML']['sizing'], P['ML']['exit'], r, tag='base') for r in ('R0', Rstar)]) for d in DRAWS]
        ovm, _ = run_tasks(tasks, label='regime overlay ML'); rows.append(ovm)
        gm = ovm.groupby('regime')[['sharpe', 'mdd', 'cagr']].mean()
        d = dict(draw_averaged=gm.to_dict('index'), sharpe_gap=float(gm.sharpe[Rstar] - gm.sharpe['R0']),
                 mdd_R_star=float(gm.mdd[Rstar]), mdd_R0=float(gm.mdd['R0']))
        d['adopts'] = bool(d['sharpe_gap'] >= -0.10 and abs(d['mdd_R_star']) <= abs(d['mdd_R0']))
        d['close_calls'] = [dict(test='sharpe_gap', value=d['sharpe_gap'], threshold=-0.10, margin=d['sharpe_gap'] + 0.10)] if abs(d['sharpe_gap'] + 0.10) < 0.02 else []
        out['regime_overlay']['ML'] = d
        if d['adopts']: F_ML['regime'] = Rstar
    else:
        out['regime_overlay']['ML'] = 'no R*: P_ML keeps R0'
    C0 = dict(signal='ML', sizing='P5x8', exit='X1', regime='R0')
    out['finalists'] = dict(F_ML=F_ML, F_MOM=F_MOM, C0=C0, F_ML_is_C0=bool(F_ML == C0))
    out['close_calls_note'] = ('each decision lists as close_calls the thresholds cleared or missed by less than 0.02 of Sharpe or by at most '
                               'one matched pair (for the drawdown ratio of the regime overlay, by less than 0.02); nothing here changes a rule')
    out['data'] = 'second run, after CORRECAO.md: the nine foreign series dropped, every member span screened, BK and MMC merged'
    keepc = ['family', 'step', 'signal', 'universe', 'period', 'sizing', 'exit', 'regime', 'cost', 'lot', 'tag', 'draw', 'sharpe', 'cagr', 'mdd',
             'vol', 'trades_year', 'mean_hold_sessions', 'cost_pct_year', 'fin_pct_year', 'mean_positions', 'invested', 'stale_exits',
             'skip_lot_too_small', 'skip_risk_cap', 'skip_margin_cap', 'skip_regime', 'sharpe_after_2008']
    pd.concat(rows, ignore_index=True)[keepc].to_csv(f'{RES}/fatorial_dev.csv', index=False, float_format='%.6f')
    json.dump(jd(out), open(f'{RES}/selecao.json', 'w'), indent=1)
    print(json.dumps(jd({k: v for k, v in out.items() if k != 'families'}), indent=1))
    for fam in FAM: print(fam, json.dumps(jd(out['families'][fam]['factors']), indent=1))
