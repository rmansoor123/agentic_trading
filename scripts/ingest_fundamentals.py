"""Populate fundamentals (sector / industry / market_cap / shares_outstanding) on the
securities table in place. Needs the EODHD All-In-One entitlement (fundamentals).

Idempotent: only overwrites a field when the adapter returns a non-empty/non-zero
value, and never re-validates (leaves the store usable).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/ingest_fundamentals.py
"""
from __future__ import annotations

import logging
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter
from barstore.store.barstore import BarStore

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("ingest_fundamentals")


def update_fundamentals(store, adapter, tickers, *, sleep_s: float = 0.0,
                        on_progress=None, only_missing: bool = False,
                        only_missing_valuation: bool = False) -> int:
    """Fetch fundamentals for each ticker and write them onto the securities table.
    Returns the number of tickers updated. Does not call set_meta (validation intact).

    only_missing=True skips tickers that already have a market_cap — critical for the
    EODHD budget, since the Fundamentals endpoint costs 10 API calls each and stored
    values never need re-fetching.

    only_missing_valuation=True skips tickers that already have a positive P/E — used
    by the weekly job to backfill the newer valuation fields (pe, peg, roe, ...) onto
    stores that predate them without re-fetching everything. Self-healing: once a
    ticker's valuation is populated it is skipped on later runs."""
    secs = store._read_table("securities").copy().set_index("ticker", drop=False)
    # ensure the newer valuation columns exist (0.0 default) so rows we don't
    # touch this pass persist as 0.0 rather than NaN.
    for k in ("pe", "peg", "pb", "ps", "ev_ebitda", "profit_margin", "roe",
              "dividend_yield", "eps", "eps_est_next_year", "analyst_target"):
        if k not in secs.columns:
            secs[k] = 0.0
    if only_missing and "market_cap" in secs.columns:
        have = set(secs[secs["market_cap"].fillna(0) > 0]["ticker"])
        tickers = [t for t in tickers if t not in have]
    if only_missing_valuation and "pe" in secs.columns:
        have = set(secs[secs["pe"].fillna(0) > 0]["ticker"])
        tickers = [t for t in tickers if t not in have]
    updated = 0
    n = len(tickers)
    for i, t in enumerate(tickers, start=1):
        if t not in secs.index:
            continue
        try:
            m = adapter.fetch_metadata(t) or {}
        except Exception as e:                       # noqa: BLE001 — isolate one bad ticker
            log.warning("fundamentals fetch for %s failed: %s", t, e)
            continue
        if m.get("sector"):
            secs.loc[t, "sector"] = m["sector"]
        if m.get("industry"):
            secs.loc[t, "industry"] = m["industry"]
        if m.get("market_cap"):
            secs.loc[t, "market_cap"] = float(m["market_cap"])
        if m.get("shares_outstanding"):
            secs.loc[t, "shares_outstanding"] = float(m["shares_outstanding"])
        # valuation / quality fields for the indicator layer (0.0 when absent)
        for k in ("pe", "peg", "pb", "ps", "ev_ebitda", "profit_margin", "roe",
                  "dividend_yield", "eps", "eps_est_next_year", "analyst_target"):
            if k in m:
                secs.loc[t, k] = float(m[k] or 0.0)
        updated += 1
        if sleep_s:
            time.sleep(sleep_s)
        if on_progress and (i % 100 == 0 or i == n):
            on_progress(i, n, updated)
    store.write_securities(secs.reset_index(drop=True))
    return updated


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    store = BarStore(data_dir)
    tickers = store._read_table("securities")["ticker"].tolist()
    only_missing = os.environ.get("INGEST_ONLY_MISSING", "").lower() in ("1", "true", "yes")
    log.info("updating fundamentals for %d tickers in %s (only_missing=%s)",
             len(tickers), data_dir, only_missing)

    def prog(i, n, u):
        log.info("fundamentals %d/%d (updated %d)", i, n, u)

    n = update_fundamentals(store, EODHDAdapter(api_token=token), tickers,
                            sleep_s=0.02, on_progress=prog, only_missing=only_missing)
    log.info("DONE. updated %d securities", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
