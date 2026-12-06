"""Snapshot SPY's holdings (ticker, sector, index weight) for the /market page.

Weekly. Each run appends a dated snapshot to data/market_map/spy_holdings.parquet;
the attribution anchors every date to the nearest earlier snapshot, so the history
gets more accurate the longer this runs. One API call.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/refresh_spy_holdings.py
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from barstore.adapters.eodhd import EODHDAdapter   # noqa: E402
from market_service import MarketService            # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        print("EODHD_API_TOKEN not set")
        return 2
    svc = MarketService(data_dir)
    symbol = svc.cfg.get("benchmark", "SPY")
    holdings = EODHDAdapter(api_token=token).fetch_etf_holdings(symbol)
    if len(holdings) < 400:          # SPY holds ~503; a short list is a vendor fault
        print(f"refusing {symbol} snapshot: only {len(holdings)} holdings returned")
        return 1
    today = dt.date.today().isoformat()
    n = svc.save_holdings(holdings, today)
    print(f"saved {n} {symbol} holdings (weight sum {holdings['weight'].sum():.4f}) "
          f"snapshot {today}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
