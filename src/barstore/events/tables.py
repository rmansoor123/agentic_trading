"""Point-in-time event tables: earnings, insider filings, news sentiment (signal-lab
spec section 1).

Each row carries the moment it became public — earnings report_date + timing, insider
filing_date, sentiment date — so the lab can read only what was known on a date. Tables
are Parquet files in the data dir, upserted on a natural key: re-fetching a window
(late filings, revised estimates) replaces rows instead of duplicating them.

Coverage records which tickers a table holds complete history for. A ticker that was
never fetched must read as unknown (NaN), not as "no insider buying" (0).
"""
from __future__ import annotations

import json
import os

import pandas as pd

from barstore.adapters.eodhd import EARNINGS_COLUMNS, INSIDER_COLUMNS, SENTIMENT_COLUMNS

TABLES: dict[str, tuple[list[str], list[str]]] = {
    "earnings": (EARNINGS_COLUMNS, ["ticker", "report_date", "period_end"]),
    "insider": (INSIDER_COLUMNS, ["ticker", "owner_cik", "txn_date", "filing_date", "code",
                                  "shares", "price"]),
    "sentiment": (SENTIMENT_COLUMNS, ["ticker", "date"]),
}
COVERAGE_FILE = "events_coverage.json"


class EventStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    def path(self, name: str) -> str:
        return os.path.join(self.data_dir, f"{name}.parquet")

    def exists(self, name: str) -> bool:
        return os.path.exists(self.path(name))

    def read(self, name: str) -> pd.DataFrame:
        cols, _ = TABLES[name]
        if not self.exists(name):
            return pd.DataFrame(columns=cols)
        return pd.read_parquet(self.path(name))

    def upsert(self, name: str, df: pd.DataFrame) -> int:
        """Store `df`, replacing rows with the same key; returns rows not stored before."""
        cols, key = TABLES[name]
        new = df[cols].drop_duplicates(key, keep="last")
        if new.empty:
            return 0
        old = self.read(name)
        seen = new.merge(old[key].drop_duplicates(), on=key, how="inner")
        added = len(new) - len(seen)
        merged = new if old.empty else pd.concat([old, new], ignore_index=True)
        merged = merged.drop_duplicates(key, keep="last").reset_index(drop=True)
        tmp = self.path(name) + ".tmp"
        merged.to_parquet(tmp, index=False)
        os.replace(tmp, self.path(name))
        return added

    def _coverage(self) -> dict[str, list[str]]:
        p = os.path.join(self.data_dir, COVERAGE_FILE)
        if not os.path.exists(p):
            return {}
        with open(p) as f:
            return json.load(f)

    def covered(self, name: str) -> set[str]:
        return set(self._coverage().get(name, []))

    def mark_covered(self, name: str, tickers) -> None:
        cov = self._coverage()
        cov[name] = sorted(set(cov.get(name, [])) | set(tickers))
        p = os.path.join(self.data_dir, COVERAGE_FILE)
        with open(p + ".tmp", "w") as f:
            json.dump(cov, f)
        os.replace(p + ".tmp", p)
