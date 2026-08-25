"""Benchmark table repair + self-heal.

Two defects found on 2026-08-24, which together silenced every benchmark-dependent
signal in the system:

1. `safe_fetch_benchmark` degrades to an empty benchmark after 3 failed attempts (by
   design — a benchmark failure must not discard a multi-hour ingest), but nothing
   alarmed on the result, so the store validated as usable with no benchmark.
2. `update_daily` guarded its benchmark refresh with `if not b.empty`, so an empty
   benchmark was never repaired on subsequent runs. Empty stayed empty permanently.

Consequence: `store.benchmark()` returned an empty frame, `_bench_return` returned
None, and `rs_spy` was 0% populated across all 5,936 tickers — silently.
"""
import pandas as pd
import pytest

from barstore.store import schema
from barstore.ingest.benchmark_repair import (benchmark_from_bars,
                                              benchmark_needs_repair)

_BARS = pd.DataFrame([
    ("SPY", "2026-08-19", 760.0, 766.0, 759.0, 764.0, 70_000_000),
    ("SPY", "2026-08-20", 764.0, 770.0, 763.0, 769.0, 71_000_000),
    ("SPY", "2026-08-21", 769.0, 772.0, 764.0, 765.72, 72_000_000),
    ("AAPL", "2026-08-21", 308.0, 312.0, 307.0, 309.35, 40_000_000),
], columns=["ticker", "date", "open", "high", "low", "close", "volume"])


class TestBenchmarkFromBars:
    def test_extracts_only_the_benchmark_symbol(self):
        out = benchmark_from_bars(_BARS, "SPY")
        assert len(out) == 3
        assert "ticker" not in out.columns

    def test_returns_the_benchmark_schema_exactly(self):
        assert list(benchmark_from_bars(_BARS, "SPY").columns) == schema.BENCHMARK_COLUMNS

    def test_is_sorted_by_date(self):
        shuffled = _BARS.iloc[[2, 0, 1, 3]]
        out = benchmark_from_bars(shuffled, "SPY")
        assert out["date"].tolist() == ["2026-08-19", "2026-08-20", "2026-08-21"]

    def test_drops_duplicate_dates_keeping_last(self):
        dup = pd.concat([_BARS, _BARS.iloc[[2]].assign(close=999.0)], ignore_index=True)
        out = benchmark_from_bars(dup, "SPY")
        assert len(out) == 3
        assert out.iloc[-1]["close"] == 999.0

    def test_missing_symbol_returns_empty_with_correct_schema(self):
        out = benchmark_from_bars(_BARS, "QQQ")
        assert out.empty and list(out.columns) == schema.BENCHMARK_COLUMNS

    def test_empty_bars_returns_empty_with_correct_schema(self):
        out = benchmark_from_bars(_BARS.iloc[0:0], "SPY")
        assert out.empty and list(out.columns) == schema.BENCHMARK_COLUMNS


class TestNeedsRepair:
    def test_empty_benchmark_needs_repair(self):
        assert benchmark_needs_repair(pd.DataFrame(columns=schema.BENCHMARK_COLUMNS)) is True

    def test_populated_benchmark_does_not(self):
        assert benchmark_needs_repair(benchmark_from_bars(_BARS, "SPY")) is False

    @pytest.mark.parametrize("bad", [None])
    def test_missing_table_needs_repair(self, bad):
        assert benchmark_needs_repair(bad) is True
