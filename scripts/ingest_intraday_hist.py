"""1-minute history for the live watchlist — the intraday research store.

    ingest_intraday_hist.py backfill [--years 5]   # resumable; budget-aware
    ingest_intraday_hist.py topup                  # since each name's last stored bar

Backfill fetches `years` of 1-minute bars (pre/post market included) for every name on
the saved live watchlist into data/intraday_hist/<TICKER>.parquet, in 118-day windows
(vendor cap 120) at 5 API calls a window — about 16 windows, 80 calls, a name. Windows
are anchored at the first run and checkpointed; a stopped run resumes. Before each name
the day's API usage is read and the run stops if that name would take the day past the
budget's stop line (config `live.budget_stop_at`), so the evening jobs keep their calls.

Topup runs from the 6 AM job (the vendor finalises intraday bars 2-3 hours after the
close): one request per name for everything since its last stored bar, plus backfill of
names added to the watchlist since. A failure there never fails the morning run.

Both finish by refreshing data/intraday_hist/_volume_curve.json — the measured
time-of-day volume curve the live relative-volume figures divide by.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                               # noqa: E402
import requests                                                  # noqa: E402

from barstore.config import load_config                          # noqa: E402
from barstore.intraday import history as hs                      # noqa: E402
from barstore.intraday.budget import BudgetGuard, api_usage      # noqa: E402
from barstore.intraday.rvol import average_curves, cumulative_curve   # noqa: E402
from barstore.redact import hide_tokens                        # noqa: E402
from barstore.intraday.watchlist_store import WatchlistStore     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://eodhd.com/api/intraday"
log = logging.getLogger("intraday_hist")


class Fetcher:
    def __init__(self, token: str, session=None):
        self.token = token
        self.session = session or requests.Session()
        self.requests = 0

    def __call__(self, ticker: str, a: int, b: int, retries: int = 3):
        """Rows for one window; [] when the vendor has none; None on failure."""
        url = f"{BASE}/{ticker.replace('.', '-')}.US"
        params = {"interval": "1m", "from": a, "to": b, "api_token": self.token, "fmt": "json"}
        for attempt in range(1, retries + 1):
            try:
                self.requests += 1
                with hide_tokens():
                    r = self.session.get(url, params=params, timeout=120)
                if r.status_code in (402, 403, 429):
                    log.warning("%s: HTTP %s — stopping", ticker, r.status_code)
                    return None
                with hide_tokens():
                    r.raise_for_status()
                rows = r.json()
                return rows if isinstance(rows, list) else []
            except Exception as e:                   # noqa: BLE001
                if attempt == retries:
                    log.warning("%s %s-%s failed: %s", ticker, a, b, e)
                    return None
                time.sleep(2 * attempt)
        return None


def watchlist(data_dir: str) -> list[str]:
    return WatchlistStore(os.path.join(data_dir, "live_watchlist.json"),
                          seed_path=os.path.join(ROOT, "config", "live_watchlist.json")).tickers()


def backfill(store: hs.HistoryStore, fetch, tickers: list[str], years: float,
             guard: BudgetGuard, usage, now: int | None = None) -> dict:
    """Fetch every pending window. `usage()` -> calls used today. Returns a summary."""
    ck = store.checkpoint()
    now = int(now or time.time())
    anchor = ck.setdefault("anchor", {"from": now - int(years * 365.25 * 86400), "to": now})
    a_from, a_to = int(anchor["from"]), int(anchor["to"])
    summary = {"tickers": 0, "windows": 0, "rows": 0, "stopped": None}
    for t in tickers:
        todo = hs.pending(ck, t, a_from, a_to)
        if not todo:
            continue
        cost = len(todo) * hs.CALLS_PER_REQUEST
        used = usage()
        if not guard.can_spend(used, cost):
            summary["stopped"] = f"budget: {used} used, {t} needs {cost}"
            break
        for a, b in todo:
            rows = fetch(t, a, b)
            if rows is None:
                continue                             # not done: retried next run
            summary["rows"] += store.merge_save(t, hs.normalize(rows))
            hs.mark_done(ck, t, a)
            summary["windows"] += 1
        store.save_checkpoint(ck)
        summary["tickers"] += 1
        log.info("%s: %d windows, total rows so far %d", t, len(todo), summary["rows"])
    store.save_checkpoint(ck)
    return summary


def topup(store: hs.HistoryStore, fetch, tickers: list[str], guard: BudgetGuard, usage,
          now: int | None = None) -> dict:
    """Everything after the backfill anchor: from each name's last bar to now."""
    ck = store.checkpoint()
    now = int(now or time.time())
    a_to = int(ck.get("anchor", {}).get("to", now))
    summary = {"tickers": 0, "rows": 0, "stopped": None}
    for t in tickers:
        start = max(store.last_ts(t) or a_to, a_to) + 60
        wins = hs.windows(start, now)
        if not wins:
            continue
        cost = len(wins) * hs.CALLS_PER_REQUEST
        if not guard.can_spend(usage(), cost):
            summary["stopped"] = "budget"
            break
        for a, b in wins:
            rows = fetch(t, a, b)
            if rows:
                summary["rows"] += store.merge_save(t, hs.normalize(rows))
        summary["tickers"] += 1
    return summary


def refresh_curve(store: hs.HistoryStore) -> dict | None:
    curves, names = [], []
    for f in sorted(os.listdir(store.dir)) if os.path.isdir(store.dir) else []:
        if not f.endswith(".parquet"):
            continue
        df = pd.read_parquet(os.path.join(store.dir, f), columns=["timestamp", "volume"])
        # recent year only: the shape drifts slowly and old years would dominate
        df = df[df["timestamp"] >= df["timestamp"].max() - 365 * 86400]
        c = cumulative_curve(df)
        if c:
            curves.append(c)
            names.append(f[:-len(".parquet")])
    curve = average_curves(curves)
    if not curve:
        return None
    out = {"curve": curve, "bucket_minutes": 5, "tickers": names,
           "computed_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    json.dump(out, open(os.path.join(store.dir, "_volume_curve.json"), "w"))
    return out


def main(argv=None) -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["backfill", "topup", "curve"])
    ap.add_argument("--years", type=float, default=5.0)
    args = ap.parse_args(argv)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = hs.HistoryStore(os.path.join(data_dir, "intraday_hist"))
    if args.cmd == "curve":
        out = refresh_curve(store)
        log.info("volume curve from %d names", len(out["tickers"]) if out else 0)
        return 0
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    try:
        guard = BudgetGuard.from_config(load_config(os.path.join(ROOT, "config.yaml")).live)
    except Exception:                                # noqa: BLE001
        guard = BudgetGuard()
    session = requests.Session()
    usage = lambda: api_usage(token, session)["used"]          # noqa: E731
    fetch = Fetcher(token, session)
    tickers = watchlist(data_dir)
    before = usage()
    if args.cmd == "backfill":
        s = backfill(store, fetch, tickers, args.years, guard, usage)
    else:
        # names added to the watchlist since the backfill get their history first
        s = backfill(store, fetch, tickers, args.years, guard, usage)
        s.update(topup=topup(store, fetch, tickers, guard, usage))
    after = usage()
    log.info("%s done: %s | requests %d, API calls %d (usage %d -> %d)", args.cmd, s,
             fetch.requests, after - before, before, after)
    out = refresh_curve(store)
    log.info("volume curve from %d names", len(out["tickers"]) if out else 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
