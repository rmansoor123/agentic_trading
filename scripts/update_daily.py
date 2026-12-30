"""Incremental daily updater — bring the store current cheaply (Step 3).

For each ticker, fetch only bars newer than its last stored date and append them;
refresh corporate actions for updated tickers (for correct adjustment); update the
benchmark; then validate just the new slice and mark the store usable.

Does NOT refresh fundamentals (EODHD's 10-calls-each endpoint) — those are kept from
the periodic fundamentals ingest. So a daily run costs ~1-3 calls per updated ticker.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_daily.py [end_date] [--refetch-last]
"""
from __future__ import annotations

import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import numpy as np
import pandas as pd

from barstore.adapters.eodhd import EODHDAdapter
from barstore.config import load_config
from barstore.store.barstore import BarStore
from barstore.store import schema
from barstore.ingest.benchmark_repair import benchmark_from_bars
from barstore.validate.validator import QualityValidator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("update_daily")


def _next_date(d: str) -> str:
    return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


def update_to_current(store, adapter, end: str, *, vendor: str, benchmark: str = "SPY",
                      ingested_at: str | None = None, per_call_sleep: float = 0.0,
                      refresh_actions: bool = True, on_progress=None) -> int:
    """Append bars newer than each ticker's last stored date up to `end`.
    Returns the number of tickers that got new bars. Leaves the store validated."""
    ingested_at = ingested_at or f"{end}T00:00:00"
    bars = store._read_table("bars")
    if bars.empty:
        raise RuntimeError("store is empty — run the full backfill first")

    last_by = bars.groupby("ticker")["date"].max().to_dict()
    tickers = sorted(last_by)
    new_bars, new_actions = [], []
    updated, n = 0, len(tickers)

    for i, t in enumerate(tickers, start=1):
        start = _next_date(last_by[t])
        if start <= end:
            try:
                eod = adapter.fetch_eod(t, start, end)
            except Exception as e:                   # noqa: BLE001 — isolate one bad ticker
                log.warning("update %s failed: %s", t, e)
                eod = None
            if per_call_sleep:
                time.sleep(per_call_sleep)
            if eod is not None and not eod.empty:
                new_bars.append(eod.assign(ticker=t, source=vendor, ingested_at=ingested_at))
                updated += 1
                if refresh_actions:
                    try:
                        ca = adapter.fetch_corporate_actions(t)
                        if ca is not None and not ca.empty:
                            new_actions.append(ca.assign(ticker=t))
                    except Exception as e:           # noqa: BLE001
                        log.warning("corp actions %s failed: %s", t, e)
                    if per_call_sleep:
                        time.sleep(per_call_sleep)
        if on_progress and (i % 200 == 0 or i == n):
            on_progress(i, n, updated)

    # benchmark
    # NOTE: this used to be guarded by `if not b.empty`, which meant an ingest that
    # degraded to an empty benchmark could never repair itself — and an empty benchmark
    # silently nulls rs_spy and every vs-SPY calculation. Now an empty table is
    # rebuilt from the benchmark's own bars, which are already in the store.
    b = store._read_table("benchmark")
    if b.empty:
        b = benchmark_from_bars(store._read_table("bars"), benchmark)
        if not b.empty:
            log.warning("benchmark table was empty — rebuilt %d rows from bars", len(b))
            store.write_benchmark(b)
    if not b.empty:
        b_start = _next_date(b["date"].max())
        if b_start <= end:
            try:
                nb = adapter.fetch_eod(benchmark, b_start, end)
                if nb is not None and not nb.empty:
                    b = pd.concat([b, nb[schema.BENCHMARK_COLUMNS]], ignore_index=True) \
                        .drop_duplicates("date", keep="last")
                    store.write_benchmark(b)
            except Exception as e:                   # noqa: BLE001
                log.warning("benchmark update failed: %s", e)
    else:
        log.error("benchmark unavailable and not rebuildable — rs_spy and vs-SPY "
                  "metrics will be null")

    if not new_bars:
        return 0

    fresh = pd.concat(new_bars, ignore_index=True)
    merged = pd.concat([bars, fresh], ignore_index=True) \
        .drop_duplicates(["ticker", "date"], keep="last")
    store.write_bars(merged)

    actions_df = store._read_table("corporate_actions")
    if new_actions:
        actions_df = pd.concat([actions_df] + new_actions, ignore_index=True) \
            .drop_duplicates(["ticker", "ex_date", "type"], keep="last")
        store.write_corporate_actions(actions_df)

    # validate just the newly-appended slice (fast) then re-mark usable
    meta = store.store_meta()
    store.set_meta(universe_asof=end,
                   history_range=f"{merged['date'].min()}..{end}",
                   vendor=meta.get("vendor", vendor),
                   benchmark_symbol=meta.get("benchmark_symbol", benchmark))
    report = QualityValidator(max_daily_return=0.5).validate(fresh, actions_df)
    if report.quarantined:
        log.warning("new-slice quarantined %d ticker(s): %s",
                    len(report.quarantined), dict(list(report.quarantined.items())[:3]))
    store.mark_validated(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
    return updated


def update_to_current_bulk(store, adapter, end: str, *, vendor: str, benchmark: str = "SPY",
                           exchange: str = "US", ingested_at: str | None = None,
                           on_progress=None, refetch_last: bool = False) -> int:
    """Fast path: fetch each new day with ONE bulk call (all tickers), filter to our
    universe, append. Splits and dividends for the same days come from the bulk
    actions endpoint (2 more calls per day) and are written BEFORE the new slice is
    validated, so a split reads as a split and not a crash. Returns tickers updated.

    `refetch_last` also re-downloads the last stored day and replaces it: the morning
    run's true-up of bars the evening run took shortly after the close."""
    ingested_at = ingested_at or f"{end}T00:00:00"
    bars = store._read_table("bars")
    if bars.empty:
        raise RuntimeError("store is empty — run the full backfill first")
    universe = set(bars["ticker"].unique())

    first_day = bars["date"].max() if refetch_last else _next_date(bars["date"].max())
    day = first_day
    new_bars, bench_rows, days = [], [], 0
    while day <= end:
        try:
            bulk = adapter.fetch_eod_bulk(day, exchange=exchange)
        except Exception as e:                       # noqa: BLE001
            log.warning("bulk fetch %s failed: %s", day, e)
            bulk = None
        if bulk is not None and not bulk.empty:
            days += 1
            u = bulk[bulk["ticker"].isin(universe)].assign(source=vendor, ingested_at=ingested_at)
            new_bars.append(u)
            bm = bulk[bulk["ticker"] == benchmark]
            if not bm.empty:
                bench_rows.append(bm)
            if on_progress:
                on_progress(day, int(len(u)))
        day = _next_date(day)

    if not new_bars:
        return 0

    fresh = pd.concat(new_bars, ignore_index=True)
    merged = pd.concat([bars, fresh], ignore_index=True) \
        .drop_duplicates(["ticker", "date"], keep="last")
    store.write_bars(merged)
    refresh_actions_bulk(store, adapter, first_day, end, exchange=exchange)

    if bench_rows:
        b = store._read_table("benchmark")
        nb = pd.concat(bench_rows, ignore_index=True)[schema.BENCHMARK_COLUMNS]
        b = pd.concat([b, nb], ignore_index=True).drop_duplicates("date", keep="last")
        store.write_benchmark(b)

    meta = store.store_meta()
    store.set_meta(universe_asof=end,
                   history_range=f"{merged['date'].min()}..{fresh['date'].max()}",
                   vendor=meta.get("vendor", vendor),
                   benchmark_symbol=meta.get("benchmark_symbol", benchmark))
    report = QualityValidator(max_daily_return=0.5).validate(
        fresh, store._read_table("corporate_actions"))
    if report.quarantined:
        log.warning("new-slice quarantined %d ticker(s)", len(report.quarantined))
    store.mark_validated(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
    log.info("bulk update: %d trading days, %d ticker-rows appended", days, len(fresh))
    return int(fresh["ticker"].nunique())


_REDATE_DAYS = 5


def _drop_redated(existing: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Remove stored actions that `new` re-dates: same ticker, type and value, an
    ex-date within a few days but not identical. The vendor occasionally moves an
    ex-date after the fact; keeping both rows would apply a split twice."""
    if existing.empty or new.empty:
        return existing
    cand = existing.reset_index().merge(new[["ticker", "type", "value", "ex_date"]],
                                        on=["ticker", "type"], suffixes=("", "_new"))
    gap = (pd.to_datetime(cand["ex_date"]) - pd.to_datetime(cand["ex_date_new"])).dt.days.abs()
    same = (cand["value"] - cand["value_new"]).abs() <= 1e-6 * cand["value_new"].abs().clip(lower=1)
    stale = cand[same & (gap > 0) & (gap <= _REDATE_DAYS)]["index"]
    if len(stale):
        log.info("replacing %d re-dated corporate action(s)", len(stale))
    return existing.drop(index=stale.unique())


def refresh_actions_bulk(store, adapter, start: str, end: str, *,
                         exchange: str = "US") -> int:
    """Record every split and dividend with an ex-date in [start, end] for tickers we
    store — one bulk call pair per weekday. Idempotent (keyed on ticker, ex_date,
    type). Returns the number of actions that were not already stored."""
    universe = set(store._read_table("bars")["ticker"].unique())
    found = []
    for day in pd.bdate_range(start, end).strftime("%Y-%m-%d"):
        try:
            acts = adapter.fetch_actions_bulk(day, exchange=exchange)
        except Exception as e:                       # noqa: BLE001 — one bad day, keep going
            log.warning("bulk corporate actions %s failed: %s", day, e)
            continue
        if acts is not None and not acts.empty:
            found.append(acts[acts["ticker"].isin(universe)])
    if not found:
        return 0
    key = ["ticker", "ex_date", "type"]
    existing = store._read_table("corporate_actions")
    new = pd.concat(found, ignore_index=True).drop_duplicates(key, keep="last")
    existing = _drop_redated(existing, new)
    added = len(new.merge(existing[key], on=key, how="left", indicator=True)
                .query("_merge == 'left_only'"))
    merged = pd.concat([existing, new[schema.CORPORATE_ACTIONS_COLUMNS]], ignore_index=True) \
        .drop_duplicates(key, keep="last")
    store.write_corporate_actions(merged)
    return added


_SPLIT_LOOKBACK = 10            # calendar days: the vendor corrects these within a few sessions
_PRICE_COLUMNS = ["open", "high", "low", "close", "volume"]


def restate_dividends(store, adapter, end: str, *, days: int = _SPLIT_LOOKBACK) -> list[str]:
    """Download again every dividend of a stock that split in the last `days` days. The vendor restates past dividends in the new
    shares, and splits.dividends_as_traded relies on all of them being stated that way. Two calls a stock."""
    actions = store._read_table("corporate_actions")
    since = (pd.Timestamp(end) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    split = set(actions[(actions["type"] == "split") & actions["ex_date"].between(since, end)]["ticker"])
    paid = actions["type"].eq("dividend") & actions["ticker"].isin(split)
    new = []
    for t in sorted(set(actions[paid]["ticker"])):
        try:
            got = adapter.fetch_corporate_actions(t)
        except Exception as e:                       # noqa: BLE001 — the stored ones stay
            log.warning("dividends of %s failed: %s", t, type(e).__name__)
            continue
        got = got[got["type"] == "dividend"]
        if len(got):
            new.append(got.assign(ticker=t))
    if not new:
        return []
    new = pd.concat(new, ignore_index=True).drop_duplicates(["ticker", "ex_date"], keep="last")
    done = sorted(set(new["ticker"]))
    keep = actions[~(paid & actions["ticker"].isin(done))]
    store.write_corporate_actions(pd.concat([keep, new[schema.CORPORATE_ACTIONS_COLUMNS]], ignore_index=True))
    log.info("dividends restated after a split: %s", ", ".join(done))
    return done


def _unexplained(bars: pd.DataFrame, splits: pd.DataFrame) -> float:
    """Total size of the big one-day moves (log, beyond 35%) that recorded splits do not explain."""
    x = bars[bars["close"] > 0].sort_values("date")
    if len(x) < 2:
        return 0.0
    c, days = x["close"].to_numpy(float), x["date"].to_numpy()[1:]
    r = np.log(c[1:] / c[:-1])
    for ex, ratio in zip(splits["ex_date"], splits["value"]):
        i = np.searchsorted(days, ex)
        if i < len(days) and ratio > 0:
            r[i] += np.log(ratio)
    return float(np.clip(np.abs(r) - 0.35, 0, None).sum())


def repair_split_bars(store, adapter, end: str, *, days: int = _SPLIT_LOOKBACK) -> list[str]:
    """Correct bars around recent splits. Re-downloading a day on the morning of a split can
    return the day BEFORE the split already multiplied or divided by the ratio (EMBJ, Nov 13
    2026: 314.92 for 78.73), which reads as a crash and puts the stock on a lead list. The
    vendor's per-ticker history is right within days, so compare the two and take the vendor's
    rows only where that leaves less movement the splits do not explain. One call per split.
    Returns the tickers repaired."""
    actions = store._read_table("corporate_actions")
    splits = actions[actions["type"] == "split"]
    since = (pd.Timestamp(end) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    recent = splits[(splits["ex_date"] >= since) & (splits["ex_date"] <= end)]
    if recent.empty:
        return []
    start = (pd.Timestamp(since) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
    bars = store._read_table("bars")
    window = bars[bars["ticker"].isin(set(recent["ticker"])) & (bars["date"] >= start) & (bars["date"] <= end)]
    fixes, repaired = [], []
    for t, ours in window.groupby("ticker"):
        try:
            theirs = adapter.fetch_eod(t, start, end)
        except Exception as e:                       # noqa: BLE001 — one ticker, keep going
            log.warning("split check for %s failed: %s", t, type(e).__name__)
            continue
        if theirs is None or theirs.empty:
            continue
        m = ours[["date", "close"]].reset_index().merge(theirs, on="date", suffixes=("_ours", ""))
        m = m[(m["close"] > 0) & ((m["close_ours"] / m["close"] - 1).abs() > 0.02)].set_index("index")
        if m.empty:
            continue
        fixed = ours.copy()
        fixed[_PRICE_COLUMNS] = fixed[_PRICE_COLUMNS].astype(float)
        fixed.loc[m.index, _PRICE_COLUMNS] = m[_PRICE_COLUMNS].astype(float)
        own = splits[splits["ticker"] == t]
        if _unexplained(fixed, own) < _unexplained(ours, own) - 0.05:
            fixes.append(fixed.loc[m.index, _PRICE_COLUMNS])
            repaired.append(t)
    if fixes:
        bars = bars.copy()
        new = pd.concat(fixes)
        bars[_PRICE_COLUMNS] = bars[_PRICE_COLUMNS].astype(float)
        bars.loc[new.index, _PRICE_COLUMNS] = new
        store.write_bars(bars)
        log.info("corrected bars around a split: %s", ", ".join(repaired))
    return repaired


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    cfg = load_config(os.path.join(ROOT, "config.yaml"))
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    end = args[0] if args else datetime.now(timezone.utc).date().isoformat()
    refetch = "--refetch-last" in sys.argv
    store = BarStore(data_dir)
    log.info("updating %s up to %s", data_dir, end)

    def prog(day, cnt):
        log.info("bulk day %s: %d universe bars", day, cnt)

    adapter = EODHDAdapter(api_token=token)
    updated = update_to_current_bulk(store, adapter, end,
                                     vendor=cfg.vendor, on_progress=prog,
                                     refetch_last=refetch)
    try:
        repair_split_bars(store, adapter, end)
    except Exception as e:                           # noqa: BLE001 — a check, never fails the update
        log.warning("split check failed: %s", type(e).__name__)
    try:
        restate_dividends(store, adapter, end)
    except Exception as e:                           # noqa: BLE001
        log.warning("dividend restatement failed: %s", type(e).__name__)
    log.info("DONE. %d tickers updated to %s", updated, end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
