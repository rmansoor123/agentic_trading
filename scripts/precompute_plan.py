# scripts/precompute_plan.py
"""The morning plan -> data/plan.json (barstore.plan). In the evening, after every list is built: choose the picks, write them down
once before they trade, and refresh every earlier result (about 5 API calls a name looked at, for its news). With --morning, before
the open: add pre-market prices, fresh headlines and advice to the same picks (about 36 calls).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_plan.py [--morning]
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
from barstore import briefing, focus, plan as P                   # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                  # noqa: E402
from barstore.practice import in_time                             # noqa: E402
from barstore.store.barstore import BarStore                      # noqa: E402
from barstore.watchlist import is_takeover_target                 # noqa: E402
from precompute_focus import _TAIL                                # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOK = ("all", "industry_sector_neutral")
SOURCES = {"dip": "Dip buy", "book": "Daily Book", "bigger": "Tested short score"}


def _json(data_dir: str, name: str) -> dict:
    try:
        with open(os.path.join(data_dir, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write(data_dir: str, out: dict) -> None:
    dest = os.path.join(data_dir, "plan.json")
    with open(dest + ".tmp", "w") as f:
        json.dump(out, f, allow_nan=False)
    os.replace(dest + ".tmp", dest)


def headlines(adapter, ticker: str, name: str, now: dt.datetime) -> list[dict]:
    """The week's stories that name the company, newest first; [] when the vendor does not answer."""
    if adapter is None:
        return []
    try:
        got = adapter.fetch_news(ticker, (now.date() - dt.timedelta(days=7)).isoformat(), limit=15)
    except Exception as e:                           # noqa: BLE001 — its text holds the API token
        print(f"news for {ticker} failed: {type(e).__name__}")
        return []
    words = name.split()
    word = re.compile(rf"\b({re.escape(ticker)}{'|' + re.escape(words[0]) if words and len(words[0]) > 3 else ''})\b", re.I if len(ticker) > 3 else 0)
    return [{**h, "link": html.unescape(h["link"])} for h in got if word.search(h["title"])]


def candidates(data_dir: str, as_of: str, store: BarStore) -> tuple[list[dict], list[dict]]:
    """(buys, shorts) in order of preference, each with what the plan needs to judge and show it."""
    dips, bigger = (_json(data_dir, "practice_plans.json").get("today") or {}), _json(data_dir, "practice_bigger.json")
    buys = [(d["ticker"], "dip", d["why"]) for d in dips.get("buys", [])] if dips.get("as_of") == as_of else []
    j = pd.read_parquet(os.path.join(data_dir, "book", "journal.parquet"))
    j = j[(j["as_of"].astype(str) == as_of) & (j["universe"] == BOOK[0]) & (j["variant"] == BOOK[1]) & (j["side"] == "long")]
    have = {b[0] for b in buys}
    buys += [(t, "book", []) for t in j.sort_values("score", ascending=False)["ticker"] if t not in have]
    shorts = [(x["ticker"], "bigger", []) for x in bigger.get("leads", [])] if bigger.get("as_of") == as_of else []
    secs = store._read_table("securities").drop_duplicates("ticker").set_index("ticker")
    path, reports = os.path.join(data_dir, "earnings_upcoming.parquet"), {}
    if os.path.exists(path):
        u = pd.read_parquet(path, columns=["ticker", "report_date"]).astype(str)
        reports = u[u["report_date"] > as_of].groupby("ticker")["report_date"].min().to_dict()
    start = (pd.Timestamp(as_of) - pd.Timedelta(days=330)).strftime("%Y-%m-%d")

    def one(t, source, why):
        h = store.history(t, start, as_of, as_of=as_of).drop_duplicates("date").set_index("date")
        if len(h) < 30 or h.index[-1] != as_of:
            return None
        c, prev = h["close"], h["close"].shift(1)
        if source == "book":
            if len(c) < 200 or c.iloc[-1] <= c.tail(200).mean():
                return None
            moves = [f"{'up' if m > 0 else 'down'} {abs(m):.0%} in {k}" for k, n in (("6 months", 126), ("1 month", 21)) if abs(m := c.iloc[-1] / c.iloc[-1 - n] - 1) >= 0.03]
            why = ["high on the Daily Book's combined score", *moves, f"{c.iloc[-1] / c.tail(200).mean() - 1:.0%} above its 200-day average"]
        elif source == "bigger":
            why = focus.reasons(t, pd.DataFrame({t: c}), [])
        atr = float(pd.concat([h["high"] - h["low"], (h["high"] - prev).abs(), (h["low"] - prev).abs()], axis=1).max(axis=1).tail(14).mean())
        s = secs.loc[t] if t in secs.index else {}
        cap = s.get("market_cap")
        return {"ticker": t, "name": _TAIL.sub("", str(s.get("name") or t)).strip(" ,-"), "industry": s.get("industry") or None, "market_cap": float(cap) if cap and cap > 0 else None,
                "dollar_volume": store.dollar_volume(t, as_of), "report_date": reports.get(t), "source": SOURCES[source], "why": why, "close": float(c.iloc[-1]), "atr": atr,
                "chart": [round(float(v), 4) for v in c.tail(30)]}

    def lazily(rows):                                # the book is long: look only as far as needed
        return (x for r in rows if (x := one(*r)))
    return lazily(buys), lazily(shorts)


