"""One-trade simulator on session arrays.

Entry is the open of bar `entry_m` (the strategy put the signal on an earlier, closed
bar). Bars entry_m..exit_m are scanned for the stop and target; a bar touching both
counts as the stop (we cannot know the order inside a minute). A stop gapped through
fills at that bar's open, and so does a target; the open comes before the rest of the bar. Otherwise the trade exits at bar exit_m's close, or — when
`next_close` — at the next session's close with no stop (an overnight hold).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Trade:
    ticker: str
    day: object
    entry_m: int
    side: int
    entry_px: float
    stop: float | None = None
    target: float | None = None
    exit_m: int = 389
    next_close: bool = False
    plan_exit: int = -1            # the exit bar planned at entry (baseline uses it)
    exit_px: float = float("nan")
    reason: str = ""
    ret: float = float("nan")
    r: float = float("nan")


def run(S, d: int, entry_m: int, side: int, stop=None, target=None, exit_m: int = 389,
        next_close: bool = False) -> Trade:
    t = Trade(S.ticker, S.days[d], entry_m, side, float(S.O[d, entry_m]), stop, target,
              exit_m, next_close)
    return fill(S, d, t)


def fill(S, d: int, t: Trade) -> Trade:
    e, x = t.entry_m, t.exit_m
    t.plan_exit = x
    entry = t.entry_px
    if t.next_close:
        t.exit_px, t.reason = float(S.next_close[d]), "next_close"
    else:
        hi, lo, op = S.H[d, e:x + 1], S.L[d, e:x + 1], S.O[d, e:x + 1]
        n = len(hi)
        k_stop = k_tgt = n
        if t.stop is not None:
            hit = lo <= t.stop if t.side > 0 else hi >= t.stop
            if hit.any():
                k_stop = int(np.argmax(hit))
        if t.target is not None:
            hit = hi >= t.target if t.side > 0 else lo <= t.target
            if hit.any():
                k_tgt = int(np.argmax(hit))
        over = k_tgt < n and k_tgt > 0 and (op[k_tgt] >= t.target if t.side > 0 else op[k_tgt] <= t.target)
        if k_stop < n and (k_stop < k_tgt or (k_stop == k_tgt and not over)):
            o = op[k_stop]
            gapped = o < t.stop if t.side > 0 else o > t.stop
            t.exit_px, t.reason = float(o if gapped else t.stop), "stop"
            t.exit_m = e + k_stop
        elif k_tgt < n:
            t.exit_px, t.reason = float(op[k_tgt] if over else t.target), "target"
            t.exit_m = e + k_tgt
        else:
            t.exit_px, t.reason = float(S.C[d, x]), "time"
    t.ret = t.side * (t.exit_px / entry - 1.0)
    if t.stop is not None and t.stop != entry:
        t.r = t.ret / (abs(entry - t.stop) / entry)
    return t
