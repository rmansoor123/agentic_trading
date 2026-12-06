"""Point-in-time event tables: earnings, insider filings, news sentiment (signal-lab
spec section 1).

Each row carries the moment it became public — earnings report_date + timing, insider
filing_date, sentiment date — so the lab can read only what was known on a date. Tables
are Parquet files in the data dir, upserted on a natural key: re-fetching a window
(late filings, revised estimates) replaces rows instead of duplicating them.

Coverage records which tickers a table holds complete history for. A ticker that was
never fetched must read as unknown (NaN), not as "no insider buying" (0). The coverage
file also records which tables finished their backfill ("_complete") and how far the
nightly refresh has read each table ("_fetched_through"); per-ticker sentiment fetch
dates live in sentiment_fetched.parquet.

The backfill and the nightly refresh may run at the same time, so every
read-modify-write of a table or of the coverage file holds an exclusive lock on
<data_dir>/events.lock.
"""
from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager

import pandas as pd

from barstore.adapters.eodhd import EARNINGS_COLUMNS, INSIDER_COLUMNS, SENTIMENT_COLUMNS

TABLES: dict[str, tuple[list[str], list[str]]] = {
    "earnings": (EARNINGS_COLUMNS, ["ticker", "report_date", "period_end"]),
    "insider": (INSIDER_COLUMNS, ["ticker", "owner_cik", "txn_date", "filing_date", "code",
                                  "shares", "price"]),
    "sentiment": (SENTIMENT_COLUMNS, ["ticker", "date"]),
}
COVERAGE_FILE = "events_coverage.json"
LOCK_FILE = "events.lock"
SENTIMENT_FETCHED_FILE = "sentiment_fetched.parquet"


class EventStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    @contextmanager
    def _locked(self):
        """Exclusive lock across processes (and across EventStore instances)."""
        with open(os.path.join(self.data_dir, LOCK_FILE), "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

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
        with self._locked():
            old = self.read(name)
            seen = new.merge(old[key].drop_duplicates(), on=key, how="inner")
            added = len(new) - len(seen)
            merged = new if old.empty else pd.concat([old, new], ignore_index=True)
            merged = merged.drop_duplicates(key, keep="last").reset_index(drop=True)
            tmp = self.path(name) + ".tmp"
            merged.to_parquet(tmp, index=False)
            os.replace(tmp, self.path(name))
        return added

    def _coverage(self) -> dict:
        p = os.path.join(self.data_dir, COVERAGE_FILE)
        if not os.path.exists(p):
            return {}
        with open(p) as f:
            return json.load(f)

    def _write_coverage(self, cov: dict) -> None:
        p = os.path.join(self.data_dir, COVERAGE_FILE)
        with open(p + ".tmp", "w") as f:
            json.dump(cov, f)
        os.replace(p + ".tmp", p)

    def covered(self, name: str) -> set[str]:
        return set(self._coverage().get(name, []))

    def mark_covered(self, name: str, tickers) -> None:
        with self._locked():
            cov = self._coverage()
            cov[name] = sorted(set(cov.get(name, [])) | set(tickers))
            self._write_coverage(cov)

    def complete(self) -> set[str]:
        """Tables whose backfill finished (every target ticker covered)."""
        return set(self._coverage().get("_complete", []))

    def mark_complete(self, name: str) -> None:
        with self._locked():
            cov = self._coverage()
            cov["_complete"] = sorted(set(cov.get("_complete", [])) | {name})
            self._write_coverage(cov)

    def fetched_through(self, name: str) -> str | None:
        """Last end date of a nightly refresh of `name` with no failed request."""
        return self._coverage().get("_fetched_through", {}).get(name)

    def set_fetched_through(self, name: str, date: str) -> None:
        with self._locked():
            cov = self._coverage()
            cov.setdefault("_fetched_through", {})[name] = date
            self._write_coverage(cov)

    def _sentiment_fetched_path(self) -> str:
        return os.path.join(self.data_dir, SENTIMENT_FETCHED_FILE)

    def sentiment_fetched(self) -> dict[str, str]:
        """ticker -> end date of its last successful nightly sentiment fetch."""
        p = self._sentiment_fetched_path()
        if not os.path.exists(p):
            return {}
        df = pd.read_parquet(p)
        return dict(zip(df["ticker"].astype(str), df["fetched_through"].astype(str)))

    def set_sentiment_fetched(self, tickers, date: str) -> None:
        with self._locked():
            cur = self.sentiment_fetched()
            cur.update({t: date for t in tickers})
            df = pd.DataFrame(sorted(cur.items()), columns=["ticker", "fetched_through"])
            p = self._sentiment_fetched_path()
            df.to_parquet(p + ".tmp", index=False)
            os.replace(p + ".tmp", p)
