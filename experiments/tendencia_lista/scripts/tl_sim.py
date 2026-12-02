# Simulator of plano.json (tendencia_lista): daily returns per unit of notional, the 200-session signal, the size rule,
# the one-session delay, the band, the daily accounting on equity, ALL, the NULL rotation, the mix and the scaling.
# Pure functions on numpy arrays; nothing here reads the market data. Tests: test_tl.py.
import numpy as np, pandas as pd

ANN = 252          # the plan annualises volatility with sqrt(252); Sharpe ratios use the same factor
BAND = 0.25


# ---------------------------------------------------------------- daily returns per unit of notional (plan: daily_returns_per_unit_of_notional)
def fx_returns(pr, r_base, r_quote, cd, m_fx):
    """pr: close / previous close - 1 of the pair BASE/QUOTE. Rates a year as decimals. cd: calendar days since the previous session."""
    long = pr + (r_base - r_quote - m_fx) * cd / 365
    short = -pr + (r_quote - r_base - m_fx) * cd / 365
    return long, short


def idx_returns(pr, div_yield, r_local, cd, m_idx):
    """Futures CFD of an index quoted as a price level: x is the excess return, the markup is paid on both sides."""
    x = pr + (div_yield - r_local) * cd / 365
    return x - m_idx * cd / 365, -x - m_idx * cd / 365


def idx_cash_returns(pr, div_yield, r_local, cd, spread=0.037):
    """Information only: cash CFD. A long pays r_local + spread and receives the dividends; a short receives r_local - spread and pays them."""
    long = pr + (div_yield - (r_local + spread)) * cd / 365
    short = -pr + ((r_local - spread) - div_yield) * cd / 365
    return long, short


def fund_returns(pr_adj, fund_fee, r_usd, cd, m_com):
    """Commodity proxied by a fund: the fund's fee is given back and the interest it earns on its cash is taken out."""
    x = pr_adj + (fund_fee - r_usd) * cd / 365
    return x - m_com * cd / 365, -x - m_com * cd / 365


def crypto_returns(pr, cd, f_long, f_short):
    return pr - f_long * cd / 365, -pr - f_short * cd / 365


# ---------------------------------------------------------------- signal, volatility, readiness, size
def signal_ma(px, n=200):
    """+1 if the close is above the mean of its last n closes (the close of t included), else -1; NaN before n closes exist."""
    px = pd.Series(np.asarray(px, dtype=float)); m = px.rolling(n, min_periods=n).mean()
    return np.where(m.isna(), np.nan, np.where(px > m, 1.0, -1.0))


def signal_mom(px, n=252):
    """Information only: the sign of the n-session return (+1 if above zero, else -1)."""
    px = pd.Series(np.asarray(px, dtype=float)); r = px / px.shift(n) - 1
    return np.where(r.isna(), np.nan, np.where(r > 0, 1.0, -1.0))


def vol_ann(pr, n=60):
    """Standard deviation of the last n daily price returns (t included) x sqrt(252)."""
    return pd.Series(np.asarray(pr, dtype=float)).rolling(n, min_periods=n).std(ddof=1).values * np.sqrt(ANN)


def ready_flags(own, need=260):
    """True on the sessions that have at least `need` closes of the market's own before them."""
    own = np.asarray(own, dtype=bool); before = np.concatenate([[0], np.cumsum(own)[:-1]])
    return before >= need


def targets(sig, vol, ready, mode):
    """Target weights decided at each close. sig, vol, ready: [T, M]. mode: 'LS', 'LF' or 'BH'.
    weight = position sign x min(0.10 / vol, 2.0) / N, N = number of ready markets of the tab at t; 0 where not ready."""
    ready = np.asarray(ready, dtype=bool); N = ready.sum(axis=1, keepdims=True)
    with np.errstate(divide='ignore', invalid='ignore'):
        size = np.minimum(0.10 / vol, 2.0) / np.where(N > 0, N, 1)
    pos = {'LS': sig, 'LF': np.maximum(sig, 0.0), 'BH': np.ones_like(sig)}[mode]
    w = pos * size
    return np.where(ready & np.isfinite(w), w, 0.0)


