"""The seven pre-registered intraday strategies (spec 2026-12-17-intraday-lab-design.md).

Every generator reads only bars that have closed when it decides, and enters at the open
of the bar after the signal bar (bar index + 1). Grids are fixed here, before any run.
Bar index m = minutes since 09:30 ET; bar 29 closes at 10:00, bar 359 at 15:30.
"""
from __future__ import annotations

import itertools

import numpy as np

from barstore.flow.netbuy import bvc_signed, net_ratio, prev_sigma

from .sim import Trade, fill

LAST_ENTRY = 330                  # entries no later than the 15:00 bar


def _first(mask_row: np.ndarray) -> int | None:
    return int(np.argmax(mask_row)) if mask_row.any() else None


def _time_trade(S, d, e, x, side, next_close=False) -> Trade:
    return fill(S, d, Trade(S.ticker, S.days[d], e, side, float(S.O[d, e]), exit_m=x,
                            next_close=next_close))


# 1 ---------------------------------------------------------------------------------
def orb(S, or_min: int, rvol_min: float | None, target_r: float | None) -> list[Trade]:
    out = []
    orh = S.H[:, :or_min].max(axis=1)
    orl = S.L[:, :or_min].min(axis=1)
    w = S.C[:, or_min:LAST_ENTRY]
    up, dn = w > orh[:, None], w < orl[:, None]
    for d in range(len(S.days)):
        if rvol_min is not None:
            base = S.base_cumV[d, or_min - 1]
            if not (base > 0) or S.cumV[d, or_min - 1] / base < rvol_min:
                continue
        iu, idn = _first(up[d]), _first(dn[d])
        if iu is None and idn is None:
            continue
        if idn is None or (iu is not None and iu < idn):
            side, k, stop = 1, iu, orl[d]
        else:
            side, k, stop = -1, idn, orh[d]
        e = or_min + k + 1
        entry = S.O[d, e]
        risk = side * (entry - stop)
        if risk <= 0:
            continue
        tgt = entry + side * target_r * risk if target_r else None
        out.append(fill(S, d, Trade(S.ticker, S.days[d], e, side, float(entry), float(stop), tgt)))
    return out


# 2 ---------------------------------------------------------------------------------
def gap(S, lo: float, hi: float, mode: str, confirm: int) -> list[Trade]:
    out = []
    with np.errstate(invalid="ignore", divide="ignore"):
        g = S.O[:, 0] / S.prev_close - 1.0
    for d in np.where((np.abs(g) >= lo) & (np.abs(g) < hi))[0]:
        side = int(np.sign(g[d])) * (1 if mode == "go" else -1)
        if confirm:
            if side * (S.C[d, confirm - 1] - S.O[d, 0]) <= 0:
                continue
            e = confirm
        else:
            e = 1
        out.append(_time_trade(S, d, e, 389, side))
    return out


# 3 ---------------------------------------------------------------------------------
def _runs(mask: np.ndarray) -> np.ndarray:
    """Consecutive-true count ending at each bar, per day."""
    r = np.zeros(mask.shape, dtype=int)
    r[:, 0] = mask[:, 0]
    for m in range(1, mask.shape[1]):
        r[:, m] = np.where(mask[:, m], r[:, m - 1] + 1, 0)
    return r


def vwap(S, pattern: str, n: int, atr_stop: bool, start: int = 30) -> list[Trade]:
    out = []
    below, above = S.C < S.vwap, S.C > S.vwap
    rb, ra = _runs(below), _runs(above)
    rb_prev = np.zeros_like(rb); rb_prev[:, 1:] = rb[:, :-1]
    ra_prev = np.zeros_like(ra); ra_prev[:, 1:] = ra[:, :-1]
    if pattern == "reclaim":
        long_ev = above & (rb_prev >= n)
        short_ev = below & (ra_prev >= n)
    else:
        short_ev = (rb_prev >= n) & (S.H >= S.vwap) & (S.C < S.vwap)
        long_ev = (ra_prev >= n) & (S.L <= S.vwap) & (S.C > S.vwap)
    ev = (long_ev | short_ev)[:, start:LAST_ENTRY]
    for d in np.where(ev.any(axis=1))[0]:
        if atr_stop and not np.isfinite(S.atr[d]):
            continue
        s = start + int(np.argmax(ev[d]))
        side = 1 if long_ev[d, s] else -1
        e = s + 1
        entry = float(S.O[d, e])
        stop = entry - side * 0.5 * S.atr[d] if atr_stop else None
        out.append(fill(S, d, Trade(S.ticker, S.days[d], e, side, entry, stop)))
    return out


