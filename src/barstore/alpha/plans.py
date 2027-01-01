"""The plan of a trade: entry, stop, target and the last day, and what it made in the past. One unit is the stock's usual daily swing (without the market's part, half a year, known that evening) times the root of the horizon.
  entry    the next open; not filled when it opens more than CHASE daily swings beyond the close, on the side of the trade
  stop     STOP units from the entry, at most WORST; a price that opens beyond it is left at the open
  target   TARGET units from the entry; a price that opens beyond it is left at the open
  time     else the close of the last session
Both stop and target on one day: the stop first, because a day's high and low do not say which came first."""
from __future__ import annotations

import numpy as np

STOP, TARGET, CHASE, WORST = 0.75, 1.5, 1.5, 0.20
UNFILLED, STOPPED, REACHED, TIME = 0, 1, 2, 3
WORDS = {UNFILLED: "not filled", STOPPED: "stop", REACHED: "target", TIME: "time"}


def distances(swing, h: int) -> tuple[np.ndarray, np.ndarray]:
    """(stop, target) as shares of the entry. swing: usual daily swing."""
    u = np.asarray(swing, float) * h ** .5
    return np.minimum(STOP * u, WORST), TARGET * u


def follow(w: dict, swing: np.ndarray, t: np.ndarray, j: np.ndarray, side: int, h: int) -> dict[str, np.ndarray]:
    """What the plan made from each row (session t, stock j), before costs: ret (NaN: not filled or not over), how, days. w: open, high, low, close, sessions x stocks, NaN where not traded."""
    O, H, L, C = w["open"], w["high"], w["low"], w["close"]
    T, n, s = len(O), len(t), swing[t, j].astype("float64")
    over = t + h < T
    e = np.where(over, O[np.minimum(t + 1, T - 1), j], np.nan).astype("float64")
    far = side * (e / C[t, j] - 1) > CHASE * s
    a, b = distances(s, h)
    b = np.minimum(b, .95) if side < 0 else b                                              # a price cannot fall by more than all of itself
    stop, goal = e * (1 - side * a), e * (1 + side * b)
    ret, how, days, last = np.full(n, np.nan), np.full(n, UNFILLED, "int8"), np.zeros(n, "int16"), e.copy()
    live = np.flatnonzero(over & np.isfinite(e) & np.isfinite(a) & ~far)
    for k in range(1, h + 1):
        if not len(live):
            break
        i, jj = t[live] + k, j[live]
        o, hi, lo, c = (x[i, jj].astype("float64") for x in (O, H, L, C))
        bad, good = (lo <= stop[live], hi >= goal[live]) if side > 0 else (hi >= stop[live], lo <= goal[live])
        worse, better = (np.fmin(o, stop[live]), np.fmax(o, goal[live])) if side > 0 else (np.fmax(o, stop[live]), np.fmin(o, goal[live]))
        first = good & ~bad | (good & (side * (o - goal[live]) >= 0))                       # it opened beyond the target: sold before the day could turn
        out = bad | good
        q = live[out]
        ret[q], how[q], days[q] = side * (np.where(first, better, worse)[out] / e[q] - 1), np.where(first[out], REACHED, STOPPED), k
        last[live] = np.where(np.isfinite(c), c, last[live])
        live = live[~out]
    for q in live[~np.isfinite(C[t[live] + h, j[live]].astype("float64"))] if len(live) else ():     # halted on its last day: sold at its next open, as everywhere else here; never traded again: its last price stands
        later = np.flatnonzero(np.isfinite(O[t[q] + h + 1:, j[q]]))
        last[q] = O[t[q] + h + 1 + later[0], j[q]] if len(later) else last[q]
    ret[live], how[live], days[live] = side * (last[live] / e[live] - 1), TIME, h
    return {"ret": ret, "how": how, "days": days}


def tonight(close: float, swing: float, side: int, h: int, cost: float) -> dict:
    """The plan in prices of this evening. The zone: from half a daily swing better than the close to the last price at which it is still taken."""
    a, b = (float(x) for x in distances(swing, h))
    b = min(b, .95) if side < 0 else b
    lo, hi = sorted((close * (1 - side * .5 * swing), close * (1 + side * CHASE * swing)))
    return {"entry": close, "zone": [lo, hi], "stop": close * (1 - side * a), "target": close * (1 + side * b), "risk": a, "gain": b, "cost": cost, "ratio": (b - cost) / (a + cost) if a + cost > 0 else None,
            "needed": (a + cost) / (a + b) if a + b > 0 else None, "hold": h}


GONE = 21                                                                                    # sessions without a trade after which a stock counts as gone
WAITING, RUNNING, NO_FILL, LOST = "waiting", "running", "not filled", "no longer traded here"


def progress(w: dict, swing: float, t: int, j: int, side: int, h: int) -> dict:
    """Where the plan made at session t stands today: {status, ret (before costs), days, left: the session it ended}. The same rules as follow(), for a trade that may not be over."""
    O, H, L, C = (w[k][:, j] for k in ("open", "high", "low", "close"))
    T = len(O)
    if t + 1 >= T:
        return {"status": WAITING, "ret": None, "days": 0, "left": None}
    e = float(O[t + 1])
    if not np.isfinite(e) or not np.isfinite(swing) or side * (e / C[t] - 1) > CHASE * swing:
        return {"status": NO_FILL, "ret": None, "days": 0, "left": None}
    a, b = (float(x) for x in distances(swing, h))
    stop, goal, last = e * (1 - side * a), e * (1 + side * (min(b, .95) if side < 0 else b)), e
    for k in range(1, h + 1):
        if t + k >= T:
            return {"status": RUNNING, "ret": side * (last / e - 1), "days": k - 1, "left": None}
        o, hi, lo = float(O[t + k]), float(H[t + k]), float(L[t + k])
        bad, good = (lo <= stop, hi >= goal) if side > 0 else (hi >= stop, lo <= goal)
        if good and (not bad or side * (o - goal) >= 0):
            x = o if side * (o - goal) > 0 else goal
            return {"status": WORDS[REACHED], "ret": side * (x / e - 1), "days": k, "left": t + k}
        if bad:
            x = o if side * (o - stop) < 0 else stop
            return {"status": WORDS[STOPPED], "ret": side * (x / e - 1), "days": k, "left": t + k}
        last = float(C[t + k]) if np.isfinite(C[t + k]) else last
    if not np.isfinite(C[t + h]):                                                            # halted on its last day: as in follow(); what it is worth is not known before it trades again
        later = np.flatnonzero(np.isfinite(O[t + h + 1:]))
        if not len(later) and T - 1 - (t + h) < GONE:
            return {"status": RUNNING, "ret": side * (last / e - 1), "days": h, "left": None}
        last = float(O[t + h + 1 + later[0]]) if len(later) else last
    return {"status": WORDS[TIME], "ret": side * (last / e - 1), "days": h, "left": t + h}
