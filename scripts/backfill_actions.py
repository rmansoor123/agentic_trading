"""Backfill splits and dividends from the bulk corporate-actions endpoint.

The daily bulk updater did not record corporate actions until 2026-12-05, so every
split and dividend after the initial ingest was missing. This fills a date range
(2 API calls per weekday) and is safe to re-run.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/backfill_actions.py 2026-08-01 [end]
"""
import logging
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter    # noqa: E402
from barstore.store.barstore import BarStore         # noqa: E402
from update_daily import refresh_actions_bulk        # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("backfill_actions")


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    start = sys.argv[1]
    end = sys.argv[2] if len(sys.argv) > 2 else date.today().isoformat()
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    store = BarStore(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")))
    added = refresh_actions_bulk(store, EODHDAdapter(api_token=token), start, end)
    log.info("recorded %d new corporate actions with ex-date %s..%s", added, start, end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
