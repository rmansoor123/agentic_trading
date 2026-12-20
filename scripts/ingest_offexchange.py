# scripts/ingest_offexchange.py
"""FINRA weekly off-exchange volume (dark pools and wholesalers) per stock — public, no key.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/ingest_offexchange.py

First run backfills from late 2021 (all the API keeps) (resumable); later runs fetch new weeks and refetch the last
six (late Tier 2 publication, revisions). No EODHD calls.
"""
from __future__ import annotations

import datetime as dt
import os
import sys

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.flow import offexchange as OX                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    store = OX.OffExchangeStore(data_dir)
    n = OX.update(store, requests.Session(), dt.date.today(), log=lambda m: print(m, flush=True))
    df = store.load()
    print(f"off-exchange: {n} weeks fetched; stored {len(df):,} rows, "
          f"{df['week_start'].min() if len(df) else '-'}..{df['week_start'].max() if len(df) else '-'}",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
