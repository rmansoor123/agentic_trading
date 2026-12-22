# scripts/precompute_briefing.py
"""Pre-market briefing -> data/briefing.json (src/barstore/briefing.py).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_briefing.py

launchd com.agentictrading.briefing, weekdays 5:45 and 6:15 AM PT. EODHD calls: one per
quoted symbol (watchlist + today's ideas + the Daily Book, ~300) and one for the
economic calendar. A failed quote or calendar call leaves that section empty, never the
whole briefing.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402

from barstore import briefing as B                               # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("briefing")
BOOK_DEFAULT = ("all", "industry_sector_neutral")


def _read(path: str, **kw) -> pd.DataFrame:
    return pd.read_parquet(path, **kw) if os.path.exists(path) else pd.DataFrame()


def inputs(data_dir: str) -> dict:
    with open(os.path.join(data_dir, "live_watchlist.json")) as f:
        wl = pd.DataFrame(json.load(f).get("symbols") or [], columns=["ticker", "group"])
    pb = _read(os.path.join(data_dir, "playbook.parquet"))
    if not pb.empty:
        pb = pb[pb["as_of"] == pb["as_of"].max()]
    ideas = pb.reindex(columns=["ticker", "side", "bucket_name", "conviction", "tier",
                                "entry", "stop", "target"])
    j = _read(os.path.join(data_dir, "book", "journal.parquet"))
    if not j.empty:
        j = j[(j["universe"] == BOOK_DEFAULT[0]) & (j["variant"] == BOOK_DEFAULT[1])
              & (j["side"] != "hedge")]
        j = j[j["as_of"] == j["as_of"].max()]
    book = j.reindex(columns=["ticker", "side"])
    reg = _read(os.path.join(data_dir, "macro", "regime.parquet"))
    regime = None
    if not reg.empty:
        r = reg.dropna(subset=["composite"]).iloc[-1]
        regime = {"date": str(r["date"]), "label": r["regime"], "composite": float(r["composite"])}
    return {"watchlist": wl, "ideas": ideas, "book": book, "regime": regime,
            "reported": _read(os.path.join(data_dir, "earnings.parquet"),
                              columns=["ticker", "report_date", "timing", "actual", "estimate"]),
            "upcoming": _read(os.path.join(data_dir, "earnings_upcoming.parquet"))}


def last_closes(data_dir: str, tickers: set[str]) -> tuple[str, pd.Series]:
    bench = pd.read_parquet(os.path.join(data_dir, "benchmark.parquet"), columns=["date"])
    last = str(bench["date"].astype(str).max())
    bars = pd.read_parquet(os.path.join(data_dir, "bars.parquet"),
                           columns=["ticker", "date", "close"], filters=[("date", "==", last)])
    bars = bars[bars["ticker"].isin(tickers)]
    return last, bars.set_index("ticker")["close"].astype("float64")


def schwab_days(data_dir: str) -> float | None:
    """Days left on the Schwab market-data login (None when never logged in). Reads the
    stored token only — no Schwab call."""
    try:
        import time
        from barstore.schwab import client as S
        tok = S.TokenStore(data_dir).load()
        if not tok or "refresh_expires_at" not in tok:
            return None
        return round((tok["refresh_expires_at"] - time.time()) / 86400, 1)
    except Exception:                            # noqa: BLE001 — no banner rather than no briefing
        return None


def run(data_dir: str, adapter, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(B.ET)
    today = now.astimezone(B.ET).date().isoformat()
    x = inputs(data_dir)
    names = set(x["watchlist"]["ticker"]) | set(x["ideas"]["ticker"]) | set(x["book"]["ticker"])
    last_session, close = last_closes(data_dir, names)
    close_ts = dt.datetime.combine(dt.date.fromisoformat(last_session), dt.time(16, 0),
                                   tzinfo=B.ET).timestamp()
    try:
        quotes = adapter.fetch_extended_quotes(sorted(names))
    except Exception as e:                       # noqa: BLE001 — briefing without prices
        log.warning("quotes failed: %s", e)
        quotes = pd.DataFrame(columns=["ticker", "last", "eth_price", "eth_time"])
    try:
        end = (dt.date.fromisoformat(today) + dt.timedelta(days=B.WEEK_DAYS)).isoformat()
        events = adapter.fetch_economic_events(today, end)
    except Exception as e:                       # noqa: BLE001
        log.warning("economic calendar failed: %s", e)
        events = pd.DataFrame(columns=["date", "event", "importance"])
    out = B.build(today, now.astimezone(B.ET).isoformat(timespec="minutes"), last_session,
                  x["regime"], x["watchlist"], x["ideas"], x["book"], quotes, close, close_ts,
                  x["reported"], x["upcoming"], events)
    out["schwab_login_days"] = schwab_days(data_dir)
    path = os.path.join(data_dir, "briefing.json")
    with open(path + ".tmp", "w") as f:
        json.dump(out, f, default=str)
    os.replace(path + ".tmp", path)
    log.info("briefing %s: %d priced, %d idea flags, %d earnings today, %d events today",
             today, out["priced"], out["idea_flags"], len(out["earnings"]["today"]),
             len(out["economy"]["today"]))
    return out


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    run(data_dir, EODHDAdapter(os.environ["EODHD_API_TOKEN"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
