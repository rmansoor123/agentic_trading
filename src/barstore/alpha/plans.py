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


def follow(w: dict, swing: np.ndarray, t: np.ndarray, j: np.ndarray, side: int, h: int, lost=None) -> dict[str, np.ndarray]:
    """What the plan of Phase 6 made from each row (session t, stock j), before costs: ret (NaN: not filled, not over, or no result), how, days. Since Phase 7 the trades are followed in one place, trade/follow.py."""
    from barstore.trade import follow as F, rules as R, world
    x, y = F.trade(world.plain(w, swing, lost), t, j, side, h, R.USUAL)
    over = np.isin(y["how"], F.OVER)
    how = np.select([y["how"] == F.STOP, y["how"] == F.TARGET, over], [STOPPED, REACHED, TIME], UNFILLED).astype("int8")
    return {"ret": np.where(over, y["ret"], np.nan), "how": how, "days": np.where(over, y["days"], 0), "end": y["how"]}


def tonight(close: float, swing: float, side: int, h: int, cost: float) -> dict:
    """The plan in prices of this evening. The zone: from half a daily swing better than the close to the last price at which it is still taken."""
    a, b = (float(x) for x in distances(swing, h))
    b = min(b, .95) if side < 0 else b
    lo, hi = sorted((close * (1 - side * .5 * swing), close * (1 + side * CHASE * swing)))
    return {"entry": close, "zone": [lo, hi], "stop": close * (1 - side * a), "target": close * (1 + side * b), "risk": a, "gain": b, "cost": cost, "ratio": (b - cost) / (a + cost) if a + cost > 0 else None,
            "needed": (a + cost) / (a + b) if a + b > 0 else None, "hold": h}