# 4 ---------------------------------------------------------------------------------
SECTOR_OF = {"NVDA": "SMH", "AVGO": "SMH", "MU": "SMH", "TSM": "SMH", "SNDK": "SMH",
             "AAPL": "XLK", "MSFT": "XLK", "ORCL": "XLK", "AMZN": "XLY", "TSLA": "XLY",
             "META": "XLC", "GOOG": "XLC", "BA": "XLI", "BE": "XLI", "BTI": "XLP",
             "SPCX": "QQQ", "ANT": "QQQ"}


def rel_strength(S, E, t_bar: int, thr: float, mode: str) -> list[Trade]:
    out = []
    ei = E.index()
    for d, day in enumerate(S.days):
        j = ei.get(day)
        if j is None:
            continue
        rs = S.C[d, t_bar] / S.prev_close[d] - 1.0
        re_ = E.C[j, t_bar] / E.prev_close[j] - 1.0
        spread = rs - re_
        if not np.isfinite(spread) or abs(spread) < thr:
            continue
        side = int(np.sign(spread)) * (1 if mode == "continue" else -1)
        out.append(_time_trade(S, d, t_bar + 1, 389, side))
    return out


# 5 ---------------------------------------------------------------------------------
def lead_lag(Lead, F, n: int, theta: float) -> list[Trade]:
    out = []
    fi = F.index()
    pairs = [(d, fi[day]) for d, day in enumerate(Lead.days) if day in fi]
    if not pairs:
        return out
    ld = np.array([p[0] for p in pairs])
    fd = np.array([p[1] for p in pairs])
    s = 14
    while s + n <= 359:
        ref = Lead.C[ld, s - n] if s - n >= 0 else Lead.O[ld, 0]
        r = Lead.C[ld, s] / ref - 1.0
        for k in np.where(np.abs(r) >= theta)[0]:
            side = int(np.sign(r[k]))
            out.append(_time_trade(F, fd[k], s + 1, s + n, side))
        s += n
    return out


# 6 ---------------------------------------------------------------------------------
def momentum(S, thr: float, need_r12: bool) -> list[Trade]:
    out = []
    r1 = S.C[:, 29] / S.prev_close - 1.0
    r12 = S.C[:, 359] / S.C[:, 329] - 1.0
    for d in range(len(S.days)):
        if not np.isfinite(r1[d]) or r1[d] == 0 or abs(r1[d]) < thr:
            continue
        side = int(np.sign(r1[d]))
        if need_r12 and np.sign(r12[d]) != side:
            continue
        out.append(_time_trade(S, d, 360, 389, side))
    return out


# 7 ---------------------------------------------------------------------------------
def reversal_short(S, x_atr: float, entry: str, exit: str) -> list[Trade]:
    out = []
    move = S.prev_close - S.prev_prev_close
    big = move >= x_atr * S.atr_prev
    orl = S.L[:, :15].min(axis=1)
    for d in np.where(big)[0]:
        if entry == "open":
            e = 1
        else:
            s = None
            for m in range(15, LAST_ENTRY):
                if entry == "vwap_loss":
                    if S.C[d, m] < S.vwap[d, m] and S.C[d, m - 1] >= S.vwap[d, m - 1]:
                        s = m
                        break
                elif S.C[d, m] < orl[d]:
                    s = m
                    break
            if s is None:
                continue
            e = s + 1
        nc = exit == "next_close"
        if nc and not np.isfinite(S.next_close[d]):
            continue
        out.append(_time_trade(S, d, e, 389, -1, next_close=nc))
    return out


