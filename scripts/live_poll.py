"""Daytime delayed-quote poller and the nightly purge of temporary live data.

    live_poll.py run     # launchd, weekdays 6:25 AM PT: poll the S&P 500 + the live
                         # watchlist every 5 min, 09:30-16:00 ET, plus a 16:20 closing round
    live_poll.py once    # one round now (manual check)
    live_poll.py purge   # launchd, daily 5:05 PM PT: delete data/live_tmp past 20:00 ET

Quotes are EODHD's delayed `real-time` endpoint (15-20 min behind, one API call per
symbol). Each round is written to data/live_tmp/<ET date>/sp500_polls/ and the round's
cost and the day's usage to poll_status.json; the backend's /api/live/movers reads both.
Everything under data/live_tmp is temporary and purged after the post-market close.
See barstore.intraday.poller for the schedule, budget and holiday rules.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pandas as pd                                             # noqa: E402
import requests                                                 # noqa: E402

from barstore.config import load_config                         # noqa: E402
from barstore import job_status                             # noqa: E402
from barstore.intraday import live_tmp, poller                  # noqa: E402
from barstore.intraday.budget import BudgetGuard, Pace, api_usage   # noqa: E402
from barstore.intraday.watchlist_store import WatchlistStore    # noqa: E402
from barstore.market_calendar import session_close          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("live_poll")


def universe(data_dir: str) -> list[str]:
    """S&P 500 constituents (latest SPY holdings snapshot) + the saved live watchlist."""
    p = os.path.join(data_dir, "market_map", "spy_holdings.parquet")
    spx: list[str] = []
    if os.path.exists(p):
        h = pd.read_parquet(p)
        spx = h[h["snapshot_date"] == h["snapshot_date"].max()]["ticker"].dropna().tolist()
    wl = WatchlistStore(os.path.join(data_dir, "live_watchlist.json"),
                        seed_path=os.path.join(ROOT, "config", "live_watchlist.json")).tickers()
    return list(dict.fromkeys([*spx, *wl]))


def _write_status(data_dir: str, day: str, status: dict) -> None:
    path = live_tmp.poll_status_path(data_dir, day)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    json.dump(status, open(tmp, "w"), indent=1, default=str)
    os.replace(tmp, path)
    job_status.record(data_dir, "live_quotes", status)          # live_tmp is purged every evening


def one_round(data_dir: str, token: str, tickers: list[str], cfg: dict, session,
              status: dict) -> pd.DataFrame:
    now = dt.datetime.now(dt.timezone.utc)
    day = live_tmp.et_date(now)
    q, calls, failed = poller.fetch_round(session, token, tickers,
                                          batch_size=int(cfg.get("batch_size", 20)))
    if not q.empty:
        live_tmp.write_part(live_tmp.polls_dir(data_dir, day), q, prefix="round")
    status["rounds"] = status.get("rounds", 0) + 1
    close = session_close(now.astimezone(poller.ET).date())
    if close and now <= close + dt.timedelta(minutes=1) and not q.empty:
        status["session_rounds"] = status.get("session_rounds", 0) + 1
    status["calls_spent"] = status.get("calls_spent", 0) + calls
    status.update(last_round_at=now.isoformat(), last_round_calls=calls,
                  last_round_quotes=int(len(q)), last_round_failed_batches=failed,
                  tickers=len(tickers))
    _write_status(data_dir, day, status)
    return q


def run(data_dir: str, token: str, cfg: dict, once: bool = False) -> int:
    guard = BudgetGuard.from_config(cfg)
    every = int(cfg.get("poll_every_minutes", 5))
    slow = int(cfg.get("slow_every_minutes", 15))
    tickers = universe(data_dir)
    if not tickers:
        log.error("no tickers to poll (no SPY holdings snapshot, empty watchlist)")
        return 1
    session = requests.Session()
    start = dt.datetime.now(dt.timezone.utc)
    day = live_tmp.et_date(start)
    status: dict = {"day": day, "started_at": start.isoformat(), "pace": Pace.NORMAL.value}
    log.info("polling %d tickers (S&P 500 + live watchlist), every %d min", len(tickers), every)
    pace = Pace.NORMAL
    last = None                                      # last slot run — never run a slot twice
    while True:
        now = dt.datetime.now(dt.timezone.utc)
        if live_tmp.et_date(now) != day:
            break
        nxt = now if once else poller.next_round(now, every, pace, slow, after=last)
        if nxt is None:
            log.info("session done: %d rounds, %d calls", status.get("rounds", 0),
                     status.get("calls_spent", 0))
            break
        status["next_round_at"] = nxt.isoformat()
        _write_status(data_dir, day, status)
        wait = (nxt - dt.datetime.now(dt.timezone.utc)).total_seconds()
        if wait > 0:
            time.sleep(wait)
        try:
            usage = api_usage(token, session)
        except Exception as e:                       # noqa: BLE001 — no reading: assume the worst
            log.warning("usage check failed (%s) — skipping this round", e)
            if once:
                return 1
            time.sleep(60)
            continue
        pace = poller.guard_pace(guard, usage["used"], len(tickers))
        status.update(usage=usage, pace=pace.value)
        if pace is Pace.STOP:
            log.warning("budget: %d of %d calls used — polling stopped for today",
                        usage["used"], usage["limit"])
            status["stopped"] = "budget"
            _write_status(data_dir, day, status)
            return 0
        q = one_round(data_dir, token, tickers, cfg, session, status)
        last = nxt
        log.info("round %s ET: %d quotes, %d calls (usage before %d, pace %s)",
                 dt.datetime.now(poller.ET).strftime("%H:%M"), len(q),
                 status["last_round_calls"], usage["used"], pace.value)
        if poller.is_holiday(q, dt.datetime.now(dt.timezone.utc)):
            log.info("SPY quote is not dated today — market closed (holiday); stopping")
            status["stopped"] = "market closed"
            _write_status(data_dir, day, status)
            return 0
        if once:
            break
    return 0


def main(argv: list[str]) -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    cmd = argv[1] if len(argv) > 1 else "run"
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    if cmd == "purge":
        gone = live_tmp.purge(data_dir)
        log.info("purged live_tmp: %s", gone or "nothing")
        return 0
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    try:
        cfg = load_config(os.path.join(ROOT, "config.yaml")).live or {}
    except Exception:                                # noqa: BLE001
        cfg = {}
    if cmd == "run":
        if dt.datetime.now(poller.ET).weekday() >= 5:
            log.info("weekend — nothing to poll")
            return 0
        return run(data_dir, token, cfg)
    if cmd == "once":
        return run(data_dir, token, cfg, once=True)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