# ---------------------------------------------------------------- the daily accounting
def simulate(tgt, rl, rs, pr, can, half_rt, i0, i1, delay=1, detail=False):
    """tgt[..., T, M]: target weights decided at each close (leading axes: independent runs sharing the returns).
    rl, rs, pr [T, M]: long return, short return and price return of each session. can [T, M]: the market has a close
    of its own on that session and can trade. half_rt [M]: round trip / 2. Sessions i0..i1 (inclusive) are simulated;
    the first decision is the one of the close of i0, so with delay 1 the first trade is at the close of i0 + 1 and the
    first session that earns anything is i0 + 2.
    At each close s: the held weights earn the session's returns; they drift; then they trade towards the target decided
    at the close of s - delay, under the band. Trade costs come out of the return of s.
    Returns r[..., T] (0 outside i0..i1) and, with detail, the weights held during each session and the trades."""
    tgt = np.asarray(tgt, dtype=float); lead = tgt.shape[:-2]; T, M = tgt.shape[-2:]
    w = np.zeros(lead + (M,)); r = np.zeros(lead + (T,))
    if detail: held = np.zeros(lead + (T, M)); traded = np.zeros(lead + (T, M))
    for s in range(i0, i1 + 1):
        if detail: held[..., s, :] = w
        g = np.where(w > 0, w * rl[s], -w * rs[s]).sum(axis=-1)
        wd = w * (1 + pr[s]) / (1 + g[..., None])
        d = s - delay
        if d >= i0:
            tg = tgt[..., d, :]
            move = can[s] & ((np.sign(wd) != np.sign(tg)) | (tg == 0) | (np.abs(wd - tg) > BAND * np.abs(tg)))
            wn = np.where(move, tg, wd)
        else:
            wn = wd
        dw = np.abs(wn - wd)
        r[..., s] = g - (dw * half_rt).sum(axis=-1)
        if detail: traded[..., s, :] = dw
        w = wn
    return (r, held, traded) if detail else r


def simulate_lots(tgt, rl, rs, can, half_rt, lot_value, i0, i1, equity0):
    """Information only: the same rule on an account of `equity0` dollars that can only hold whole minimum lots.
    lot_value [T, M]: dollars of notional of one minimum lot at each close. A position is its target rounded down to
    whole lots; the weight held is lots x lot value / equity. Returns r[T], the equity path, the share of the nonzero
    target positions that could be held with at least one lot, and the number of trades."""
    T, M = tgt.shape; lots = np.zeros(M); E = float(equity0); r = np.zeros(T); eq = np.full(T, np.nan)
    asked = 0; could = 0; ntr = 0; w = np.zeros(M)
    for s in range(i0, i1 + 1):
        g = float(np.where(w > 0, w * rl[s], -w * rs[s]).sum()); E1 = E * (1 + g)
        lv = lot_value[s]; ok = np.isfinite(lv) & (lv > 0); lvs = np.where(ok, lv, 1.0)
        if E1 <= 0: r[s] = -1.0; eq[s:] = 0.0; break
        wd = np.where(ok, lots * lvs / E1, w); cost = 0.0
        d = s - 1
        if d >= i0:
            tg = tgt[d]
            move = can[s] & ok & ((np.sign(wd) != np.sign(tg)) | (tg == 0) | (np.abs(wd - tg) > BAND * np.abs(tg)))
            want = np.sign(tg) * np.floor(np.abs(tg) * E1 / lvs + 1e-9)
            nz = tg != 0; asked += int(nz.sum()); could += int((nz & ok & (np.abs(want) >= 1)).sum())
            new = np.where(move, want, lots); dl = np.abs(new - lots)
            cost = float((dl * lvs / E1 * half_rt).sum()); ntr += int((dl > 0).sum()); lots = new
        r[s] = g - cost; E = E * (1 + r[s]); eq[s] = E
        w = np.where(ok, lots * lvs / E, wd)
    return r, eq, (could / asked if asked else float('nan')), ntr


