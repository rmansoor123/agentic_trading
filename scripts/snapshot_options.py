# scripts/snapshot_options.py
"""Nightly option-chain snapshot from Schwab (READ-ONLY market data) for the S&P 500 + the
live watchlist: every contract expiring within 60 days -> data/options/chains/<date>.parquet,
and the per-underlying summary (put/call volume, IV spread, skew) ->
data/options/summary.parquet. Schwab keeps no history, so this builds ours for the lab.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/snapshot_options.py [--limit N]
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from barstore.schwab import client as S                           # noqa: E402
from barstore.schwab.chains import flatten_chain, summarize        # noqa: E402
from live_poll import universe                                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAYS_AHEAD = 60
INDEXES = {"SPX": "$SPX", "NDX": "$NDX", "RUT": "$RUT"}


def schwab_symbol(t: str) -> str:
    return INDEXES.get(t, t.replace("-", "/"))     # BRK-B -> BRK/B


def run(data_dir: str, limit: int | None = None, progress=print) -> pd.DataFrame:
    md = S.MarketData(S.Credentials.from_env(), S.TokenStore(data_dir))
    days = md.refresh_days_left()
    if days is not None and days < 1:
        progress(f"WARNING: Schwab login expires in {days * 24:.0f} h — run scripts/schwab_auth.py login")
    tickers = universe(data_dir) + list(INDEXES)
    if limit:
        tickers = tickers[:limit]
    today = dt.date.today()
    frm, to = today.isoformat(), (today + dt.timedelta(days=DAYS_AHEAD)).isoformat()
    parts, failed, t0 = [], [], time.time()
    for t in tickers:
        try:
            resp = md.chain(schwab_symbol(t), frm, to)
        except S.SchwabAuthError:
            raise
        except Exception as e:                       # one bad symbol never stops the run
            failed.append(f"{t}: {e}"[:120])
            continue
        if resp.get("status") != "SUCCESS":
            continue
        c = flatten_chain(resp, frm)
        if not c.empty:
            parts.append(c.assign(underlying=t))
    if not parts:
        progress("no option chains returned")
        return pd.DataFrame()
    contracts = pd.concat(parts, ignore_index=True)
    out = os.path.join(data_dir, "options", "chains")
    os.makedirs(out, exist_ok=True)
    contracts.to_parquet(os.path.join(out, f"{frm}.parquet"), index=False)
    summ = summarize(contracts)
    spath = os.path.join(data_dir, "options", "summary.parquet")
    if os.path.exists(spath):
        old = pd.read_parquet(spath)
        summ = pd.concat([old[old["date"] != frm], summ], ignore_index=True)
    summ.to_parquet(spath + ".tmp", index=False)
    os.replace(spath + ".tmp", spath)
    progress(f"options {frm}: {contracts.underlying.nunique()} underlyings, {len(contracts):,} contracts, "
             f"{len(failed)} failed, {time.time() - t0:.0f}s" + (f"; e.g. {failed[0]}" if failed else ""))
    return contracts


def main() -> int:
    args = sys.argv[1:]
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    run(os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data")), limit=limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
