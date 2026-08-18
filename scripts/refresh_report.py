"""Precompute + cache the daily report (the batch step behind instant page loads).

Run after a data update; later this is called automatically by the daily updater.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/refresh_report.py [as_of]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from service import EngineService  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    as_of = sys.argv[1] if len(sys.argv) > 1 else None
    print(f"precomputing daily report for {data_dir} (as_of={as_of or 'latest'})...")
    result = EngineService(data_dir).precompute(as_of=as_of)
    print(f"cached: as_of={result['as_of']}  recs={result['recommendations']}  "
          f"computed_at={result['computed_at']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