# ---------------------------------------------------------------- ALL, NULL, mix, scaling
def combine_all(rs_, starts):
    """One third of each tab's portfolio; a tab not yet started leaves its share to the others.
    rs_: list of r[..., T]; starts: the first session of each tab. Before any tab starts the return is 0."""
    T = rs_[0].shape[-1]; on = np.array([np.arange(T) >= s for s in starts], dtype=float)      # [tabs, T]
    n = on.sum(axis=0); tot = sum(r * o for r, o in zip(rs_, on))
    return tot / np.where(n > 0, n, 1)


def rotate(sig, first, shift):
    """NULL: the signal series from session `first` to the end, rotated in time by `shift` sessions, wrapping around.
    The value that was at first + j goes to first + (j + shift) mod length. Sessions before `first` are left alone."""
    out = np.array(sig, dtype=float); out[first:] = np.roll(out[first:], shift)
    return out


def null_shift(rng, length):
    """A rotation between 250 and length - 250 sessions (both included)."""
    return int(rng.integers(250, length - 250 + 1))


def compound_on(r, dates, sessions):
    """Compound daily returns r (on `dates`) onto the coarser `sessions`: each session takes every date after the
    previous session up to and including itself."""
    k = np.searchsorted(sessions.values, dates.values, side='left'); ok = k < len(sessions)
    s = pd.Series(np.log1p(np.asarray(r, dtype=float))[ok]).groupby(k[ok]).sum()
    out = pd.Series(0.0, index=sessions); out.iloc[s.index.values] = np.expm1(s.values)
    return out


def vol_of(r):
    return float(np.std(np.asarray(r, dtype=float), ddof=1) * np.sqrt(ANN))


def mix_ratio(r_idx_p1, r_cand_p1):
    """volatility of IDX_FUT in P1 / volatility of the candidate in P1 (both on IDX_FUT's sessions)."""
    return vol_of(r_idx_p1) / vol_of(r_cand_p1)


def mix(r_idx, r_cand, ratio):
    return 0.5 * np.asarray(r_idx, dtype=float) + 0.5 * ratio * np.asarray(r_cand, dtype=float)


def scale_k(r_base_p1):
    """k = 0.10 / annualised volatility of the candidate's base-cost daily returns in P1."""
    return 0.10 / vol_of(r_base_p1)


# ---------------------------------------------------------------- statistics
def sharpe(r, axis=-1):
    r = np.asarray(r, dtype=float); sd = r.std(axis=axis, ddof=1)
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(sd > 0, r.mean(axis=axis) / sd * np.sqrt(ANN), np.nan)


def stats(r, years):
    """r: daily returns of the window; years: its length in calendar years."""
    r = np.asarray(r, dtype=float); eq = np.cumprod(1 + r); peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]
    return dict(ann_return=float(eq[-1] ** (1 / years) - 1) if eq[-1] > 0 else -1.0, sharpe=float(sharpe(r)),
                max_drawdown=float(min((eq / peak - 1).min(), 0.0)), vol=vol_of(r))


def month_stats(r, dates):
    m = (1 + pd.Series(np.asarray(r, dtype=float), index=dates)).groupby([dates.year, dates.month]).prod() - 1
    return dict(months=int(len(m)), positive_months=float((m > 0).mean()), median_month=float(m.median()), worst_month=float(m.min()),
                months_plus10=int((m >= 0.10).sum())), m


def stationary_idx(T, B, mean_block, rng):
    """As experiments/godmode_ls/scripts/ls_lib.py: B stationary-bootstrap resamples of T sessions."""
    idx = np.empty((B, T), dtype=np.int64); idx[:, 0] = rng.integers(0, T, B)
    jump = rng.random((B, T)) < 1.0 / mean_block; new = rng.integers(0, T, (B, T))
    for t in range(1, T): idx[:, t] = np.where(jump[:, t], new[:, t], (idx[:, t - 1] + 1) % T)
    return idx
