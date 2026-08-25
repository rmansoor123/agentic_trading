"""Rebuild the benchmark table from bars already in the store — pure, no IO.

The benchmark symbol (SPY) is ingested twice: once into `bars` like any security, and
once into the dedicated `benchmark` table that `store.benchmark()` reads. When the
second write degrades to empty — see `safe_fetch_benchmark`'s retry-then-degrade path —
the first copy is still there, so the table can be rebuilt locally without refetching.
"""
from __future__ import annotations

import pandas as pd

from ..store import schema


def benchmark_from_bars(bars: pd.DataFrame, symbol: str = "SPY") -> pd.DataFrame:
    """Benchmark-shaped frame for `symbol`, taken from the bars table.

    Sorted by date, duplicates resolved last-wins, always the benchmark schema even
    when the symbol is absent.
    """
    empty = pd.DataFrame(columns=schema.BENCHMARK_COLUMNS)
    if bars is None or bars.empty or "ticker" not in bars.columns:
        return empty
    rows = bars[bars["ticker"] == symbol]
    if rows.empty:
        return empty
    return (rows.sort_values("date")
                .drop_duplicates("date", keep="last")
                [schema.BENCHMARK_COLUMNS]
                .reset_index(drop=True))


def benchmark_needs_repair(benchmark: pd.DataFrame | None) -> bool:
    """True when the benchmark table is missing or empty.

    Callers should treat this as a hard problem, not a warning: an empty benchmark
    silently nulls `rs_spy`, the vs-SPY scorecard verdict, and every excess-return
    calculation, with no error anywhere.
    """
    return benchmark is None or benchmark.empty
