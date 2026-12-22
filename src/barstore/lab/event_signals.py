"""Signals from dated events — earnings, insider filings, news sentiment (signal-lab
spec section 1, Phase 2).

Point-in-time rule: a signal on session t may read only what was public before the
open of t+1, where the lab enters. Every event is mapped to the first session it may
be read on (`avail`), and windows are counted in calendar days ending at t inclusive.

  * Earnings: the report day for a before-market report; the next session for an
    after-market report or unknown timing (the market's reaction, which one signal
    scores, only exists then).
  * Insider: the first session on or after the Form 4 filing date (not the trade date).
  * Sentiment: the first session on or after the news date.

EPS basis: the vendor's EPS is split-adjusted (not dividend-adjusted) as of the day it
was fetched, so eps_surprise_price divides by the close as traded on the report's
session put on that split basis — raw close / the product of the ticker's splits with
an ex-date after it — never by the panel's split- and dividend-adjusted close, which
would carry later dividends back into the past. A split after the last fetch leaves old
EPS on the old basis, so the weekly job refetches the earnings calendar before each
lab run (scripts/run_weekly.sh).

Sentiment before SENTIMENT_START is left NaN: the vendor covers too few names to rank
before 2021 (AAPL had news on 33 days in 2019, 352 in 2021), and news_attention needs
67 days of covered history for its baseline.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from barstore.events.tables import TABLES, EventStore
from barstore.lab.price_signals import raw_dollar_volume_20
from barstore.store.barstore import BarStore

EARNINGS_CARRY_DAYS = 95
EARNINGS_COLUMNS_OUT = ("eps_surprise", "eps_surprise_price", "earnings_reaction",
                        "days_since_report", "sue_yoy", "beat_streak")
# sue_yoy / beat_streak (pre-registered 2026-12-21, docs/superpowers/specs/
# 2026-12-21-long-side-signals-design.md)
SUE_LAG, SUE_WINDOW, SUE_MIN = 4, 8, 4
STREAK_CAP = 8


def sessions_of(bench: pd.DataFrame) -> np.ndarray:
    return np.sort(bench["date"].astype(str).unique())


def _map_sessions(dates: pd.Series, sessions: np.ndarray, side: str) -> pd.Series:
    d = dates.astype(str).to_numpy()
    idx = np.searchsorted(sessions, d, side=side)
    # a date before the first known session cannot be placed in the calendar
    ok = (idx < len(sessions)) & (d >= sessions[0])
    out = np.full(len(d), None, dtype=object)
    out[ok] = sessions[idx[ok]]
    return pd.Series(out, index=dates.index, dtype=object)


def first_session_on_or_after(dates: pd.Series, sessions: np.ndarray) -> pd.Series:
    return _map_sessions(dates, sessions, "left")


def first_session_after(dates: pd.Series, sessions: np.ndarray) -> pd.Series:
    return _map_sessions(dates, sessions, "right")


def asof_sum(keys: pd.DataFrame, events: pd.DataFrame, lag_days: int = 0) -> np.ndarray:
    """Per key row: sum of the same ticker's event values dated on or before
    key.date - lag_days."""
    if events.empty or keys.empty:
        return np.zeros(len(keys))
    ev = events.groupby(["ticker", "date"], as_index=False)["value"].sum()
    ev["_d"] = pd.to_datetime(ev["date"])
    ev = ev.sort_values("_d", kind="stable")
    ev["_cum"] = ev.groupby("ticker", sort=False)["value"].cumsum()
    k = pd.DataFrame({"ticker": keys["ticker"].to_numpy(),
                      "_d": pd.to_datetime(keys["date"]).to_numpy()
                      - np.timedelta64(lag_days, "D"),
                      "_i": np.arange(len(keys))}).sort_values("_d", kind="stable")
    m = pd.merge_asof(k, ev[["ticker", "_d", "_cum"]], on="_d", by="ticker",
                      direction="backward")
    return m.sort_values("_i")["_cum"].fillna(0.0).to_numpy(dtype="float64")


def window_sum(keys: pd.DataFrame, events: pd.DataFrame, days: int) -> np.ndarray:
    """Per key row: sum of the ticker's event values dated in (t - days, t]."""
    if events.empty or keys.empty:
        return np.zeros(len(keys))
    ones = events.assign(value=1.0)
    count = asof_sum(keys, ones, 0) - asof_sum(keys, ones, days)  # exact for counts
    total = asof_sum(keys, events, 0) - asof_sum(keys, events, days)
    return np.where(count == 0, 0.0, total)


