"""Daily buying/selling-pressure metrics (spec 2026-12-19-flow-design.md, "Metrics").

Every trade has a buyer and a seller, so "buying pressure" means volume concentrated on
up days, closes near the day's high, and volume rising with price; "selling pressure" the
mirror. All metrics use only the row's own day and earlier days. FINRA inputs are
point-in-time: a day's short-sale volume is used from the next session (it is published
after the close), and a short-interest figure from its `available_from` session.

Inputs per ticker: date-sorted adjusted open/high/low/close and raw volume (split-adjusted
prices; the metrics are ratios, so the adjustment basis does not move them).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

VOL_AVG = 50                         # "above-average volume" = above the prior 50 sessions
PRICE_METRICS = ["acc_dist_20", "acc_dist_60", "updown_vol_20", "updown_vol_60",
                 "clv_20", "clv_60", "cmf_20", "obv_slope_20"]
FINRA_METRICS = ["short_ratio_5", "short_ratio_z", "short_of_consolidated_5",
                 "si_pct_shares", "days_to_cover", "si_change"]
METRICS = PRICE_METRICS + FINRA_METRICS

# Pre-registered direction: +1 = high value expected to outperform, -1 = underperform.
ORIENTATION = {
    "acc_dist_20": 1, "acc_dist_60": 1, "updown_vol_20": 1, "updown_vol_60": 1,
    "clv_20": 1, "clv_60": 1, "cmf_20": 1, "obv_slope_20": 1,
    "short_ratio_5": -1, "short_ratio_z": -1, "short_of_consolidated_5": -1,
    "si_pct_shares": -1, "days_to_cover": -1, "si_change": -1,
}


def close_location(high, low, close) -> np.ndarray:
    """((close - low) - (high - close)) / (high - low): +1 at the high, -1 at the low,
    0 on a zero-range day."""
    h, l, c = (np.asarray(x, dtype="float64") for x in (high, low, close))
    rng = h - l
    with np.errstate(invalid="ignore", divide="ignore"):
        v = ((c - l) - (h - c)) / rng
    return np.where(rng > 0, v, 0.0)


def price_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """One ticker, date-sorted: adds PRICE_METRICS (+ helper avg_volume_20)."""
    c = df["close"].astype("float64")
    per = (df["raw_close"] / df["split_close"]).astype("float64") if {"raw_close", "split_close"} <= set(df) else 1.0       # today's shares in one of that day's
    v = (df["volume"].astype("float64") * per).fillna(0.0)                                          # one basis, or every split looks like a rush
    ret = c.pct_change()
    avg50 = v.rolling(VOL_AVG, min_periods=VOL_AVG).mean().shift(1)
    heavy = v > avg50
    acc = ((ret > 0) & heavy).astype("float64").where(avg50.notna())
    dist = ((ret < 0) & heavy).astype("float64").where(avg50.notna())
    up_v = v.where(ret > 0, 0.0)
    dn_v = v.where(ret < 0, 0.0)
    clv = pd.Series(close_location(df["high"], df["low"], c), index=df.index)
    sign = np.sign(ret).fillna(0.0)
    out = df.copy()
    for n in (20, 60):
        out[f"acc_dist_{n}"] = (acc.rolling(n, min_periods=n).sum()
                                - dist.rolling(n, min_periods=n).sum())
        u = up_v.rolling(n, min_periods=n).sum()
        d = dn_v.rolling(n, min_periods=n).sum()
        # log ratio with a 1-share floor: symmetric, finite on one-sided windows
        out[f"updown_vol_{n}"] = np.log((u + 1.0) / (d + 1.0)).where(u.notna() & d.notna())
        out[f"clv_{n}"] = clv.rolling(n, min_periods=n).mean()
    vs20 = v.rolling(20, min_periods=20).sum()
    with np.errstate(invalid="ignore", divide="ignore"):
        out["cmf_20"] = ((clv * v).rolling(20, min_periods=20).sum() / vs20).where(vs20 > 0)
        out["obv_slope_20"] = ((sign * v).rolling(20, min_periods=20).sum() / vs20).where(vs20 > 0)
    out["avg_volume_20"] = v.rolling(20, min_periods=20).mean() / per                     # in the shares of that day, as the reports count
    return out


def short_volume_metrics(df: pd.DataFrame, sv: pd.DataFrame) -> pd.DataFrame:
    """Adds the short-volume metrics. `sv`: this ticker's rows (date, short_volume,
    finra_volume). Aligned to the bar dates, then shifted one session: day D's file is
    published after D's close, so the row for D sees up to D-1."""
    out = df.copy()
    if sv is None or sv.empty:
        for c in ("short_ratio_5", "short_ratio_z", "short_of_consolidated_5"):
            out[c] = np.nan
        return out
    s = sv.drop_duplicates("date").set_index("date").reindex(out["date"])
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = (s["short_volume"] / s["finra_volume"]).where(s["finra_volume"] > 0)
        of_cons = (s["short_volume"].to_numpy() / out["volume"].astype("float64").to_numpy())
    ratio = pd.Series(ratio.to_numpy(), index=out.index).shift(1)
    of_cons = pd.Series(np.where(np.isfinite(of_cons), of_cons, np.nan), index=out.index).shift(1)
    m5 = ratio.rolling(5, min_periods=4).mean()
    m20 = ratio.rolling(20, min_periods=15).mean()
    s20 = ratio.rolling(20, min_periods=15).std()
    out["short_ratio_5"] = m5
    out["short_ratio_z"] = ((m5 - m20) / s20).where(s20 > 0)
    out["short_of_consolidated_5"] = of_cons.clip(upper=1.0).rolling(5, min_periods=4).mean()
    return out


