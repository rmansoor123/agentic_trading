"""Market breadth and industry indexes from our own daily bars (spec A2, A3).

Both are built ticker-chunk by ticker-chunk from adjusted bars (barstore.lab.panel.
load_adjusted_bars: adjusted OHLC, raw volume, `raw_close` as traded, `split_close` on
today's split basis). Per-chunk results are SUMS per date (or per group and date), which add
across chunks exactly, so the whole market never sits in memory at once.

Eligibility is the signal lab's gate: raw close >= $5 and 20-day mean raw dollar volume
>= $1M. Moving averages, 52-week highs/lows and returns use adjusted closes, so a split is
never read as a crash. An industry's return on date d uses members eligible at d-1 with
d-1 weights — the index never picks its members with the day's own price.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.calibration import _roll
from barstore.lab.price_signals import raw_dollar_volume_20

MIN_PRICE = 5.0
MIN_DOLLAR_VOLUME = 1e6
MIN_MEMBERS = 5
# A member's daily return is clipped to this band before it enters an index: one bad
# print (an unrecorded reverse split, a vendor glitch — measured: +3,700% in one Food
# Distribution name on 2026-09-02) would otherwise dominate an equal-weight index forever.
MEMBER_RET_CLIP = (-0.5, 1.0)

BREADTH_SUMS = ["n", "n50", "above50", "n200", "above200", "n52", "new_highs", "new_lows",
                "advancers", "decliners"]
IND_SUMS = ["n", "sum_ret", "sum_w", "sum_wret", "n50", "above50"]


def _prep(bars: pd.DataFrame) -> pd.DataFrame:
    df = bars.sort_values(["ticker", "date"]).reset_index(drop=True)
    df["close"] = df["close"].astype("float64")
    g = df.groupby("ticker", sort=False)["close"]
    df["ret"] = g.pct_change()
    df["ma50"] = _roll(df, "close", 50, "mean")
    df["ma200"] = _roll(df, "close", 200, "mean")
    df["hi252"] = _roll(df, "close", 252, "max", minp=200)
    df["lo252"] = _roll(df, "close", 252, "min", minp=200)
    dv20 = raw_dollar_volume_20(df)
    df["eligible"] = (df["raw_close"] >= MIN_PRICE) & (dv20 >= MIN_DOLLAR_VOLUME)
    return df


def breadth_sums(bars: pd.DataFrame) -> pd.DataFrame:
    """Per-date sums for one chunk of tickers."""
    df = _prep(bars)
    e = df["eligible"]
    has50, has200, has52 = df["ma50"].notna(), df["ma200"].notna(), df["hi252"].notna()
    parts = pd.DataFrame({
        "date": df["date"],
        "n": e,
        "n50": e & has50,
        "above50": e & has50 & (df["close"] > df["ma50"]),
        "n200": e & has200,
        "above200": e & has200 & (df["close"] > df["ma200"]),
        "n52": e & has52,
        "new_highs": e & has52 & (df["close"] >= df["hi252"]),
        "new_lows": e & has52 & (df["close"] <= df["lo252"]),
        "advancers": e & (df["ret"] > 0),
        "decliners": e & (df["ret"] < 0),
    })
    return parts.groupby("date")[BREADTH_SUMS].sum().astype("int64")


def finish_breadth(sums: pd.DataFrame) -> pd.DataFrame:
    s = sums.groupby(level=0).sum().sort_index()
    out = pd.DataFrame(index=s.index)
    out["n"] = s["n"]
    out["pct_above_50"] = s["above50"] / s["n50"].replace(0, np.nan)
    out["pct_above_200"] = s["above200"] / s["n200"].replace(0, np.nan)
    out["new_highs"] = s["new_highs"]
    out["new_lows"] = s["new_lows"]
    out["nh_nl"] = (s["new_highs"] - s["new_lows"]) / s["n52"].replace(0, np.nan)
    out["advancers"] = s["advancers"]
    out["decliners"] = s["decliners"]
    tot = (s["advancers"] + s["decliners"]).replace(0, np.nan)
    out["ad_ratio"] = (s["advancers"] - s["decliners"]) / tot
    out.index.name = "date"
    return out.reset_index()


def industry_sums(bars: pd.DataFrame, groups: pd.DataFrame,
                  shares: pd.Series | None = None) -> pd.DataFrame:
    """Per (level, group, date) sums for one chunk. `groups`: ticker, level ('sector' or
    'industry'), group. `shares`: ticker -> share count, for cap weights (optional)."""
    df = _prep(bars)
    g = df.groupby("ticker", sort=False)
    prev_ok = g["eligible"].shift(1).fillna(False).astype(bool)
    if shares is not None:
        cap = df["split_close"].astype("float64") * df["ticker"].map(shares).astype("float64")
        w = cap.groupby(df["ticker"], sort=False).shift(1)
    else:
        w = pd.Series(np.nan, index=df.index)
    ok = prev_ok & df["ret"].notna()
    ret = df["ret"].clip(*MEMBER_RET_CLIP).where(ok, 0.0)
    w = w.where(ok & (w > 0), 0.0).fillna(0.0)
    has50 = df["eligible"] & df["ma50"].notna()
    base = pd.DataFrame({
        "ticker": df["ticker"], "date": df["date"],
        "n": ok.astype("int64"), "sum_ret": ret, "sum_w": w, "sum_wret": w * ret,
        "n50": has50.astype("int64"),
        "above50": (has50 & (df["close"] > df["ma50"])).astype("int64"),
    })
    m = base.merge(groups, on="ticker", how="inner")
    return m.groupby(["level", "group", "date"])[IND_SUMS].sum()


def finish_industries(sums: pd.DataFrame, min_members: int = MIN_MEMBERS) -> pd.DataFrame:
    s = sums.groupby(level=[0, 1, 2]).sum().sort_index().reset_index()
    enough = s["n"] >= min_members
    s["ret_ew"] = (s["sum_ret"] / s["n"].replace(0, np.nan)).where(enough)
    s["ret_cw"] = (s["sum_wret"] / s["sum_w"].replace(0, np.nan)).where(enough)
    s["breadth_50"] = (s["above50"] / s["n50"].replace(0, np.nan)).where(s["n50"] >= min_members)
    s = s.sort_values(["level", "group", "date"]).reset_index(drop=True)
    for col, out in (("ret_ew", "index_ew"), ("ret_cw", "index_cw")):
        s[out] = (1.0 + s[col].fillna(0.0)).groupby([s["level"], s["group"]]).cumprod()
    return s


def group_map(securities: pd.DataFrame) -> pd.DataFrame:
    """ticker -> (level, group) rows for sectors and industries of common stocks."""
    c = securities[securities["type"] == "common"]
    rows = []
    for level in ("sector", "industry"):
        x = c[["ticker", level]].rename(columns={level: "group"})
        x = x[x["group"].notna() & (x["group"].astype(str).str.strip() != "")]
        rows.append(x.assign(level=level))
    return pd.concat(rows, ignore_index=True)[["ticker", "level", "group"]]
