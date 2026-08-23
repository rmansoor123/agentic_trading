"""Coverage guardrail — prove the store matches the authoritative symbol universe.

Compares what we've stored against the NASDAQ Trader directory files (the same
authoritative source the ingester uses) and, optionally, EODHD's US symbol list.
Reports the gap by category and exits non-zero when the shortfall of clean common
stocks exceeds a threshold — so the nightly job (or a human) is alerted instead of
a gap sitting silent, which is exactly how RBLX/SNOW went missing.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/audit_coverage.py [--max-missing N] [--json]
"""
import json
import os
import sys

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.ingest.universe import build_universe   # noqa: E402
from barstore.store.barstore import BarStore          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NASDAQ_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"


# NASDAQ 5th-letter share-class suffixes (warrant/bankruptcy/rights/unit/foreign/
# ADR/misc) — excluded so the audit matches scripts/ingest_missing.py's clean filter
# and does not count units/warrants/rights as "missing common stock".
_BAD_SUFFIX = ("W", "Q", "R", "U", "F", "Y", "Z")


def _clean(tickers):
    out = set()
    for t in tickers:
        if not (t.isalpha() and len(t) <= 5):
            continue
        if len(t) == 5 and t[-1] in _BAD_SUFFIX:
            continue
        out.add(t)
    return out


def audit(data_dir: str) -> dict:
    nd = requests.get(NASDAQ_URL, timeout=60).text
    ot = requests.get(OTHER_URL, timeout=60).text
    u = build_universe(nd, ot)
    common = set(u[u["type"] == "common"]["ticker"])
    etf = set(u[u["type"] == "ETF"]["ticker"])
    ours = set(BarStore(data_dir)._read_table("securities")["ticker"])

    # clean = pure-letter symbols (exclude warrants/rights/units/preferred stubs)
    clean_common = _clean(common)
    missing_common = clean_common - ours
    missing_etf = _clean(etf) - ours
    covered = len(clean_common & ours)
    pct = 100.0 * covered / max(1, len(clean_common))
    return {
        "authoritative_common": len(common),
        "authoritative_etf": len(etf),
        "clean_common": len(clean_common),
        "stored": len(ours),
        "covered_clean_common": covered,
        "coverage_pct_clean_common": round(pct, 2),
        "missing_clean_common": len(missing_common),
        "missing_clean_etf": len(missing_etf),
        "missing_common_sample": sorted(missing_common)[:25],
    }


def main() -> int:
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    max_missing = 50
    if "--max-missing" in sys.argv:
        max_missing = int(sys.argv[sys.argv.index("--max-missing") + 1])
    r = audit(data_dir)
    if "--json" in sys.argv:
        print(json.dumps(r, indent=2))
    else:
        print(f"Authoritative (NASDAQ Trader): {r['authoritative_common']} common, "
              f"{r['authoritative_etf']} ETF")
        print(f"Clean common stocks: {r['clean_common']}  |  stored & covered: "
              f"{r['covered_clean_common']}  ({r['coverage_pct_clean_common']}%)")
        print(f"MISSING clean common: {r['missing_clean_common']}  |  "
              f"MISSING clean ETF: {r['missing_clean_etf']}")
        if r["missing_common_sample"]:
            print("  sample missing:", ", ".join(r["missing_common_sample"]))
    if r["missing_clean_common"] > max_missing:
        print(f"\nFAIL: {r['missing_clean_common']} clean common stocks missing "
              f"(> {max_missing}). Run scripts/ingest_missing.py.", file=sys.stderr)
        return 1
    print(f"\nOK: coverage within tolerance (<= {max_missing} missing).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