def earnings_events(earn: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    # a row without an actual (scheduled, not yet reported, or a stale moved date) is
    # not an event
    e = earn.dropna(subset=["report_date", "actual"])
    if e.empty:
        return pd.DataFrame(columns=["ticker", "avail", "actual", "estimate"])
    before = e["timing"].eq("before").to_numpy()
    on = first_session_on_or_after(e["report_date"], sessions)
    after = first_session_after(e["report_date"], sessions)
    e = e.assign(avail=np.where(before, on, after)).dropna(subset=["avail"])
    e = e.sort_values(["ticker", "avail", "period_end"], kind="stable")
    e = e.drop_duplicates(["ticker", "avail"], keep="last")
    return e[["ticker", "avail", "actual", "estimate"]].reset_index(drop=True)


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


SPLIT_COLUMNS = ["ticker", "ex_date", "value"]


def later_split_factor(ev: pd.DataFrame, splits: pd.DataFrame | None) -> np.ndarray:
    """Per event row: product of the ticker's split ratios with ex_date > avail — the
    divisor that puts the traded price on today's split basis (4.0 for a later 4:1)."""
    out = np.ones(len(ev))
    if splits is None or splits.empty or ev.empty:
        return out
    k = pd.DataFrame({"ticker": ev["ticker"].to_numpy(), "avail": ev["avail"].astype(str),
                      "_i": np.arange(len(ev))})
    m = k.merge(splits[SPLIT_COLUMNS], on="ticker", how="inner")
    m = m[m["ex_date"].astype(str) > m["avail"]]
    if m.empty:
        return out
    f = m.groupby("_i")["value"].prod()
    out[f.index.to_numpy()] = f.to_numpy(dtype="float64")
    return out


def add_earnings_signals(p: pd.DataFrame, earn: pd.DataFrame, bench: pd.DataFrame,
                         carry_days: int = EARNINGS_CARRY_DAYS,
                         splits: pd.DataFrame | None = None) -> pd.DataFrame:
    """`p` needs `close` (adjusted, for the reaction) and `raw_close` (as traded, for
    eps_surprise_price). `splits` (ticker, ex_date, value) — None means no splits."""
    sessions = sessions_of(bench)
    ev = earnings_events(earn, sessions)
    if ev.empty:
        for c in EARNINGS_COLUMNS_OUT:
            p[c] = np.nan
        return p
    r = p.groupby("ticker", sort=False)["close"].pct_change()
    spy = bench.drop_duplicates("date").sort_values("date").set_index("date")["close"]
    ar = r - p["date"].map(spy.pct_change())
    react = pd.DataFrame({"ticker": p["ticker"], "avail": p["date"],
                          "_raw": p["raw_close"], "_ar": ar})
    ev = ev.merge(react, on=["ticker", "avail"], how="left")
    diff = ev["actual"] - ev["estimate"]
    ev["eps_surprise"] = diff / ev["estimate"].abs().clip(lower=0.01)
    ev["eps_surprise_price"] = diff / (ev["_raw"] / later_split_factor(ev, splits))
    ev["earnings_reaction"] = ev["_ar"]
    ev = ev.merge(earnings_history(earn, sessions), on=["ticker", "avail"], how="left")
    ev["_d"] = pd.to_datetime(ev["avail"])
    ev["_avail"] = ev["_d"]
    ev = ev.sort_values("_d", kind="stable")
    keys = pd.DataFrame({"ticker": p["ticker"].to_numpy(),
                         "_d": pd.to_datetime(p["date"]).to_numpy(),
                         "_i": np.arange(len(p))}).sort_values("_d", kind="stable")
    m = pd.merge_asof(keys, ev[["ticker", "_d", "_avail", "eps_surprise",
                                "eps_surprise_price", "earnings_reaction", "sue_yoy",
                                "beat_streak"]],
                      on="_d", by="ticker", direction="backward",
                      tolerance=pd.Timedelta(days=carry_days))
    m = m.sort_values("_i")
    for c in ("eps_surprise", "eps_surprise_price", "earnings_reaction", "sue_yoy",
              "beat_streak"):
        p[c] = m[c].to_numpy(dtype="float64")
    p["days_since_report"] = (m["_d"] - m["_avail"]).dt.days.to_numpy(dtype="float64")
    return p


SENTIMENT_START = "2021-03-15"   # 2021 coverage + 67 days of attention baseline
INSIDER_COLUMNS_OUT = ("insider_buyers_30", "insider_buyers_90", "insider_net_buy_90")
SENTIMENT_COLUMNS_OUT = ("news_tone_7d", "news_attention")
EVENT_COLUMNS: tuple[str, ...] = (EARNINGS_COLUMNS_OUT + INSIDER_COLUMNS_OUT
                                  + SENTIMENT_COLUMNS_OUT)


def distinct_active(keys: pd.DataFrame, events: pd.DataFrame, days: int) -> np.ndarray:
    """Per key row: how many distinct owners of the ticker have an event in
    (t - days, t]. Each event keeps its owner active on [d, d + days); overlapping spans
    of one owner are merged, then active owners = spans started by t - spans ended by t."""
    if events.empty or keys.empty:
        return np.zeros(len(keys))
    e = events[["ticker", "owner", "date"]].drop_duplicates()
    e = e.assign(_d=pd.to_datetime(e["date"])).sort_values(["ticker", "owner", "_d"])
    end = e["_d"] + pd.Timedelta(days=days)
    prev_end = end.groupby([e["ticker"], e["owner"]], sort=False).shift()
    span = (prev_end.isna() | (e["_d"] >= prev_end)).cumsum()
    spans = e.assign(_end=end, _span=span).groupby("_span").agg(
        ticker=("ticker", "first"), start=("_d", "first"), stop=("_end", "last"))
    starts = pd.DataFrame({"ticker": spans["ticker"], "date": spans["start"], "value": 1.0})
    stops = pd.DataFrame({"ticker": spans["ticker"], "date": spans["stop"], "value": 1.0})
    return asof_sum(keys, starts) - asof_sum(keys, stops)


def add_insider_signals(p: pd.DataFrame, ins: pd.DataFrame, bench: pd.DataFrame,
                        covered: set[str]) -> pd.DataFrame:
    sessions = sessions_of(bench)
    i = ins[ins["code"].isin(["P", "S"])].dropna(subset=["filing_date"])
    i = i.assign(date=first_session_on_or_after(i["filing_date"], sessions)) \
        .dropna(subset=["date"])
    value = (i["shares"].astype("float64") * i["price"].astype("float64")).fillna(0.0)
    signed = pd.DataFrame({"ticker": i["ticker"], "date": i["date"],
                           "value": np.where(i["code"] == "P", value, -value)})
    # owner identity: the CIK, or the name when the filing carries no CIK
    cik = i["owner_cik"].fillna("").astype(str)
    owner = cik.where(cik != "", "name:" + i["owner_name"].fillna("").astype(str))
    is_buy = i["code"] == "P"
    buys = i.loc[is_buy].assign(owner=owner[is_buy])
    keys = p[["ticker", "date"]]
    p["insider_buyers_30"] = distinct_active(keys, buys, 30)
    p["insider_buyers_90"] = distinct_active(keys, buys, 90)
    dv20 = raw_dollar_volume_20(p)
    net = window_sum(keys, signed, 90) / (20.0 * dv20.where(dv20 > 0))
    # ranks net buying among names with insider activity: no P/S filing in the window
    # is NaN here (the buyer counts keep their 0)
    active = window_sum(keys, signed.assign(value=1.0), 90) > 0
    p["insider_net_buy_90"] = net.where(active)
    unknown = ~p["ticker"].isin(covered)
    p.loc[unknown, list(INSIDER_COLUMNS_OUT)] = np.nan
    return p


def add_sentiment_signals(p: pd.DataFrame, sent: pd.DataFrame, bench: pd.DataFrame,
                          covered: set[str], start: str = SENTIMENT_START) -> pd.DataFrame:
    sessions = sessions_of(bench)
    s = sent.assign(date=first_session_on_or_after(sent["date"], sessions)) \
        .dropna(subset=["date"])
    count = pd.DataFrame({"ticker": s["ticker"], "date": s["date"],
                          "value": s["count"].astype("float64")})
    weighted = count.assign(value=count["value"] * s["tone"].astype("float64").fillna(0.0))
    keys = p[["ticker", "date"]]
    c7 = window_sum(keys, count, 7)
    prior = window_sum(keys, count, 67) - c7
    tone = window_sum(keys, weighted, 7) / np.where(c7 > 0, c7, np.nan)
    p["news_tone_7d"] = tone
    p["news_attention"] = np.log((1.0 + c7) / (1.0 + prior * 7.0 / 60.0))
    unknown = ~p["ticker"].isin(covered) | (p["date"] < start)
    p.loc[unknown, list(SENTIMENT_COLUMNS_OUT)] = np.nan
    return p


@dataclass
class EventTables:
    earnings: pd.DataFrame
    insider: pd.DataFrame
    sentiment: pd.DataFrame
    insider_covered: set[str] = field(default_factory=set)
    sentiment_covered: set[str] = field(default_factory=set)
    splits: pd.DataFrame = field(
        default_factory=lambda: pd.DataFrame(columns=SPLIT_COLUMNS))


def load_event_tables(data_dir: str) -> EventTables | None:
    es = EventStore(data_dir)
    if not any(es.exists(n) for n in TABLES):
        return None
    ca = BarStore(data_dir)._read_table("corporate_actions")
    splits = ca.loc[ca["type"] == "split", SPLIT_COLUMNS].reset_index(drop=True)
    return EventTables(earnings=es.read("earnings"), insider=es.read("insider"),
                       sentiment=es.read("sentiment"),
                       insider_covered=es.covered("insider"),
                       sentiment_covered=es.covered("sentiment"),
                       splits=splits)


def add_event_signals(p: pd.DataFrame, events: EventTables,
                      bench: pd.DataFrame) -> pd.DataFrame:
    # the insider table can hold millions of rows; keep only this panel's tickers
    tickers = set(p["ticker"].unique())
    earn = events.earnings[events.earnings["ticker"].isin(tickers)]
    ins = events.insider[events.insider["ticker"].isin(tickers)]
    sent = events.sentiment[events.sentiment["ticker"].isin(tickers)]
    splits = events.splits[events.splits["ticker"].isin(tickers)]
    p = add_earnings_signals(p, earn, bench, splits=splits)
    p = add_insider_signals(p, ins, bench, events.insider_covered)
    return add_sentiment_signals(p, sent, bench, events.sentiment_covered)
