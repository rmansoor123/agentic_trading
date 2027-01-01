"""Fifteen factors in five families, three each, signed so that higher should do better; written down before any result. All of them are places among the stocks of the day, around zero, and an unknown fact counts as average."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.opportunity import features as F

FRESH = 60                                                             # sessions a report counts for
FAMILIES = {"momentum": ("Momentum", ("mom", "half", "high"), 63), "residual": ("Residual momentum", ("res_year", "res_half", "own"), 63), "reversal": ("Reversal", ("back_5", "res_back", "back_21"), 5),
            "drift": ("Earnings drift", ("move", "beat", "both"), 42), "rotation": ("Sector leadership", ("sec_63", "ind_21", "ind_126"), 21)}
NAMES = {"mom": "One year without the last month", "half": "126 days", "high": "Close to its one-year high", "res_year": "One year without the last month, beyond market and industry", "res_half": "Half a year without the last month, beyond market and industry",
         "own": "63 days against its industry", "back_5": "Fell over 5 days", "res_back": "Fell over 5 days, beyond market and industry", "back_21": "Fell over 21 days", "move": "Move on a report of the last 60 sessions",
         "beat": "Beat in the last 60 sessions", "both": "Beat and rise, or miss and fall", "sec_63": "Sector over 63 days", "ind_21": "Industry over 21 days", "ind_126": "Industry over 126 days"}
FACTORS = tuple(NAMES)
CONTEXT = {"c_swing": "vol_21", "c_dollars": "dollars", "c_size": "cap", "c_short": "si"}
INPUTS = (*FACTORS, *CONTEXT)
TIDE = {"m_spy_200": .07, "m_spy_21": .04, "m_vol": .006, "m_above50": .2}        # market facts and their usual spread
NEEDS = ("mom", "r_126", "hi_252", "own_63", "r_5", "r_21", "e_age", "e_move", "e_beat", "s_63", "i_21", "i_126", "vol_21", "dollars", "cap", "si", *TIDE)
OWN = ("res_year", "res_half", "res_back", "beta")                     # worked out from prices here, the rest is in the database


def residuals(D, base: dict) -> dict[str, pd.DataFrame]:
    """What a stock did beyond the market's part and beyond its industry, in its own swings. base: intel/lifecycle.py base()."""
    own = base["own"].diff().where(base["r"].notna())
    D.ok = F.eligible(D)
    x = own - F._group(D, own, D.ind, 5).fillna(0.0)
    part = lambda a, n, least: (a.rolling(n, min_periods=least).sum() / (a.rolling(n, min_periods=least).std() * n ** .5))
    late = x.shift(21)
    m, r = base["m"], base["r"]
    cov = r.mul(m, axis=0).rolling(252, min_periods=126).mean() - r.rolling(252, min_periods=126).mean().mul(m.rolling(252, min_periods=126).mean(), axis=0)
    return {"res_year": part(late, 231, 126), "res_half": part(late, 105, 63), "res_back": -(x.rolling(5, min_periods=4).sum() / (x.shift(5).rolling(63, min_periods=40).std() * 5 ** .5)), "beta": cov.div(m.rolling(252, min_periods=126).var(), axis=0).clip(-1, 4)}


def signed(z: pd.DataFrame) -> pd.DataFrame:
    """The factors as numbers, higher is better. z: NEEDS and OWN."""
    fresh = z["e_age"] <= FRESH
    way = np.sign(z["e_beat"])
    out = {"mom": z["mom"], "half": z["r_126"], "high": z["hi_252"], "res_year": z["res_year"], "res_half": z["res_half"], "own": z["own_63"], "back_5": -z["r_5"], "res_back": z["res_back"], "back_21": -z["r_21"],
           "move": z["e_move"].where(fresh), "beat": way.where(fresh), "both": z["e_move"].where(fresh & (way * z["e_move"] > 0)), "sec_63": z["s_63"], "ind_21": z["i_21"], "ind_126": z["i_126"]}
    return pd.DataFrame({**out, **{k: z[v] for k, v in CONTEXT.items()}}, z.index).astype("float32")


def places(z: pd.DataFrame) -> pd.DataFrame:
    """Places of the day from -0.5 to 0.5; unknown is 0. z: one or many whole days, with a column date."""
    x = signed(z)
    return (x.groupby(z["date"]).rank(pct=True) - .5 - .5 / x.groupby(z["date"]).transform("count")).fillna(0.0).astype("float32")


def tide(z: pd.DataFrame) -> np.ndarray:
    """The market's facts on one scale: the same for all stocks of a day."""
    mid = {"m_vol": .01, "m_above50": .55}
    return np.column_stack([((z[k] - mid.get(k, 0)) / s).clip(-3, 3).fillna(0.0) for k, s in TIDE.items()]).astype("float32")


def families(p: pd.DataFrame) -> pd.DataFrame:
    """Each family as the plain average of its three places, and `equal`, the plain average of the five families (each as a place of the day first would change nothing in order, so the averages are used as they are)."""
    out = pd.DataFrame({k: p[list(v[1])].mean(axis=1) for k, v in FAMILIES.items()}, p.index)
    return out.assign(equal=out.mean(axis=1)).astype("float32")
