# scripts/snapshot_options.py
"""Nightly option-chain snapshot from Schwab (READ-ONLY market data) for the S&P 500 + the
live watchlist: every contract expiring within 60 days -> data/options/chains/<date>.parquet,
and the per-underlying summary (put/call volume, IV spread, skew) ->
data/options/summary.parquet. Schwab keeps no history, so this builds ours for the lab.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/snapshot_options.py [--limit N | --resummarize]

Starts 35 minutes before the close (12:25 PM ET on early-close days, never on holidays) and
retries whatever the network dropped until 8 PM ET. data/options/status.json says how it went.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import time

import pandas as pd
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore.schwab import client as S                           # noqa: E402
from barstore.market_calendar import ET                            # noqa: E402
from barstore.schwab.chains import (dividend_expected, flatten_chain, nearest_expiry,  # noqa: E402
                                     summarize)
from barstore.schwab.snapshots import read_status, snapshot_window, write_status  # noqa: E402
from live_poll import universe                                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAYS_AHEAD = 60
RETRY_SECONDS = 300
MAX_STREAK = 10          # failures in a row that mean the network is down
MIN_SHARE = 0.8          # of the universe, for the day to count as taken
INDEXES = {"SPX": "$SPX", "NDX": "$NDX", "RUT": "$RUT"}


def schwab_symbol(t: str) -> str:
    return INDEXES.get(t, t.replace("-", "/"))     # BRK-B -> BRK/B


def _read(path: str, **kw) -> pd.DataFrame:
    return pd.read_parquet(path, **kw) if os.path.exists(path) else pd.DataFrame()


def _write(df: pd.DataFrame, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_parquet(path + ".tmp", index=False)
    os.replace(path + ".tmp", path)


def short_rate(data_dir: str, day: str) -> float:
    """3-month Treasury yield known on `day`, as a fraction (NaN when not stored)."""
    s = _read(os.path.join(data_dir, "macro", "series.parquet"))
    if s.empty:
        return float("nan")
    s = s[(s["series"] == "UST3M") & (s["available"].astype(str) <= day)].sort_values("date")
    return float(s["value"].iloc[-1]) / 100 if len(s) else float("nan")


def summary_of(data_dir: str, contracts: pd.DataFrame, day: str, late: set[str]) -> pd.DataFrame:
    """The day's summary. After the close quotes go stale, so names fetched late keep their
    volumes but not the two price-based measures."""
    actions = _read(os.path.join(data_dir, "corporate_actions.parquet"),
                    columns=["ticker", "ex_date", "type"])
    due = dividend_expected(actions, day, nearest_expiry(contracts)) if not actions.empty else set()
    out = summarize(contracts, rate=short_rate(data_dir, day), no_spread=due | set(INDEXES))
    out["late"] = out["underlying"].isin(late)
    out.loc[out["late"], ["iv_spread", "skew"]] = float("nan")
    return out


def save(data_dir: str, contracts: pd.DataFrame, day: str, late: set[str]) -> None:
    _write(contracts, os.path.join(data_dir, "options", "chains", f"{day}.parquet"))
    spath = os.path.join(data_dir, "options", "summary.parquet")
    old, new = _read(spath), summary_of(data_dir, contracts, day, late)
    _write(pd.concat([old[old["date"] != day], new], ignore_index=True) if len(old) else new, spath)


def resummarize(data_dir: str, progress=print) -> None:
    """Rebuild summary.parquet from the stored chains."""
    folder = os.path.join(data_dir, "options", "chains")
    spath = os.path.join(data_dir, "options", "summary.parquet")
    old = _read(spath)
    late = old[old["late"].eq(True)] if "late" in old else pd.DataFrame(columns=["date", "underlying"])
    days = sorted(f[:10] for f in os.listdir(folder) if f.endswith(".parquet"))
    _write(pd.concat([summary_of(data_dir, _read(os.path.join(folder, f"{d}.parquet")), d,
                                 set(late.loc[late["date"] == d, "underlying"]))
                      for d in days], ignore_index=True), spath)
    progress(f"summary rebuilt for {len(days)} day(s)")


def worth_retrying(e: Exception) -> bool:
    """Network trouble or a server error — not a symbol Schwab does not know (HTTP 4xx)."""
    return isinstance(e, requests.RequestException) or "HTTP 5" in str(e) or "rate limited" in str(e)


def fetch_pass(md, tickers: list[str], frm: str, to: str, parts: dict,
               clock) -> tuple[list[str], list[str]]:
    """Try every ticker once, adding chains (stamped with the fetch time) to `parts`. Returns (retry later, rejected). A run
    of failures means the network is down: the rest are left for the next pass."""
    again, rejected, streak = [], [], 0
    for i, t in enumerate(tickers):
        try:
            resp = md.chain(schwab_symbol(t), frm, to)
        except S.SchwabAuthError:
            raise
        except Exception as e:                       # noqa: BLE001 — one symbol never stops the run
            if not worth_retrying(e):
                rejected.append(t)
                continue
            again.append(t)
            streak += 1
            if streak >= MAX_STREAK:
                return again + tickers[i + 1:], rejected
            continue
        streak = 0
        if resp.get("status") == "SUCCESS":
            c = flatten_chain(resp, frm)
            if not c.empty:
                parts[t] = c.assign(underlying=t, captured_at=clock().astimezone(ET).isoformat(timespec="seconds"))
    return again, rejected


def run(data_dir: str, md, tickers: list[str], clock=lambda: dt.datetime.now(ET),
        sleep=time.sleep, progress=print) -> dict:
    """Take today's snapshot, retrying what the network dropped until 8 PM ET."""
    now = clock()
    day = now.astimezone(ET).date().isoformat()
    state, close, deadline = snapshot_window(now)
    prior = read_status(data_dir)
    if state != "open" or (prior.get("date") == day and prior.get("status") == "ok"):
        progress(f"options {day}: nothing to do ({state if state != 'open' else 'already taken'})")
        return prior
    to = (dt.date.fromisoformat(day) + dt.timedelta(days=DAYS_AHEAD)).isoformat()
    path = os.path.join(data_dir, "options", "chains", f"{day}.parquet")
    stored = _read(path, columns=["underlying"])
    best = stored["underlying"].nunique() if len(stored) else 0
    parts, rejected, pending = {}, [], list(tickers)
    status = {"date": day, "status": "failed", "underlyings": best, "missing": len(tickers), "late": 0}
    while True:
        try:
            pending, bad = fetch_pass(md, pending, day, to, parts, clock)
            rejected += bad
            reason = "network" if pending else ""
        except S.SchwabAuthError as e:
            progress(f"options {day}: {e}")
            reason, pending = "login", pending or list(tickers)
        late = {t for t, c in parts.items() if dt.datetime.fromisoformat(c["captured_at"].iloc[0]) > close}
        if len(parts) > best:
            save(data_dir, pd.concat(parts.values(), ignore_index=True), day, late)
            best = len(parts)
            status["late"] = len(late)
        got = best >= MIN_SHARE * len(tickers)
        status.update(status="ok" if got else "partial" if best else "failed",
                      underlyings=best, missing=len(pending), rejected=len(rejected), reason=reason,
                      checked_at=clock().astimezone(ET).isoformat(timespec="minutes"))
        again = bool(pending) and reason != "login" and clock() + dt.timedelta(seconds=RETRY_SECONDS) < deadline
        status["retrying"] = again
        write_status(data_dir, status)
        progress(f"options {day}: {status['status']}, {best} underlyings, {len(pending)} to retry, "
                 f"{len(rejected)} rejected{f', {len(late)} after the close' if late else ''}{f' ({reason})' if reason else ''}"
                 + (f"; waiting on {', '.join(pending[:5])}" if pending else ""))
        if not again:
            return status
        sleep(RETRY_SECONDS)


def main() -> int:
    args = sys.argv[1:]
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    if "--resummarize" in args:
        resummarize(data_dir)
        return 0
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    md = S.MarketData(S.Credentials.from_env(), S.TokenStore(data_dir))
    days = md.refresh_days_left()
    if days is not None and days < 1:
        print(f"WARNING: Schwab login expires in {days * 24:.0f} h — run scripts/schwab_auth.py login")
    status = run(data_dir, md, (universe(data_dir) + list(INDEXES))[:limit])
    return 1 if status.get("status") == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
