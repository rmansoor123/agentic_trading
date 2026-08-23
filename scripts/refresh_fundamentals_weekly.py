"""Weekly fundamentals refresh — backfill/refresh valuation fields, budget-bounded.

The EODHD Fundamentals endpoint costs 10 API calls per ticker, so a full-universe
refresh is expensive. This job refreshes only tickers whose valuation is still
missing (pe <= 0), capped at WEEKLY_FUNDAMENTALS_CAP tickers per run so it stays
well under the 100k/day quota. It is self-healing and rolling: each run populates
another slice; once a ticker's valuation is filled it is skipped thereafter.

    BARSTORE_DATA_DIR=./data WEEKLY_FUNDAMENTALS_CAP=3000 \
        .venv/bin/python scripts/refresh_fundamentals_weekly.py
"""
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter        # noqa: E402
from barstore.store.barstore import BarStore            # noqa: E402
from ingest_fundamentals import update_fundamentals     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("refresh_fundamentals_weekly")


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    cap = int(os.environ.get("WEEKLY_FUNDAMENTALS_CAP", "3000"))
    # liquid_only restricts the refresh to the tradeable universe the screener /
    # Analyze page actually surface (same $5 price / $1M dollar-volume floor as
    # IndicatorsService), so we don't spend fundamentals quota on illiquid names.
    liquid_only = os.environ.get("WEEKLY_FUNDAMENTALS_LIQUID_ONLY", "0").lower() \
        in ("1", "true", "yes")
    store = BarStore(data_dir)
    secs = store._read_table("securities")
    # target tickers that still lack valuation (pe <= 0)
    if "pe" in secs.columns:
        pending = secs[secs["pe"].fillna(0) <= 0]["ticker"].tolist()
    else:
        pending = secs["ticker"].tolist()
    if liquid_only:
        dates = sorted(store._read_table("bars")["date"].unique().tolist())
        as_of = dates[-1]
        liquid = set(store.universe(as_of, min_price=5.0, min_dollar_volume=1_000_000.0))
        before = len(pending)
        pending = [t for t in pending if t in liquid]
        log.info("liquid-only: %d pending narrowed to %d tradeable tickers",
                 before, len(pending))
    batch = pending[:cap]
    log.info("weekly fundamentals: %d pending, refreshing %d this run (~%d API calls)",
             len(pending), len(batch), len(batch) * 10)

    def prog(i, n, u):
        log.info("fundamentals %d/%d (updated %d)", i, n, u)

    n = update_fundamentals(store, EODHDAdapter(api_token=token), batch,
                            sleep_s=0.02, on_progress=prog, only_missing_valuation=True)
    log.info("DONE. updated %d securities (%d still pending)", n, max(0, len(pending) - n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
