"""Append missing major-exchange common stocks + ETFs to the store.

Audits our universe against EODHD's US symbol list, then ingests the clean,
pure-letter tickers we're missing on major exchanges (bars + corporate actions).
Name/exchange/type come from the symbol list (free); fundamentals are left to the
weekly job. ~3 API calls per ticker (EOD + dividends + splits).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/ingest_missing.py [--limit N] [--dry-run]
"""
import logging
import os
import sys

import pandas as pd
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter, _norm_type   # noqa: E402
from barstore.redact import hide_tokens                        # noqa: E402
from barstore.store.barstore import BarStore                    # noqa: E402
from ingest_full import run_ingest, persist_store               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("ingest_missing")

_MAJOR = {"NASDAQ", "NYSE", "NYSE ARCA", "NYSE MKT", "BATS", "AMEX"}


# derivatives / non-common instruments EODHD mistypes as "Common Stock"
SYMBOLS_URL = "https://eodhd.com/api/exchange-symbol-list/US"
_BAD_NAME = ("warrant", "right", " unit", "units", "notes", "preferred",
             "depositary", "debenture", " test ", "tick pilot")
# NASDAQ 5th-letter share-class suffixes we don't want (W=warrant, Q=bankruptcy,
# R=rights, U=unit, F=foreign, Y=ADR, Z=misc). Applied only to 5-letter symbols.
_BAD_SUFFIX = ("W", "Q", "R", "U", "F", "Y", "Z")


def find_missing(store: BarStore, token: str) -> pd.DataFrame:
    """Clean common stocks + ETFs on major exchanges not yet stored — excluding
    warrants/rights/units/preferreds/foreign/test instruments."""
    with hide_tokens():
        r = requests.get(SYMBOLS_URL, params={"api_token": token, "fmt": "json"}, timeout=60)
        df = pd.DataFrame(r.json())
    ours = set(store._read_table("securities")["ticker"])
    eq = df[df["Type"].isin(["Common Stock", "ETF"]) & df["Exchange"].isin(_MAJOR)].copy()
    eq["Code"] = eq["Code"].astype(str)
    eq = eq[eq["Code"].str.fullmatch(r"[A-Z]{1,5}")]
    # drop 5-letter special-class symbols (keep genuine 5-letter tickers rare on these exchanges)
    eq = eq[~((eq["Code"].str.len() == 5) & (eq["Code"].str[-1].isin(_BAD_SUFFIX)))]
    name_l = eq["Name"].fillna("").str.lower()
    eq = eq[~name_l.apply(lambda s: any(b in s for b in _BAD_NAME))]
    missing = eq[~eq["Code"].isin(ours)]
    return missing.rename(columns={"Code": "ticker", "Name": "name",
                                   "Exchange": "exchange", "Type": "type"})[
        ["ticker", "name", "exchange", "type"]]


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    dry = "--dry-run" in sys.argv

    store = BarStore(data_dir)
    universe = find_missing(store, token)
    universe["type"] = universe["type"].map(_norm_type)         # 'Common Stock'/'ETF' -> normalized
    if limit:
        universe = universe.head(limit)
    log.info("missing clean major-exchange tickers to ingest: %d (~%d API calls)",
             len(universe), len(universe) * 3)
    if dry or universe.empty:
        print(universe.head(30).to_string(index=False))
        return 0

    dates = sorted(store._read_table("bars")["date"].unique().tolist())
    end = dates[-1]
    ingested_at = f"{end}T00:00:00"

    # seed with existing data so checkpoints/persist write the UNION, never overwrite
    seed_bars = [store._read_table("bars")]
    seed_actions = [store._read_table("corporate_actions")]
    seed_secs = store._read_table("securities").to_dict("records")

    def prog(i, n, ok, fail):
        log.info("ingest %d/%d  (new ok=%d, failed=%d)", i, n, ok - len(seed_secs), fail)

    all_bars, all_actions, secs, failures = run_ingest(
        adapter=EODHDAdapter(api_token=token), universe=universe, store=store,
        start="1900-01-01", end=end, vendor="eodhd", ingested_at=ingested_at,
        fetch_fundamentals=False, seed_bars=seed_bars, seed_actions=seed_actions,
        seed_secs=seed_secs, on_progress=prog, checkpoint_every=2000)

    bench = store._read_table("benchmark")
    persist_store(store, all_bars, all_actions, secs, bench,
                  end=end, vendor="eodhd", validate=True)
    added = len(secs) - len(seed_secs)
    log.info("DONE. added %d tickers, %d failed (empty/no-data)", added, len(failures))
    return 0


if __name__ == "__main__":
    sys.exit(main())
