"""Does a leg pass? Four tests, all required (spec section 2):

1. >= 4 of 5 chronological periods positive, with a gap of horizon + embargo sessions
   cut from the end of each period so no forward window spans two periods.
2. Size-corrected Newey-West t >= 3.0 (overlapping holding periods make naive t
   overstate confidence; 3.0 rather than 2.0 because hundreds of tests are run).
   See "Sizing the t" below — pass_t() is the one t every decision reads.
3. Positive in up-market AND down-market dates, each with >= 60 dates.
(4. Redundancy is decided across signals in evaluate.prune_redundant.)

Sizing the t
------------
The spec says "Newey-West, lag = horizon". Its intent is that a pure-noise leg reaches
t >= 3 about as rarely as a normal does (one-sided 0.00135). Measured, lag = horizon
does not deliver that at long horizons: the Bartlett kernel underweights the
autocovariances of overlapping h-day returns, and with ~2,500 / h effectively
independent observations the variance estimate itself is noisy. Simulation
(scripts/nw_lag_sim.py: pure-noise overlapping h-day returns, sum of h iid normals,
n = N - h dates, 100,000 draws per cell; standard error of each P about 0.00015):

    h    N     raw NW lag=1h   lag=2h   lag=3h   | rule: lag=3h, t / (1 + 4 lag/n)
    2    2520         0.0034   0.0022   0.0021   | 0.0018
    5    2520         0.0057   0.0031   0.0024   | 0.0020
    21   2520         0.0078   0.0041   0.0037   | 0.0019
    63   2520         0.0101   0.0072   0.0077   | 0.0012
    126  2520         0.0153   0.0135   0.0168   | 0.0014
    63   3276         0.0093   0.0058   0.0064   | 0.0014
    126  3276         0.0125   0.0102   0.0124   | 0.0011
    180  3276         0.0168   0.0145   0.0187   | 0.0013
    252  3276         0.0214   0.0211   0.0285   | 0.0013

No lag multiple alone holds P(t >= 3) <= 0.003 at h = 63 and 126 (longer lags trade
bias for a noisier variance estimate), so the rule has two parts:

  * lag = NW_LAG_MULTIPLE x horizon (3h): best raw size at short horizons;
  * the t is divided by 1 + NW_SMALL_SAMPLE_SCALE x lag / n (4.0), an empirically calibrated
    shrink that is negligible when the lag is small relative to the dates (h = 2:
    about 1%) and grows as the effective sample shrinks (h = 126, 10 years: about 1.6).

Every horizon in the table, including bucket 7's 252 on 13 years, measures <= 0.0020
(target <= 0.003).
If the rule is wrong it errs strict: fewer passes at long horizons, never more.

History guard
-------------
judge() refuses a leg with fewer than n_periods x (horizon + embargo) x 2 dates — each
of the five periods must hold at least two non-overlapping holding windows after its
gap is cut. Bucket 7 (252 sessions): 5 x 257 x 2 = 2,570 dated legs, plus the 252
sessions at the end that have no forward return yet, is ~11.2 years of evaluation
history, so the weekly run uses --years 13 (spec: >= 10 years where data allows).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


NW_LAG_MULTIPLE = 3            # Bartlett lag = 3 x horizon
NW_SMALL_SAMPLE_SCALE = 4.0     # t / (1 + 4 x lag / n)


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


def nw_lag(horizon: int) -> int:
    return NW_LAG_MULTIPLE * int(horizon)


def small_sample_factor(lag: int, n: int) -> float:
    return 1.0 + NW_SMALL_SAMPLE_SCALE * lag / n


def pass_t(x: pd.Series, horizon: int) -> float:
    """The t the pass bar reads for an h-day leg: Newey-West at lag nw_lag(h), shrunk
    by small_sample_factor (module docstring: sized by simulation)."""
    n = int(pd.Series(x).notna().sum())
    lag = nw_lag(horizon)
    t = newey_west_t(x, lag)
    return t / small_sample_factor(lag, n) if n else float("nan")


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
    t = pass_t(s, horizon)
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
