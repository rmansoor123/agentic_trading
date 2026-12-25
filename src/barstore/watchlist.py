"""Running now: stocks up GAIN+ in 21 sessions and within NEAR of their 52-week high.

A watchlist, NOT a buy rule. In the runner study (docs/DECISIONS.md, 2026-12-25) these ran another
20%+ within a month 19% of the time against 16.4% for equally jumpy stocks, but crashed 20%+ 14% of
the time and lagged those stocks in falling markets.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

GAIN, NEAR, LOOKBACK = 0.30, 0.05, 21
MIN_PRICE, MIN_DOLLAR_VOLUME, YEAR = 5.0, 5e6, 252
ODDS = {"run": 0.190, "run_peers": 0.164, "crash": 0.139}


def split_adjusted(close: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    """Closes (dates x tickers) on the last date's split basis."""
    out = close.copy()
    s = splits[(splits["value"] > 0) & splits["ticker"].isin(out.columns)
               & (splits["ex_date"] > out.index[0]) & (splits["ex_date"] <= out.index[-1])]
    for t, d, v in zip(s["ticker"], s["ex_date"], s["value"]):
        out.loc[out.index < d, t] /= v
    return out


def running(close: pd.DataFrame, dollar_volume: pd.DataFrame) -> pd.DataFrame:
    """Today's names: ticker, gain, from_high, days (sessions in a row it has qualified), last,
    chart. `close` split-adjusted, dates x tickers, a year and a month or more of rows."""
    high = close.rolling(YEAR, min_periods=247).max()
    gain = close / close.shift(LOOKBACK) - 1
    hit = (gain >= GAIN) & (close >= (1 - NEAR) * high)
    liquid = dollar_volume.tail(63).median() >= MIN_DOLLAR_VOLUME
    now = hit.iloc[-1] & liquid.reindex(close.columns).fillna(False) & (close.iloc[-1] >= MIN_PRICE)
    rows = []
    for t in close.columns[now]:
        h = hit[t].to_numpy()[::-1]
        rows.append({"ticker": t, "gain": float(gain[t].iloc[-1]), "from_high": float(close[t].iloc[-1] / high[t].iloc[-1] - 1),
                     "days": int(np.argmin(h)) if not h.all() else len(h), "last": float(close[t].iloc[-1]),
                     "chart": [round(float(x), 4) for x in close[t].dropna().tail(30)]})
    return pd.DataFrame(rows, columns=["ticker", "gain", "from_high", "days", "last", "chart"])


def themes(rows: list[dict]) -> list[dict]:
    """Rows grouped by industry, biggest group first; industries with one name go under Others."""
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r.get("industry") or "", []).append(r)
    groups = [{"theme": k, "stocks": v} for k, v in by.items() if k and len(v) > 1]
    rest = [r for k, v in by.items() if not k or len(v) == 1 for r in v]
    groups.sort(key=lambda g: (-len(g["stocks"]), g["theme"]))
    if rest:
        groups.append({"theme": "Others", "stocks": rest})
    for g in groups:
        g["stocks"].sort(key=lambda r: -(r.get("market_cap") or 0))
    return groups


_LISTICLE = re.compile(r"^\d+ |\bstocks\b|stock movers|market news|top gainers|wall street|nasdaq|dow jones", re.I)


_FILLER = re.compile(r"\?$|^(why|is|what|how|should)\b|fair value|zacks|overvalued|undervalued|valuation|better value", re.I)


def _word(name: str) -> str:
    return re.split(r"[\s,.]", name.strip())[0].lower() if name else ""


def is_takeover_target(title: str, ticker: str, name: str) -> bool:
    """The title says someone is buying this company (not that it is buying someone)."""
    who = rf"(?:\b{re.escape(ticker.lower())}\b" + (rf"|\b{re.escape(_word(name))}" if len(_word(name)) > 2 else "") + ")"
    if _FILLER.search(title):                    # "Should you buy X?" is not a bid
        return False
    x = title.lower()
    return bool(re.search(rf"\b(?:acquires?|buys?|acquisition of|takeover of|buyout of|merger with)\s+(?:\w+\s+)?{who}", x)
                or re.search(rf"{who}.*\b(?:to be (?:acquired|bought|taken private)|acquisition offer|(?:takeover|buyout) (?:offer|bid)|"
                             r"go(?:es|ing)? private|take-private)", x))


def best_headline(articles: list[dict], ticker: str, name: str) -> dict | None:
    """The story to show, always about this company (its name or ticker in the title) and never a
    round-up: takeover news first, then the newest real news, then the newest opinion piece."""
    word = _word(name)

    def about(a: dict) -> bool:
        return bool(re.search(rf"\b{re.escape(ticker)}\b", a["title"])) or (len(word) > 2 and word in a["title"].lower())
    good = [{**a, "takeover": is_takeover_target(a["title"], ticker, name)} for a in articles
            if about(a) and not _LISTICLE.search(a["title"])]
    if not good:
        return None
    return max(good, key=lambda a: (a["takeover"], not _FILLER.search(a["title"]), a["date"]))
