"""Snapshot the index funds' holdings (SPY, QQQ, IWM ...: ticker, sector, weight) for the "What moved the indexes" page.

Weekly. Each run appends a dated snapshot to data/market_map/<fund>_holdings.parquet;
the attribution anchors every date to the nearest earlier snapshot, so the history
gets more accurate the longer this runs. One download a fund.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/refresh_spy_holdings.py [FUND ...]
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
    svc, adapter = MarketService(data_dir), EODHDAdapter(api_token=token)
    today, failed = dt.date.today().isoformat(), 0
    funds = sys.argv[1:] or list(svc.funds())
    for fund in funds:
        least = int((svc.cfg.get("min_holdings") or {}).get(fund, 25))
        try:
            holdings = adapter.fetch_etf_holdings(fund)
        except Exception as e:                       # noqa: BLE001 — one fund failing must not stop the others
            print(f"{fund}: download failed ({type(e).__name__}); the last snapshot stays")
            failed += 1
            continue
        total = float(holdings["weight"].sum())
        if len(holdings) < least or not 0.9 <= total <= 1.1:        # a short or odd list is a vendor fault
            print(f"refusing {fund} snapshot: {len(holdings)} holdings, weight sum {total:.4f}")
            failed += 1
            continue
        n = svc.save_holdings(holdings, today, fund)
        print(f"saved {n} {fund} holdings (weight sum {total:.4f}) snapshot {today}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