# 8 (flow spec 2026-12-19) ------------------------------------------------------------
def _signed(S):
    """Bulk-volume-classified signed volume for every bar, cached on the Sessions."""
    if getattr(S, "_signed", None) is None:
        S._signed = bvc_signed(S.C, S.V, first_close=S.O[:, 0], sigma=prev_sigma(S.C))
    return S._signed


def net_buying(S, window: int, mode: str, thr: float) -> list[Trade]:
    """Net buying over the first `window` minutes (signed / total volume, bulk volume
    classification with the previous session's sigma). follow: trade its sign when
    |net| >= thr. divergence: buy when net >= thr but price is down from the prior
    close at the window's end (accumulation into weakness), sell the mirror. Enter at
    the next bar's open, exit at the close."""
    out = []
    nb = net_ratio(_signed(S), S.V, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = S.C[:, window - 1] / S.prev_close - 1.0
    for d in range(len(S.days)):
        x = nb[d]
        if not np.isfinite(x) or abs(x) < thr:
            continue
        side = 1 if x > 0 else -1
        if mode == "divergence":
            if not np.isfinite(r[d]) or np.sign(r[d]) != -side:
                continue
        out.append(_time_trade(S, d, window, 389, side))
    return out


# ---- registry ---------------------------------------------------------------------
GRIDS = {
    "orb": [dict(or_min=a, rvol_min=b, target_r=c)
            for a, b, c in itertools.product((5, 15, 30), (None, 1.5), (None, 2.0))],
    "gap": [dict(lo=lo, hi=hi, mode=m, confirm=c)
            for (lo, hi), m, c in itertools.product(((0.01, 0.02), (0.02, 0.04), (0.04, np.inf)),
                                                    ("fade", "go"), (0, 15))],
    "vwap": [dict(pattern=p, n=n, atr_stop=a)
             for p, n, a in itertools.product(("reclaim", "reject"), (15, 30, 60), (False, True))],
    "rel_strength": [dict(t_bar=t, thr=th, mode=m)
                     for t, th, m in itertools.product((29, 59, 149), (0.01, 0.02), ("continue", "revert"))],
    "lead_lag": [dict(direction=dr, n=n, theta=th)
                 for dr, n, th in itertools.product(("mega_to_index", "index_to_mega"), (5, 15), (0.001, 0.0025))],
    "momentum": [dict(thr=t, universe=u, need_r12=r)
                 for t, u, r in itertools.product((0.0, 0.005, 0.01), ("etfs", "stocks"), (False, True))],
    "reversal_short": [dict(x_atr=x, entry=e, exit=ex)
                       for x, e, ex in itertools.product((1.5, 2.5), ("open", "vwap_loss", "or_fail"),
                                                         ("close", "next_close"))],
    "net_buying": [dict(window=w, mode=m, thr=t)
                   for w, m, t in itertools.product((30, 60), ("follow", "divergence"), (0.1, 0.2))],
}

MEGA = ("MAGS", "SMH", "NVDA")
INDEX = ("SPY", "QQQ")


def run(name: str, params: dict, U: dict, stocks: set) -> list[Trade]:
    """All trades of one combo over the universe U {ticker: Sessions}."""
    out: list[Trade] = []
    if name == "lead_lag":
        p = dict(params)
        leaders, followers = (MEGA, INDEX) if p.pop("direction") == "mega_to_index" else (INDEX, MEGA)
        for a in leaders:
            for b in followers:
                if a in U and b in U:
                    out += lead_lag(U[a], U[b], **p)
        return out
    if name == "rel_strength":
        for t, etf in SECTOR_OF.items():
            if t in U and etf in U:
                out += rel_strength(U[t], U[etf], **params)
        return out
    if name == "momentum":
        p = dict(params)
        want_stocks = p.pop("universe") == "stocks"
        for t, S in U.items():
            if (t in stocks) == want_stocks:
                out += momentum(S, **p)
        return out
    fn = {"orb": orb, "gap": gap, "vwap": vwap, "reversal_short": reversal_short,
          "net_buying": net_buying}[name]
    for S in U.values():
        out += fn(S, **params)
    return out
