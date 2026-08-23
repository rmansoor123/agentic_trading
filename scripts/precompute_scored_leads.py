"""Precompute + cache the composite scored-leads table (data/scored_leads.parquet).

Runs nightly after the report + indicators. Free — no API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/precompute_scored_leads.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from scoring_service import ScoringService  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    print(f"precomputing scored leads for {data_dir}...")
    n = ScoringService(data_dir).precompute()
    print(f"cached scored leads for {n} tickers -> {os.path.join(data_dir, 'scored_leads.parquet')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
