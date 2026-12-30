"""Precompute the /market page tables: ETF returns and SPY attribution.

Runs nightly after the bar update. Free — no API calls (stored bars + the
holdings snapshots written by refresh_spy_holdings.py).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_market_map.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from market_service import MarketService    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    t0 = time.time()
    out = MarketService(data_dir).precompute()
    print(f"market map through {out['as_of']}: {out['days']} days, {out['etfs']} ETFs, "
          f"{out['holdings']} SPY holdings (coverage {out.get('coverage', 0):.1%}) "
          f"in {time.time() - t0:.0f}s; " + ", ".join(f"{f} {x['holdings']} ({x['coverage']:.1%})" for f, x in out["funds"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
