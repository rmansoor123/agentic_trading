"""Factor neutralization and market-regime classification — pure, no IO.

Raw factors carry uncontrolled sector, size and beta exposure. When `pullback_20d`
ranks a name highly it may be saying "this stock pulled back" or merely "small caps
fell this week" — and the second is a macro bet nobody chose to make. Neutralizing
strips the shared component and leaves the stock-specific residual, which is what a
stock-selection signal is supposed to measure.

Two ways to do it, both standard:

* DEMEAN by group — subtract the group mean. Simple, exactly right for a categorical
  exposure like sector.
* REGRESS OUT continuous controls — fit factor ~ controls cross-sectionally and keep
  the residual. Needed for size and beta, where the exposure is a number, not a label.

Regime classification is the second half. A factor that works in trending markets and
fails in reversals has an average IC near zero, which reads as "no signal" when the
truth is "conditional signal". Measuring IC within regime is what separates those.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def demean_by_group(values: pd.Series, groups: pd.Series,
                    min_group_size: int = 10) -> pd.Series:
    """Subtract each group's mean. Groups below `min_group_size` fall back to the
    overall mean, since a two-name sector's mean is that name.
    """
    df = pd.DataFrame({"v": values, "g": groups.fillna("(none)")})
    sizes = df.groupby("g")["v"].transform("size")
    means = df.groupby("g")["v"].transform("mean")
    overall = df["v"].mean()
    adj = means.where(sizes >= min_group_size, overall)
    return df["v"] - adj


def regress_out(target: pd.Series, controls: pd.DataFrame,
                min_obs: int = 30) -> pd.Series:
    """Cross-sectional OLS residual of `target` on `controls`, with an intercept.

    Returns the target unchanged when there is too little data or the controls are
    degenerate — never raises, since one bad date must not abort a panel-wide run.
    """
    m = target.notna() & controls.notna().all(axis=1)
    if m.sum() < min_obs:
        return target
    y = target[m].to_numpy(dtype="float64")
    X = controls[m].to_numpy(dtype="float64")
    X = np.column_stack([np.ones(len(X)), X])
    try:
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    except np.linalg.LinAlgError:
        return target
    resid = pd.Series(np.nan, index=target.index, dtype="float64")
    resid[m] = y - X @ beta
    return resid


def neutralize_cross_section(df: pd.DataFrame, factor: str,
                             sector_col: str = "sector",
                             size_col: str | None = "log_mcap",
                             beta_col: str | None = "beta",
                             min_group_size: int = 10) -> pd.Series:
    """Remove sector, size and beta exposure from one factor on one date.

    Sector first (categorical demean), then size and beta regressed out of the residual.
    Size enters as LOG market cap — raw cap spans four orders of magnitude, and a linear
    control on it would be dominated by a handful of mega-caps.
    """
    out = df[factor]
    if sector_col in df.columns:
        out = demean_by_group(out, df[sector_col], min_group_size)
    controls = [c for c in (size_col, beta_col) if c and c in df.columns]
    if controls:
        out = regress_out(out, df[controls])
    return out


def neutralize_panel(panel: pd.DataFrame, factors: list[str], **kw) -> pd.DataFrame:
    """Neutralize each factor within each date. Adds `<factor>_neu` columns.

    Per date, never pooled: a cross-sectional signal is a statement about names
    relative to each other on the same day.
    """
    present = [f for f in factors if f in panel.columns]
    out = panel.copy()
    for f in present:
        out[f + "_neu"] = np.nan
    for _, idx in panel.groupby("date", sort=False).groups.items():
        chunk = panel.loc[idx]
        for f in present:
            out.loc[idx, f + "_neu"] = neutralize_cross_section(chunk, f, **kw)
    return out


# ---- market regime ------------------------------------------------------

def classify_regimes(benchmark: pd.DataFrame, vol_window: int = 20,
                     trend_window: int = 200) -> pd.DataFrame:
    """Label each date by market trend and volatility state.

    Both are computed from data available AT that date — a trailing MA and trailing
    realised vol — so a regime label never depends on the future. Splitting IC by a
    lookahead regime label would be a subtle and very flattering bug.

    Returns `date, trend, vol, regime` where trend is up/down, vol is low/high relative
    to the trailing median, and regime is their combination.
    """
    b = benchmark.sort_values("date").copy()
    close = b["close"].astype("float64")
    b["ma"] = close.rolling(trend_window, min_periods=trend_window // 2).mean()
    b["trend"] = np.where(close >= b["ma"], "up", "down")
    ret = close.pct_change()
    rv = ret.rolling(vol_window).std()
    # Expanding median, so "high vol" means high relative to history KNOWN at the time.
    med = rv.expanding(min_periods=vol_window * 3).median()
    b["vol"] = np.where(rv >= med, "high", "low")
    b.loc[b["ma"].isna(), "trend"] = "unknown"
    b.loc[med.isna(), "vol"] = "unknown"
    b["regime"] = b["trend"] + "/" + b["vol"]
    return b[["date", "trend", "vol", "regime"]]


def attach_regimes(panel: pd.DataFrame, regimes: pd.DataFrame) -> pd.DataFrame:
    """Join regime labels onto a panel by date."""
    return panel.merge(regimes, on="date", how="left")
