"""Standalone evaluation of the pressure metrics (spec 2026-12-19-flow-design.md,
"Evaluation"). Not the signal lab — the metrics are wired into the lab separately — but
the lab's own pass bar (barstore.lab.verdict.judge: Newey-West t >= 3 shrunk for small
samples, 4 of 5 sub-periods positive, positive in SPY-up and SPY-down markets).

Per date: forward returns winsorised at the 1st/99th percentile; names ranked on the
metric in its PRE-REGISTERED direction (pressure.ORIENTATION) into quintiles; the series
judged is top-quintile mean minus bottom-quintile mean. Nothing is chosen on the data:
the direction is fixed in advance and the train period is reported only to show whether
the test result had the same sign before. The verdict reads the TEST period alone.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from barstore.lab.verdict import judge

MIN_NAMES = 50                 # a date needs this many ranked names (10 per quintile)
QUINTILES = 5


def winsorize_by_date(panel: pd.DataFrame, col: str, lo=0.01, hi=0.99) -> pd.Series:
    g = panel.groupby("date")[col]
    return panel[col].clip(lower=g.transform(lambda s: s.quantile(lo)),
                           upper=g.transform(lambda s: s.quantile(hi)))


def date_series(panel: pd.DataFrame, metric: str, orient: int, horizons) -> pd.DataFrame:
    """Per date and horizon: spread (top - bottom quintile), long (top - mean), short
    (mean - bottom), and the rank IC — all in the metric's pre-registered direction.
    `panel` must carry w_fwd_<h> (winsorised forward returns)."""
    p = panel[["date", metric, *[f"w_fwd_{h}" for h in horizons]]].dropna(subset=[metric])
    if p.empty:
        return pd.DataFrame()
    n = p.groupby("date")[metric].transform("size")
    p = p[n >= MIN_NAMES].copy()
    if p.empty:
        return pd.DataFrame()
    pct = (orient * p[metric]).groupby(p["date"]).rank(pct=True, method="first")
    p["q"] = np.minimum((pct * QUINTILES).apply(math.ceil), QUINTILES).astype(int)
    out = {}
    for h in horizons:
        col = f"w_fwd_{h}"
        valid = p[col].notna()
        q = p[valid].groupby(["date", "q"])[col].mean().unstack()
        mean = p[valid].groupby("date")[col].mean()
        out[f"spread_{h}"] = q[QUINTILES] - q[1]
        out[f"long_{h}"] = q[QUINTILES] - mean
        out[f"short_{h}"] = mean - q[1]
        r = pct[valid]
        f = p.loc[valid, col].groupby(p.loc[valid, "date"]).rank(pct=True)
        out[f"ic_{h}"] = pd.DataFrame({"r": r, "f": f, "d": p.loc[valid, "date"]}) \
            .groupby("d").apply(lambda g: g["r"].corr(g["f"]), include_groups=False)
    return pd.DataFrame(out).sort_index()


def non_overlap_t(s: pd.Series, h: int) -> float:
    x = s.dropna().iloc[::h]
    if len(x) < 10 or x.std(ddof=1) == 0:
        return float("nan")
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def assess(series: pd.Series, h: int, regime: pd.Series, train_end: str) -> dict:
    s = series.dropna().sort_index()
    tr, te = s[s.index <= train_end], s[s.index > train_end]
    v = judge(te, h, regime) if len(te) else None
    return {
        "train_mean": float(tr.mean()) if len(tr) else float("nan"),
        "train_n": int(len(tr)),
        "test_mean": float(te.mean()) if len(te) else float("nan"),
        "test_n": int(len(te)),
        "t": v.t if v else float("nan"),
        "t_nonoverlap": non_overlap_t(te, h),
        "positive_periods": v.positive_periods if v else 0,
        "up_mean": v.up_mean if v else float("nan"),
        "down_mean": v.down_mean if v else float("nan"),
        "passed": bool(v and v.passed and len(tr) and tr.mean() > 0),
        "reasons": "; ".join((v.reasons if v else ["no test dates"])
                             + ([] if (len(tr) and tr.mean() > 0) else ["train mean not positive"])),
    }
