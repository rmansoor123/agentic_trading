"""Pre-market briefing: one page to read before the open (Horizons "Pre-market" tab).

Deterministic summary of data already held plus one batch of extended-hours quotes:
  * regime — the Market View label and composite (data/macro/regime.parquet);
  * gaps — extended-hours price vs the last stored close for the watchlist, today's ideas
    and the Daily Book; an idea whose price is already past its stop or target is flagged;
  * earnings — reports today and over the next week for those names;
  * economy — US events today and over the next week (medium / high importance).

Nothing here changes a lead, a score or the book; it only describes the morning.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo("America/New_York")
BIG_GAP = 0.04          # the intraday lab's gap-fade threshold (near-miss, not a passed signal)
WEEK_DAYS = 7


def confirmed(quotes: pd.DataFrame, before: pd.Series) -> pd.Series:
    """Is the extended-hours trade one a person could have got? Late-reported trades arrive at prices
    far from the market, so it must lie within 1% of the bid-ask range, and that range must be
    narrow: 3%, or half the move from `before` when that is more. True when no bid or ask is given."""
    if not {"bid", "ask"} <= set(quotes.columns):
        return pd.Series(True, index=quotes.index)
    p, bid, ask = (quotes[c].astype("float64") for c in ("eth_price", "bid", "ask"))
    quoted = bid.gt(0) & ask.gt(0) & ask.ge(bid)
    wide = (ask / bid - 1) > ((p / before - 1).abs() / 2).clip(lower=0.03)
    return ~quoted | (p.ge(bid * 0.99) & p.le(ask * 1.01) & ~wide)


def price_now(quotes: pd.DataFrame, since_ts: float) -> pd.Series:
    """Per ticker: the extended-hours trade when it is newer than `since_ts` (the last
    stored close) and `confirmed`, else the regular-session last trade."""
    q = quotes.set_index("ticker")
    fresh = q["eth_time"].notna() & (q["eth_time"] > since_ts) & q["eth_price"].notna() & confirmed(q, q["last"])
    return q["eth_price"].where(fresh, q["last"])


def gaps(names: pd.DataFrame, now_price: pd.Series, last_close: pd.Series) -> pd.DataFrame:
    """names: ticker plus optional side/entry/stop/target/source columns. Adds price,
    prev_close, gap and, for ideas, a flag when the price is beyond the stop or target."""
    out = names.copy()
    out["prev_close"] = out["ticker"].map(last_close)
    out["price"] = out["ticker"].map(now_price)
    out["gap"] = out["price"] / out["prev_close"] - 1.0
    flag = pd.Series("", index=out.index, dtype=object)
    if {"side", "stop", "target"} <= set(out.columns):
        long = out["side"].eq("long")
        short = out["side"].eq("short")
        p = out["price"]
        flag[long & (p <= out["stop"])] = "below stop"
        flag[long & (p >= out["target"])] = "past target"
        flag[short & (p >= out["stop"])] = "above stop"
        flag[short & (p <= out["target"])] = "past target"
    flag[(flag == "") & (out["gap"].abs() >= BIG_GAP)] = "big gap"
    out["flag"] = flag
    return out


def _records(df: pd.DataFrame, cols: list[str]) -> list[dict]:
    d = df[[c for c in cols if c in df.columns]].replace({np.nan: None})
    return d.to_dict(orient="records")


def earnings_window(today: str, reported: pd.DataFrame, upcoming: pd.DataFrame,
                    names: set[str]) -> dict:
    """Reports today (with the beat/miss when already out) and in the next week, for `names`."""
    end = (dt.date.fromisoformat(today) + dt.timedelta(days=WEEK_DAYS)).isoformat()
    rep = reported[(reported["report_date"] == today) & reported["ticker"].isin(names)]
    rep = rep.assign(surprise=(rep["actual"] - rep["estimate"])
                     / rep["estimate"].abs().clip(lower=0.01))
    up = upcoming[upcoming["ticker"].isin(names) & (upcoming["report_date"] >= today)
                  & (upcoming["report_date"] <= end)]
    up = up[~up["ticker"].isin(set(rep["ticker"]))]
    cols = ["ticker", "report_date", "timing", "estimate", "actual", "surprise"]
    return {"today": _records(pd.concat([rep, up[up["report_date"] == today]]), cols),
            "week": _records(up[up["report_date"] > today].sort_values("report_date"), cols)}


def economy(events: pd.DataFrame, today: str) -> dict:
    """US events by ET date: today and the next week — high importance, and medium
    importance except routine Treasury auctions."""
    if events.empty:
        return {"today": [], "week": []}
    routine = events["event"].fillna("").str.contains("Auction", case=False)
    e = events[events["importance"].eq("high")
               | (events["importance"].eq("medium") & ~routine)].copy()
    t = pd.to_datetime(e["date"], utc=True).dt.tz_convert(ET)
    e["et_date"] = t.dt.strftime("%Y-%m-%d")
    e["et_time"] = t.dt.strftime("%H:%M")
    e = e.sort_values(["et_date", "et_time"])
    cols = ["et_date", "et_time", "event", "importance", "estimate", "previous", "actual", "unit"]
    end = (dt.date.fromisoformat(today) + dt.timedelta(days=WEEK_DAYS)).isoformat()
    return {"today": _records(e[e["et_date"] == today], cols),
            "week": _records(e[(e["et_date"] > today) & (e["et_date"] <= end)], cols)}


def build(today: str, generated_at: str, last_session: str, regime: dict | None,
          watchlist: pd.DataFrame, ideas: pd.DataFrame, book: pd.DataFrame,
          quotes: pd.DataFrame, last_close: pd.Series, close_ts: float,
          reported: pd.DataFrame, upcoming: pd.DataFrame, events: pd.DataFrame) -> dict:
    now_price = price_now(quotes, close_ts) if not quotes.empty else pd.Series(dtype=float)
    w = gaps(watchlist, now_price, last_close)
    i = gaps(_one_per_name(ideas), now_price, last_close)
    b = gaps(book, now_price, last_close)
    names = set(w["ticker"]) | set(i["ticker"]) | set(b["ticker"])
    priced = [x for x in (w, i, b) if not x.empty]
    idea_cols = ["ticker", "side", "styles", "conviction", "tier", "entry", "stop",
                 "target", "prev_close", "price", "gap", "flag"]
    book_moves = b.dropna(subset=["gap"])
    return {
        "today": today, "generated_at": generated_at, "last_session": last_session,
        "regime": regime,
        "watchlist": _records(w.sort_values("gap", key=lambda s: -s.abs()),
                              ["ticker", "group", "prev_close", "price", "gap", "flag"]),
        "ideas": _records(i.sort_values("conviction", ascending=False), idea_cols),
        "idea_flags": int((i["flag"] != "").sum()) if not i.empty else 0,
        "book": {
            "names": int(len(b)), "priced": int(book_moves["gap"].notna().sum()),
            "long_gap": _mean(book_moves, "long"), "short_gap": _mean(book_moves, "short"),
            "movers": _records(book_moves.sort_values("gap", key=lambda s: -s.abs()).head(10),
                               ["ticker", "side", "prev_close", "price", "gap", "flag"]),
        },
        "priced": int(sum(x["price"].notna().sum() for x in priced)),
        "earnings": earnings_window(today, reported, upcoming, names),
        "economy": economy(events, today),
    }


def _one_per_name(ideas: pd.DataFrame) -> pd.DataFrame:
    """One row per (ticker, side): the highest-conviction idea, with every style listed."""
    if ideas.empty:
        return ideas.assign(styles=pd.Series(dtype=object))
    styles = ideas.groupby(["ticker", "side"])["bucket_name"].agg(
        lambda s: ", ".join(dict.fromkeys(s.dropna().astype(str))))
    top = ideas.sort_values("conviction", ascending=False).drop_duplicates(["ticker", "side"])
    return top.assign(styles=[styles[(t, s)] for t, s in zip(top["ticker"], top["side"])])


def _mean(b: pd.DataFrame, side: str) -> float | None:
    s = b.loc[b["side"] == side, "gap"]
    return float(s.mean()) if len(s) else None
