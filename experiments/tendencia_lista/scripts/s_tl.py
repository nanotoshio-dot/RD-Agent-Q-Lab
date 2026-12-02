# Step 3 of plano.json: candidates, benchmarks, nulls, bootstrap and criteria in both periods, then the information-only
# parts. Reads /tmp/tendencia_lista/painel.pkl (dados_tl.py) and dados/taxas.csv; writes resultados/.
import os, sys, json, time
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); EXP = os.path.dirname(HERE); sys.path.insert(0, HERE)
import tl_sim as S
PLAN = json.load(open(f'{EXP}/plano.json')); WORK = '/tmp/tendencia_lista'; RES = f'{EXP}/resultados'
N_NULL = int(os.environ.get('TL_NULLS', 200)); N_BOOT = int(os.environ.get('TL_BOOT', 5000)); BOOT_SEED = 20261202   # env: dry runs of the code only
TABS = ['FX', 'IDX', 'OUT']; MODES = ['LS', 'LF']; PERS = ['P1', 'P2']
CANDS = [f'{t}_{m}' for t in TABS + ['ALL'] for m in MODES]
P = pd.read_pickle(f'{WORK}/painel.pkl'); CAL = P['cal']; T = len(CAL); MK = P['mk']
TX = pd.read_csv(f'{EXP}/dados/taxas.csv', index_col=0)
CD = np.concatenate([[1], np.diff(CAL.values).astype('timedelta64[D]').astype(int)]).astype(float)
_mon = pd.Index(CAL.strftime('%Y-%m')).map(lambda m: m if m >= TX.index[0] else TX.index[0])
RATE = {c: TX[c].reindex(_mon).values / 100 for c in TX.columns}          # decimal a year, on the calendar
NAMES = {t: list(PLAN['markets'][t]['yahoo']) for t in TABS}
MKT = PLAN['markets']


def ix(d, side='left'): return int(CAL.searchsorted(pd.Timestamp(d), side=side))


WIN = {p: (ix(PLAN['periods'][p][0]), ix(PLAN['periods'][p][1], 'right') - 1) for p in PERS}


def years(i0, i1): return (CAL[i1] - CAL[i0 - 1]).days / 365.25


def prepare(cost='base', sig='ma200', fx_zero_diff=False, idx_cash=False, crypto_f=None, no_markup=False):
    """Arrays [T, M] of every tab under one cost set and one signal definition."""
    C = dict(PLAN['costs'][cost]); rt = C['round_trip']
    if crypto_f: C['f_long'], C['f_short'] = crypto_f
    if no_markup: C.update(m_fx=0.0, m_idx=0.0, m_com=0.0, f_long=0.0, f_short=0.0)
    need = 300 if sig == 'ma300' else 260
    D = {}
    for tab in TABS:
        nm = NAMES[tab]; M = len(nm)
        pr = np.zeros((T, M)); rl = np.zeros((T, M)); rs = np.zeros((T, M)); can = np.zeros((T, M), bool)
        sg = np.full((T, M), np.nan); vol = np.full((T, M), np.nan); ready = np.zeros((T, M), bool); hrt = np.zeros(M)
        for j, n in enumerate(nm):
            m = MK[n]; px = m['px'].values; p = np.nan_to_num(m['px'].pct_change().values, nan=0.0)
            pr[:, j] = p; can[:, j] = m['own'].values; ready[:, j] = S.ready_flags(m['own'].values, need)
            sg[:, j] = {'ma200': lambda: S.signal_ma(px, 200), 'ma100': lambda: S.signal_ma(px, 100), 'ma300': lambda: S.signal_ma(px, 300),
                        'mom252': lambda: S.signal_mom(px, 252)}[sig]()
            v = m['px'].pct_change().values; vol[:, j] = S.vol_ann(v, 60)
            if tab == 'FX':
                rb, rq = RATE[n[:3]], RATE[n[3:]]
                if fx_zero_diff: rb = rq = np.zeros(T)
                rl[:, j], rs[:, j] = S.fx_returns(p, rb, rq, CD, C['m_fx']); hrt[j] = rt['FX'] / 2
            elif tab == 'IDX':
                dy = MKT['IDX']['dividend_yield_a_year'][n]; rloc = RATE[MKT['IDX']['rate_currency'][n]]
                if idx_cash: rl[:, j], rs[:, j] = S.idx_cash_returns(p, dy, rloc, CD, 0.0 if no_markup else 0.037)
                else: rl[:, j], rs[:, j] = S.idx_returns(p, dy, rloc, CD, C['m_idx'])
                hrt[j] = rt['IDX'] / 2
            elif m['kind'] == 'OUT_fund':
                fee = MKT['OUT']['fund_fee_a_year'][MKT['OUT']['yahoo'][n]]
                rl[:, j], rs[:, j] = S.fund_returns(p, fee, RATE['USD'], CD, C['m_com']); hrt[j] = rt['OUT_fund'] / 2
            else:
                rl[:, j], rs[:, j] = S.crypto_returns(p, CD, C['f_long'], C['f_short']); hrt[j] = rt['OUT_crypto'] / 2
        D[tab] = dict(names=nm, pr=pr, rl=rl, rs=rs, can=can, sig=sg, vol=vol, ready=ready, hrt=hrt)
    return D


