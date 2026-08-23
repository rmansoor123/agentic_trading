"""Precompute + cache the per-stock indicator table (data/indicators.parquet).

Runs after the nightly bar update so the Analyze page and flag-screening serve
instantly. Free — no API calls (uses stored bars + fundamentals).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_indicators.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from indicators_service import IndicatorsService  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    print(f"precomputing indicator table for {data_dir}...")
    n = IndicatorsService(data_dir).precompute()
    print(f"cached indicators for {n} tickers -> {os.path.join(data_dir, 'indicators.parquet')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
