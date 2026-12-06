"""Re-stamp checkpoint outcomes for every idea in the idea book (data/ideas.duckdb).

Nightly, after the bar update. Recomputes all ideas from adjusted bars, so newly
reached checkpoints fill in and a split recorded later corrects older ideas. Free —
no API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_ideas.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from ideas_service import IdeasService    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    t0 = time.time()
    n = IdeasService(data_dir).stamp_outcomes()
    print(f"idea book: stamped outcomes for {n} idea(s) in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