def card(side: str, c: dict, as_of: str, news: list[dict]) -> dict:
    stop, target = P.levels(side, c["close"], c["atr"])
    return {**{k: v for k, v in c.items() if k != "atr"}, "stop_pct": stop, "target_pct": target, "hold": P.HOLD[side], "exit_date": P.sessions_after(as_of, P.HOLD[side]),
            "headline": news[0] if news else None, "now": None}


def news_record(data_dir: str, store: BarStore, as_of: str) -> list[dict]:
    """Every news trade written down before an open (scripts/precompute_morning.py): from that open to the same day's close."""
    path = os.path.join(data_dir, "news_trades_log.parquet")
    log = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame()
    if log.empty:
        return []
    start = str(log["as_of"].min())
    spy = store.benchmark(start, as_of, as_of=as_of).drop_duplicates("date").set_index("date")
    bars = {t: store.history(t, start, as_of, as_of=as_of).drop_duplicates("date").set_index("date") for t in log["ticker"].unique()}
    return P.trades(log, bars, spy, {"buy": 1, "short": 1})


def evening(data_dir: str, adapter=None, now: dt.datetime | None = None) -> dict:
    now, store = now or dt.datetime.now(dt.timezone.utc), BarStore(data_dir)
    as_of = str(store._ticker_bars("SPY")["date"].astype(str).max())
    log_path = os.path.join(data_dir, "plan_log.parquet")
    log = pd.read_parquet(log_path) if os.path.exists(log_path) else pd.DataFrame(columns=P.COLUMNS)
    dips = {d["ticker"] for d in ((_json(data_dir, "practice_plans.json").get("today") or {}).get("buys") or [])}
    bigger = {x["ticker"] for x in _json(data_dir, "practice_bigger.json").get("leads", [])}
    news: dict[str, list[dict]] = {}

    def takeover(c):
        if P.pinned(c["chart"]):
            return True
        news[c["ticker"]] = headlines(adapter, c["ticker"], c["name"], now)
        return any(is_takeover_target(h["title"], c["ticker"], c["name"]) for h in news[c["ticker"]])
    b, s = candidates(data_dir, as_of, store)
    buys, left_b = P.choose("buy", b, bigger, as_of, takeover)
    shorts, left_s = P.choose("short", s, dips | {x["ticker"] for x in buys}, as_of, takeover)
    trade_date = P.sessions_after(as_of, 1)
    known = log["as_of"].eq(as_of).any()
    if known:                                        # already written down: show those, do not choose again
        old = _json(data_dir, "plan.json")
        if old.get("as_of") == as_of:
            buys, shorts, left_b, left_s = old["buys"], old["shorts"], old["left_out"], []
        else:
            known = False
    if not known:
        buys, shorts = ([card(side, c, as_of, news.get(c["ticker"], [])) for c in x] for side, x in (("buy", buys), ("short", shorts)))
        if not log["as_of"].eq(as_of).any() and in_time(as_of, now, trade_date):
            new = [{"as_of": as_of, "side": side, "ticker": c["ticker"], "name": c["name"], "source": c["source"], "stop": c["stop_pct"], "target": c["target_pct"],
                    "recorded_at": now.isoformat(timespec="seconds")} for side, x in (("buy", buys), ("short", shorts)) for c in x]
            if new:
                new = pd.DataFrame(new, columns=P.COLUMNS).astype({"stop": float, "target": float})
                log = new if log.empty else pd.concat([log, new], ignore_index=True)
                log.to_parquet(log_path + ".tmp", index=False)
                os.replace(log_path + ".tmp", log_path)
    rows = []
    if len(log):
        start = str(log["as_of"].min())
        spy = store.benchmark(start, as_of, as_of=as_of).drop_duplicates("date").set_index("date")
        rows = P.trades(log, {t: store.history(t, start, as_of, as_of=as_of).drop_duplicates("date").set_index("date") for t in log["ticker"].unique()}, spy)
    news_rows = news_record(data_dir, store, as_of)
    out = {"as_of": as_of, "trade_date": trade_date, "updated": now.isoformat(timespec="seconds"), "prices_at": None, "buys": buys, "shorts": shorts, "left_out": left_b + left_s,
           "trades": rows, "summary": P.summary(rows), "news_trades": news_rows, "news_summary": P.summary(news_rows)}
    _write(data_dir, out)
    print(f"plan for {trade_date}: buy {[c['ticker'] for c in buys]}, short {[c['ticker'] for c in shorts]}, left out {out['left_out']}")
    return out


