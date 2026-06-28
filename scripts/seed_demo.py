"""Seed the synthetic demo store into ./data so the web app has data to serve.

Usage:
    .venv/bin/python scripts/seed_demo.py [data_dir]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from demo_data import generate_demo_store, DEMO_TICKERS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data")
    store = generate_demo_store(data_dir)
    meta = store.store_meta()
    print(f"Seeded synthetic demo store -> {data_dir}")
    print(f"  tickers: {len(DEMO_TICKERS)} ({', '.join(DEMO_TICKERS)})")
    print(f"  history: {meta['history_range']}")
    print(f"  vendor:  {meta['vendor']}  validated: {meta['last_validated_at']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
