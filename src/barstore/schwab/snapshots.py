"""When to take the daily option-chain snapshot, and whether days are missing. Schwab keeps
no history, so a missed day is gone for good."""
from __future__ import annotations

import datetime as dt
import json
import os

from barstore.market_calendar import ET, is_trading_day, session_close

LEAD = dt.timedelta(minutes=35)        # start this long before the close (a run takes ~11 min)
GIVE_UP = dt.time(20, 0)               # ET; the day's volume is still served in the evening
LOOKBACK = 5                           # sessions the app checks for gaps


def snapshot_window(now: dt.datetime) -> tuple[str, dt.datetime | None, dt.datetime | None]:
    """(state, close, deadline); state is 'closed' (no session), 'early', 'open' or 'over'."""
    now = now.astimezone(ET)
    close = session_close(now.date())
    if close is None:
        return "closed", None, None
    deadline = dt.datetime.combine(now.date(), GIVE_UP, tzinfo=ET)
    state = "early" if now < close - LEAD else "open" if now < deadline else "over"
    return state, close, deadline


def read_status(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, "options", "status.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_status(data_dir: str, status: dict) -> None:
    path = os.path.join(data_dir, "options", "status.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(status, f, indent=1)
    os.replace(path + ".tmp", path)


def report(data_dir: str, now: dt.datetime | None = None) -> dict:
    """The last run's status plus `missed`: recent sessions with no chain file, counted from
    the first snapshot. Today counts once its window is over."""
    now = (now or dt.datetime.now(ET)).astimezone(ET)
    folder = os.path.join(data_dir, "options", "chains")
    have = {f[:10] for f in os.listdir(folder) if f.endswith(".parquet")} \
        if os.path.isdir(folder) else set()
    missed: list[str] = []
    if have:
        d = now.date() if snapshot_window(now)[0] == "over" else now.date() - dt.timedelta(days=1)
        checked = 0
        while checked < LOOKBACK and d.isoformat() > min(have):
            if is_trading_day(d):
                checked += 1
                if d.isoformat() not in have:
                    missed.append(d.isoformat())
            d -= dt.timedelta(days=1)
    return {**read_status(data_dir), "last": max(have) if have else None, "missed": sorted(missed)}
