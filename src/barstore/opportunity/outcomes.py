"""What happened after each stock and day. Decided at the close of day t, bought at the next open, held 1 to 252 sessions: the first session is t + 1, so `ret_1` runs from its open to its close.
The rule is the engine's (lab/engine.py; tests compare the two): no open, no trade; no price on the last day, sold at the next open; left the exchange, the last price; a record that just stops, no outcome.

Per horizon h      ret_h return · mfe_h, mae_h best and worst price on the way · vol_h daily swings · path_h net move against all moves (1 straight up, -1 straight down) ·
                   above_h share of closes over the entry price · mkt_h, avg_h, sec_h, ind_h return minus SPY, the average eligible stock, the other stocks of its sector and industry · state_h
Per row            up_5 ... up_100, dn_5 ... dn_50: the session in which the price was first 5% ... above or below the entry (0: not within 252 sessions, or not yet) · seen: sessions that have passed since
From up_ and dn_ follow the chance of any target or stop, the time it takes, and which came first, for buys and shorts alike."""
from __future__ import annotations

import numpy as np

HORIZONS = (1, 3, 5, 10, 21, 42, 63, 126, 252)
UP, DOWN = (5, 10, 20, 30, 50, 100), (5, 10, 20, 30, 50)
GONE = 10                                              # as in the engine
OK, PENDING, DOUBT, GAP, HALT, ENDED, NO_OPEN, LOST = range(8)
STATES = {OK: "clean", PENDING: "not over yet", DOUBT: "crosses a doubtful price record", GAP: "no price on the last day and no proof of a halt", HALT: "halted on the last day, sold at the next open",
          ENDED: "the company left the exchange before the end, last price used", NO_OPEN: "no open the next day: not tradable",
          LOST: "our prices stop and nothing proves that the company left: unresolved"}
USABLE = (OK, HALT, ENDED)                             # the states an average may use
FINAL = (*USABLE, NO_OPEN)                             # nothing that becomes known later changes these
PER_HORIZON = ("ret", "mfe", "mae", "vol", "path", "above", "mkt", "avg", "sec", "ind")


def believed(x, horizons, names=PER_HORIZON):
    """x (a table or a dict of arrays) without the numbers of outcomes that cannot be trusted. The one place where that is decided: follow() gives a doubtful record a number, so that it can be looked at; no average may use it."""
    for h in horizons:
        bad = ~np.isin(np.asarray(x[f"state_{h}"]), USABLE)
        for k in names:
            if f"{k}_{h}" in x:
                x[f"{k}_{h}"] = np.where(bad, np.nan, np.asarray(x[f"{k}_{h}"], float)).astype("float32")
    return x


def next_open(o: np.ndarray) -> np.ndarray:
    """For each session and stock: the first session from there on with an open (T: none)."""
    T = len(o)
    out = np.full((T + 1, o.shape[1]), T, np.int32)
    for k in range(T - 1, -1, -1):
        out[k] = np.where(np.isfinite(o[k]), k, out[k + 1])
    return out


