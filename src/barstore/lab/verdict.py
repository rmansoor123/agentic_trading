"""Does a leg pass? Four tests, all required (spec section 2):

1. >= 4 of 5 chronological periods positive, with a gap of horizon + embargo sessions
   cut from the end of each period so no forward window spans two periods.
2. Newey-West t >= 3.0 with lag = horizon (overlapping holding periods make naive t
   overstate confidence; 3.0 rather than 2.0 because hundreds of tests are run).
3. Positive in up-market AND down-market dates, each with >= 60 dates.
(4. Redundancy is decided across signals in evaluate.prune_redundant.)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PassBar:
    min_t: float = 3.0
    n_periods: int = 5
    min_positive_periods: int = 4
    embargo: int = 5
    min_regime_dates: int = 60


def newey_west_t(x: pd.Series, lag: int) -> float:
    v = pd.Series(x).dropna().to_numpy(dtype="float64")
    n = len(v)
    if n < 30:
        return float("nan")
    e = v - v.mean()
    s = e @ e / n
    L = min(lag, n - 1)
    for k in range(1, L + 1):
        s += 2 * (1 - k / (L + 1)) * (e[k:] @ e[:-k] / n)
    se = math.sqrt(s / n) if s > 0 else 0.0
    return float(v.mean() / se) if se > 0 else float("nan")


def period_means(series: pd.Series, n_periods: int, gap: int) -> list[float]:
    s = series.dropna().sort_index()
    blocks = np.array_split(np.arange(len(s)), n_periods)
    out = []
    for i, idx in enumerate(blocks):
        if i < n_periods - 1:
            idx = idx[:max(0, len(idx) - gap)]
        out.append(float(s.iloc[idx].mean()) if len(idx) else float("nan"))
    return out


def regime_means(series: pd.Series, regime: pd.Series) -> dict[str, tuple[float, int]]:
    s = series.dropna()
    r = regime.reindex(s.index)
    out = {}
    for k in ("up", "down"):
        part = s[r == k]
        out[k] = (float(part.mean()) if len(part) else float("nan"), int(len(part)))
    return out


@dataclass
class Verdict:
    n_dates: int
    mean: float
    t: float
    periods: list[float]
    positive_periods: int
    up_mean: float
    up_n: int
    down_mean: float
    down_n: int
    passed: bool
    reasons: list[str] = field(default_factory=list)


def judge(series: pd.Series, horizon: int, regime: pd.Series,
          bar: PassBar = PassBar()) -> Verdict:
    s = series.dropna().sort_index()
    reasons = []
    gap = horizon + bar.embargo
    if len(s) < bar.n_periods * gap * 2:
        reasons.append(f"too little history ({len(s)} dates for a {horizon}-day horizon)")
    t = newey_west_t(s, horizon)
    if not (t >= bar.min_t):
        reasons.append(f"t {t:.2f} < {bar.min_t}")
    periods = period_means(s, bar.n_periods, gap)
    pos = sum(1 for p in periods if p > 0)
    if pos < bar.min_positive_periods:
        reasons.append(f"{pos}/{bar.n_periods} periods positive")
    rm = regime_means(s, regime)
    for k in ("up", "down"):
        mean, n = rm[k]
        if n < bar.min_regime_dates:
            reasons.append(f"only {n} {k}-market dates")
        elif not mean > 0:
            reasons.append(f"{k}-market mean {mean:+.4%}")
    return Verdict(n_dates=len(s), mean=float(s.mean()) if len(s) else float("nan"),
                   t=t, periods=periods, positive_periods=pos,
                   up_mean=rm["up"][0], up_n=rm["up"][1],
                   down_mean=rm["down"][0], down_n=rm["down"][1],
                   passed=not reasons, reasons=reasons)
