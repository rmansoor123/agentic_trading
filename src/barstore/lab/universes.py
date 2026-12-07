"""The stock universes the lab tests and leads are built for.

"all" is every tradeable US common stock (the original lab). "large" adds a market-cap
floor of $2B. Market cap history is not stored, so the lab's point-in-time cap is the
split-adjusted close that day x today's share count: the price part is exactly what
traded, and share counts drift slowly (buybacks, issuance) next to price. Each universe
keeps its own lab results, lead file and ledger source, so a signal proven on small
stocks is never used for large ones and the two books are scored apart.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Universe:
    name: str
    min_market_cap: float
    lab_subdir: str          # under the data dir: results.parquet, runs/, status_log
    leads_stem: str          # <stem>.parquet and <stem>_meta.json in the data dir
    source: str              # the ledger's source tag for its leads
    label: str


UNIVERSES: dict[str, Universe] = {
    "all": Universe("all", 0.0, "lab", "lab_leads", "lab", "All stocks"),
    "large": Universe("large", 2e9, "lab_large", "lab_leads_large", "lab_large",
                      "Large caps ($2B+)"),
}


def universe(name: str) -> Universe:
    if name not in UNIVERSES:
        raise KeyError(f"unknown universe {name!r} (known: {', '.join(UNIVERSES)})")
    return UNIVERSES[name]


def market_cap_series(p: pd.DataFrame, shares) -> pd.Series:
    """Point-in-time market cap per row: split_close x the ticker's share count (NaN when
    the count is unknown, which keeps the row out of any cap-gated universe)."""
    n = p["ticker"].map(pd.Series(shares, dtype="float64"))
    return p["split_close"].astype("float64") * n


def share_counts(securities: pd.DataFrame) -> pd.Series:
    """ticker -> shares outstanding (positive, finite) from the securities table."""
    s = securities.set_index("ticker")["shares_outstanding"].astype("float64")
    return s[np.isfinite(s) & (s > 0)]
