"""Temporary same-day live data: tick spill and delayed-quote polls, purged nightly.

The user wants intraday data kept only for the session it belongs to. Everything here
lives under `<data>/live_tmp/<YYYY-MM-DD>/` (the ET trading date) and is deleted after
the post-market close (20:00 ET): earlier days always, today's once it is past 20:00.
The only reason anything touches disk at all is restart recovery — a backend restart
mid-session would otherwise rebuild the opening range, VWAP and day volume from
whenever it reconnected.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import time
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")
PURGE_AFTER = dt.time(20, 0)                  # post-market close
_DATE_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TICK_COLUMNS = ["ticker", "ts", "price", "volume", "market_state"]


def root(data_dir: str) -> str:
    return os.path.join(data_dir, "live_tmp")


def et_date(now: dt.datetime) -> str:
    return now.astimezone(ET).date().isoformat()


def day_dir(data_dir: str, day: str) -> str:
    return os.path.join(root(data_dir), day)


def dirs_to_purge(names: list[str], now: dt.datetime,
                  purge_after: dt.time = PURGE_AFTER) -> list[str]:
    """Date directories that must go: every earlier ET date, and today once the
    post-market session has closed. Non-date names are left alone."""
    local = now.astimezone(ET)
    today = local.date().isoformat()
    out = []
    for n in names:
        if not _DATE_DIR.match(n):
            continue
        if n < today or (n == today and local.time() >= purge_after):
            out.append(n)
    return sorted(out)


def purge(data_dir: str, now: dt.datetime | None = None,
          purge_after: dt.time = PURGE_AFTER) -> list[str]:
    now = now or dt.datetime.now(dt.timezone.utc)
    r = root(data_dir)
    if not os.path.isdir(r):
        return []
    gone = dirs_to_purge(os.listdir(r), now, purge_after)
    for n in gone:
        shutil.rmtree(os.path.join(r, n), ignore_errors=True)
    return gone


def purge_day(data_dir: str, day: str) -> bool:
    p = day_dir(data_dir, day)
    if os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)
        return True
    return False


def write_part(dir_path: str, df: pd.DataFrame, prefix: str = "part") -> str:
    """One parquet part per flush (parquet has no append); readers glob the dir."""
    os.makedirs(dir_path, exist_ok=True)
    name = f"{prefix}-{time.time_ns()}.parquet"
    tmp = os.path.join(dir_path, f".{name}.tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, os.path.join(dir_path, name))
    return os.path.join(dir_path, name)


def read_parts(dir_path: str) -> pd.DataFrame:
    if not os.path.isdir(dir_path):
        return pd.DataFrame()
    files = sorted(f for f in os.listdir(dir_path) if f.endswith(".parquet") and not f.startswith("."))
    frames = []
    for f in files:
        try:
            frames.append(pd.read_parquet(os.path.join(dir_path, f)))
        except Exception:                    # noqa: BLE001 — a torn part is skipped, not fatal
            continue
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


class TickSpill:
    """Buffers live ticks and flushes them to today's spill dir every few seconds."""

    def __init__(self, data_dir: str, flush_seconds: float = 5.0, max_buffer: int = 5000,
                 clock=time.monotonic):
        self.data_dir = data_dir
        self.flush_seconds = flush_seconds
        self.max_buffer = max_buffer
        self.clock = clock
        self._buf: list[tuple] = []
        self._last = clock()

    def ticks_dir(self, day: str) -> str:
        return os.path.join(day_dir(self.data_dir, day), "ticks")

    def add(self, tick) -> None:
        self._buf.append((tick.ticker, float(tick.ts), float(tick.price),
                          float(tick.volume), str(tick.market_state)))
        if len(self._buf) >= self.max_buffer or self.clock() - self._last >= self.flush_seconds:
            self.flush()

    def flush(self) -> int:
        self._last = self.clock()
        if not self._buf:
            return 0
        df = pd.DataFrame(self._buf, columns=TICK_COLUMNS)
        self._buf = []
        # partition by the ticks' own ET date, so a flush straddling midnight splits cleanly
        days = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert(ET).dt.date.astype(str)
        for day, part in df.groupby(days):
            write_part(self.ticks_dir(day), part)
        return len(df)

    def load(self, day: str) -> pd.DataFrame:
        df = read_parts(self.ticks_dir(day))
        return df.sort_values("ts", kind="stable").reset_index(drop=True) if not df.empty else df


def polls_dir(data_dir: str, day: str) -> str:
    """Delayed-quote polls of the S&P 500 + watchlist, one part per round."""
    return os.path.join(day_dir(data_dir, day), "sp500_polls")


def poll_status_path(data_dir: str, day: str) -> str:
    return os.path.join(day_dir(data_dir, day), "poll_status.json")