def morning(data_dir: str, adapter, now: dt.datetime | None = None) -> dict:
    now, out = now or dt.datetime.now(dt.timezone.utc), _json(data_dir, "plan.json")
    if not out or out["trade_date"] != now.astimezone(briefing.ET).date().isoformat():
        print("plan: no picks for today, nothing to refresh")
        return out
    cards = [(side, c) for side, k in (("buy", "buys"), ("short", "shorts")) for c in out[k]]
    if not cards:
        return out
    closed = dt.datetime.combine(dt.date.fromisoformat(out["as_of"]), dt.time(16), briefing.ET).timestamp()
    try:
        price = briefing.price_now(adapter.fetch_extended_quotes([c["ticker"] for _, c in cards]), closed)
        out["prices_at"] = now.isoformat(timespec="seconds")
    except Exception as e:                           # noqa: BLE001 — its text holds the API token
        print(f"plan: quotes failed: {type(e).__name__}")
        price = pd.Series(dtype=float)
    for side, c in cards:
        p = price.get(c["ticker"])
        if p is not None and p > 0:
            move = float(p) / c["close"] - 1
            c["now"] = {"price": float(p), "move": move, "skip": P.advice(side, move, c["stop_pct"], c["target_pct"])}
        found = headlines(adapter, c["ticker"], c["name"], now)
        c["headline"] = found[0] if found else c["headline"]
        if P.pinned(c["chart"]) or any(is_takeover_target(h["title"], c["ticker"], c["name"]) for h in found):
            c["now"] = {**(c["now"] or {"price": c["close"], "move": 0.0}), "skip": "takeover news"}
    out["updated"] = now.isoformat(timespec="seconds")
    _write(data_dir, out)
    print("plan refreshed:", [(c["ticker"], c["now"]) for _, c in cards])
    return out


if __name__ == "__main__":
    folder, token = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), os.environ.get("EODHD_API_TOKEN")
    vendor = EODHDAdapter(token) if token else None
    if "--morning" in sys.argv:
        morning(folder, vendor)
    else:
        evening(folder, vendor)