def short_interest_metrics(df: pd.DataFrame, si: pd.DataFrame, shares: float | None) -> pd.DataFrame:
    """Adds si_pct_shares, days_to_cover, si_change from the latest short-interest row
    whose `available_from` <= the row's date (as-of join: never a figure before its
    publication). Days to cover uses our consolidated 20-day average volume."""
    out = df.copy()
    if si is None or si["available_from"].isna().all():      # none, or none published yet (new listing)
        for c in ("si_pct_shares", "days_to_cover", "si_change"):
            out[c] = np.nan
        return out
    s = si.dropna(subset=["available_from"]).copy()
    s["key"] = pd.to_datetime(s["available_from"])
    s = s.sort_values(["key", "settlement_date"]).drop_duplicates("key", keep="last")
    left = pd.DataFrame({"row": out.index, "key": pd.to_datetime(out["date"])}).sort_values("key")
    j = pd.merge_asof(left, s[["key", "short_interest", "prev_short_interest"]],
                      on="key", direction="backward").set_index("row").reindex(out.index)
    si_now = j["short_interest"].astype("float64")
    prev = j["prev_short_interest"].astype("float64")
    per = (out["raw_close"] / out["split_close"]).astype("float64") if {"raw_close", "split_close"} <= set(out) else 1.0       # shares is today's count
    with np.errstate(invalid="ignore", divide="ignore"):
        out["si_pct_shares"] = si_now * per / shares if shares and shares > 0 else np.nan
        avg = out["avg_volume_20"] if "avg_volume_20" in out else \
            out["volume"].astype("float64").rolling(20, min_periods=20).mean()
        out["days_to_cover"] = (si_now / avg).where(avg > 0)
        out["si_change"] = (si_now / prev - 1.0).where(prev > 0)
    return out


def forward_returns(df: pd.DataFrame, horizons, sessions=None) -> pd.DataFrame:
    """Enter at the next open, exit at the close `h` sessions later (the lab's terms)."""
    from barstore.lab.engine import forward_returns as shared
    x = shared(df.assign(ticker=""), horizons, sessions=sessions if sessions is not None else sorted(set(df["date"])))
    return df.assign(**{f"fwd_{h}d": x[f"fwd_{h}d"] for h in horizons})


def ticker_metrics(df: pd.DataFrame, sv: pd.DataFrame | None, si: pd.DataFrame | None,
                   shares: float | None, horizons=(), sessions=None) -> pd.DataFrame:
    out = price_metrics(df.sort_values("date").reset_index(drop=True))
    out = short_volume_metrics(out, sv)
    out = short_interest_metrics(out, si, shares)
    if horizons:
        out = forward_returns(out, horizons, sessions)
    return out