def follow(w: dict, t: np.ndarray, j: np.ndarray, spy: dict, doubt: np.ndarray | None = None, unproven: np.ndarray | None = None, horizons=HORIZONS, lost: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """w: open, high, low, close, dates x stocks, NaN where not traded; later: next_open(open); spy: open, close.  doubt: dates x stocks, a price record that cannot be trusted on that day.
    unproven: no price that day and nothing proves a halt. lost: per stock, True where its record stops and nothing proves that the company left (lab/endings.py): no outcome, rather than the last price."""
    O, H, L, C, later = (w[k] for k in ("open", "high", "low", "close", "later"))
    T, n, deep = len(C), len(t), max(horizons)
    e = np.full(n, np.nan)
    in_time = t + 1 < T
    e[in_time] = O[t[in_time] + 1, j[in_time]]
    buys = np.isfinite(e) & (e > 0)
    if doubt is None:
        doubt = np.zeros((T, C.shape[1]), bool)
    if unproven is None:
        unproven = np.zeros_like(doubt)
    past = np.vstack([np.zeros((1, C.shape[1]), np.int32), np.cumsum(doubt, 0, dtype=np.int32)])       # past[k]: doubtful days before session k
    out = {"seen": np.clip(T - 1 - t, 0, deep).astype(np.int16), "entry_gap": np.where(buys, e / _close(C, t, j) - 1, np.nan).astype(np.float32)}
    up, dn = {k: np.zeros(n, np.uint8) for k in UP}, {k: np.zeros(n, np.uint8) for k in DOWN}
    top, bottom, last, last_at = e.copy(), e.copy(), e.copy(), np.minimum(t + 1, T - 1)
    run, walked, square, days, over = (np.zeros(n) for _ in range(5))
    so, sc = spy["open"], spy["close"]
    for h in range(1, deep + 1):
        i, there = np.minimum(t + h, T - 1), t + h < T
        o, hi, lo, c = O[i, j], H[i, j], L[i, j], C[i, j]
        q = buys & there & np.isfinite(c)
        top[q], bottom[q] = np.fmax(np.fmax(top, hi), o)[q], np.fmin(np.fmin(bottom, lo), o)[q]
        with np.errstate(all="ignore"):
            step = np.where(q, np.log(c / last), 0.0)
            for k in UP:
                m = q & (up[k] == 0) & (top >= e * (1 + k / 100) * (1 - 1e-9))
                up[k][m] = h
            for k in DOWN:
                m = q & (dn[k] == 0) & (bottom <= e * (1 - k / 100) * (1 + 1e-9))
                dn[k][m] = h
        walked += np.abs(step)
        square += step * step
        days += q
        over += q & (c > e)
        last[q], last_at[q] = c[q], i[q]
        if h not in horizons:
            continue
        state = np.full(n, OK, np.uint8)
        px, at, best, worst, at_open = last.copy(), last_at.copy(), top.copy(), bottom.copy(), np.zeros(n, bool)
        dark = buys & there & ~np.isfinite(c)                          # no price on the last day
        nxt = later[np.minimum(t + h + 1, T), j]
        sold = dark & (nxt < T)
        k = np.minimum(nxt, T - 1)
        px[sold], at[sold], at_open[sold] = O[k, j][sold], k[sold], True
        best[sold], worst[sold] = np.fmax(best, px)[sold], np.fmin(worst, px)[sold]
        state[sold] = np.where(unproven[i, j], GAP, HALT)[sold]
        gone = dark & ~sold & (T - 1 - last_at >= GONE)
        state[gone] = ENDED if lost is None else np.where(lost[j], LOST, ENDED)[gone]
        state[(buys & ~there) | (dark & ~sold & ~gone) | ~in_time] = PENDING
        crossed = past[np.minimum(at + 1, T), j] - past[np.minimum(t + 2, T), j]            # after the entry day: a wrong step between two prices matters only if the trade spans it
        state[np.isin(state, USABLE) & (crossed > 0)] = DOUBT
        state[in_time & ~buys] = NO_OPEN
        fine = ~np.isin(state, (PENDING, NO_OPEN, LOST))
        f = lambda x: np.where(fine, x, np.nan).astype(np.float32)
        s0 = np.where(in_time, so[np.minimum(t + 1, T - 1)], np.nan)
        with np.errstate(all="ignore"):
            r = px / e - 1
            net = np.log(px / e)
            out[f"ret_{h}"], out[f"mfe_{h}"], out[f"mae_{h}"] = f(r), f(best / e - 1), f(worst / e - 1)
            out[f"vol_{h}"] = f(np.sqrt(square / np.maximum(days, 1)))
            out[f"path_{h}"] = f(np.where(walked > 0, np.clip(net / np.maximum(walked, np.abs(net)), -1, 1), 0))
            out[f"above_{h}"] = f(over / np.maximum(days, 1))
            out[f"mkt_{h}"] = f(r - (np.where(at_open, so[at], sc[at]) / s0 - 1))
        out[f"state_{h}"] = state
    return out | {f"up_{k}": v for k, v in up.items()} | {f"dn_{k}": v for k, v in dn.items()}


def _close(C, t, j):
    return np.where(np.isfinite(C[t, j]), C[t, j], np.nan)


def against(out: dict, t: np.ndarray, groups: dict[str, tuple[np.ndarray, int]], horizons=HORIZONS) -> None:
    """Adds avg_h, sec_h, ind_h: the return minus the mean of the other stocks in the group on the same day. groups: name -> (code per row, -1 unknown; the fewest others needed).
    Only outcomes that can be trusted make the mean."""
    for name, (code, least) in groups.items():
        key = np.where(code >= 0, t.astype(np.int64) * (int(code.max(initial=0)) + 2) + code, -1)
        _, inv = np.unique(key, return_inverse=True)
        for h in horizons:
            r = out[f"ret_{h}"].astype(float)
            good = np.isin(out[f"state_{h}"], USABLE) & np.isfinite(r) & (key >= 0)
            total, count = np.bincount(inv, np.where(good, r, 0.0)), np.bincount(inv, good)
            others = count[inv] - good
            with np.errstate(all="ignore"):
                mean = (total[inv] - np.where(good, r, 0.0)) / others
            out[f"{name}_{h}"] = np.where((others >= least) & (key >= 0), r - mean, np.nan).astype(np.float32)
