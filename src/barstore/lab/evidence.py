"""What the trades of a rule can and cannot prove. One place for every verdict.

Trades of one month move together and long holds overlap, so whole blocks of months are drawn again and again (circular block bootstrap) instead of single trades. Forty rules tried means some look good
by luck, so the chance is also corrected for the number tried (Holm). Three different things are kept apart: does it make money (net), does it beat the average stock over the same days (ex),
and could the test have seen an edge at all (seen: the smallest edge found four times in five).

Labels: under validation  ahead even after the correction for all rules tried, in both halves, year by year, and at double costs. Not proven: it still needs years nobody has looked at.
        promising         ahead with a chance under 5% on its own, in both halves and at double costs; the correction for many tries is not passed.
        rejected          even the top of the range is under 0.5 points a trade: this version is not worth trading. Says nothing about other versions.
        inconclusive      everything else. Not the same as unprofitable.
        restricted        the data for companies that no longer trade is missing, so no verdict is allowed."""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

WORTH, DRAWS, LEAST = 0.005, 10_000, 50
WIDEN = 1.2                                            # on random rules with real prices the plain range held the truth 87 to 90% of the time instead of 95 (phase1_power.py); this puts it right
LABELS = {"under validation": "Under validation", "promising": "Ahead, may be luck", "inconclusive": "Inconclusive", "rejected": "Rejected in this version", "restricted": "Cannot be judged: data missing", "few": "Too few trades"}
_z = NormalDist().inv_cdf


def bootstrap(x: pd.Series, day: pd.Series, hold: float, draws: int = DRAWS, seed: int = 1) -> dict | None:
    """The average of x a trade with its 95% range, standard error, and the chance of doing this well with no edge at all (one-sided). `day`: when each trade was decided."""
    m = pd.to_datetime(day.astype(str).str[:7])
    ok = x.notna().to_numpy()
    g = x[ok].groupby(m[ok]).agg(["sum", "size"])
    g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="MS"), fill_value=0)
    n = len(g)
    if n < 24 or ok.sum() < LEAST:
        return None
    block = min(n // 4, 3 + int(hold // 21))
    r = np.random.default_rng(seed)
    at = (r.integers(0, n, (draws, math.ceil(n / block)))[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n] % n
    s, k = g["sum"].to_numpy(float), g["size"].to_numpy(float)
    mean, got = s.sum() / k.sum(), s[at].sum(1) / np.maximum(k[at].sum(1), 1)
    got = mean + WIDEN * (got - mean)
    return {"mean": mean, "low": float(np.quantile(got, .025)), "high": float(np.quantile(got, .975)), "se": float(got.std()), "p": float((1 + (got - mean >= mean).sum()) / (draws + 1)), "months": n}


def holm(p: list[float], tried: int | None = None) -> list[float]:
    """The chances corrected for the number of rules tried, `tried` if more were tried than are listed."""
    n, out, high = max(tried or 0, len(p)), [0.0] * len(p), 0.0
    for k, i in enumerate(np.argsort(p)):
        high = max(high, min(1.0, (n - k) * p[i]))
        out[i] = high
    return out


def seen(se: float, tried: int = 1, power: float = 0.8) -> float:
    """The smallest true edge a trade that this test finds with the given power, at 5% one-sided, corrected for the number tried."""
    return (_z(1 - 0.05 / tried) + _z(power)) * se


def power(edge: float, se: float, tried: int = 1) -> float:
    """How often a true edge of this size would be found."""
    return NormalDist().cdf(edge / se - _z(1 - 0.05 / tried))


def walk_forward(z: pd.DataFrame, start: int = 2017) -> dict:
    """Year by year as one would have lived it: a rule is traded in a year only if all its trades finished before that year were ahead of the average stock. z: d, exit, ex, r."""
    took, years = [], []
    for y in range(start, int(z["d"].max()[:4]) + 1):
        past, now = z[z["exit"] < f"{y}-01-01"], z[z["d"].str[:4] == str(y)]
        if len(past) >= LEAST and past["ex"].mean() > 0 and len(now):
            took.append(now)
            years.append(now["ex"].mean() > 0)
    t = pd.concat(took) if took else z.iloc[:0]
    return {"years": len(years), "right": int(sum(years)), "trades": len(t), "ex": float(t["ex"].mean()) if len(t) else None, "net": float(t["r"].mean()) if len(t) else None}


def judge(ex: dict | None, chance: float, early: float, late: float, double_cost: float, walk: float | None, usable: bool = True) -> str:
    if not usable:
        return "restricted"
    if ex is None:
        return "few"
    steady = ex["mean"] > 0 and early > 0 and late > 0 and double_cost > 0
    if steady and chance < .05 and (walk or 0) > 0:
        return "under validation"
    if steady and ex["p"] < .05:
        return "promising"
    return "rejected" if ex["high"] < WORTH else "inconclusive"