def start_of(D, tab, per):
    """First session of the period with at least 3 ready markets in the tab."""
    a, b = WIN[per]; ok = np.where(D[tab]['ready'][a:b + 1].sum(axis=1) >= 3)[0]
    return a + int(ok[0])


def tab_targets(d, mode, sig=None):
    sg = d['sig'] if sig is None else sig
    size = S.targets(np.ones_like(d['vol']), d['vol'], d['ready'], 'BH')
    pos = {'LS': sg, 'LF': np.maximum(sg, 0.0), 'BH': np.ones_like(sg)}[mode]
    return np.where(d['ready'] & np.isfinite(pos), pos, 0.0) * size


def run_all(D, modes=('LS', 'LF', 'BH'), delay=1, detail=False):
    """Daily returns [T] of every tab and of ALL, per mode and period. With detail, also held weights and trades per tab."""
    R = {}; DET = {}; ST = {}
    for per in PERS:
        i1 = WIN[per][1]; st = {t: start_of(D, t, per) for t in TABS}; st['ALL'] = min(st.values()); ST[per] = st
        for mode in modes:
            rs_ = []
            for t in TABS:
                d = D[t]; out = S.simulate(tab_targets(d, mode), d['rl'], d['rs'], d['pr'], d['can'], d['hrt'], st[t], i1, delay=delay, detail=detail)
                if detail: DET[(t, mode, per)] = out[1:]; out = out[0]
                R[(f'{t}_{mode}', per)] = out; rs_.append(out)
            R[(f'ALL_{mode}', per)] = S.combine_all(rs_, [st[t] for t in TABS])
    return R, ST, DET


