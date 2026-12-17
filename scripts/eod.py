"""End-of-day refresh: wait for the vendor's EOD data, and record that the evening run
finished.

EODHD publishes the day's bars some time after the 4 PM ET close (it does not document
when; all of 2026-12-14 was there by 6:33 PM ET). `wait` polls the bulk endpoint
(100 calls a check) until the data is complete — the benchmark has today's bar and at
least READY_COVERAGE of the tickers that traded on the last stored session do — or a
deadline passes. Every check is appended to data/eod_arrival.jsonl, so the real arrival
time can be read off after a week and the start time tuned.

`mark` writes data/eod_status.json naming the session the evening run completed;
`done` exits 0 when that is the latest stored session, which the 6 AM run uses to skip
the pipeline the evening already ran.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/eod.py day|wait|mark DAY|done
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                    # noqa: E402
from barstore.adapters.eodhd import EODHDAdapter                 # noqa: E402
from barstore.store.barstore import BarStore                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = ZoneInfo("America/New_York")
READY_COVERAGE = 0.95
POLL_SECONDS = 600
CLOSE_ET = (16, 0)
DEADLINE_ET = (22, 0)            # 7 PM Pacific; after it the 6 AM run does the work
log = logging.getLogger("eod")


def trading_date(now: datetime | None = None) -> str:
    """The session date in New York — not UTC, which rolls over at 4-5 PM Pacific."""
    now = now or datetime.now(timezone.utc)
    return now.astimezone(ET).date().isoformat()


def _last_session(store) -> str:
    """The last date with real breadth — not the newest date, which can be a holiday
    on which the vendor sent a few stray prints."""
    return sessions.last_session(store._read_table("bars")[["ticker", "date"]]) or ""


def expected_tickers(store) -> set[str]:
    """Tickers with a bar on the last stored session: the names today should cover."""
    bars = store._read_table("bars")[["ticker", "date"]]
    return set(bars.loc[bars["date"] == _last_session(store), "ticker"])


def in_window(now: datetime) -> bool:
    """Between the close and the deadline, New York time. A launch outside it (the Mac
    woke after the deadline, or a run before the close) would wait on the wrong day."""
    t = now.astimezone(ET)
    return (t.hour, t.minute) >= CLOSE_ET and (t.hour, t.minute) <= DEADLINE_ET


def readiness(bulk: pd.DataFrame, day: str, expected: set[str],
              benchmark: str = "SPY") -> dict:
    today = bulk[bulk["date"].astype(str) == day] if not bulk.empty else bulk
    have = set(today["ticker"]) if not today.empty else set()
    coverage = len(have & expected) / len(expected) if expected else 0.0
    has_bench = benchmark in have
    return {"rows": int(len(today)), "coverage": round(coverage, 4), "benchmark": has_bench,
            "ready": bool(has_bench and coverage >= READY_COVERAGE)}


def _log_check(data_dir: str, entry: dict) -> None:
    with open(os.path.join(data_dir, "eod_arrival.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")


def wait(data_dir: str, adapter, day: str, interval: float = POLL_SECONDS,
         deadline: datetime | None = None, now=None, sleep=time.sleep, store=None) -> bool:
    """Poll until `day`'s bars are complete (True) or `deadline` passes (False)."""
    store = store or BarStore(data_dir)
    if _last_session(store) >= day:
        log.info("%s is already stored", day)
        return True
    now = now or (lambda: datetime.now(ET))
    if deadline is None:
        d = datetime.fromisoformat(day)
        deadline = datetime(d.year, d.month, d.day, *DEADLINE_ET, tzinfo=ET)
    expected = expected_tickers(store)
    while now() <= deadline:
        try:
            bulk = adapter.fetch_eod_bulk(day)
            state = readiness(bulk, day, expected)
        except Exception as e:                       # noqa: BLE001 — retry next interval
            state = {"rows": 0, "coverage": 0.0, "benchmark": False, "ready": False,
                     "error": str(e)[:200]}
        _log_check(data_dir, {"day": day, "checked_at": now().isoformat(timespec="seconds"),
                              **state})
        log.info("%s: %s", day, state)
        if state["ready"]:
            return True
        sleep(interval)
    log.warning("%s not complete by %s — the 6 AM run will pick it up", day,
                deadline.isoformat(timespec="minutes"))
    return False


def mark_done(data_dir: str, store=None) -> str:
    store = store or BarStore(data_dir)
    session = _last_session(store)
    path = os.path.join(data_dir, "eod_status.json")
    with open(path + ".tmp", "w") as f:
        json.dump({"session": session,
                   "completed_at": datetime.now(ET).isoformat(timespec="seconds")}, f)
    os.replace(path + ".tmp", path)
    return session


def done(data_dir: str, store=None) -> bool:
    path = os.path.join(data_dir, "eod_status.json")
    if not os.path.exists(path):
        return False
    with open(path) as f:
        status = json.load(f)
    store = store or BarStore(data_dir)
    return status.get("session") == _last_session(store)


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "wait":
        token = os.environ.get("EODHD_API_TOKEN", "")
        if not token:
            log.error("EODHD_API_TOKEN not set")
            return 2
        if not in_window(datetime.now(ET)):
            log.info("outside %02d:%02d-%02d:%02d ET — nothing to wait for", *CLOSE_ET, *DEADLINE_ET)
            return 3
        day = trading_date()
        if datetime.fromisoformat(day).weekday() >= 5:
            log.info("%s is a weekend", day)
            return 3
        return 0 if wait(data_dir, EODHDAdapter(api_token=token), day) else 3
    if cmd == "day":
        print(trading_date())
        return 0
    if cmd == "mark":
        # only when the evening update really stored DAY; otherwise the 6 AM run must
        # not skip anything
        store = BarStore(data_dir)
        if len(sys.argv) > 2 and _last_session(store) != sys.argv[2]:
            log.warning("latest stored session is %s, not %s — not marking done",
                        _last_session(store), sys.argv[2])
            return 1
        log.info("evening run complete for %s", mark_done(data_dir, store))
        return 0
    if cmd == "done":
        return 0 if done(data_dir) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
