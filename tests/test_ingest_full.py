"""Regression tests for the resilient full-universe ingest.

The bug these lock down: the original script accumulated everything in memory and
wrote the store only at the very end, AFTER an unguarded benchmark fetch — so any
late failure (quota, network, benchmark) discarded the entire run and left an empty
store. These tests prove partial progress and ticker data now survive.
"""
import pandas as pd
import pytest

import ingest_full
from barstore.adapters.base import DataSourceAdapter
from barstore.store.barstore import BarStore


class StubAdapter(DataSourceAdapter):
    def __init__(self, bench_fails=False):
        self.bench_fails = bench_fails

    def fetch_eod(self, symbol, start, end):
        if symbol == "SPY" and self.bench_fails:
            raise RuntimeError("boom: benchmark endpoint down")
        return pd.DataFrame([
            {"date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 500000},
            {"date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 500000},
            {"date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 500000},
        ])

    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame(columns=["ex_date", "type", "value"])

    def fetch_metadata(self, symbol):
        return {"name": symbol, "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW"}

    def fetch_snapshot(self, symbols):
        return {s: 12.0 for s in symbols}


def _universe(tickers):
    return pd.DataFrame([{"ticker": t, "name": t, "exchange": "NASDAQ", "type": "common"} for t in tickers])


def _run(adapter, tickers, store, checkpoint_every=0):
    return ingest_full.run_ingest(
        adapter, _universe(tickers), store, "2020-01-01", "2020-01-06", "eodhd",
        ingested_at="t", checkpoint_every=checkpoint_every, per_call_sleep=0.0)


def test_persist_store_writes_validated_usable_store(tmp_path):
    store = BarStore(str(tmp_path))
    bars, actions, secs, fails = _run(StubAdapter(), ["AAA", "BBB"], store)
    bench, bench_ca = ingest_full.safe_fetch_benchmark(StubAdapter(), "2020-01-01", "2020-01-06")
    ingest_full.persist_store(store, bars, actions, secs, bench,
                              end="2020-01-06", vendor="eodhd", validate=True)
    assert store.store_meta()["last_validated_at"] is not None
    assert set(store.universe("2020-01-06")) == {"AAA", "BBB"}
    assert store.is_survivorship_biased() is True


def test_benchmark_failure_does_not_lose_the_run(tmp_path):
    """THE core regression: a crashing benchmark fetch must NOT discard ticker data."""
    store = BarStore(str(tmp_path))
    adapter = StubAdapter(bench_fails=True)
    bars, actions, secs, fails = _run(adapter, ["AAA", "BBB"], store)

    bench, bench_ca = ingest_full.safe_fetch_benchmark(adapter, "2020-01-01", "2020-01-06")
    assert bench.empty  # degraded gracefully, no exception

    ingest_full.persist_store(store, bars, actions, secs, bench,
                              end="2020-01-06", vendor="eodhd", validate=True)
    # store is still written and usable despite the benchmark failure
    assert store.store_meta()["last_validated_at"] is not None
    h = store.history("AAA", "0000-01-01", "2020-01-06", as_of="2020-01-06")
    assert len(h) == 3


def test_checkpoint_persists_partial_progress(tmp_path):
    """A crash mid-run leaves a usable partial store on disk (checkpointing)."""
    store = BarStore(str(tmp_path))
    _run(StubAdapter(), [f"T{i}" for i in range(5)], store, checkpoint_every=2)
    # checkpoints at i=2 and i=4 flushed raw bars to disk even before any final write
    bars = store._read_table("bars")
    assert bars["ticker"].nunique() >= 4


def test_resume_seeds_preserve_prior_progress(tmp_path):
    """Resume with seeds must keep already-ingested tickers even when checkpoints
    fire mid-run (the union is written, not just the new tickers)."""
    store = BarStore(str(tmp_path))
    # first pass: AAA, BBB
    b1, a1, s1, _ = _run(StubAdapter(), ["AAA", "BBB"], store)
    ingest_full.persist_store(store, b1, a1, s1, None, end="2020-01-06", vendor="eodhd", validate=False)

    # resume: seed from the store, fetch only CCC, with a checkpoint at every ticker
    seed_secs = store._read_table("securities").to_dict("records")
    seed_bars = [store._read_table("bars")]
    b2, a2, s2, _ = ingest_full.run_ingest(
        StubAdapter(), _universe(["CCC"]), store, "2020-01-01", "2020-01-06", "eodhd",
        ingested_at="t", checkpoint_every=1, per_call_sleep=0.0,
        seed_bars=seed_bars, seed_secs=seed_secs)
    ingest_full.persist_store(store, b2, a2, s2, None, end="2020-01-06", vendor="eodhd", validate=True)

    assert set(store.universe("2020-01-06")) == {"AAA", "BBB", "CCC"}   # union preserved


def test_per_ticker_failure_is_isolated(tmp_path):
    """One bad ticker is recorded as a failure; the rest still ingest."""
    class OneBad(StubAdapter):
        def fetch_eod(self, symbol, start, end):
            if symbol == "BAD":
                raise RuntimeError("no data")
            return super().fetch_eod(symbol, start, end)

    store = BarStore(str(tmp_path))
    bars, actions, secs, fails = _run(OneBad(), ["AAA", "BAD", "CCC"], store)
    assert {s["ticker"] for s in secs} == {"AAA", "CCC"}
    assert any(f["ticker"] == "BAD" for f in fails)
