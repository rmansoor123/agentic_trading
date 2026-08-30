"""Factor evaluation — IC, decay, monotonicity, correlation. Pure, no IO.

Which of the 51 metrics actually carry information, at which horizon, and which are
duplicates of each other. Everything downstream is judgement until this is measured:
bucket 5 currently equal-weights six momentum-family factors, and if they are 0.9
correlated that is one signal counted six times, silently dominating the composite.

The metric is the INFORMATION COEFFICIENT: the cross-sectional Spearman correlation
between a factor's value on day t and forward return over the next h days. One number
per date gives an IC time series, and what matters is not any single value but

    ICIR = mean(IC) / std(IC)

the consistency of the relationship. A factor with mean IC 0.02 that is positive most
days beats one averaging 0.05 through wild swings. Realistic equity factor ICs are
0.02-0.05 — anything much larger on real data means a bug or lookahead, not an edge.

Spearman rather than Pearson throughout: it is rank-based, so a single outlier cannot
manufacture a correlation. That is the same defect that made raw z-scores reach |75|
in the original composite.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class ICResult:
    factor: str
    horizon: int
    n_dates: int
    mean_ic: float
    std_ic: float
    icir: float
    hit_rate: float                     # share of dates with IC of the expected sign
    t_stat: float
    series: list = field(default_factory=list, repr=False)


def _spearman(a: pd.Series, b: pd.Series) -> float | None:
    """Rank correlation, robust to outliers. None when the sample is too thin."""
    m = a.notna() & b.notna()
    if m.sum() < 20:
        return None
    ra, rb = a[m].rank(), b[m].rank()
    if ra.std() == 0 or rb.std() == 0:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


def information_coefficient(panel: pd.DataFrame, factor: str, fwd_col: str,
                            min_names: int = 20) -> ICResult | None:
    """IC time series for one factor at one horizon, plus its summary statistics.

    Computed per DATE and then averaged, never pooled. Pooling every ticker-day into
    one correlation would let a few large days dominate and would ignore that names on
    the same date share market-wide moves.
    """
    if factor not in panel.columns or fwd_col not in panel.columns:
        return None
    ics = []
    for date, g in panel.groupby("date", sort=True):
        if len(g) < min_names:
            continue
        ic = _spearman(g[factor], g[fwd_col])
        if ic is not None:
            ics.append((date, ic))
    if len(ics) < 20:
        return None
    vals = np.array([v for _, v in ics])
    mean, std = float(vals.mean()), float(vals.std(ddof=1))
    icir = mean / std if std > 0 else 0.0
    # t-stat on the mean IC. NOTE: overlapping forward windows make consecutive ICs
    # serially correlated, so this OVERSTATES significance. Treat it as a ranking aid,
    # not a p-value.
    t = mean / (std / np.sqrt(len(vals))) if std > 0 else 0.0
    return ICResult(factor=factor, horizon=int(fwd_col.split("_")[1].rstrip("d")),
                    n_dates=len(vals), mean_ic=mean, std_ic=std, icir=icir,
                    hit_rate=float((np.sign(vals) == np.sign(mean)).mean()),
                    t_stat=float(t), series=[(d, float(v)) for d, v in ics])


def decay_curve(panel: pd.DataFrame, factor: str, horizons) -> dict[int, float]:
    """Mean IC at each horizon — where a factor's information actually lives.

    The peak is the horizon that factor belongs to. A factor whose IC peaks at 63 days
    contributes noise to a 3-day setup no matter how sensible it looks there.
    """
    out = {}
    for h in horizons:
        r = information_coefficient(panel, factor, f"fwd_{h}d")
        if r is not None:
            out[h] = r.mean_ic
    return out


def quantile_returns(panel: pd.DataFrame, factor: str, fwd_col: str,
                     n_bins: int = 5, min_names: int = 50) -> dict | None:
    """Mean forward return per factor quintile, and whether the pattern is monotone.

    Monotonicity separates a real factor from a lucky tail. A factor where only the top
    bin works is usually a handful of outliers; one that steps cleanly across all five
    is describing something systematic.
    """
    rows = []
    for date, g in panel.groupby("date", sort=True):
        g = g.dropna(subset=[factor, fwd_col])
        if len(g) < min_names:
            continue
        # Winsorise forward returns within the date before averaging. Raw means are
        # dominated by a few extreme movers — an unwinsorised run reported a quintile
        # mean of +3875%, which is one lottery ticket, not a bin. Same fat-tail defect
        # already fixed in calibration.evaluate.
        lo, hi = g[fwd_col].quantile(0.01), g[fwd_col].quantile(0.99)
        g = g.assign(**{fwd_col: g[fwd_col].clip(lo, hi)})
        try:
            bins = pd.qcut(g[factor].rank(method="first"), n_bins, labels=False)
        except ValueError:
            continue
        rows.append(g.assign(_bin=bins).groupby("_bin")[fwd_col].mean())
    if len(rows) < 20:
        return None
    means = pd.concat(rows, axis=1).mean(axis=1)
    vals = [float(means.get(i, np.nan)) for i in range(n_bins)]
    if any(np.isnan(v) for v in vals):
        return None
    inc = all(vals[i] <= vals[i + 1] for i in range(n_bins - 1))
    dec = all(vals[i] >= vals[i + 1] for i in range(n_bins - 1))
    # Spearman of bin index against mean return: 1.0 = perfectly monotone increasing.
    ranks = np.arange(n_bins)
    mono = float(np.corrcoef(ranks, pd.Series(vals).rank())[0, 1])
    return {"bins": vals, "spread": vals[-1] - vals[0],
            "monotone": inc or dec, "monotonicity": mono, "n_dates": len(rows)}


def factor_correlation(panel: pd.DataFrame, factors: list[str],
                       min_names: int = 50) -> pd.DataFrame:
    """Average cross-sectional rank correlation between factors.

    Computed per date and averaged, so it measures how similarly factors RANK names on
    a typical day. Two factors above ~0.8 here are one factor for weighting purposes,
    and equal-weighting them doubles that signal without anyone deciding to.
    """
    present = [f for f in factors if f in panel.columns]
    if len(present) < 2:
        return pd.DataFrame()
    # Long-lookback factors (rsi needs 14 bars, pct_52w needs 252, ma_cross needs 200)
    # are entirely NaN on early dates. Averaging matrices that contain NaN columns
    # propagates NaN through the whole result — an earlier run returned NaN for every
    # pair involving pct_52w. Require every factor to be present on a date before that
    # date contributes.
    mats = []
    for _, g in panel.groupby("date", sort=True):
        g = g[present].dropna()
        if len(g) < min_names:
            continue
        c = g.rank().corr(method="pearson")      # rank + pearson == spearman
        if c.isna().any().any():
            continue
        mats.append(c)
    if not mats:
        return pd.DataFrame()
    return sum(mats) / len(mats)


def redundant_groups(corr: pd.DataFrame, threshold: float = 0.8) -> list[list[str]]:
    """Clusters of factors that rank names near-identically.

    Single-link clustering: any factor correlated above `threshold` with any member
    joins the group, because redundancy is transitive for weighting purposes.
    """
    if corr.empty:
        return []
    cols = list(corr.columns)
    seen, groups = set(), []
    for f in cols:
        if f in seen:
            continue
        group = {f}
        changed = True
        while changed:
            changed = False
            for g in cols:
                if g in group:
                    continue
                if any(abs(corr.loc[g, h]) >= threshold for h in group
                       if not pd.isna(corr.loc[g, h])):
                    group.add(g)
                    changed = True
        seen |= group
        if len(group) > 1:
            groups.append(sorted(group))
    return groups
