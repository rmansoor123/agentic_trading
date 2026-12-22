"""Long-side candidates pre-registered 2026-12-21
(docs/superpowers/specs/2026-12-21-long-side-signals-design.md).

Columns added to a lab panel (ticker, date as 'YYYY-MM-DD'), each known by the close of
the panel date:
  * sue_yoy, beat_streak — from the earnings table, read from each report's `avail`
    session (barstore.lab.event_signals rule) and carried 95 calendar days;
  * si_change, days_to_cover — FINRA short interest from its `available_from` date,
    carried 45 calendar days (two settlements a month);
  * combinations of existing lab columns, as the mean of the date's percentile ranks.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab.event_signals import EARNINGS_CARRY_DAYS, earnings_events
from barstore.lab.registry import Registry, Signal

SI_CARRY_DAYS = 45
SUE_LAG, SUE_WINDOW, SUE_MIN = 4, 8, 4
STREAK_CAP = 8

LONG_COLUMNS = ("sue_yoy", "beat_streak", "si_change", "days_to_cover",
                "dip_strong_ind", "high_strong_ind", "insider_dd", "beat_oversold",
                "quiet_strength")
# lab columns the combinations read
INPUT_COLUMNS = ("ret_5d", "pct_52w", "drawdown_from_high", "insider_buyers_90",
                 "eps_surprise", "rs_spy_126", "vol_percentile")

CANDIDATES = [
    ("sue_yoy", "sue_yoy", 1, "earnings", "standardized unexpected earnings vs a year ago"),
    ("beat_streak", "beat_streak", 1, "earnings", "consecutive estimate beats"),
    ("short_interest_change", "si_change", -1, "short_interest", "rising short interest predicts weakness"),
    ("days_to_cover", "days_to_cover", -1, "short_interest", "days to cover (Hong et al. 2016)"),
    ("dip_in_strong_industry", "dip_strong_ind", 1, "combo", "short-term dip in a strong industry"),
    ("high_in_strong_industry", "high_strong_ind", 1, "combo", "near the 52-week high in a strong industry"),
    ("insider_buy_after_drop", "insider_dd", -1, "combo", "insiders buying after a drawdown"),
    ("beat_and_oversold", "beat_oversold", 1, "combo", "oversold after an earnings beat"),
    ("quiet_strength", "quiet_strength", 1, "combo", "relative strength with low volatility"),
]


def registry() -> Registry:
    reg = Registry()
    for name, column, orientation, family, why in CANDIDATES:
        reg.register(Signal(name=name, family=family, orientation=orientation,
                            column=column, rationale=why))
    return reg


def earnings_history(earn: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    """Per report (ticker, avail): sue_yoy and beat_streak from that report's history."""
    ev = earnings_events(earn, sessions)
    if ev.empty:
        return pd.DataFrame(columns=["ticker", "avail", "sue_yoy", "beat_streak"])
    ev = ev.sort_values(["ticker", "avail"], kind="stable").reset_index(drop=True)
    g = ev.groupby("ticker", sort=False)
    change = ev["actual"] - g["actual"].shift(SUE_LAG)
    sd = change.groupby(ev["ticker"], sort=False).transform(
        lambda s: s.shift(1).rolling(SUE_WINDOW, min_periods=SUE_MIN).std())
    ev["sue_yoy"] = change / sd.where(sd > 0)
    beat = (ev["actual"] > ev["estimate"]).where(ev["estimate"].notna())
    streak = np.zeros(len(ev))
    run, prev = 0, None
    for i, (t, b) in enumerate(zip(ev["ticker"].to_numpy(), beat.to_numpy())):
        if t != prev:
            run, prev = 0, t
        run = run + 1 if b is True or b == 1.0 else 0
        streak[i] = min(run, STREAK_CAP)
    ev["beat_streak"] = np.where(beat.isna(), np.nan, streak)
    return ev[["ticker", "avail", "sue_yoy", "beat_streak"]]


def short_interest_metrics(si: pd.DataFrame) -> pd.DataFrame:
    """Per (ticker, available_from): si_change (log change vs the previous settlement,
    NaN across a split) and days_to_cover."""
    s = si.dropna(subset=["available_from"]).copy()
    cur = s["short_interest"].astype("float64")
    prev = s["prev_short_interest"].astype("float64")
    ok = (cur > 0) & (prev > 0)
    split = s["split_flag"].fillna("").astype(str).str.strip().isin(["", "N", "False", "0"])
    s["si_change"] = np.where(ok & split, np.log(cur.where(ok) / prev.where(ok)), np.nan)
    s["days_to_cover"] = s["finra_days_to_cover"].astype("float64")
    s["avail"] = pd.to_datetime(s["available_from"]).dt.strftime("%Y-%m-%d")
    s = s.sort_values(["ticker", "avail", "settlement_date"]).drop_duplicates(
        ["ticker", "avail"], keep="last")
    return s[["ticker", "avail", "si_change", "days_to_cover"]]


def carry(panel: pd.DataFrame, ev: pd.DataFrame, cols, days: int) -> pd.DataFrame:
    """The latest event value per (ticker, date) with avail <= date, at most `days` old."""
    keys = pd.DataFrame({"ticker": panel["ticker"].to_numpy(),
                         "_d": pd.to_datetime(panel["date"]).to_numpy(),
                         "_i": np.arange(len(panel))}).sort_values("_d", kind="stable")
    right = ev.assign(_d=pd.to_datetime(ev["avail"]))[["ticker", "_d", *cols]] \
        .sort_values("_d", kind="stable")
    m = pd.merge_asof(keys, right, on="_d", by="ticker", direction="backward",
                      tolerance=pd.Timedelta(days=days)).sort_values("_i")
    for c in cols:
        panel[c] = m[c].to_numpy(dtype="float64")
    return panel


def _rank(panel: pd.DataFrame, s: pd.Series) -> pd.Series:
    return s.astype("float64").groupby(panel["date"]).rank(pct=True)


def add_combinations(panel: pd.DataFrame) -> pd.DataFrame:
    """Needs ret_5d, pct_52w, drawdown_from_high, insider_buyers_90, eps_surprise,
    rs_spy_126, vol_percentile and ind_mom_6_1."""
    ind = _rank(panel, panel["ind_mom_6_1"])
    panel["dip_strong_ind"] = (_rank(panel, -panel["ret_5d"]) + ind) / 2
    panel["high_strong_ind"] = (_rank(panel, panel["pct_52w"]) + ind) / 2
    panel["insider_dd"] = panel["drawdown_from_high"].where(panel["insider_buyers_90"] >= 1)
    panel["beat_oversold"] = (-panel["ret_5d"]).where(panel["eps_surprise"] > 0)
    panel["quiet_strength"] = (_rank(panel, panel["rs_spy_126"])
                               + _rank(panel, -panel["vol_percentile"])) / 2
    return panel


def add_long_signals(panel: pd.DataFrame, earn: pd.DataFrame | None,
                     si: pd.DataFrame | None, sessions: np.ndarray) -> pd.DataFrame:
    if earn is not None and not earn.empty:
        panel = carry(panel, earnings_history(earn, sessions), ["sue_yoy", "beat_streak"],
                      EARNINGS_CARRY_DAYS)
    else:
        panel["sue_yoy"] = panel["beat_streak"] = np.nan
    if si is not None and not si.empty:
        panel = carry(panel, short_interest_metrics(si), ["si_change", "days_to_cover"],
                      SI_CARRY_DAYS)
    else:
        panel["si_change"] = panel["days_to_cover"] = np.nan
    return add_combinations(panel)
