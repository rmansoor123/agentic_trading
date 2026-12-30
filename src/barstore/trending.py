"""Stocks in play and the news behind them, both directions.

What the study found (scripts/run_trending_news_study.py, docs/DECISIONS.md 2026-12-25): moves on solid news, with the
trend or not, had no edge for buys or shorts. One group passed: a 10%+ jump with no story, not on earnings, tends to
fall back over the next month (`tested_short`). Everything else here is information.
"""
from __future__ import annotations

import datetime as dt
import os

import numpy as np
import pandas as pd

from barstore import headline_grade as H
from barstore.movers import earnings_sessions, unconfirmed
from barstore.news_reason import reason

SOLID_UP = {"deal", "drug", "analyst", "management"}          # as defined before the study
SOLID_DOWN = SOLID_UP | {"share_sale", "legal_short"}
GIANT = 50e9
NEED = {"now": (0.03, 0.015), "1D": (0.05, 0.025), "5D": (0.10, 0.05)}   # move needed: most stocks, $50B+ companies
JUMP = 0.10
CROWD = 4                                                      # stocks moving the same way that make it an industry move
RANK = {"solid": 0, "explained": 1, "other": 2, "none": 3}
MIN_DAY_DOLLARS, MIN_PRICE = 20e6, 5.0                         # stocks one can trade in size
EACH_SIDE = 60                                                 # news lookups a side, 5 API calls each


def universe(data_dir: str, last: str) -> pd.DataFrame:
    """Common stocks trading $20M+ a day, with their last close, name and size."""
    since = (dt.date.fromisoformat(last) - dt.timedelta(days=30)).isoformat()
    b = pd.read_parquet(os.path.join(data_dir, "bars.parquet"), columns=["ticker", "date", "close", "volume"],
                        filters=[("date", ">=", since)])
    s = pd.read_parquet(os.path.join(data_dir, "securities.parquet"), columns=["ticker", "name", "type", "sector", "industry", "market_cap"])
    s = s[s["type"] == "common"].drop_duplicates("ticker").set_index("ticker")
    dollars = (b["close"] * b["volume"]).groupby(b["ticker"]).median()
    u = b[b["date"].astype(str) == last].drop_duplicates("ticker", keep="last").set_index("ticker")[["close"]]
    u = u.join(s, how="inner")
    return u[(dollars.reindex(u.index) >= MIN_DAY_DOLLARS) & (u["close"] >= MIN_PRICE)]


def surprise(earn: pd.DataFrame, days: list[str]) -> dict:
    """(ticker, session) -> 1 beat, -1 miss, 0 in line, no estimate, or reports that disagree."""
    a, e = earn["actual"], earn["estimate"]
    out: dict = {}
    for sign, g in ((1, earn[a > e]), (-1, earn[a < e]), (0, earn[~((a > e) | (a < e))])):
        for k in earnings_sessions(g, days):
            out[k] = sign if out.get(k, sign) == sign else 0
    return out


def in_play(s: pd.DataFrame) -> pd.DataFrame:
    """Stocks with a large enough move. `s`: by ticker with now, 1D, 5D (fractions) and market_cap. Adds `side`
    (the direction of the latest large move) and `over` (every period with a large move in that direction)."""
    giant = s["market_cap"].ge(GIANT)
    side, over = pd.Series(0, index=s.index), pd.Series([[] for _ in s.index], index=s.index, dtype=object)
    size = pd.Series(0.0, index=s.index)
    for p, (need, need_giant) in NEED.items():
        x, bar = s[p].astype("float64"), np.where(giant, need_giant, need)
        hit = x.abs().ge(bar)
        side = side.where(side.ne(0) | ~hit, np.sign(x).fillna(0).astype(int))
        same = hit & np.sign(x).eq(side)
        for t in s.index[same]:
            over[t].append(p)
        size = np.maximum(size, (x.abs() / bar).where(same, 0))
    out = s.assign(side=side, over=over, size=size)[side.ne(0)].sort_values("size", ascending=False, kind="stable")
    return pd.concat([g.head(EACH_SIDE) for _, g in out.groupby("side")]) if len(out) else out


def trend(close: float, ma200: float | None, half: float | None) -> str | None:
    """Against the 200-day average and six months ago; 'mixed' when they disagree."""
    if not (ma200 and np.isfinite(ma200) and half is not None and np.isfinite(half)):
        return None
    return "up" if close > ma200 and half > 0 else "down" if close < ma200 and half < 0 else "mixed"


def story(articles: list[dict], ticker: str, name: str, side: int, over: list[str], since: dict[str, str], reported: dict[str, int], healthcare: bool = False) -> dict:
    """The news behind a move: the best grade over the periods it moved in, latest period first. `since`: the UTC
    start of each period; `reported`: period -> earnings result, for periods holding the reaction to a report."""
    best = None
    for p in over:
        got = {**H.grade([a for a in articles if a["date"] >= since[p]], ticker, name, side, healthcare), "eps": None}
        if p in reported:                            # the calendar knows; the headline is a bonus
            got = {**got, "headline": got["headline"] if got["why"] == "earnings" else None, "grade": "solid", "why": "earnings",
                   "label": "Reported earnings", "eps": {1: "beat", -1: "missed"}.get(reported[p])}
        if best is None or RANK[got["grade"]] < RANK[best["grade"]]:
            best = got
    return best


def with_industry(rows: list[dict]) -> list[dict]:
    """A stock with no reason of its own, in an industry where many moved the same way, moved with it. Returns those
    industries, largest first."""
    by: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("industry"):
            by.setdefault((r["industry"], r["side"]), []).append(r)
    groups = [{"industry": i, "side": s, "count": len(g), "tickers": [r["ticker"] for r in g]} for (i, s), g in by.items() if len(g) >= CROWD]
    for g in groups:
        for r in by[(g["industry"], g["side"])]:
            if r["grade"] in ("other", "none") and r["news_ok"]:
                r["grade"], r["label"] = "industry", f"Moving with its industry ({g['count']} in {g['industry']})"
    return sorted(groups, key=lambda g: -g["count"])


def tested_short(day: float | None, reported: bool, articles: list[dict], ticker: str, name: str, start: str, end: str) -> bool:
    """The one group that passed, read exactly as in the study: the last session's move is a 10%+ jump, not on
    earnings, and no story about the company from the close before it to the end of that day."""
    if day is None or day < JUMP or reported or unconfirmed(day, "none"):
        return False
    return reason([a for a in articles if start <= a["date"] <= end], ticker, name)[0] == "none"


NAMES = {"A1 buy: beat, jump, uptrend": ("buy", "Jumped on an earnings beat, already in an uptrend"),
         "B1 buy: solid news, jump, uptrend": ("buy", "Jumped on other solid news, already in an uptrend"),
         "A2 short: miss, drop, downtrend": ("short", "Fell on an earnings miss, already in a downtrend"),
         "B2 short: solid news, drop, downtrend": ("short", "Fell on other solid news, already in a downtrend"),
         "B3 short: jump, no story": ("short", "Jumped with no story"),
         "B4 short: drop, no story": ("short", "Fell with no story")}


def evidence(study: dict) -> list[dict]:
    """The study's six setups after a month, for the page."""
    out = []
    for key, (side, label) in NAMES.items():
        r = (study.get("tests") or {}).get(key, {}).get("21")
        if r and "t" in r:
            out.append({"side": side, "label": label, **{k: r[k] for k in ("n", "vs_average", "vs_spy", "win", "t", "periods")}, "passed": r["verdict"] == "pass"})
    return out
