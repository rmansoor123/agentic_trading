"""Research store of 1-minute bars for the live watchlist (data/intraday_hist/).

Kept permanently — this is what intraday strategies are tested on. Separate from
data/intraday_1m (the earlier 90-day liquidity-universe ingest) and from the live
feed, which is temporary.

EODHD's intraday endpoint returns at most 120 days of 1-minute bars per request, at 5
API calls a request, including pre- and post-market. A backfill is a fixed list of
windows per ticker, anchored at the first run, with each finished window recorded in a
checkpoint so an interrupted or budget-stopped run resumes where it stopped. A window
that comes back empty (before a listing date) is finished; a failed request is not.
"""
from __future__ import annotations

import json
import os
import tempfile

import pandas as pd

WINDOW_DAYS = 118                 # under the vendor's 120-day cap, with margin
CALLS_PER_REQUEST = 5
COLUMNS = ["timestamp", "datetime", "open", "high", "low", "close", "volume"]


def windows(start: int, end: int, days: int = WINDOW_DAYS) -> list[tuple[int, int]]:
    """Consecutive [from, to] epoch-second windows covering start..end."""
    step = days * 86400
    out, a = [], int(start)
    while a < end:
        b = min(a + step, int(end))
        out.append((a, b))
        a = b + 1
    return out


def normalize(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows or [])
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    if "timestamp" not in df and "datetime" in df:
        df["timestamp"] = pd.to_datetime(df["datetime"], utc=True).astype("int64") // 10**9
    for c in COLUMNS:
        if c not in df:
            df[c] = pd.NA
    df = df[COLUMNS].copy()
    df["timestamp"] = pd.to_numeric(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    df["timestamp"] = df["timestamp"].astype("int64")
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    return df


class HistoryStore:
    def __init__(self, directory: str):
        self.dir = directory
        self.ckpt_path = os.path.join(directory, "_checkpoint.json")

    def path(self, ticker: str) -> str:
        return os.path.join(self.dir, f"{ticker}.parquet")

    def load(self, ticker: str) -> pd.DataFrame:
        p = self.path(ticker)
        return pd.read_parquet(p) if os.path.exists(p) else pd.DataFrame(columns=COLUMNS)

    def merge_save(self, ticker: str, new: pd.DataFrame) -> int:
        """Union with what is stored (keyed on timestamp, newest wins); returns new rows."""
        if new is None or new.empty:
            return 0
        old = self.load(ticker)
        both = pd.concat([old, new], ignore_index=True) if len(old) else new
        both = both.drop_duplicates("timestamp", keep="last").sort_values("timestamp")
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path(ticker) + ".tmp"
        both.to_parquet(tmp, index=False)
        os.replace(tmp, self.path(ticker))
        return int(len(both) - len(old))

    def last_ts(self, ticker: str) -> int | None:
        df = self.load(ticker)
        return int(df["timestamp"].max()) if len(df) else None

    # ---- checkpoint -------------------------------------------------------------
    def checkpoint(self) -> dict:
        try:
            return json.load(open(self.ckpt_path))
        except (OSError, ValueError):
            return {}

    def save_checkpoint(self, ck: dict) -> None:
        os.makedirs(self.dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.dir, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(ck, f, indent=1)
        os.chmod(tmp, 0o644)
        os.replace(tmp, self.ckpt_path)


def pending(ck: dict, ticker: str, anchor_from: int, anchor_to: int) -> list[tuple[int, int]]:
    done = set(ck.get("tickers", {}).get(ticker, {}).get("done", []))
    return [w for w in windows(anchor_from, anchor_to) if w[0] not in done]


def mark_done(ck: dict, ticker: str, window_from: int) -> None:
    t = ck.setdefault("tickers", {}).setdefault(ticker, {"done": []})
    if window_from not in t["done"]:
        t["done"].append(window_from)
