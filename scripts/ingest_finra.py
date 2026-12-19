"""FINRA short-selling data: daily short-sale volume and bi-monthly short interest.

    ingest_finra.py backfill    # every session since 2018-08-01 + every settlement date
                                # since 2017-12-29; resumable (a stored day is skipped)
    ingest_finra.py update      # nightly (6 AM run): new sessions, recent missing days
                                # retried, new/revised short-interest settlement dates

Free public data, no API key, no EODHD calls. Short volume lands in
data/flow/short_volume/<YYYY-MM-DD>.parquet, short interest in
data/flow/short_interest.parquet. See barstore.flow.finra for the point-in-time rules.
Research data: the 6 AM run treats a failure here as a warning, never a failed run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import duckdb                                                     # noqa: E402
import requests                                                  # noqa: E402

from barstore.flow import finra                                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("ingest_finra")
RETRY_SESSIONS = 5            # a missing day this recent is asked for again


def sessions(data_dir: str) -> list[str]:
    """Trading sessions = SPY's dates in the bar store (SPY prints every session and
    never on a closed day)."""
    path = os.path.join(data_dir, "bars.parquet")
    q = f"select distinct date from '{path}' where ticker = 'SPY' order by date"
    return [str(d) for d in duckdb.sql(q).df()["date"].tolist()]


def run(data_dir: str, mode: str) -> int:
    days = sessions(data_dir)
    if not days:
        log.error("no SPY sessions in %s", data_dir)
        return 1
    http = requests.Session()
    sv = finra.ShortVolumeStore(data_dir)
    retry_after = days[-RETRY_SESSIONS] if mode == "update" and len(days) >= RETRY_SESSIONS else None
    res = finra.backfill_short_volume(sv, http, days, retry_missing_after=retry_after,
                                      pause=0.2 if mode == "backfill" else 0.5, log=log.info)
    log.info("short volume: %s (stored days now %d, %s..%s)", res, len(sv.days()),
             (sv.days() or ["-"])[0], (sv.days() or ["-"])[-1])
    si = finra.update_short_interest(finra.ShortInterestStore(data_dir), http, days,
                                     dt.date.today(), log=log.info)
    log.info("short interest: %s", si)
    return 1 if res["failed"] else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["backfill", "update"])
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    return run(data_dir, a.mode)


if __name__ == "__main__":
    sys.exit(main())
