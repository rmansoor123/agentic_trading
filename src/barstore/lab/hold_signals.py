"""Long candidates for 1-6 month holds, pre-registered 2026-12-24
(docs/superpowers/specs/2026-12-24-long-hold-signals-design.md). Every column is known by the
close of the panel date."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab.event_signals import (EARNINGS_CARRY_DAYS, distinct_active, earnings_events,
                                        earnings_history, first_session_on_or_after)
from barstore.lab.long_signals import _rank, carry
from barstore.lab.registry import Registry, Signal

TTM_DAYS = 400
INSIDER_DAYS = 90
INPUT_COLUMNS = ("split_close", "mom_12_1", "earnings_reaction", "squeeze_percentile",
                 "beat_streak", "sue_yoy")
HOLD_COLUMNS = ("opp_insiders_90", "officer_buyers_90", "sue_trend", "sue_accel", "earnings_yield",
                "value_mom", "confirmed_surprise", "tight_beats")

CANDIDATES = [
    ("opportunistic_insiders", "opp_insiders_90", "insider", "insiders buying outside their yearly routine"),
    ("officer_buying", "officer_buyers_90", "insider", "officers buying"),
    ("earnings_trend", "sue_trend", "earnings", "average earnings surprise over a year"),
    ("earnings_acceleration", "sue_accel", "earnings", "growth surprise rising from the last report"),
    ("earnings_yield", "earnings_yield", "earnings", "trailing reported EPS over price"),
    ("value_and_momentum", "value_mom", "combo", "cheap on earnings and rising"),
    ("confirmed_surprise", "confirmed_surprise", "combo", "earnings surprise the price agreed with"),
    ("tight_after_beats", "tight_beats", "combo", "tight range after a run of beats"),
]


def registry() -> Registry:
    reg = Registry()
    for name, column, family, why in CANDIDATES:
        reg.register(Signal(name=name, family=family, orientation=1, column=column, rationale=why))
    return reg


def earnings_metrics(earn: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    """Per report (ticker, avail): sue_trend, sue_accel and ttm_eps from reports up to it."""
    cols = ["ticker", "avail", "sue_trend", "sue_accel", "ttm_eps"]
    ev = earnings_events(earn, sessions)
    if ev.empty:
        return pd.DataFrame(columns=cols)
    ev = ev.merge(earnings_history(earn, sessions)[["ticker", "avail", "sue_yoy"]], on=["ticker", "avail"])
    ev = ev.sort_values(["ticker", "avail"], kind="stable").reset_index(drop=True)
    by = ev.groupby("ticker", sort=False)
    ev["sue_trend"] = by["sue_yoy"].transform(lambda s: s.rolling(4, min_periods=3).mean())
    ev["sue_accel"] = ev["sue_yoy"] - by["sue_yoy"].shift(1)
    d = pd.to_datetime(ev["avail"])
    span = (d - d.groupby(ev["ticker"], sort=False).shift(3)).dt.days
    ev["ttm_eps"] = by["actual"].transform(lambda s: s.rolling(4).sum()).where(span <= TTM_DAYS)
    return ev[cols]


def insider_buys(ins: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    """Purchases (ticker, owner, date = first session on or after filing) with `officer` and
    `routine`: that owner also bought this stock in the same calendar month a year earlier."""
    b = ins[(ins["code"] == "P")].dropna(subset=["filing_date", "txn_date"])
    b = b.assign(date=first_session_on_or_after(b["filing_date"], sessions)).dropna(subset=["date"])
    cik = b["owner_cik"].fillna("").astype(str)
    b["owner"] = cik.where(cik != "", "name:" + b["owner_name"].fillna("").astype(str))
    b["officer"] = b["relationship"].fillna("").eq("Officer")
    t = pd.to_datetime(b["txn_date"])
    month = t.dt.year * 12 + t.dt.month
    seen = pd.MultiIndex.from_arrays([b["ticker"], b["owner"], month])
    b["routine"] = pd.MultiIndex.from_arrays([b["ticker"], b["owner"], month - 12]).isin(seen)
    return b[["ticker", "owner", "date", "officer", "routine"]]


def add_hold_signals(panel: pd.DataFrame, earn: pd.DataFrame, ins: pd.DataFrame, covered: set[str],
                     sessions: np.ndarray) -> pd.DataFrame:
    panel = carry(panel, earnings_metrics(earn, sessions), ["sue_trend", "sue_accel", "ttm_eps"],
                  EARNINGS_CARRY_DAYS)
    price = panel["split_close"].astype("float64")
    panel["earnings_yield"] = panel.pop("ttm_eps") / price.where(price > 0)
    buys = insider_buys(ins, sessions)
    keys, known = panel[["ticker", "date"]], panel["ticker"].isin(covered).to_numpy()
    for col, rows in (("opp_insiders_90", buys[~buys["routine"]]), ("officer_buyers_90", buys[buys["officer"]])):
        panel[col] = np.where(known, distinct_active(keys, rows, INSIDER_DAYS), np.nan)
    panel["value_mom"] = (_rank(panel, panel["earnings_yield"]) + _rank(panel, panel["mom_12_1"])) / 2
    panel["confirmed_surprise"] = (_rank(panel, panel["sue_yoy"]) + _rank(panel, panel["earnings_reaction"])) / 2
    panel["tight_beats"] = (_rank(panel, -panel["squeeze_percentile"]) + _rank(panel, panel["beat_streak"])) / 2
    return panel
