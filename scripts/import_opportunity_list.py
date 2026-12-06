"""Import the "Opp Leads" sheet of Opportunity List.xlsx into the idea book.

Sheet layout: one block of rows per bucket (label in column A), one column per date
(the second "Date" header row), tickers in the cells. Every daily listing becomes an
idea entered at that date's close. Re-running skips ideas already imported.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/import_opportunity_list.py \
        "data/Opportunity List.xlsx" [--dry-run]
"""
from __future__ import annotations

import os
from datetime import datetime
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "webapp", "backend"))

from barstore.ideas import parse_cell    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = "Opp Leads"
BUCKET_MAP = {"Fid": "Fid Port"}          # sheet label -> idea-book bucket
SKIP_BUCKETS = {"Trading Ideas"}
SHORT_BUCKETS = {"Put Options"}
SKIP_CELLS = {"AMC - Z"}                   # agreed with the user: not importable


def _leads_header(df: pd.DataFrame) -> int:
    """Row index of the "Date" header that sits directly above a bucket label."""
    for i in range(len(df) - 1):
        if df.iat[i, 1] == "Date" and isinstance(df.iat[i + 1, 0], str):
            return i
    raise ValueError("could not find the leads header row")


def parse_opp_leads(df: pd.DataFrame, known: set[str]) -> tuple[list[dict], list[dict]]:
    """(ideas, skipped). `known` is the set of tickers with stored prices."""
    h = _leads_header(df)
    date_cols = {c: pd.Timestamp(v).strftime("%Y-%m-%d")
                 for c, v in df.iloc[h].items()
                 if isinstance(v, (pd.Timestamp, datetime)) and pd.notna(v)}
    rows, skipped, bucket = [], [], None
    for i in range(h + 1, len(df)):
        label = df.iat[i, 0]
        if isinstance(label, str) and label.strip():
            name = label.strip()
            bucket = None if name in SKIP_BUCKETS else BUCKET_MAP.get(name, name)
        if bucket is None:
            continue
        direction = "short" if bucket in SHORT_BUCKETS else "long"
        for c, day in date_cols.items():
            cell = df.iat[i, c]
            if pd.isna(cell) or not str(cell).strip():
                continue
            if str(cell).strip() in SKIP_CELLS:
                skipped.append({"date": day, "bucket": bucket, "cell": str(cell).strip(),
                                "reason": "skipped by agreement"})
                continue
            tickers, note = parse_cell(str(cell))
            if not tickers:
                skipped.append({"date": day, "bucket": bucket, "cell": str(cell).strip(),
                                "reason": "not a ticker"})
                continue
            for t in tickers:
                if t not in known:
                    skipped.append({"date": day, "bucket": bucket, "cell": t,
                                    "reason": "no price data"})
                    continue
                rows.append({"ticker": t, "direction": direction, "bucket": bucket,
                             "entry_date": day, "entry_basis": "close", "note": note,
                             "source_key": f"excel|{day}|{bucket}|{t}|{direction}"})
    # a ticker repeated in one bucket on one day is one idea
    unique = {r["source_key"]: r for r in rows}
    return list(unique.values()), skipped


def main() -> int:
    from ideas_service import IdeasService    # needs the web backend on the path

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else os.path.join(ROOT, "data", "Opportunity List.xlsx")
    dry = "--dry-run" in sys.argv
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))

    svc = IdeasService(data_dir)
    known = set(svc.store._ensure_bars_index())
    df = pd.read_excel(path, sheet_name=SHEET, header=None)
    rows, skipped = parse_opp_leads(df, known)

    by_bucket = pd.Series([r["bucket"] for r in rows]).value_counts()
    print(f"parsed {len(rows)} ideas from {path} ({SHEET}):")
    for b, n in by_bucket.items():
        print(f"  {b:18s} {n}")
    print(f"skipped {len(skipped)} cell(s):")
    for s in skipped:
        print(f"  {s['date']}  {s['bucket']:16s} {s['cell']!r:14s} {s['reason']}")
    if dry:
        print("dry run — nothing written")
        return 0

    n = svc.import_ideas(rows, source="excel")
    print(f"imported {n} new idea(s) ({len(rows) - n} already present)")
    print(f"stamped outcomes for {svc.stamp_outcomes()} idea(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