def jd(o):
    if isinstance(o, dict): return {str(k): jd(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [jd(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not np.isfinite(o) else round(float(o), 6)
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.bool_): return bool(o)
    return o


def full_stats(r, i0, i1, k=1.0):
    w = r[i0:i1 + 1]; y = years(i0, i1); u = S.stats(w, y); s = S.stats(k * w, y); ms, _ = S.month_stats(k * w, CAL[i0:i1 + 1])
    return dict(unscaled=u, scaled=s, monthly_scaled=ms, k=k, start=str(CAL[i0].date()), end=str(CAL[i1].date()), years=y)


def bench_curves():
    c = pd.read_csv(f'{os.path.dirname(EXP)}/godmode_ls/resultados/curvas_ls.csv', parse_dates=['date'])
    out = {}
    for per, lab in (('P1', 'P1_MOM_IDX'), ('P2', 'P2')):
        g = c[c.period == lab].set_index('date')[['IDX_FUT', 'T1']]
        out[per] = g.pct_change().iloc[1:], g.index[0]
    return out


def main():
    t0 = time.time(); OUT = dict(plan=PLAN['name'], plan_sha256='a28f06c50599cbe1f2aff9116803829103afd74212228d72182ba148d2883feb',
                                 nulls=N_NULL, bootstrap=dict(kind='stationary', mean_block=20, resamples=N_BOOT, seed=BOOT_SEED))
    DB = prepare('base'); DS = prepare('stress'); D0 = prepare('base', no_markup=True)
    RB, ST, DET = run_all(DB, detail=True); RSt, _, _ = run_all(DS)
    OUT['tab_start'] = {p: {t: str(CAL[i].date()) for t, i in ST[p].items()} for p in PERS}
    OUT['ready_from'] = {n: str(CAL[np.argmax(DB[t]['ready'][:, j])].date()) for t in TABS for j, n in enumerate(NAMES[t])}
    ROWS = [n for n in CANDS] + [f'BH_{t}' for t in TABS + ['ALL']]
    tabof = lambda c: c.rsplit('_', 1)[0] if not c.startswith('BH_') else c[3:]
    for d_ in (RB, RSt):                                             # BH rows are named BH_<tab>
        for (c, per) in list(d_):
            if c.endswith('_BH'): d_[(f'BH_{c[:-3]}', per)] = d_.pop((c, per))
    K = {c: S.scale_k(RB[(c, 'P1')][ST['P1'][tabof(c)]:WIN['P1'][1] + 1]) for c in ROWS}
    OUT['k'] = K

    # ---- statistics of every candidate and BH, both periods, both cost sets
    RESU = {}
    for c in ROWS:
        for per in PERS:
            i0, i1 = ST[per][tabof(c)], WIN[per][1]
            RESU[(c, per)] = dict(base=full_stats(RB[(c, per)], i0, i1, K[c]), stress=full_stats(RSt[(c, per)], i0, i1, K[c]))

    # ---- trades, exposure, costs, financing and the two legs (base cost), per tab then ALL
    LEG = {}; MKROWS = []
    for per in PERS:
        i1 = WIN[per][1]
        for mode in ('LS', 'LF', 'BH'):
            parts = {}
            for t in TABS:
                d = DB[t]; d0 = D0[t]; held, traded = DET[(t, mode, per)]; i0 = ST[per][t]; y = years(i0, i1)
                lw = np.maximum(held, 0); sw = np.maximum(-held, 0)
                pl_long = lw * d['rl']; pl_short = sw * d['rs']; cost = traded * d['hrt']
                after = np.vstack([held[1:], held[-1:]]); side = np.where(after != 0, np.sign(after), np.sign(held))
                c_long = np.where(side > 0, cost, 0.0); c_short = np.where(side < 0, cost, 0.0)
                charges = -(lw * (d['rl'] - d0['rl']) + sw * (d['rs'] - d0['rs']))             # markups and crypto financing paid
                carry = lw * (d0['rl'] - d['pr']) + sw * (d0['rs'] + d['pr'])                  # interest difference, dividends less interest
                parts[t] = dict(long=(pl_long - c_long).sum(1), short=(pl_short - c_short).sum(1), cost=cost.sum(1), charges=charges.sum(1),
                                carry=carry.sum(1), gross=np.abs(held).sum(1), glong=lw.sum(1), gshort=sw.sum(1), ntr=(traded > 1e-12).sum(1).astype(float))
                LEG[(f'{t}_{mode}', per)] = {k: float(v[i0:i1 + 1].sum() / y) if k not in ('gross', 'glong', 'gshort') else float(v[i0:i1 + 1].mean())
                                             for k, v in parts[t].items()}
                if mode != 'BH':
                    for j, n in enumerate(d['names']):
                        MKROWS.append(dict(market=n, tab=t, period=per, mode=mode, ready_in_period=bool(d['ready'][i0:i1 + 1, j].any()),
                                           contribution_year=float((pl_long[i0:i1 + 1, j] + pl_short[i0:i1 + 1, j] - cost[i0:i1 + 1, j]).sum() / y),
                                           contribution_long_year=float((pl_long - c_long)[i0:i1 + 1, j].sum() / y),
                                           contribution_short_year=float((pl_short - c_short)[i0:i1 + 1, j].sum() / y),
                                           share_time_long=float((held[i0:i1 + 1, j] > 0).mean()), share_time_short=float((held[i0:i1 + 1, j] < 0).mean()),
                                           mean_abs_weight=float(np.abs(held[i0:i1 + 1, j]).mean())))
            i0 = ST[per]['ALL']; y = years(i0, i1); starts = [ST[per][t] for t in TABS]
            LEG[(f'ALL_{mode}', per)] = {}
            for k in parts['FX']:
                v = S.combine_all([parts[t][k] for t in TABS], starts)[i0:i1 + 1]
                LEG[(f'ALL_{mode}', per)][k] = float(v.mean()) if k in ('gross', 'glong', 'gshort') else float(v.sum() / y)
    for (c, per), v in LEG.items():
        key = c if c in CANDS else 'BH_' + c[:-3]
        RESU[(key, per)]['base'].update(trades_year=v['ntr'], mean_gross_exposure=v['gross'], mean_long_exposure=v['glong'], mean_short_exposure=v['gshort'],
                                        trade_costs_pct_year=v['cost'], charges_paid_pct_year=v['charges'], carry_received_pct_year=v['carry'],
                                        long_legs_return_year=v['long'], short_legs_return_year=v['short'])

    # ---- NULL: every market's signal series rotated in time; LS and LF share the rotations
    i2004 = ix('2004-01-01'); first = {t: [max(i2004, int(np.argmax(DB[t]['ready'][:, j]))) for j in range(len(NAMES[t]))] for t in TABS}
    SH = np.zeros((N_NULL, sum(len(NAMES[t]) for t in TABS)), int)
    sgn = {t: np.repeat(DB[t]['sig'][None], N_NULL, axis=0) for t in TABS}
    for k in range(N_NULL):
        rng = np.random.default_rng(9000 + k); q = 0
        for t in TABS:
            for j in range(len(NAMES[t])):
                sh = S.null_shift(rng, T - first[t][j]); SH[k, q] = sh; q += 1
                sgn[t][k, :, j] = S.rotate(DB[t]['sig'][:, j], first[t][j], sh)
    NULL = {}
    for per in PERS:
        i1 = WIN[per][1]
        for mode in MODES:
            rs_ = []
            for t in TABS:
                d = DB[t]; size = S.targets(np.ones_like(d['vol']), d['vol'], d['ready'], 'BH')
                pos = sgn[t] if mode == 'LS' else np.maximum(sgn[t], 0.0)
                tg = np.where(d['ready'] & np.isfinite(pos), pos, 0.0) * size
                r = S.simulate(tg, d['rl'], d['rs'], d['pr'], d['can'], d['hrt'], ST[per][t], i1); rs_.append(r)
                NULL[(f'{t}_{mode}', per)] = S.sharpe(r[:, ST[per][t]:i1 + 1])
            ra = S.combine_all(rs_, [ST[per][t] for t in TABS]); NULL[(f'ALL_{mode}', per)] = S.sharpe(ra[:, ST[per]['ALL']:i1 + 1])
        print('null', per, round(time.time() - t0), 's', flush=True)
    del sgn
    for c in CANDS:
        for per in PERS:
            sh = RESU[(c, per)]['base']['unscaled']['sharpe']; nl = NULL[(c, per)]
            RESU[(c, per)]['null'] = dict(p90=float(np.percentile(nl, 90)), median=float(np.median(nl)), mean=float(nl.mean()), p10=float(np.percentile(nl, 10)),
                                          share_of_null_below=float((nl < sh).mean()))

    # ---- benchmarks from godmode_ls, the mix with the index, the bootstrap
    BC = bench_curves(); BEN = {}
    for per in PERS:
        rb, base = BC[per]; y = (rb.index[-1] - base).days / 365.25
        for b in ('IDX_FUT', 'T1'):
            ms, _ = S.month_stats(rb[b].values, rb.index); u = S.stats(rb[b].values, y)
            BEN[(b, per)] = dict(base=dict(unscaled=u, scaled=u, monthly_scaled=ms, k=1.0, start=str(rb.index[0].date()), end=str(rb.index[-1].date()), years=y))
    MIX = {}
    for c in CANDS:
        ratio = None
        for per in PERS:
            rb, base = BC[per]; i0, i1 = ST[per][tabof(c)], WIN[per][1]
            sess = rb.index[rb.index >= CAL[i0]]; ri = rb.IDX_FUT.reindex(sess).values
            rc = S.compound_on(RB[(c, per)][i0:i1 + 1], CAL[i0:i1 + 1], sess).values
            if per == 'P1': ratio = S.mix_ratio(ri, rc)
            m = S.mix(ri, rc, ratio); y = (sess[-1] - (CAL[i0 - 1])).days / 365.25
            sm = S.stats(m, y); si = S.stats(ri, y)
            idx = S.stationary_idx(len(sess), N_BOOT, 20, np.random.default_rng(BOOT_SEED))
            dif = S.sharpe(m[idx]) - S.sharpe(ri[idx])
            MIX[(c, per)] = dict(ratio=ratio, window=[str(sess[0].date()), str(sess[-1].date())], sessions=len(sess), mix=sm, idx_fut_same_window=si,
                                 candidate_sharpe_on_index_sessions=float(S.sharpe(rc)), correlation_with_idx_fut=float(np.corrcoef(ri, rc)[0, 1]),
                                 boot_share_mix_higher_sharpe=float((dif > 0).mean()), boot_mean_difference=float(dif.mean()))
        print('mix', c, round(time.time() - t0), 's', flush=True)

    # ---- criteria and verdicts
    CRIT = {}
    for c in CANDS:
        g = lambda per, cost, k: RESU[(c, per)][cost]['unscaled'][k]
        n1 = {p: bool(g(p, 'base', 'ann_return') > 0 and g(p, 'base', 'sharpe') >= 0.30) for p in PERS}
        n2 = {p: bool(g(p, 'stress', 'ann_return') > 0) for p in PERS}
        n3 = {p: bool(g(p, 'base', 'sharpe') >= RESU[(c, p)]['null']['p90']) for p in PERS}
        n4 = {p: bool(MIX[(c, p)]['mix']['sharpe'] > MIX[(c, p)]['idx_fut_same_window']['sharpe'] and
                      abs(MIX[(c, p)]['mix']['max_drawdown']) < abs(MIX[(c, p)]['idx_fut_same_window']['max_drawdown'])) for p in PERS}
        b2 = MIX[(c, 'P2')]['boot_share_mix_higher_sharpe']
        n6 = {p: bool(g(p, 'base', 'sharpe') > MIX[(c, p)]['idx_fut_same_window']['sharpe']) for p in PERS}
        n6b = {p: bool(MIX[(c, p)]['candidate_sharpe_on_index_sessions'] > MIX[(c, p)]['idx_fut_same_window']['sharpe']) for p in PERS}
        K_ = dict(N1=dict(by_period=n1, holds=all(n1.values())), N2=dict(by_period=n2, holds=all(n2.values())), N3=dict(by_period=n3, holds=all(n3.values())),
                  N4=dict(by_period=n4, holds=all(n4.values())),
                  N5=dict(P2=b2, P1_reported=MIX[(c, 'P1')]['boot_share_mix_higher_sharpe'], holds=bool(b2 >= 0.80), indicative=bool(0.70 <= b2 < 0.80)),
                  N6_alone=dict(by_period=n6, holds=all(n6.values()), same_answer_on_index_sessions=bool(n6 == n6b)))
        n14 = all(K_[k]['holds'] for k in ('N1', 'N2', 'N3', 'N4'))
        if n14 and K_['N5']['holds'] and K_['N6_alone']['holds']: v = 'PASSA_SOZINHA'
        elif n14 and K_['N5']['holds']: v = 'PASSA_COMO_COMPLEMENTO'
        elif n14 and K_['N5']['indicative']: v = 'INDICATIVO'
        else: v = 'NAO_PASSA'
        K_['failed'] = [k for k in ('N1', 'N2', 'N3', 'N4', 'N5', 'N6_alone') if not K_[k]['holds']]
        K_['verdict'] = v; CRIT[c] = K_
    SELL = {}
    for t in TABS + ['ALL']:
        hi = {p: bool(RESU[(f'{t}_LS', p)]['base']['unscaled']['sharpe'] > RESU[(f'{t}_LF', p)]['base']['unscaled']['sharpe']) for p in PERS}
        SELL[t] = dict(LS_sharpe_higher=hi, answer={2: 'helped', 0: 'hurt', 1: 'mixed'}[sum(hi.values())],
                       sharpe={p: dict(LS=RESU[(f'{t}_LS', p)]['base']['unscaled']['sharpe'], LF=RESU[(f'{t}_LF', p)]['base']['unscaled']['sharpe']) for p in PERS},
                       legs_unscaled_pct_year={p: dict(long=LEG[(f'{t}_LS', p)]['long'], short=LEG[(f'{t}_LS', p)]['short']) for p in PERS},
                       legs_scaled_pct_year={p: dict(long=K[f'{t}_LS'] * LEG[(f'{t}_LS', p)]['long'], short=K[f'{t}_LS'] * LEG[(f'{t}_LS', p)]['short']) for p in PERS})

    # ---- information only
    INFO = {}

    def short_stats(R_, ST_, cands=CANDS):
        o = {}
        for c in cands:
            for per in PERS:
                i0, i1 = ST_[per][tabof(c)], WIN[per][1]; w = R_[(c, per)][i0:i1 + 1]; y = years(i0, i1)
                u = S.stats(w, y); s = S.stats(K[c] * w, y)
                o[f'{c}|{per}'] = dict(sharpe=u['sharpe'], ann_return_scaled=s['ann_return'], ann_return_unscaled=u['ann_return'], max_drawdown_scaled=s['max_drawdown'])
        return o
    # each market on its own
    alone = {}
    for per in PERS:
        a, i1 = WIN[per]
        for t in TABS:
            d = DB[t]
            for j, n in enumerate(d['names']):
                rd = d['ready'][a:i1 + 1, j]
                if not rd.any(): continue
                i0 = a + int(np.argmax(rd)); y = years(i0, i1)
                one = dict(vol=d['vol'][:, [j]], ready=d['ready'][:, [j]], sig=d['sig'][:, [j]])
                for mode in MODES:
                    r = S.simulate(tab_targets(one, mode), d['rl'][:, [j]], d['rs'][:, [j]], d['pr'][:, [j]], d['can'][:, [j]], d['hrt'][[j]], i0, i1)
                    st = S.stats(r[i0:i1 + 1], y); alone[(n, per, mode)] = dict(ann=st['ann_return'], sharpe=st['sharpe'], start=str(CAL[i0].date()))
    for row in MKROWS:
        a_ = alone.get((row['market'], row['period'], row['mode']))
        row.update(alone_ann_return=a_['ann'] if a_ else np.nan, alone_sharpe=a_['sharpe'] if a_ else np.nan, alone_start=a_['start'] if a_ else '')
    for sig in ('ma100', 'ma300', 'mom252'):
        Dv = prepare('base', sig=sig); Rv, STv, _ = run_all(Dv, modes=MODES); INFO[f'signal_{sig}'] = short_stats(Rv, STv)
    Rv, STv, _ = run_all(DB, modes=MODES, delay=0); INFO['no_delay'] = short_stats(Rv, STv)
    Rv, STv, _ = run_all(prepare('base', fx_zero_diff=True), modes=MODES); INFO['fx_rate_difference_zero'] = short_stats(Rv, STv, ['FX_LS', 'FX_LF', 'ALL_LS', 'ALL_LF'])
    Rv, STv, _ = run_all(prepare('base', idx_cash=True), modes=MODES); INFO['idx_cash_cfd'] = short_stats(Rv, STv, ['IDX_LS', 'IDX_LF', 'ALL_LS', 'ALL_LF'])
    Rv, STv, _ = run_all(prepare('base', crypto_f=(0.30, 0.15)), modes=MODES); INFO['crypto_financing_30_15'] = short_stats(Rv, STv, ['OUT_LS', 'OUT_LF', 'ALL_LS', 'ALL_LF'])
    INFO['main_for_comparison'] = short_stats(RB, ST)

    # account size: whole minimum lots, one account per candidate
    px = lambda n: MK[n]['px'].values
    audusd = np.where(np.isfinite(px('AUDUSD')), px('AUDUSD'), px('AUDJPY') / px('USDJPY'))
    usd_of = dict(USD=np.ones(T), EUR=px('EURUSD'), GBP=px('GBPUSD'), AUD=audusd, NZD=px('NZDUSD'), JPY=1 / px('USDJPY'))
    LV = {}
    for n in NAMES['FX']: LV[n] = 1000 * usd_of[n[:3]]
    for n in NAMES['IDX']:
        cur = dict(US500='USD', NAS100='USD', US30='USD', GER40='EUR', UK100='GBP', FRA40='EUR', EU50='EUR', JPN225='JPY', HK50='HKD', AUS200='AUD')[n]
        LV[n] = (1.0 if n == 'JPN225' else 0.1) * px(n) * (np.full(T, 1 / 7.8) if cur == 'HKD' else usd_of[cur])
    mult = dict(USOIL=10, UKOIL=10, NGAS=1000, XAGUSD=50, COPPER=2500)
    for n in mult: LV[n] = mult[n] * P['lots'][n].values
    for n in ('BTCUSD', 'ETHUSD'): LV[n] = 0.01 * px(n)
    OUT['lot_value_usd_last'] = {n: float(LV[n][-1]) for n in LV}
    LOTS = {}
    for c in CANDS:
        t, mode = c.rsplit('_', 1)
        for per in PERS:
            i1 = WIN[per][1]; i0 = ST[per][t]; y = years(i0, i1)
            if t == 'ALL':
                on = np.array([np.arange(T) >= ST[per][x] for x in TABS]).sum(0); on = np.where(on > 0, on, 1)[:, None]
                started = [np.arange(T)[:, None] >= ST[per][x] for x in TABS]
                tg = np.hstack([tab_targets(DB[x], mode) * s_ / on for x, s_ in zip(TABS, started)]); nm = sum((NAMES[x] for x in TABS), [])
                cat = lambda k: np.hstack([DB[x][k] for x in TABS]); rl, rs, can, hrt = cat('rl'), cat('rs'), cat('can'), np.concatenate([DB[x]['hrt'] for x in TABS])
            else:
                d = DB[t]; tg = tab_targets(d, mode); nm = d['names']; rl, rs, can, hrt = d['rl'], d['rs'], d['can'], d['hrt']
            lv = np.column_stack([LV[n] for n in nm])
            for scale, kk in (('scaled', K[c]), ('unscaled', 1.0)):
                for E0 in (1000, 5000, 10000):
                    r, eq, share, ntr = S.simulate_lots(kk * tg, rl, rs, can, hrt, lv, i0, i1, float(E0))
                    st = S.stats(r[i0:i1 + 1], y)
                    LOTS[f'{c}|{per}|{scale}|{E0}'] = dict(share_of_targets_held=share, ann_return=st['ann_return'], sharpe=st['sharpe'], max_drawdown=st['max_drawdown'],
                                                           trades_year=ntr / y)
    INFO['account_size'] = LOTS

    # ---- files
    OUT['results'] = {f'{c}|{per}': v for (c, per), v in {**RESU, **BEN}.items()}
    OUT['mix'] = {f'{c}|{per}': v for (c, per), v in MIX.items()}
    OUT['criteria'] = CRIT; OUT['selling_side'] = SELL; OUT['information_only'] = INFO
    OUT['null_rotations_first_run'] = SH[0].tolist()
    json.dump(jd(OUT), open(f'{RES}/tl.json', 'w'), indent=1)
    rows = []
    for (c, per), v in {**RESU, **BEN}.items():
        for cost in ('base', 'stress'):
            if cost not in v: continue
            x = v[cost]; row = dict(name=c, period=per, cost=cost, start=x['start'], end=x['end'], k=x['k'])
            for sc in ('scaled', 'unscaled'): row.update({f'{kk}_{sc}': x[sc][kk] for kk in ('ann_return', 'sharpe', 'max_drawdown', 'vol')})
            row.update(x['monthly_scaled'])
            for kk in ('trades_year', 'mean_gross_exposure', 'mean_long_exposure', 'mean_short_exposure', 'trade_costs_pct_year', 'charges_paid_pct_year',
                       'carry_received_pct_year', 'long_legs_return_year', 'short_legs_return_year'): row[kk] = x.get(kk, np.nan)
            if 'null' in v and cost == 'base': row.update({f'null_{kk}': vv for kk, vv in v['null'].items()})
            if c in CRIT: row['verdict'] = CRIT[c]['verdict']
            rows.append(row)
    pd.DataFrame(rows).to_csv(f'{RES}/tabela_tl.csv', index=False, float_format='%.6f')
    pd.DataFrame(MKROWS).to_csv(f'{RES}/mercados_tl.csv', index=False, float_format='%.6f')
    pd.DataFrame({f'{c}|{per}': NULL[(c, per)] for c in CANDS for per in PERS}).to_csv(f'{RES}/nulo_tl.csv', index_label='run', float_format='%.5f')
    cur = []
    for per in PERS:
        i0, i1 = ST[per]['ALL'], WIN[per][1]; idx = CAL[i0 - 1:i1 + 1]; df = pd.DataFrame(index=idx)
        for c in ROWS:
            r = K[c] * RB[(c, per)][i0:i1 + 1]; df[c] = np.concatenate([[1.0], np.cumprod(1 + r)])
        rb, base = BC[per]
        for b in ('IDX_FUT', 'T1'):
            e = pd.concat([pd.Series([1.0], index=[base]), (1 + rb[b]).cumprod()]); df[b] = e.reindex(idx.union(e.index)).ffill().reindex(idx).fillna(1.0).values
        df.insert(0, 'period', per); df.index.name = 'date'; cur.append(df.reset_index())
    pd.concat(cur).to_csv(f'{RES}/curvas_tl.csv', index=False, float_format='%.6f')
    print('done', round(time.time() - t0), 's')


if __name__ == '__main__':
    main()
