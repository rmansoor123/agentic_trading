"""Signals derivable from prices that the metric library does not have yet.

Lottery family — stocks that behave like lottery tickets have a long record of
underperforming, which makes them short candidates:
  * max_ret_21: largest single-day return in the last 21 sessions (Bali, Cakici &
    Whitelaw 2011, "MAX").
  * ivol_63: idiosyncratic volatility — the part of daily-return variance SPY does not
    explain, annualised (Ang, Hodrick, Xing & Zhang 2006).
  * skew_63: skewness of daily returns (Boyer, Mitton & Vorkink 2010).
Liquidity family:
  * log_dollar_volume: log of 20-day mean close x volume. Measured ICIR -0.49
    (docs/DECISIONS.md, 2026-09-08) — the illiquidity premium.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.calibration import _roll

_TD = 252


def add_lab_signals(df: pd.DataFrame, bench: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["ticker", "date"]).reset_index(drop=True)
    df["_r"] = df.groupby("ticker", sort=False)["close"].pct_change()

    df["max_ret_21"] = _roll(df, "_r", 21, "max", minp=15)
    df["skew_63"] = _roll(df, "_r", 63, "skew", minp=40)

    m = bench[["date", "close"]].drop_duplicates("date").sort_values("date")
    m = m.assign(_m=m["close"].pct_change())[["date", "_m"]]
    df = df.merge(m, on="date", how="left").sort_values(["ticker", "date"]) \
        .reset_index(drop=True)
    both = df["_r"].notna() & df["_m"].notna()
    df["_rr"] = df["_r"].where(both)
    df["_mm"] = df["_m"].where(both)
    df["_rm"] = df["_rr"] * df["_mm"]
    df["_r2"] = df["_rr"] ** 2
    df["_m2"] = df["_mm"] ** 2
    w, mp = 63, 40
    er = _roll(df, "_rr", w, "mean", minp=mp)
    em = _roll(df, "_mm", w, "mean", minp=mp)
    erm = _roll(df, "_rm", w, "mean", minp=mp)
    er2 = _roll(df, "_r2", w, "mean", minp=mp)
    em2 = _roll(df, "_m2", w, "mean", minp=mp)
    var_r = er2 - er ** 2
    var_m = em2 - em ** 2
    cov = erm - er * em
    beta = cov / var_m.replace(0, np.nan)
    resid = (var_r - beta * cov).clip(lower=0)          # var_r - beta^2 var_m
    df["ivol_63"] = np.sqrt(resid * _TD)

    df["_dv"] = (df["close"] * df["volume"]).replace(0, np.nan)
    df["log_dollar_volume"] = np.log(_roll(df, "_dv", 20, "mean", minp=15))

    return df.drop(columns=[c for c in df.columns if c.startswith("_")])
