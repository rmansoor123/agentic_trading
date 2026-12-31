"""The leaders family — stocks that keep leading, including while the market falls (spec
docs/superpowers/specs/2026-12-19-market-view-design.md, section C).

Every value uses only closes up to its own date. Columns:

  mom_12_1, mom_6_1   return from t-252 / t-126 to t-21 (Jegadeesh & Titman 1993: skip
                      the last month, which reverses)
  rs_spy_63, rs_spy_126  63/126-session return minus SPY's over the same window
  rs_ind_63           63-session return minus the stock's industry index (equal weight,
                      data/macro/industries.parquet) — NaN without the industry table
  rs_line_high        (close/SPY) over its 252-session max: 1.0 = relative-strength line
                      at a new high
  leader_dd           close over its 252-session high, ONLY on dates SPY is >= 5% below its
                      own 252-session high (NaN otherwise) — the leader in a falling market
  resil_20, resil_60  mean of (r - beta*m) on SPY-down sessions in the last 20/60
                      (>= 5 / >= 15 such sessions), beta from 63 sessions
  new_listing_ret     close over the first stored close - 1, for listings 21-125 sessions
                      old (needs the first-trade dates; see young_rows)

New listings have fewer than the 260 bars the panel builder requires, so they never reach
the main panel; young_rows() builds their rows (gate inputs, forward returns, this column
only) and build_lab_panel appends them when `new_listing_ret` is requested.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from barstore.calibration import _roll, attach_forward_returns
from barstore.lab.price_signals import raw_dollar_volume_20

LEADER_COLUMNS = ("mom_12_1", "mom_6_1", "rs_spy_63", "rs_spy_126", "rs_ind_63",
                  "rs_line_high", "leader_dd", "resil_20", "resil_60", "new_listing_ret")
SPY_DRAWDOWN = -0.05
NEW_LISTING_AGE = (21, 125)


@dataclass
class LeaderContext:
    industry_of: pd.Series | None = None      # ticker -> industry
    industry_ret63: pd.DataFrame | None = None  # date, group, ind_ret63
    first_date: pd.Series | None = None       # ticker -> first stored session (ISO)


def load_leader_context(data_dir: str, securities: pd.DataFrame | None = None,
                        bars_path: str | None = None) -> LeaderContext:
    ctx = LeaderContext()
    if securities is not None and "industry" in securities.columns:
        s = securities.set_index("ticker")["industry"]
        ctx.industry_of = s[s.notna() & (s.astype(str).str.strip() != "")]
    ipath = os.path.join(data_dir, "macro", "industries.parquet")
    if os.path.exists(ipath):
        ind = pd.read_parquet(ipath, columns=["level", "group", "date", "index_ew", "n"])
        ind = ind[ind["level"] == "industry"].sort_values(["group", "date"])
        lvl = ind["index_ew"].where(ind["n"] >= 5)
        prev = lvl.groupby(ind["group"]).shift(63)
        ind = ind.assign(ind_ret63=lvl / prev - 1.0)
        ctx.industry_ret63 = ind[["date", "group", "ind_ret63"]].dropna()
    bpath = bars_path or os.path.join(data_dir, "bars.parquet")
    if os.path.exists(bpath):
        import duckdb
        f = duckdb.sql(f"select ticker, min(date) as d from read_parquet('{bpath}') "
                       f"group by ticker").df()
        ctx.first_date = f.set_index("ticker")["d"].astype(str)
    return ctx


def _spy(bench: pd.DataFrame) -> pd.DataFrame:
    b = bench[["date", "close"]].drop_duplicates("date").sort_values("date").reset_index(drop=True)
    c = b["close"].astype("float64")
    return pd.DataFrame({
        "date": b["date"], "_spy": c, "_m": c.pct_change(),
        "_spy63": c / c.shift(63) - 1.0, "_spy126": c / c.shift(126) - 1.0,
        "_spy_dd": c / c.rolling(252, min_periods=200).max() - 1.0,
    })


def _ages(df: pd.DataFrame, bench: pd.DataFrame, first_date: pd.Series | None) -> pd.Series:
    """Sessions since the ticker's first stored session (NaN when unknown or before the
    loaded calendar)."""
    if first_date is None:
        return pd.Series(np.nan, index=df.index)
    cal = pd.Index(sorted(bench["date"].unique()))
    pos = pd.Series(np.arange(len(cal)), index=cal)
    first = df["ticker"].map(first_date)
    fpos = first.map(pos)                     # NaN when listed before the calendar starts
    return df["date"].map(pos) - fpos


def new_listing_ret(df: pd.DataFrame, bench: pd.DataFrame,
                    first_date: pd.Series | None) -> pd.Series:
    age = _ages(df, bench, first_date)
    first_close = df.groupby("ticker", sort=False)["close"].transform("first")
    first_here = df.groupby("ticker", sort=False)["date"].transform("first")
    starts_here = first_here == df["ticker"].map(first_date) if first_date is not None else False
    lo, hi = NEW_LISTING_AGE
    ok = age.between(lo, hi) & starts_here
    return (df["close"].astype("float64") / first_close - 1.0).where(ok)


def add_leader_signals(df: pd.DataFrame, bench: pd.DataFrame,
                       ctx: LeaderContext | None = None) -> pd.DataFrame:
    ctx = ctx or LeaderContext()
    df = df.sort_values(["ticker", "date"]).reset_index(drop=True)
    c = df["close"].astype("float64")
    g = df.groupby("ticker", sort=False)
    shift = lambda k: g["close"].shift(k).astype("float64")              # noqa: E731
    df["mom_12_1"] = shift(21) / shift(252) - 1.0
    df["mom_6_1"] = shift(21) / shift(126) - 1.0
    df = df.merge(_spy(bench), on="date", how="left").sort_values(["ticker", "date"]) \
        .reset_index(drop=True)
    c = df["close"].astype("float64")
    g = df.groupby("ticker", sort=False)
    r63 = c / g["close"].shift(63) - 1.0
    df["rs_spy_63"] = r63 - df["_spy63"]
    df["rs_spy_126"] = c / g["close"].shift(126) - 1.0 - df["_spy126"]
    if ctx.industry_of is not None and ctx.industry_ret63 is not None:
        ind = df["ticker"].map(ctx.industry_of)
        key = pd.DataFrame({"date": df["date"], "group": ind})
        m = key.merge(ctx.industry_ret63, on=["date", "group"], how="left")
        df["rs_ind_63"] = r63 - m["ind_ret63"].to_numpy()
    else:
        df["rs_ind_63"] = np.nan
    df["_ratio"] = c / df["_spy"]
    df["rs_line_high"] = df["_ratio"] / _roll(df, "_ratio", 252, "max", minp=200)
    df["_hi"] = _roll(df, "close", 252, "max", minp=200)
    df["leader_dd"] = (c / df["_hi"]).where(df["_spy_dd"] <= SPY_DRAWDOWN)

    df["_r"] = g["close"].pct_change()
    both = df["_r"].notna() & df["_m"].notna()
    df["_rr"], df["_mm"] = df["_r"].where(both), df["_m"].where(both)
    df["_rm"], df["_m2"] = df["_rr"] * df["_mm"], df["_mm"] ** 2
    er, em = _roll(df, "_rr", 63, "mean", minp=40), _roll(df, "_mm", 63, "mean", minp=40)
    cov = _roll(df, "_rm", 63, "mean", minp=40) - er * em
    var_m = _roll(df, "_m2", 63, "mean", minp=40) - em ** 2
    beta = cov / var_m.replace(0, np.nan)
    down = both & (df["_mm"] < 0)
    df["_res_dn"] = (df["_rr"] - beta * df["_mm"]).where(down & beta.notna(), 0.0)
    df["_n_dn"] = (down & beta.notna()).astype("float64")
    for w, need in ((20, 5), (60, 15)):
        s = _roll(df, "_res_dn", w, "sum", minp=w)
        n = _roll(df, "_n_dn", w, "sum", minp=w)
        df[f"resil_{w}"] = (s / n).where(n >= need)
    df["new_listing_ret"] = new_listing_ret(df, bench, ctx.first_date)
    return df.drop(columns=[x for x in df.columns if x.startswith("_")])


def young_rows(bars: pd.DataFrame, bench: pd.DataFrame, ctx: LeaderContext,
               horizons, min_bars: int = 260) -> pd.DataFrame:
    """Rows for tickers with fewer than `min_bars` bars (dropped by the panel builder):
    gate inputs, close, atr_pct, log_dollar_volume, new_listing_ret and forward returns.
    Every other signal column is left absent (NaN once appended)."""
    counts = bars.groupby("ticker")["date"].transform("size")
    b = bars[counts < min_bars].sort_values(["ticker", "date"]).reset_index(drop=True)
    if b.empty:
        return b
    for col in ("open", "high", "low", "close", "volume"):
        b[col] = b[col].astype("float64")
    g = b.groupby("ticker", sort=False)
    prev = g["close"].shift(1)
    tr = pd.concat([b["high"] - b["low"], (b["high"] - prev).abs(),
                    (b["low"] - prev).abs()], axis=1).max(axis=1)
    b["_tr"] = tr
    b["atr_pct"] = _roll(b, "_tr", 14, "mean") / b["close"]
    dv = raw_dollar_volume_20(b)
    b["log_dollar_volume"] = np.log(dv.where(dv > 0))
    b["new_listing_ret"] = new_listing_ret(b, bench, ctx.first_date)
    b = attach_forward_returns(b, horizons, sessions=sorted(set(bench["date"])) if bench is not None and len(bench) else None)
    return b.drop(columns=["_tr"])
