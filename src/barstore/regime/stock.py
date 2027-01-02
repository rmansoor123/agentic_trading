"""One stock: its strength, its form, and whether it is turning. Places of the day run from 0 (lowest) to 1 (highest) among the stocks that could be traded."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.intel import lifecycle as W
from barstore.regime.groups import first

FORMS = ("none clear", "breakout", "pullback", "reversal", "consolidation", "trending")
NEED = ("r_5", "r_21", "r_63", "r_126", "tight", "v_updown", "d_20", "d_50", "d_200", "slope_50", "own_63")
WITHIN, WAIT, UNIT = 21, 42, 21
TURNS = {                                               # name -> (what was, what is now, what confirms it)
    "strength": ("Underperformance to strength", "Among the weakest 40% over half a year, now among the strongest 30% over a month", "Among the strongest 40% over three months"),
    "expansion": ("Quiet to expansion", "Unusually quiet within a week, now above its 20-day high", "A usual month's move higher"),
    "buying": ("Selling to buying", "More volume on falling days two months ago, now more on rising days, still below its 200-day average", "Above its 200-day average"),
    "recovery": ("Lost pace to recovery", "Strong over half a year, lost pace, and now ahead again", "A three-month closing high"),
}


def place(x: pd.Series, day=None) -> np.ndarray:
    g = pd.Series(np.asarray(x, float)).groupby(np.zeros(len(x), int) if day is None else np.asarray(day))
    return ((g.rank() - .5) / g.transform("count")).to_numpy()


def describe(z: pd.DataFrame, sd, day=None) -> pd.DataFrame:
    """One row a stock: ahead (of the S&P 500 over 63 sessions), own (of its industry), faster (ahead over 21 by more than the pace of 63), quiet (place, 1 = quietest), buying (place of volume on rising days), half, month, quarter (places over 126, 21, 63), form.
    z: NEED, m_spy_21, m_spy_63 and the wave stages micro_up_stage, short_up_stage."""
    n = lambda c: z[c].to_numpy(float)
    a21, a63 = n("r_21") - n("m_spy_21"), n("r_63") - n("m_spy_63")
    p = {k: place(z[c], day) for k, c in (("half", "r_126"), ("month", "r_21"), ("quarter", "r_63"), ("week", "r_5"), ("buying", "v_updown"), ("width", "tight"))}
    sd = np.asarray(sd, float)
    st = lambda c: np.nan_to_num(n(c)) == W.IGNITION
    with np.errstate(invalid="ignore"):
        same = np.sign(n("d_50")) * np.sign(n("slope_50")) > 0
        form = np.select([st("micro_up_stage") | st("short_up_stage"), (p["half"] >= .8) & (n("d_50") > 0) & (p["week"] <= .2), (p["quarter"] <= .2) & (p["month"] >= .6), (p["width"] <= 1 / 3) & (np.abs(n("d_20")) <= sd * 5 ** .5), same & (np.abs(p["quarter"] - .5) >= .1)], [1, 2, 3, 4, 5], 0)
        faster = a21 > a63 / 3
    return pd.DataFrame({"ahead": a63, "ahead_21": a21, "own": n("own_63"), "faster": faster, "quiet": 1 - p["width"], "buying": p["buying"], "half": p["half"], "month": p["month"], "quarter": p["quarter"], "form": form.astype("int8")}, index=z.index)


def turns(a: dict[str, np.ndarray], last: np.ndarray, hi20: np.ndarray, sd: np.ndarray) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """{name: (forming, the slower sign)}, sessions x stocks. Forming: the first session in WITHIN with the signs. a: places (half, month, quarter, width, buying) and d_200, NaN where the stock could not be traded; last: closes; hi20: highest price of 20 sessions, today included."""
    back = lambda x, n: np.vstack([np.full((n, x.shape[1]), np.nan, "float32"), x[:-n]])
    with np.errstate(invalid="ignore"):
        was_quiet, slow = W.recent(a["width"] <= .2, 5), W.recent(a["month"] <= .3, 10)
        high = pd.DataFrame(last).rolling(63, min_periods=40).max().to_numpy()
        here = np.isfinite(a["month"])
        sign = {"strength": (a["half"] <= .4) & (a["month"] >= .7), "expansion": was_quiet & (last > back(hi20, 1)) & here, "buying": (back(a["buying"], 42) <= 1 / 3) & (a["buying"] >= 2 / 3) & (a["d_200"] < 0), "recovery": (a["half"] >= .7) & slow & (a["month"] >= .5)}
        slower = {"strength": a["quarter"] >= .6, "expansion": None, "buying": a["d_200"] > 0, "recovery": last >= high}
    return {k: (first(v, WITHIN), slower[k]) for k, v in sign.items()}


def confirm(name: str, t: np.ndarray, j: np.ndarray, slower, last: np.ndarray, sd: np.ndarray) -> np.ndarray:
    """Sessions from forming to confirmed for cases (t, j); -1: not within WAIT sessions (or not yet)."""
    T, out = len(last), np.full(len(t), -1, "int16")
    goal = last[t, j] * (1 + sd[t, j] * UNIT ** .5) if name == "expansion" else None
    for k in range(0 if slower is not None else 1, WAIT + 1):
        d = np.minimum(t + k, T - 1)
        with np.errstate(invalid="ignore"):
            hit = (last[d, j] >= goal) if slower is None else slower[d, j]
        m = (out < 0) & (t + k < T) & hit
        out[m] = k
    return out
