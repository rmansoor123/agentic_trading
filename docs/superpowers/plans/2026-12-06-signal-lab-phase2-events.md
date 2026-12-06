# Signal Lab Phase 2 — Earnings, Insider and Sentiment Signals Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ingest earnings, insider-filing and news-sentiment history from EODHD, turn it into point-in-time signals, and score them in the signal lab next to the Phase-1 price signals.

**Architecture:** Three new adapter methods fetch the data; an `EventStore` keeps three append/upsert Parquet tables plus a coverage record; a budgeted, resumable backfill script fills history and a nightly script keeps it current. `barstore.lab.event_signals` maps every event to the first session it may be read on and computes nine signal columns per (ticker, date) inside the existing chunked panel build. The catalog gains 12 signals; the evaluator, verdict and pass bar are unchanged.

**Tech Stack:** Python 3.13, pandas, numpy, requests, pytest. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-06-signal-lab-design.md` (Phase 2 = build-order item 2: "New information — earnings, insider, sentiment ingestion, backfill, signals; re-run.")

## Global Constraints

- **Point-in-time rule (spec, verbatim):** "Every row of new data carries the moment it became public: earnings `report_date` + before/after market (an after-market report is usable from the next session), insider filing date (not transaction date), sentiment date. A signal on date *t* may only read rows public before the open of *t+1* (the entry)."
- "Static fields joined on ticker (current market cap, current sector) may not be used as signal inputs for history."
- New tables (Parquet, in `data/`): `earnings.parquet`, `insider.parquet`, `sentiment.parquet`.
- Orientation is declared from economics, never fitted. A direction that is genuinely ambiguous is registered twice, once each way.
- Do not change `src/barstore/lab/verdict.py`, `legs.py` or `evaluate.py`: the pass bar is fixed.
- EODHD quota is 100,000 calls/day, shared with the nightly and weekly jobs. Measured costs (2026-12-06): earnings calendar 1 per request, insider 10 per request, sentiment 5 per ticker (batching tickers saves nothing). The weekly fundamentals refresh uses ~55k on Sundays.
- Tests: `.venv/bin/python -m pytest -q` (pytest `pythonpath` already includes `src`, `scripts`, `webapp/backend`). Adapter tests inject `http_get`; never call the network in tests.
- Dates are ISO strings `YYYY-MM-DD` throughout the store and panel.

## Measured facts the design relies on (probed 2026-12-06)

- `calendar/earnings?from&to` returns every exchange; a full year is one request (2019: 165,583 rows). Rows: `code` (`AAPL.US`), `report_date`, `date` (period end), `before_after_market` (`BeforeMarket` / `AfterMarket` / null — null on ~25-55% of rows before 2016), `actual`, `estimate`. US rows with an estimate: ~2,000 per three-week season in 2008, ~4,500 from 2016. EPS is split-adjusted to today (AAPL 2005 actual 0.01).
- `insider-transactions?code&from&to&limit` returns transaction codes P and S only, newest first, with `reportDate` (Form 4 filing date) and `transactionDate`. `limit` max 1000; `offset` is ignored, so a response of exactly 1000 rows is truncated. Market-wide (no `code`) filters by transaction date; recent single days hold 288-847 rows, a busy 2015 day hit the 1000 cap.
- `sentiments?s=A.US,B.US&from&to` returns `{ticker: [{date, count, normalized}]}`. Coverage is thin before 2021 (AAPL: 33 news days in 2019, 352 in 2021; CROX: 3 in 2019, 172 in 2021).
- `user` returns `apiRequests` (used today) and `dailyRateLimit`.

## File Structure

| File | Responsibility |
|---|---|
| `src/barstore/adapters/eodhd.py` (modify) | `fetch_earnings_calendar`, `fetch_insider`, `fetch_sentiment`, `api_usage` |
| `src/barstore/events/__init__.py` (create) | package marker |
| `src/barstore/events/tables.py` (create) | `EventStore`: column contracts, upsert on natural keys, coverage record |
| `scripts/backfill_events.py` (create) | one-time, budgeted, resumable history backfill |
| `scripts/update_events.py` (create) | nightly incremental refresh |
| `scripts/run_nightly.sh` (modify) | call `update_events.py` after `update_daily.py` |
| `src/barstore/lab/event_signals.py` (create) | session mapping, window sums, earnings / insider / sentiment signal columns, `EventTables`, `add_event_signals` |
| `src/barstore/lab/catalog.py` (modify) | 12 event signals, `full_registry()` |
| `src/barstore/lab/panel.py` (modify) | `build_lab_panel(..., events=None)` |
| `scripts/run_signal_lab.py` (modify) | load event tables when present, use `full_registry()` |
| `docs/DECISIONS.md` (modify, Task 8) | Phase-2 run entry |

---

### Task 1: EODHD adapter — earnings calendar, insider filings, sentiment, usage

**Files:**
- Modify: `src/barstore/adapters/eodhd.py`
- Test: `tests/test_eodhd_events.py`

**Interfaces:**
- Produces:
  - `EODHDAdapter.fetch_earnings_calendar(start: str, end: str) -> pd.DataFrame` with columns `["ticker", "report_date", "period_end", "timing", "actual", "estimate"]`; US rows only; `ticker` has `.US` stripped; `timing` in `{"before", "after", None}`; `actual`/`estimate` float (NaN when missing).
  - `EODHDAdapter.fetch_insider(start: str, end: str, ticker: str | None = None, limit: int = 1000) -> pd.DataFrame` with columns `["ticker", "txn_date", "filing_date", "owner_cik", "owner_name", "relationship", "code", "shares", "price"]`. No row filtering, so `len(df) == limit` means the response was truncated.
  - `EODHDAdapter.fetch_sentiment(tickers: list[str], start: str, end: str) -> pd.DataFrame` with columns `["ticker", "date", "count", "tone"]` (`tone` = vendor `normalized`).
  - `EODHDAdapter.api_usage() -> tuple[int, int]` = (calls used today, daily limit).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_eodhd_events.py
"""Event endpoints: earnings calendar, insider filings, news sentiment, API usage."""
import math

from barstore.adapters.eodhd import EODHDAdapter


class _R:
    def __init__(self, p):
        self.p = p

    def raise_for_status(self):
        pass

    def json(self):
        return self.p


def _adapter(payload, calls):
    def get(url, params=None, timeout=None):
        calls.append((url, dict(params)))
        return _R(payload)
    return EODHDAdapter("tok", http_get=get)


def test_earnings_calendar_keeps_us_rows_and_maps_timing():
    payload = {"earnings": [
        {"code": "AAPL.US", "report_date": "2026-11-02", "date": "2026-09-30",
         "before_after_market": "AfterMarket", "actual": 2.05, "estimate": 1.98},
        {"code": "JPM.US", "report_date": "2026-10-14", "date": "2026-09-30",
         "before_after_market": "BeforeMarket", "actual": 5.1, "estimate": None},
        {"code": "XYZ.US", "report_date": "2026-10-15", "date": "2026-09-30",
         "before_after_market": None, "actual": None, "estimate": 0.2},
        {"code": "2388.TW", "report_date": "2026-10-15", "date": "2026-09-30",
         "before_after_market": None, "actual": 1.0, "estimate": 1.0}]}
    calls = []
    df = _adapter(payload, calls).fetch_earnings_calendar("2026-10-01", "2026-11-30")
    assert list(df.columns) == ["ticker", "report_date", "period_end", "timing",
                                "actual", "estimate"]
    assert df["ticker"].tolist() == ["AAPL", "JPM", "XYZ"]
    assert df["timing"].tolist() == ["after", "before", None]
    assert df["estimate"].isna().tolist() == [False, True, False]
    assert math.isnan(df["actual"].iloc[2])
    url, params = calls[0]
    assert url.endswith("/calendar/earnings")
    assert params["from"] == "2026-10-01" and params["to"] == "2026-11-30"


def test_earnings_calendar_empty_response():
    df = _adapter({"earnings": []}, []).fetch_earnings_calendar("2026-10-01", "2026-10-02")
    assert df.empty and "timing" in df.columns


def test_insider_maps_fields_and_passes_ticker():
    payload = [
        {"code": "AAPL", "exchange": "US", "date": "2026-12-01", "reportDate": "2026-12-03",
         "ownerCik": "0001780525", "ownerName": "Newstead Jennifer",
         "ownerRelationship": "Officer", "transactionDate": "2026-12-01",
         "transactionCode": "S", "transactionAmount": 2398, "transactionPrice": 350.93},
        {"code": "AAPL", "exchange": "US", "date": "2026-11-27", "reportDate": "2026-11-30",
         "ownerCik": None, "ownerName": "Khan Sabih", "ownerRelationship": "Officer",
         "transactionDate": "2026-11-27", "transactionCode": "P",
         "transactionAmount": 100, "transactionPrice": None}]
    calls = []
    df = _adapter(payload, calls).fetch_insider("2026-11-01", "2026-12-05", ticker="AAPL")
    assert list(df.columns) == ["ticker", "txn_date", "filing_date", "owner_cik",
                                "owner_name", "relationship", "code", "shares", "price"]
    assert df["filing_date"].tolist() == ["2026-12-03", "2026-11-30"]
    assert df["txn_date"].tolist() == ["2026-12-01", "2026-11-27"]
    assert df["code"].tolist() == ["S", "P"]
    assert df["owner_cik"].tolist() == ["0001780525", ""]
    assert df["shares"].tolist() == [2398.0, 100.0]
    assert math.isnan(df["price"].iloc[1])
    params = calls[0][1]
    assert calls[0][0].endswith("/insider-transactions")
    assert params["code"] == "AAPL.US" and params["limit"] == 1000
    assert params["from"] == "2026-11-01" and params["to"] == "2026-12-05"


def test_insider_market_wide_sends_no_code():
    calls = []
    df = _adapter([], calls).fetch_insider("2026-12-01", "2026-12-01")
    assert df.empty and "filing_date" in df.columns
    assert "code" not in calls[0][1]


def test_sentiment_flattens_per_ticker_lists():
    payload = {"AAPL.US": [{"date": "2026-12-04", "count": 3, "normalized": 0.4},
                           {"date": "2026-12-05", "count": 1, "normalized": -0.2}],
               "MSFT.US": []}
    calls = []
    df = _adapter(payload, calls).fetch_sentiment(["AAPL", "MSFT"], "2026-12-01", "2026-12-05")
    assert list(df.columns) == ["ticker", "date", "count", "tone"]
    assert df["ticker"].tolist() == ["AAPL", "AAPL"]
    assert df["count"].tolist() == [3, 1]
    assert df["tone"].tolist() == [0.4, -0.2]
    assert calls[0][1]["s"] == "AAPL.US,MSFT.US"
    assert calls[0][0].endswith("/sentiments")


def test_api_usage():
    a = _adapter({"apiRequests": 74330, "dailyRateLimit": 100000}, [])
    assert a.api_usage() == (74330, 100000)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_eodhd_events.py -v`
Expected: FAIL with `AttributeError: 'EODHDAdapter' object has no attribute 'fetch_earnings_calendar'`

- [ ] **Step 3: Implement**

Add near the top of `src/barstore/adapters/eodhd.py` (after `_norm_type`):

```python
_TIMING = {"BeforeMarket": "before", "AfterMarket": "after"}
EARNINGS_COLUMNS = ["ticker", "report_date", "period_end", "timing", "actual", "estimate"]
INSIDER_COLUMNS = ["ticker", "txn_date", "filing_date", "owner_cik", "owner_name",
                   "relationship", "code", "shares", "price"]
SENTIMENT_COLUMNS = ["ticker", "date", "count", "tone"]


def _num(x) -> float:
    try:
        return float(x) if x is not None else float("nan")
    except (TypeError, ValueError):
        return float("nan")
```

Add these methods to `EODHDAdapter` (after `fetch_etf_holdings`):

```python
    def fetch_earnings_calendar(self, start: str, end: str) -> pd.DataFrame:
        """Every US earnings report with report_date in [start, end] — one request, any
        span (a full year is ~165k rows across all exchanges). `timing` is "before" /
        "after" the market, or None when the vendor does not say."""
        data = self._json("calendar/earnings", **{"from": start, "to": end}) or {}
        rows = []
        for r in data.get("earnings") or []:
            code = r.get("code") or ""
            if not code.endswith(".US"):
                continue
            rows.append({"ticker": code[:-3], "report_date": r.get("report_date"),
                         "period_end": r.get("date"),
                         "timing": _TIMING.get(r.get("before_after_market")),
                         "actual": _num(r.get("actual")), "estimate": _num(r.get("estimate"))})
        return pd.DataFrame(rows, columns=EARNINGS_COLUMNS)

    def fetch_insider(self, start: str, end: str, ticker: str | None = None,
                      limit: int = 1000) -> pd.DataFrame:
        """Form 4 open-market purchases (code P) and sales (S) with transaction date in
        [start, end], newest first — for one ticker, or market-wide when `ticker` is None.
        The vendor caps a response at `limit` (max 1000) and ignores offset, so a result
        of exactly `limit` rows is truncated; callers split the window."""
        params = {"from": start, "to": end, "limit": limit}
        if ticker:
            params["code"] = f"{ticker}.US"
        rows = self._json("insider-transactions", **params) or []
        out = [{"ticker": r.get("code") or "",
                "txn_date": r.get("transactionDate") or r.get("date"),
                "filing_date": r.get("reportDate"),
                "owner_cik": str(r.get("ownerCik") or ""),
                "owner_name": r.get("ownerName") or "",
                "relationship": r.get("ownerRelationship") or "",
                "code": r.get("transactionCode") or "",
                "shares": _num(r.get("transactionAmount")),
                "price": _num(r.get("transactionPrice"))} for r in rows]
        return pd.DataFrame(out, columns=INSIDER_COLUMNS)

    def fetch_sentiment(self, tickers: list[str], start: str, end: str) -> pd.DataFrame:
        """Daily news count and tone (vendor `normalized`, -1..1) per ticker. Costs 5 calls
        per ticker whether batched or not; batching only saves round trips."""
        data = self._json("sentiments", s=",".join(f"{t}.US" for t in tickers),
                          **{"from": start, "to": end}) or {}
        if not isinstance(data, dict):
            return pd.DataFrame(columns=SENTIMENT_COLUMNS)
        rows = [{"ticker": code[:-3] if code.endswith(".US") else code, "date": r["date"],
                 "count": int(r.get("count") or 0), "tone": _num(r.get("normalized"))}
                for code, vals in data.items() for r in (vals or [])]
        return pd.DataFrame(rows, columns=SENTIMENT_COLUMNS)

    def api_usage(self) -> tuple[int, int]:
        """(API calls used today, daily limit) for this account."""
        u = self._json("user")
        return int(u["apiRequests"]), int(u["dailyRateLimit"])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_eodhd_events.py tests/test_eodhd_adapter.py tests/test_eodhd_bulk.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add src/barstore/adapters/eodhd.py tests/test_eodhd_events.py
git commit -m "feat(adapter): earnings calendar, insider filings, news sentiment, API usage"
```

---

### Task 2: EventStore — the three event tables and their coverage

**Files:**
- Create: `src/barstore/events/__init__.py` (empty)
- Create: `src/barstore/events/tables.py`
- Test: `tests/test_event_tables.py`

**Interfaces:**
- Consumes: column lists `EARNINGS_COLUMNS`, `INSIDER_COLUMNS`, `SENTIMENT_COLUMNS` from `barstore.adapters.eodhd` (Task 1).
- Produces:
  - `TABLES: dict[str, tuple[list[str], list[str]]]` — name -> (columns, natural key), names `"earnings"`, `"insider"`, `"sentiment"`.
  - `EventStore(data_dir)`: `.read(name) -> DataFrame` (empty with the right columns when missing), `.upsert(name, df) -> int` (rows not already stored; replaces on key, keeps the newest), `.exists(name) -> bool`, `.covered(name) -> set[str]`, `.mark_covered(name, tickers) -> None`.
  - Files: `data/<name>.parquet`, coverage in `data/events_coverage.json` as `{name: [tickers...]}`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_event_tables.py
import pandas as pd

from barstore.events.tables import TABLES, EventStore


def _earn(rows):
    return pd.DataFrame(rows, columns=TABLES["earnings"][0])


def test_read_missing_table_is_empty_with_columns(tmp_path):
    es = EventStore(str(tmp_path))
    df = es.read("insider")
    assert df.empty and list(df.columns) == TABLES["insider"][0]
    assert not es.exists("insider")


def test_upsert_counts_new_rows_and_replaces_on_key(tmp_path):
    es = EventStore(str(tmp_path))
    first = _earn([["AAPL", "2026-11-02", "2026-09-30", "after", 2.05, 1.98],
                   ["MSFT", "2026-10-28", "2026-09-30", "after", 3.1, 3.0]])
    assert es.upsert("earnings", first) == 2
    revised = _earn([["AAPL", "2026-11-02", "2026-09-30", "after", 2.05, 1.99],
                     ["NVDA", "2026-11-19", "2026-10-31", "after", 1.0, 0.9]])
    assert es.upsert("earnings", revised) == 1
    out = es.read("earnings").sort_values("ticker").reset_index(drop=True)
    assert out["ticker"].tolist() == ["AAPL", "MSFT", "NVDA"]
    assert out.loc[0, "estimate"] == 1.99
    assert es.exists("earnings")
    assert (tmp_path / "earnings.parquet").exists()


def test_upsert_dedupes_within_the_batch(tmp_path):
    es = EventStore(str(tmp_path))
    df = pd.DataFrame([["A", "2024-01-02", 3, 0.1], ["A", "2024-01-02", 4, 0.2]],
                      columns=TABLES["sentiment"][0])
    assert es.upsert("sentiment", df) == 1
    assert es.read("sentiment")["count"].tolist() == [4]


def test_coverage_persists_and_accumulates(tmp_path):
    es = EventStore(str(tmp_path))
    assert es.covered("insider") == set()
    es.mark_covered("insider", ["AAPL", "MSFT"])
    es.mark_covered("insider", ["MSFT", "NVDA"])
    es.mark_covered("sentiment", ["AAPL"])
    again = EventStore(str(tmp_path))
    assert again.covered("insider") == {"AAPL", "MSFT", "NVDA"}
    assert again.covered("sentiment") == {"AAPL"}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_event_tables.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.events'`

- [ ] **Step 3: Implement**

Create empty `src/barstore/events/__init__.py`, then `src/barstore/events/tables.py`:

```python
"""Point-in-time event tables: earnings, insider filings, news sentiment (signal-lab
spec section 1).

Each row carries the moment it became public — earnings report_date + timing, insider
filing_date, sentiment date — so the lab can read only what was known on a date. Tables
are Parquet files in the data dir, upserted on a natural key: re-fetching a window
(late filings, revised estimates) replaces rows instead of duplicating them.

Coverage records which tickers a table holds complete history for. A ticker that was
never fetched must read as unknown (NaN), not as "no insider buying" (0).
"""
from __future__ import annotations

import json
import os

import pandas as pd

from barstore.adapters.eodhd import EARNINGS_COLUMNS, INSIDER_COLUMNS, SENTIMENT_COLUMNS

TABLES: dict[str, tuple[list[str], list[str]]] = {
    "earnings": (EARNINGS_COLUMNS, ["ticker", "report_date", "period_end"]),
    "insider": (INSIDER_COLUMNS, ["ticker", "owner_cik", "txn_date", "filing_date", "code",
                                  "shares", "price"]),
    "sentiment": (SENTIMENT_COLUMNS, ["ticker", "date"]),
}
COVERAGE_FILE = "events_coverage.json"


class EventStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    def path(self, name: str) -> str:
        return os.path.join(self.data_dir, f"{name}.parquet")

    def exists(self, name: str) -> bool:
        return os.path.exists(self.path(name))

    def read(self, name: str) -> pd.DataFrame:
        cols, _ = TABLES[name]
        if not self.exists(name):
            return pd.DataFrame(columns=cols)
        return pd.read_parquet(self.path(name))

    def upsert(self, name: str, df: pd.DataFrame) -> int:
        """Store `df`, replacing rows with the same key; returns rows not stored before."""
        cols, key = TABLES[name]
        new = df[cols].drop_duplicates(key, keep="last")
        if new.empty:
            return 0
        old = self.read(name)
        seen = new.merge(old[key].drop_duplicates(), on=key, how="inner")
        added = len(new) - len(seen)
        merged = new if old.empty else pd.concat([old, new], ignore_index=True)
        merged = merged.drop_duplicates(key, keep="last").reset_index(drop=True)
        tmp = self.path(name) + ".tmp"
        merged.to_parquet(tmp, index=False)
        os.replace(tmp, self.path(name))
        return added

    def _coverage(self) -> dict[str, list[str]]:
        p = os.path.join(self.data_dir, COVERAGE_FILE)
        if not os.path.exists(p):
            return {}
        with open(p) as f:
            return json.load(f)

    def covered(self, name: str) -> set[str]:
        return set(self._coverage().get(name, []))

    def mark_covered(self, name: str, tickers) -> None:
        cov = self._coverage()
        cov[name] = sorted(set(cov.get(name, [])) | set(tickers))
        p = os.path.join(self.data_dir, COVERAGE_FILE)
        with open(p + ".tmp", "w") as f:
            json.dump(cov, f)
        os.replace(p + ".tmp", p)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_event_tables.py -v`
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add src/barstore/events tests/test_event_tables.py
git commit -m "feat(events): EventStore — earnings, insider, sentiment tables with coverage"
```

---

### Task 3: Budgeted, resumable history backfill

**Files:**
- Create: `scripts/backfill_events.py`
- Test: `tests/test_backfill_events.py`

**Interfaces:**
- Consumes: Task 1 adapter methods; Task 2 `EventStore`.
- Produces (module `backfill_events`, importable from tests because `scripts` is on the pytest path):
  - `COST = {"earnings": 1, "insider": 10, "sentiment": 5}`
  - `class Budget(adapter, reserve: int, recheck_every: int = 100)` with `.spend(cost: int) -> bool`
  - `target_tickers(store, since: str) -> list[str]`
  - `backfill_earnings(es, adapter, budget, start: str, end: str) -> bool`
  - `backfill_insider(es, adapter, budget, tickers, start, end, batch=100) -> bool`
  - `backfill_sentiment(es, adapter, budget, tickers, start, end, per_call=10, batch=100) -> bool`
  - `run(data_dir, adapter, end, reserve=20000, only=("earnings", "insider", "sentiment")) -> dict[str, bool]` — True per table when complete.
  - Constants `EARNINGS_FROM = "2010-01-01"`, `INSIDER_FROM = "2010-01-01"`, `SENTIMENT_FROM = "2020-06-01"`, `TICKERS_SINCE = "2012-06-01"`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_backfill_events.py
import pandas as pd

import backfill_events as bf
from barstore.events.tables import TABLES, EventStore
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


class FakeAdapter:
    def __init__(self, limit=100_000, insider_rows=None):
        self.used, self.limit, self.calls = 0, limit, []
        self.insider_rows = insider_rows or (lambda t, s, e: 3)

    def api_usage(self):
        return self.used, self.limit

    def fetch_earnings_calendar(self, start, end):
        self.used += 1
        self.calls.append(("earnings", start, end))
        return pd.DataFrame([["AAA", start, start, "before", 1.0, 0.9]],
                            columns=TABLES["earnings"][0])

    def fetch_insider(self, start, end, ticker=None, limit=1000):
        self.used += 10
        self.calls.append(("insider", ticker, start, end))
        n = self.insider_rows(ticker, start, end)
        return pd.DataFrame([[ticker, start, start, str(i), "x", "Officer", "P", float(i), 1.0]
                             for i in range(n)], columns=TABLES["insider"][0])

    def fetch_sentiment(self, tickers, start, end):
        self.used += 5 * len(tickers)
        self.calls.append(("sentiment", tuple(tickers), start, end))
        return pd.DataFrame([[t, start, 1, 0.1] for t in tickers[:1]],
                            columns=TABLES["sentiment"][0])


def test_budget_stops_before_the_reserve():
    a = FakeAdapter(limit=1000)
    a.used = 950
    b = bf.Budget(a, reserve=30)
    assert b.spend(10) and b.spend(10)
    assert not b.spend(1)


def test_earnings_backfill_requests_one_year_at_a_time(tmp_path):
    es, a = EventStore(str(tmp_path)), FakeAdapter()
    assert bf.backfill_earnings(es, a, bf.Budget(a, 0), "2010-01-01", "2012-03-31")
    assert [c[1:] for c in a.calls] == [("2010-01-01", "2010-12-31"),
                                        ("2011-01-01", "2011-12-31"),
                                        ("2012-01-01", "2012-03-31")]
    assert len(es.read("earnings")) == 3


def test_insider_splits_truncated_windows(tmp_path):
    es = EventStore(str(tmp_path))
    span = lambda s, e: (pd.Timestamp(e) - pd.Timestamp(s)).days
    a = FakeAdapter(insider_rows=lambda t, s, e: 1000 if span(s, e) > 3000 else 5)
    assert bf.backfill_insider(es, a, bf.Budget(a, 0), ["AAA"], "2010-01-01", "2026-12-04")
    assert len(a.calls) == 7                     # 1 full + 2 halves + 4 quarters
    assert len(es.read("insider")) == 20         # only the 4 untruncated windows kept
    assert es.covered("insider") == {"AAA"}


def test_insider_resumes_after_the_budget_runs_out(tmp_path):
    es = EventStore(str(tmp_path))
    a = FakeAdapter(limit=25)                    # room for two 10-call requests
    assert not bf.backfill_insider(es, a, bf.Budget(a, 0), ["A", "B", "C"],
                                   "2020-01-01", "2020-12-31")
    assert es.covered("insider") == {"A", "B"}
    a.limit = 1000
    assert bf.backfill_insider(es, a, bf.Budget(a, 0), ["A", "B", "C"],
                               "2020-01-01", "2020-12-31")
    assert [c[1] for c in a.calls] == ["A", "B", "C"]
    assert es.covered("insider") == {"A", "B", "C"}


def test_sentiment_batches_and_covers_tickers_without_news(tmp_path):
    es, a = EventStore(str(tmp_path)), FakeAdapter()
    tickers = [f"T{i}" for i in range(12)]
    assert bf.backfill_sentiment(es, a, bf.Budget(a, 0), tickers, "2020-06-01", "2026-12-04",
                                 per_call=10)
    assert [len(c[1]) for c in a.calls] == [10, 2]
    assert es.covered("sentiment") == set(tickers)
    assert len(es.read("sentiment")) == 2


def test_target_tickers_are_common_stocks_ordered_by_dollar_volume(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=5, years=2)
    store = BarStore(d)
    out = bf.target_tickers(store, since="2000-01-01")
    assert out and set(out) <= set(DEMO_TICKERS)
    bars = store._read_table("bars")
    recent = bars.sort_values("date").groupby("ticker").tail(20)
    dv = (recent["close"] * recent["volume"]).groupby(recent["ticker"]).mean()
    assert out == dv.loc[out].sort_values(ascending=False).index.tolist()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_backfill_events.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'backfill_events'`

- [ ] **Step 3: Implement**

```python
# scripts/backfill_events.py
"""One-time backfill of earnings, insider and sentiment history (signal lab Phase 2).

Budgeted and resumable. Before each request it checks what the account has left today
and stops before cutting into `--reserve` (kept for the nightly jobs). Tickers are
recorded as covered only once their whole history is stored, so the next run continues
where this one stopped. Run it again on later days until every table reports complete.

Costs (measured 2026-12-06): earnings calendar 1 call per request (one year per
request), insider 10 per request, sentiment 5 per ticker. A full run is ~85k calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/backfill_events.py \
        [--reserve 20000] [--only earnings,insider,sentiment]
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter          # noqa: E402
from barstore.events.tables import EventStore             # noqa: E402
from barstore.store.barstore import BarStore              # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("backfill_events")

COST = {"earnings": 1, "insider": 10, "sentiment": 5}
EARNINGS_FROM = "2010-01-01"
INSIDER_FROM = "2010-01-01"
SENTIMENT_FROM = "2020-06-01"     # vendor coverage is thin before 2021; 7 months of warm-up
TICKERS_SINCE = "2012-06-01"      # traded inside the lab's 13-year window + warm-up
INSIDER_LIMIT = 1000


class Budget:
    """Spends API calls only while today's usage stays below limit - reserve. Re-reads
    the account's usage every `recheck_every` requests, so other jobs are accounted for."""

    def __init__(self, adapter, reserve: int, recheck_every: int = 100):
        self.adapter, self.reserve, self.recheck_every = adapter, reserve, recheck_every
        self._refresh()

    def _refresh(self) -> None:
        used, limit = self.adapter.api_usage()
        self.left = limit - self.reserve - used
        self._since = 0

    def spend(self, cost: int) -> bool:
        if self._since >= self.recheck_every:
            self._refresh()
        if self.left < cost:
            return False
        self.left -= cost
        self._since += 1
        return True


def target_tickers(store, since: str) -> list[str]:
    """Common stocks with a bar on or after `since`, most traded first (mean dollar volume
    over each ticker's last 20 bars), so an interrupted backfill covers the names that
    matter most."""
    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    bars = store._read_table("bars")[["ticker", "date", "close", "volume"]]
    bars = bars[bars["ticker"].isin(common)]
    last = bars.groupby("ticker")["date"].max()
    keep = set(last[last >= since].index)
    recent = bars[bars["ticker"].isin(keep)].sort_values("date").groupby("ticker").tail(20)
    dv = (recent["close"] * recent["volume"]).groupby(recent["ticker"]).mean()
    return dv.sort_values(ascending=False, kind="stable").index.tolist()


def backfill_earnings(es, adapter, budget, start: str, end: str) -> bool:
    y0, y1 = int(start[:4]), int(end[:4])
    for y in range(y0, y1 + 1):
        a = start if y == y0 else f"{y}-01-01"
        b = end if y == y1 else f"{y}-12-31"
        if not budget.spend(COST["earnings"]):
            return False
        n = es.upsert("earnings", adapter.fetch_earnings_calendar(a, b))
        log.info("earnings %s..%s: %d new rows", a, b, n)
    return True


def _insider_window(adapter, budget, ticker: str, start: str, end: str):
    """All filings for `ticker` in [start, end], halving the window while the vendor's
    1000-row cap truncates it. None when the budget runs out."""
    if not budget.spend(COST["insider"]):
        return None
    df = adapter.fetch_insider(start, end, ticker=ticker, limit=INSIDER_LIMIT)
    if len(df) < INSIDER_LIMIT:
        return [df]
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    if (b - a).days <= 31:
        log.warning("insider %s %s..%s still truncated at %d rows", ticker, start, end, len(df))
        return [df]
    mid = (a + (b - a) / 2).date()
    left = _insider_window(adapter, budget, ticker, start, mid.isoformat())
    if left is None:
        return None
    right = _insider_window(adapter, budget, ticker,
                            (mid + pd.Timedelta(days=1)).isoformat(), end)
    if right is None:
        return None
    return left + right


def _flush(es, name: str, frames: list, done: list) -> None:
    if frames:
        es.upsert(name, pd.concat(frames, ignore_index=True))
    if done:
        es.mark_covered(name, done)
    frames.clear()
    done.clear()


def backfill_insider(es, adapter, budget, tickers, start: str, end: str,
                     batch: int = 100) -> bool:
    covered = es.covered("insider")
    todo = [t for t in tickers if t not in covered]
    frames, done = [], []
    for i, t in enumerate(todo, start=1):
        got = _insider_window(adapter, budget, t, start, end)
        if got is None:
            _flush(es, "insider", frames, done)
            log.info("insider: budget reached after %d of %d tickers", i - 1, len(todo))
            return False
        frames.extend(got)
        done.append(t)
        if len(done) >= batch:
            _flush(es, "insider", frames, done)
            log.info("insider: %d/%d tickers", i, len(todo))
    _flush(es, "insider", frames, done)
    return True


def backfill_sentiment(es, adapter, budget, tickers, start: str, end: str,
                       per_call: int = 10, batch: int = 100) -> bool:
    covered = es.covered("sentiment")
    todo = [t for t in tickers if t not in covered]
    frames, done = [], []
    for i in range(0, len(todo), per_call):
        group = todo[i:i + per_call]
        if not budget.spend(COST["sentiment"] * len(group)):
            _flush(es, "sentiment", frames, done)
            log.info("sentiment: budget reached after %d of %d tickers", i, len(todo))
            return False
        frames.append(adapter.fetch_sentiment(group, start, end))
        done.extend(group)
        if len(done) >= batch:
            _flush(es, "sentiment", frames, done)
            log.info("sentiment: %d/%d tickers", i + len(group), len(todo))
    _flush(es, "sentiment", frames, done)
    return True


def run(data_dir: str, adapter, end: str, reserve: int = 20000,
        only=("earnings", "insider", "sentiment")) -> dict[str, bool]:
    es = EventStore(data_dir)
    budget = Budget(adapter, reserve)
    status: dict[str, bool] = {}
    tickers = None
    if "earnings" in only:
        status["earnings"] = backfill_earnings(es, adapter, budget, EARNINGS_FROM, end)
    if "insider" in only:
        tickers = target_tickers(BarStore(data_dir), TICKERS_SINCE)
        status["insider"] = backfill_insider(es, adapter, budget, tickers, INSIDER_FROM, end)
    if "sentiment" in only:
        store = BarStore(data_dir)
        tickers = target_tickers(store, SENTIMENT_FROM)
        status["sentiment"] = backfill_sentiment(es, adapter, budget, tickers,
                                                 SENTIMENT_FROM, end)
    return status


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    args = sys.argv[1:]
    reserve = int(args[args.index("--reserve") + 1]) if "--reserve" in args else 20000
    only = tuple(args[args.index("--only") + 1].split(",")) if "--only" in args \
        else ("earnings", "insider", "sentiment")
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    end = datetime.now(timezone.utc).date().isoformat()
    status = run(data_dir, EODHDAdapter(api_token=token), end, reserve=reserve, only=only)
    for name, complete in status.items():
        log.info("%s: %s", name, "complete" if complete
                 else "incomplete — budget reached; run again tomorrow")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_backfill_events.py -v`
Expected: 6 PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/backfill_events.py tests/test_backfill_events.py
git commit -m "feat(events): budgeted, resumable backfill of earnings, insider, sentiment"
```

---

### Task 4: Nightly event refresh

**Files:**
- Create: `scripts/update_events.py`
- Modify: `scripts/run_nightly.sh` (add one step after `update_daily.py`)
- Test: `tests/test_update_events.py`

**Interfaces:**
- Consumes: Task 1 adapter methods, Task 2 `EventStore`.
- Produces (module `update_events`):
  - `update_earnings(es, adapter, end: str, days: int = 21) -> int`
  - `update_insider(es, adapter, end: str, days: int = 14) -> int` — market-wide, one request per weekday by transaction date (filings arrive days late, so the trailing window is re-read every night)
  - `update_sentiment(es, adapter, tickers, end: str, days: int = 10, max_calls: int = 15000, per_call: int = 10) -> int`
  - `run(data_dir, adapter, end: str) -> dict[str, int]`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_update_events.py
import logging
import os

import pandas as pd

import update_events as ue
from barstore.events.tables import TABLES, EventStore


class FakeAdapter:
    def __init__(self, insider_n=3):
        self.calls, self.insider_n = [], insider_n

    def fetch_earnings_calendar(self, start, end):
        self.calls.append(("earnings", start, end))
        return pd.DataFrame([["AAA", end, end, "after", 1.0, 0.9]],
                            columns=TABLES["earnings"][0])

    def fetch_insider(self, start, end, ticker=None, limit=1000):
        self.calls.append(("insider", ticker, start, end))
        return pd.DataFrame([["AAA", start, start, str(i), "x", "Officer", "P", float(i), 1.0]
                             for i in range(self.insider_n)], columns=TABLES["insider"][0])

    def fetch_sentiment(self, tickers, start, end):
        self.calls.append(("sentiment", tuple(tickers), start, end))
        return pd.DataFrame([[t, end, 2, 0.3] for t in tickers], columns=TABLES["sentiment"][0])


def test_earnings_reads_a_trailing_window(tmp_path):
    a = FakeAdapter()
    assert ue.update_earnings(EventStore(str(tmp_path)), a, "2026-12-04", days=21) == 1
    assert a.calls == [("earnings", "2026-11-13", "2026-12-04")]


def test_insider_is_market_wide_per_weekday(tmp_path):
    a = FakeAdapter()
    n = ue.update_insider(EventStore(str(tmp_path)), a, "2026-12-04", days=7)
    days = [c[2] for c in a.calls]
    assert days == ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03",
                    "2026-12-04"]
    assert all(c[1] is None and c[2] == c[3] for c in a.calls)
    assert n == 6 * 3


def test_insider_warns_when_a_day_is_truncated(tmp_path, caplog):
    a = FakeAdapter(insider_n=1000)
    with caplog.at_level(logging.WARNING):
        ue.update_insider(EventStore(str(tmp_path)), a, "2026-12-04", days=0)
    assert "truncated" in caplog.text


def test_sentiment_caps_calls_and_batches(tmp_path):
    a = FakeAdapter()
    tickers = [f"T{i}" for i in range(25)]
    n = ue.update_sentiment(EventStore(str(tmp_path)), a, tickers, "2026-12-04",
                            days=10, max_calls=100, per_call=10)
    assert [len(c[1]) for c in a.calls] == [10, 10]       # 100 calls = 20 tickers
    assert a.calls[0][2:] == ("2026-11-24", "2026-12-04")
    assert n == 20


def test_nightly_runs_update_events_after_the_daily_update():
    sh = open(os.path.join(os.path.dirname(ue.__file__), "run_nightly.sh")).read()
    assert "scripts/update_events.py" in sh
    assert sh.index("update_daily.py") < sh.index("update_events.py") \
        < sh.index("precompute_leads.py")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_update_events.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'update_events'`

- [ ] **Step 3: Implement**

```python
# scripts/update_events.py
"""Nightly refresh of the signal-lab event tables (Phase 2).

  * earnings: the trailing 21 days of the calendar (1 call) — late reports and revised
    actuals replace earlier rows.
  * insider: market-wide filings per weekday over the trailing 14 days, by transaction
    date (10 calls each, ~100 a night). Form 4s are filed up to two business days after
    the trade, sometimes later, so recent days are re-read until they settle. The vendor
    caps a response at 1000 rows; a capped day is logged as truncated.
  * sentiment: the trailing 10 days for covered tickers in today's universe, capped at
    EVENTS_SENTIMENT_MAX_CALLS (default 15000; 5 calls per ticker).

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_events.py [END_DATE]
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.adapters.eodhd import EODHDAdapter          # noqa: E402
from barstore.events.tables import EventStore             # noqa: E402
from barstore.store.barstore import BarStore              # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("update_events")
INSIDER_LIMIT = 1000
SENTIMENT_COST = 5


def _back(end: str, days: int) -> str:
    return (pd.Timestamp(end) - pd.Timedelta(days=days)).date().isoformat()


def update_earnings(es, adapter, end: str, days: int = 21) -> int:
    return es.upsert("earnings", adapter.fetch_earnings_calendar(_back(end, days), end))


def update_insider(es, adapter, end: str, days: int = 14) -> int:
    frames = []
    for day in pd.bdate_range(_back(end, days), end).strftime("%Y-%m-%d"):
        df = adapter.fetch_insider(day, day, limit=INSIDER_LIMIT)
        if len(df) >= INSIDER_LIMIT:
            log.warning("insider %s truncated at %d rows (vendor cap)", day, len(df))
        frames.append(df)
    if not frames:
        return 0
    return es.upsert("insider", pd.concat(frames, ignore_index=True))


def update_sentiment(es, adapter, tickers, end: str, days: int = 10,
                     max_calls: int = 15000, per_call: int = 10) -> int:
    tickers = list(tickers)[:max_calls // SENTIMENT_COST]
    frames = [adapter.fetch_sentiment(tickers[i:i + per_call], _back(end, days), end)
              for i in range(0, len(tickers), per_call)]
    if not frames:
        return 0
    return es.upsert("sentiment", pd.concat(frames, ignore_index=True))


def run(data_dir: str, adapter, end: str) -> dict[str, int]:
    es = EventStore(data_dir)
    out: dict[str, int] = {}
    for name, fn in (("earnings", lambda: update_earnings(es, adapter, end)),
                     ("insider", lambda: update_insider(es, adapter, end))):
        try:
            out[name] = fn()
        except Exception as e:                    # noqa: BLE001 — one table, keep going
            log.warning("%s refresh failed: %s", name, e)
    try:
        store = BarStore(data_dir)
        as_of = store.store_meta()["history_range"].split("..")[1]
        live = set(store.universe(as_of, min_price=5.0, min_dollar_volume=1_000_000.0))
        tickers = sorted(es.covered("sentiment") & live)
        cap = int(os.environ.get("EVENTS_SENTIMENT_MAX_CALLS", "15000"))
        out["sentiment"] = update_sentiment(es, adapter, tickers, end, max_calls=cap)
    except Exception as e:                        # noqa: BLE001
        log.warning("sentiment refresh failed: %s", e)
    return out


def main() -> int:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
    token = os.environ.get("EODHD_API_TOKEN", "")
    if not token:
        log.error("EODHD_API_TOKEN not set")
        return 2
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    end = sys.argv[1] if len(sys.argv) > 1 else datetime.now(timezone.utc).date().isoformat()
    out = run(data_dir, EODHDAdapter(api_token=token), end)
    log.info("DONE. new rows: %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

In `scripts/run_nightly.sh`, insert directly after the `update_daily.py` line:

```bash
# signal-lab event data: earnings calendar, insider filings, news sentiment (lab Phase 2)
.venv/bin/python scripts/update_events.py        >> "$LOG" 2>&1
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_update_events.py -v`
Expected: 5 PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/update_events.py scripts/run_nightly.sh tests/test_update_events.py
git commit -m "feat(events): nightly refresh of earnings, insider and sentiment tables"
```

---

### Task 5: Point-in-time mapping and earnings signals

**Files:**
- Create: `src/barstore/lab/event_signals.py`
- Test: `tests/test_lab_event_signals.py`

**Interfaces:**
- Consumes: earnings table columns from Task 2 (`ticker, report_date, period_end, timing, actual, estimate`).
- Produces (later tasks rely on these exact names):
  - `first_session_on_or_after(dates: pd.Series, sessions: np.ndarray) -> pd.Series` (None past the last session)
  - `first_session_after(dates: pd.Series, sessions: np.ndarray) -> pd.Series`
  - `asof_sum(keys: pd.DataFrame, events: pd.DataFrame, lag_days: int = 0) -> np.ndarray` — keys has `ticker, date`; events has `ticker, date, value`; per key, the sum of the ticker's event values dated on or before `key.date - lag_days`.
  - `window_sum(keys, events, days: int) -> np.ndarray` — events in `(t - days, t]`.
  - `sessions_of(bench: pd.DataFrame) -> np.ndarray`
  - `earnings_events(earn: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame` with `ticker, avail, actual, estimate`
  - `add_earnings_signals(p: pd.DataFrame, earn: pd.DataFrame, bench: pd.DataFrame, carry_days: int = 95) -> pd.DataFrame` — adds `eps_surprise`, `eps_surprise_price`, `earnings_reaction`, `days_since_report`. `p` needs `ticker, date, close` (adjusted close, sorted by ticker then date, RangeIndex).
  - `EARNINGS_COLUMNS_OUT = ("eps_surprise", "eps_surprise_price", "earnings_reaction", "days_since_report")`

Definitions (the tests pin these):
- `avail` (the first session a report may be read): the report day itself for a before-market report, the next session for an after-market report **or unknown timing** (the reaction, and the return it is scored with, only exists then). The lab enters at the next open after `avail`.
- `eps_surprise = (actual - estimate) / max(|estimate|, 0.01)`.
- `eps_surprise_price = (actual - estimate) / close on avail` (EPS and the panel's close are both split-adjusted to today).
- `earnings_reaction` = the stock's close-to-close return on `avail` minus SPY's on the same session.
- `days_since_report` = calendar days from `avail` to t.
- All four carry forward from the latest report for `carry_days` (95) calendar days, then NaN.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_lab_event_signals.py
import numpy as np
import pandas as pd
import pytest

from barstore.lab.event_signals import (add_earnings_signals, earnings_events,
                                        first_session_after, first_session_on_or_after,
                                        window_sum)

SESS = pd.bdate_range("2024-01-01", "2024-12-31").strftime("%Y-%m-%d").to_numpy()
EARN_COLS = ["ticker", "report_date", "period_end", "timing", "actual", "estimate"]


def _bench(n=len(SESS)):
    return pd.DataFrame({"date": SESS[:n], "open": 100.0, "close": np.full(n, 100.0)})


def test_session_mapping():
    d = pd.Series(["2024-01-06", "2024-01-08", "2024-12-31", "2025-01-02"])  # Sat, Mon
    assert first_session_on_or_after(d, SESS).tolist() == \
        ["2024-01-08", "2024-01-08", "2024-12-31", None]
    assert first_session_after(d, SESS).tolist() == \
        ["2024-01-08", "2024-01-09", None, None]


def test_window_sum_counts_events_in_the_trailing_calendar_window():
    keys = pd.DataFrame({"ticker": ["A", "A", "A", "B"],
                         "date": ["2024-01-10", "2024-01-16", "2024-01-20", "2024-01-10"]})
    ev = pd.DataFrame({"ticker": ["A", "A", "B"],
                       "date": ["2024-01-10", "2024-01-12", "2024-01-01"],
                       "value": [1.0, 2.0, 5.0]})
    # A@01-10: (01-03, 01-10] -> 1;  A@01-16: (01-09, 01-16] -> 3
    # A@01-20: (01-13, 01-20] -> 0;  B@01-10: (01-03, 01-10] -> 0
    assert window_sum(keys, ev, days=7).tolist() == [1.0, 3.0, 0.0, 0.0]


def test_window_sum_with_no_events_is_zero():
    keys = pd.DataFrame({"ticker": ["A"], "date": ["2024-01-10"]})
    ev = pd.DataFrame(columns=["ticker", "date", "value"])
    assert window_sum(keys, ev, days=7).tolist() == [0.0]


def test_after_market_and_unknown_timing_are_read_the_next_session():
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "after", 1.0, 1.0],
                         ["B", "2024-01-15", "2023-12-31", None, 1.0, 1.0],
                         ["C", "2024-01-15", "2023-12-31", "before", 1.0, 1.0],
                         ["D", "2024-01-13", "2023-12-31", "before", 1.0, 1.0]],  # Saturday
                        columns=EARN_COLS)
    ev = earnings_events(earn, SESS).set_index("ticker")["avail"]
    assert ev.to_dict() == {"A": "2024-01-16", "B": "2024-01-16", "C": "2024-01-15",
                            "D": "2024-01-15"}


def _earnings_panel():
    # SESS[10] = 2024-01-15 (Mon), SESS[11] = 01-16, SESS[29] = 02-09, SESS[30] = 02-12
    close = np.full(len(SESS), 100.0)
    close[11:30] = 110.0
    close[30:] = 99.0
    p = pd.DataFrame({"ticker": "A", "date": SESS, "close": close})
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "after", 1.2, 1.0],
                         ["A", "2024-02-12", "2024-01-31", "before", 0.9, 1.0]],
                        columns=EARN_COLS)
    out = add_earnings_signals(p, earn, _bench()).set_index("date")
    return out


def test_earnings_signals_values_and_no_lookahead():
    out = _earnings_panel()
    # report day of an after-market report: not readable yet
    assert np.isnan(out.loc["2024-01-15", "eps_surprise"])
    r = out.loc["2024-01-16"]
    assert r["eps_surprise"] == pytest.approx(0.2)
    assert r["eps_surprise_price"] == pytest.approx(0.2 / 110.0)
    assert r["earnings_reaction"] == pytest.approx(0.10)
    assert r["days_since_report"] == 0
    assert out.loc["2024-02-09", "days_since_report"] == 24
    assert out.loc["2024-02-09", "eps_surprise"] == pytest.approx(0.2)
    r = out.loc["2024-02-12"]                        # before-market: readable same day
    assert r["eps_surprise"] == pytest.approx(-0.1)
    assert r["earnings_reaction"] == pytest.approx(99.0 / 110.0 - 1.0)


def test_earnings_signals_expire_after_the_carry_window():
    out = _earnings_panel()
    assert out.loc["2024-05-16", "eps_surprise"] == pytest.approx(-0.1)  # 94 days
    assert np.isnan(out.loc["2024-05-20", "eps_surprise"])               # 98 days


def test_tiny_estimates_are_floored():
    p = pd.DataFrame({"ticker": "A", "date": SESS[:5], "close": 10.0})
    earn = pd.DataFrame([["A", "2024-01-02", "2023-12-31", "before", 0.05, 0.0]],
                        columns=EARN_COLS)
    out = add_earnings_signals(p, earn, _bench(5))
    assert out["eps_surprise"].iloc[1] == pytest.approx(5.0)


def test_no_earnings_rows_gives_nan_columns():
    p = pd.DataFrame({"ticker": "A", "date": SESS[:5], "close": 10.0})
    out = add_earnings_signals(p, pd.DataFrame(columns=EARN_COLS), _bench(5))
    assert out["eps_surprise"].isna().all() and "days_since_report" in out
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_lab_event_signals.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.event_signals'`

- [ ] **Step 3: Implement**

```python
# src/barstore/lab/event_signals.py
"""Signals from dated events — earnings, insider filings, news sentiment (signal-lab
spec section 1, Phase 2).

Point-in-time rule: a signal on session t may read only what was public before the
open of t+1, where the lab enters. Every event is mapped to the first session it may
be read on (`avail`), and windows are counted in calendar days ending at t inclusive.

  * Earnings: the report day for a before-market report; the next session for an
    after-market report or unknown timing (the market's reaction, which one signal
    scores, only exists then).
  * Insider: the first session on or after the Form 4 filing date (not the trade date).
  * Sentiment: the first session on or after the news date.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

EARNINGS_CARRY_DAYS = 95
EARNINGS_COLUMNS_OUT = ("eps_surprise", "eps_surprise_price", "earnings_reaction",
                        "days_since_report")


def sessions_of(bench: pd.DataFrame) -> np.ndarray:
    return np.sort(bench["date"].astype(str).unique())


def _map_sessions(dates: pd.Series, sessions: np.ndarray, side: str) -> pd.Series:
    d = dates.astype(str).to_numpy()
    idx = np.searchsorted(sessions, d, side=side)
    ok = idx < len(sessions)
    out = np.full(len(d), None, dtype=object)
    out[ok] = sessions[idx[ok]]
    return pd.Series(out, index=dates.index)


def first_session_on_or_after(dates: pd.Series, sessions: np.ndarray) -> pd.Series:
    return _map_sessions(dates, sessions, "left")


def first_session_after(dates: pd.Series, sessions: np.ndarray) -> pd.Series:
    return _map_sessions(dates, sessions, "right")


def asof_sum(keys: pd.DataFrame, events: pd.DataFrame, lag_days: int = 0) -> np.ndarray:
    """Per key row: sum of the same ticker's event values dated on or before
    key.date - lag_days."""
    if events.empty or keys.empty:
        return np.zeros(len(keys))
    ev = events.groupby(["ticker", "date"], as_index=False)["value"].sum()
    ev["_d"] = pd.to_datetime(ev["date"])
    ev = ev.sort_values("_d", kind="stable")
    ev["_cum"] = ev.groupby("ticker", sort=False)["value"].cumsum()
    k = pd.DataFrame({"ticker": keys["ticker"].to_numpy(),
                      "_d": pd.to_datetime(keys["date"]).to_numpy()
                      - np.timedelta64(lag_days, "D"),
                      "_i": np.arange(len(keys))}).sort_values("_d", kind="stable")
    m = pd.merge_asof(k, ev[["ticker", "_d", "_cum"]], on="_d", by="ticker",
                      direction="backward")
    return m.sort_values("_i")["_cum"].fillna(0.0).to_numpy(dtype="float64")


def window_sum(keys: pd.DataFrame, events: pd.DataFrame, days: int) -> np.ndarray:
    """Per key row: sum of the ticker's event values dated in (t - days, t]."""
    return asof_sum(keys, events, 0) - asof_sum(keys, events, days)


def earnings_events(earn: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    e = earn.dropna(subset=["report_date"])
    if e.empty:
        return pd.DataFrame(columns=["ticker", "avail", "actual", "estimate"])
    before = e["timing"].eq("before").to_numpy()
    on = first_session_on_or_after(e["report_date"], sessions)
    after = first_session_after(e["report_date"], sessions)
    e = e.assign(avail=np.where(before, on, after)).dropna(subset=["avail"])
    e = e.sort_values(["ticker", "avail", "period_end"], kind="stable")
    e = e.drop_duplicates(["ticker", "avail"], keep="last")
    return e[["ticker", "avail", "actual", "estimate"]].reset_index(drop=True)


def add_earnings_signals(p: pd.DataFrame, earn: pd.DataFrame, bench: pd.DataFrame,
                         carry_days: int = EARNINGS_CARRY_DAYS) -> pd.DataFrame:
    sessions = sessions_of(bench)
    ev = earnings_events(earn, sessions)
    if ev.empty:
        for c in EARNINGS_COLUMNS_OUT:
            p[c] = np.nan
        return p
    r = p.groupby("ticker", sort=False)["close"].pct_change()
    spy = bench.drop_duplicates("date").sort_values("date").set_index("date")["close"]
    ar = r - p["date"].map(spy.pct_change())
    react = pd.DataFrame({"ticker": p["ticker"], "avail": p["date"],
                          "_close": p["close"], "_ar": ar})
    ev = ev.merge(react, on=["ticker", "avail"], how="left")
    diff = ev["actual"] - ev["estimate"]
    ev["eps_surprise"] = diff / ev["estimate"].abs().clip(lower=0.01)
    ev["eps_surprise_price"] = diff / ev["_close"]
    ev["earnings_reaction"] = ev["_ar"]
    ev["_d"] = pd.to_datetime(ev["avail"])
    ev["_avail"] = ev["_d"]
    ev = ev.sort_values("_d", kind="stable")
    keys = pd.DataFrame({"ticker": p["ticker"].to_numpy(),
                         "_d": pd.to_datetime(p["date"]).to_numpy(),
                         "_i": np.arange(len(p))}).sort_values("_d", kind="stable")
    m = pd.merge_asof(keys, ev[["ticker", "_d", "_avail", "eps_surprise",
                                "eps_surprise_price", "earnings_reaction"]],
                      on="_d", by="ticker", direction="backward",
                      tolerance=pd.Timedelta(days=carry_days))
    m = m.sort_values("_i")
    for c in ("eps_surprise", "eps_surprise_price", "earnings_reaction"):
        p[c] = m[c].to_numpy(dtype="float64")
    p["days_since_report"] = (m["_d"] - m["_avail"]).dt.days.to_numpy(dtype="float64")
    return p
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_lab_event_signals.py -v`
Expected: 9 PASS

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/event_signals.py tests/test_lab_event_signals.py
git commit -m "feat(lab): point-in-time event mapping and earnings signals"
```

---

### Task 6: Insider and sentiment signals, and `add_event_signals`

**Files:**
- Modify: `src/barstore/lab/event_signals.py`
- Test: `tests/test_lab_event_signals_2.py`

**Interfaces:**
- Consumes: Task 5 helpers (`first_session_on_or_after`, `asof_sum`, `window_sum`, `sessions_of`, `add_earnings_signals`); `raw_dollar_volume_20` from `barstore.lab.price_signals`; `EventStore` from Task 2.
- Produces:
  - `distinct_active(keys, events, days: int) -> np.ndarray` — events has `ticker, owner, date`; per key, the number of distinct owners with an event in `(t - days, t]`.
  - `add_insider_signals(p, ins, bench, covered: set[str]) -> pd.DataFrame` — adds `insider_buyers_30`, `insider_buyers_90`, `insider_net_buy_90`. `p` needs `ticker, date, raw_close, volume`.
  - `add_sentiment_signals(p, sent, bench, covered: set[str], start: str = SENTIMENT_START) -> pd.DataFrame` — adds `news_tone_7d`, `news_attention`.
  - `SENTIMENT_START = "2021-01-01"`
  - `EVENT_COLUMNS: tuple[str, ...]` — all nine output columns.
  - `@dataclass EventTables(earnings, insider, sentiment, insider_covered, sentiment_covered)`
  - `load_event_tables(data_dir: str) -> EventTables | None` — None when none of the three tables exists.
  - `add_event_signals(p, events: EventTables, bench) -> pd.DataFrame`

Definitions (the tests pin these):
- Insider rows are read from the first session on or after `filing_date`; rows without a filing date are dropped. Only codes `P` (purchase) and `S` (sale) count. Dollar value = shares × price (missing price counts 0).
- `insider_buyers_30` / `_90`: distinct `owner_cik` with a purchase in the window.
- `insider_net_buy_90` = (purchases − sales, dollars, 90 days) / (20 × 20-day mean RAW dollar volume) — net buying as a share of about a month's trading; NaN where dollar volume is not available.
- A ticker not in `covered` gets NaN in all three; a covered ticker with no filings gets 0.
- Sentiment: `news_tone_7d` = count-weighted mean tone over the 7-day window, NaN when no articles. `news_attention = log((1 + c7) / (1 + prior × 7/60))`, where `c7` is the 7-day article count and `prior` the count in the 60 days before that window. NaN for uncovered tickers and for dates before `start`. Vendor coverage is too thin before 2021 to rank (AAPL had news on 33 days in 2019), so both columns start at `SENTIMENT_START`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_lab_event_signals_2.py
import math

import numpy as np
import pandas as pd
import pytest

from barstore.events.tables import TABLES, EventStore
from barstore.lab.event_signals import (EVENT_COLUMNS, EventTables, add_event_signals,
                                        add_insider_signals, add_sentiment_signals,
                                        distinct_active, load_event_tables)

SESS = pd.bdate_range("2024-01-01", "2024-03-29").strftime("%Y-%m-%d").to_numpy()
INS_COLS = TABLES["insider"][0]


def _bench():
    return pd.DataFrame({"date": SESS, "open": 100.0, "close": 100.0})


def _panel(tickers=("A", "B", "C")):
    return pd.concat([pd.DataFrame({"ticker": t, "date": SESS, "close": 10.0,
                                    "raw_close": 10.0, "volume": 100_000.0})
                      for t in tickers], ignore_index=True)


def _ins(rows):
    return pd.DataFrame([[t, f, f, o, "x", "Officer", c, sh, px] for t, f, o, c, sh, px in rows],
                        columns=INS_COLS)


def test_distinct_active_merges_overlapping_spans_per_owner():
    keys = pd.DataFrame({"ticker": "A", "date": ["2024-01-04", "2024-01-05", "2024-01-12",
                                                 "2024-02-04", "2024-02-09", "2024-02-10"]})
    ev = pd.DataFrame({"ticker": "A", "owner": ["1", "1", "2"],
                       "date": ["2024-01-05", "2024-01-10", "2024-01-12"]})
    # owner 1 active [01-05, 02-09), owner 2 active [01-12, 02-11)
    assert distinct_active(keys, ev, days=30).tolist() == [0, 1, 2, 2, 1, 1]


def test_insider_signals():
    ins = _ins([("A", "2024-01-05", "1", "P", 10_000, 10.0),
                ("A", "2024-01-10", "1", "P", 5_000, 10.0),
                ("A", "2024-01-20", "2", "P", 1_000, 10.0),      # Saturday -> read Monday 01-22
                ("A", "2024-01-22", "1", "S", 20_000, 10.0),
                ("A", "2024-01-22", "3", "G", 99_000, 10.0)])    # not P/S: ignored
    out = add_insider_signals(_panel(), ins, _bench(), covered={"A", "B"})
    a = out[out["ticker"] == "A"].set_index("date")
    assert a.loc["2024-01-19", "insider_buyers_30"] == 1
    assert a.loc["2024-01-19", "insider_net_buy_90"] == pytest.approx(150_000 / 2e7)
    assert a.loc["2024-01-22", "insider_buyers_30"] == 2
    assert a.loc["2024-01-22", "insider_net_buy_90"] == pytest.approx(-40_000 / 2e7)
    assert a.loc["2024-02-09", "insider_buyers_30"] == 1     # owner 1's last buy left the window
    assert a.loc["2024-02-09", "insider_buyers_90"] == 2
    assert math.isnan(a.loc["2024-01-05", "insider_net_buy_90"])   # < 15 sessions of volume
    b = out[out["ticker"] == "B"]
    assert (b["insider_buyers_90"] == 0).all() and (b["insider_buyers_30"] == 0).all()
    c = out[out["ticker"] == "C"]
    assert c[["insider_buyers_30", "insider_buyers_90", "insider_net_buy_90"]].isna().all().all()


def test_sentiment_signals():
    sent = pd.DataFrame([["A", "2024-01-06", 2, 0.5],       # Saturday -> Monday 01-08
                         ["A", "2024-01-09", 1, -0.4]], columns=TABLES["sentiment"][0])
    out = add_sentiment_signals(_panel(), sent, _bench(), covered={"A", "B"},
                                start="2024-01-03")
    a = out[out["ticker"] == "A"].set_index("date")
    assert a.loc["2024-01-09", "news_tone_7d"] == pytest.approx((2 * 0.5 - 0.4) / 3)
    assert a.loc["2024-01-09", "news_attention"] == pytest.approx(math.log(4.0))
    assert math.isnan(a.loc["2024-01-17", "news_tone_7d"])
    assert a.loc["2024-01-17", "news_attention"] == pytest.approx(math.log(1 / (1 + 3 * 7 / 60)))
    assert math.isnan(a.loc["2024-01-02", "news_attention"])       # before `start`
    b = out[out["ticker"] == "B"].set_index("date")
    assert b.loc["2024-01-17", "news_attention"] == pytest.approx(0.0)
    assert math.isnan(b.loc["2024-01-17", "news_tone_7d"])
    assert out.loc[out["ticker"] == "C", ["news_tone_7d", "news_attention"]].isna().all().all()


def test_load_event_tables(tmp_path):
    assert load_event_tables(str(tmp_path)) is None
    es = EventStore(str(tmp_path))
    es.upsert("insider", _ins([("A", "2024-01-05", "1", "P", 10.0, 1.0)]))
    es.mark_covered("insider", ["A"])
    ev = load_event_tables(str(tmp_path))
    assert len(ev.insider) == 1 and ev.earnings.empty and ev.sentiment.empty
    assert ev.insider_covered == {"A"} and ev.sentiment_covered == set()


def test_add_event_signals_adds_every_column_and_keeps_rows():
    p = _panel()
    ev = EventTables(earnings=pd.DataFrame(columns=TABLES["earnings"][0]),
                     insider=_ins([]), sentiment=pd.DataFrame(columns=TABLES["sentiment"][0]),
                     insider_covered={"A"}, sentiment_covered=set())
    out = add_event_signals(p.copy(), ev, _bench())
    assert len(out) == len(p)
    assert set(EVENT_COLUMNS) <= set(out.columns) and len(EVENT_COLUMNS) == 9
    assert out[["ticker", "date"]].equals(p[["ticker", "date"]])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_lab_event_signals_2.py -v`
Expected: FAIL with `ImportError: cannot import name 'EVENT_COLUMNS'`

- [ ] **Step 3: Implement**

Add to the imports at the top of `src/barstore/lab/event_signals.py`:

```python
from dataclasses import dataclass, field

from barstore.events.tables import TABLES, EventStore
from barstore.lab.price_signals import raw_dollar_volume_20
```

Extend the module docstring's bullet list with:

```
Sentiment before SENTIMENT_START is left NaN: the vendor covers too few names to rank
(AAPL had news on 33 days in 2019, 352 in 2021).
```

Append to the module:

```python
SENTIMENT_START = "2021-01-01"
INSIDER_COLUMNS_OUT = ("insider_buyers_30", "insider_buyers_90", "insider_net_buy_90")
SENTIMENT_COLUMNS_OUT = ("news_tone_7d", "news_attention")
EVENT_COLUMNS: tuple[str, ...] = (EARNINGS_COLUMNS_OUT + INSIDER_COLUMNS_OUT
                                  + SENTIMENT_COLUMNS_OUT)


def distinct_active(keys: pd.DataFrame, events: pd.DataFrame, days: int) -> np.ndarray:
    """Per key row: how many distinct owners of the ticker have an event in
    (t - days, t]. Each event keeps its owner active on [d, d + days); overlapping spans
    of one owner are merged, then active owners = spans started by t - spans ended by t."""
    if events.empty or keys.empty:
        return np.zeros(len(keys))
    e = events[["ticker", "owner", "date"]].drop_duplicates()
    e = e.assign(_d=pd.to_datetime(e["date"])).sort_values(["ticker", "owner", "_d"])
    end = e["_d"] + pd.Timedelta(days=days)
    prev_end = end.groupby([e["ticker"], e["owner"]], sort=False).shift()
    span = (prev_end.isna() | (e["_d"] >= prev_end)).cumsum()
    spans = e.assign(_end=end, _span=span).groupby("_span").agg(
        ticker=("ticker", "first"), start=("_d", "first"), stop=("_end", "last"))
    starts = pd.DataFrame({"ticker": spans["ticker"], "date": spans["start"], "value": 1.0})
    stops = pd.DataFrame({"ticker": spans["ticker"], "date": spans["stop"], "value": 1.0})
    return asof_sum(keys, starts) - asof_sum(keys, stops)


def add_insider_signals(p: pd.DataFrame, ins: pd.DataFrame, bench: pd.DataFrame,
                        covered: set[str]) -> pd.DataFrame:
    sessions = sessions_of(bench)
    i = ins[ins["code"].isin(["P", "S"])].dropna(subset=["filing_date"])
    i = i.assign(date=first_session_on_or_after(i["filing_date"], sessions)) \
        .dropna(subset=["date"])
    value = (i["shares"].astype("float64") * i["price"].astype("float64")).fillna(0.0)
    signed = pd.DataFrame({"ticker": i["ticker"], "date": i["date"],
                           "value": np.where(i["code"] == "P", value, -value)})
    buys = i.loc[i["code"] == "P"].rename(columns={"owner_cik": "owner"})
    keys = p[["ticker", "date"]]
    p["insider_buyers_30"] = distinct_active(keys, buys, 30)
    p["insider_buyers_90"] = distinct_active(keys, buys, 90)
    dv20 = raw_dollar_volume_20(p)
    p["insider_net_buy_90"] = window_sum(keys, signed, 90) / (20.0 * dv20.where(dv20 > 0))
    unknown = ~p["ticker"].isin(covered)
    p.loc[unknown, list(INSIDER_COLUMNS_OUT)] = np.nan
    return p


def add_sentiment_signals(p: pd.DataFrame, sent: pd.DataFrame, bench: pd.DataFrame,
                          covered: set[str], start: str = SENTIMENT_START) -> pd.DataFrame:
    sessions = sessions_of(bench)
    s = sent.assign(date=first_session_on_or_after(sent["date"], sessions)) \
        .dropna(subset=["date"])
    count = pd.DataFrame({"ticker": s["ticker"], "date": s["date"],
                          "value": s["count"].astype("float64")})
    weighted = count.assign(value=count["value"] * s["tone"].astype("float64").fillna(0.0))
    keys = p[["ticker", "date"]]
    c7 = window_sum(keys, count, 7)
    prior = window_sum(keys, count, 67) - c7
    tone = window_sum(keys, weighted, 7) / np.where(c7 > 0, c7, np.nan)
    p["news_tone_7d"] = tone
    p["news_attention"] = np.log((1.0 + c7) / (1.0 + prior * 7.0 / 60.0))
    unknown = ~p["ticker"].isin(covered) | (p["date"] < start)
    p.loc[unknown, list(SENTIMENT_COLUMNS_OUT)] = np.nan
    return p


@dataclass
class EventTables:
    earnings: pd.DataFrame
    insider: pd.DataFrame
    sentiment: pd.DataFrame
    insider_covered: set[str] = field(default_factory=set)
    sentiment_covered: set[str] = field(default_factory=set)


def load_event_tables(data_dir: str) -> EventTables | None:
    es = EventStore(data_dir)
    if not any(es.exists(n) for n in TABLES):
        return None
    return EventTables(earnings=es.read("earnings"), insider=es.read("insider"),
                       sentiment=es.read("sentiment"),
                       insider_covered=es.covered("insider"),
                       sentiment_covered=es.covered("sentiment"))


def add_event_signals(p: pd.DataFrame, events: EventTables,
                      bench: pd.DataFrame) -> pd.DataFrame:
    p = add_earnings_signals(p, events.earnings, bench)
    p = add_insider_signals(p, events.insider, bench, events.insider_covered)
    return add_sentiment_signals(p, events.sentiment, bench, events.sentiment_covered)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_lab_event_signals.py tests/test_lab_event_signals_2.py -v`
Expected: 14 PASS

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/event_signals.py tests/test_lab_event_signals_2.py
git commit -m "feat(lab): insider and news-sentiment signals; add_event_signals"
```

---

### Task 7: Catalog, panel and runner integration

**Files:**
- Modify: `src/barstore/lab/catalog.py`
- Modify: `src/barstore/lab/panel.py` (`build_lab_panel`)
- Modify: `scripts/run_signal_lab.py` (`run`)
- Test: `tests/test_lab_event_integration.py`

**Interfaces:**
- Consumes: `EventTables`, `load_event_tables`, `add_event_signals`, `EVENT_COLUMNS` (Task 6); `EventStore` (Task 2).
- Produces:
  - `catalog.EVENT_SIGNAL_NAMES: tuple[str, ...]` (12 names), `catalog.full_registry() -> Registry` (Phase-1 signals + the 12). `default_registry()` is unchanged (still the 39 price signals).
  - `build_lab_panel(bars, bench, columns, horizons=ALL_HORIZONS, min_price=5.0, min_dollar_volume=1e6, chunk=500, keep_from=None, events: EventTables | None = None)`
  - `run_signal_lab.run(...)`: uses `full_registry()` and the event tables when `load_event_tables(data_dir)` is not None; otherwise `default_registry()` as before.

Event signals (name, column, orientation, family, rationale):

| name | column | orient | family | rationale |
|---|---|---|---|---|
| earnings_surprise | eps_surprise | +1 | earnings | post-earnings drift (Bernard & Thomas 1989) |
| earnings_surprise_vs_price | eps_surprise_price | +1 | earnings | surprise scaled by price (SUE variant) |
| earnings_reaction | earnings_reaction | +1 | earnings | announcement-return drift (Chan, Jegadeesh & Lakonishok 1996) |
| insider_buying_30d | insider_buyers_30 | +1 | insider | insider purchases predict returns (Lakonishok & Lee 2001) |
| insider_buying_90d | insider_buyers_90 | +1 | insider | clustered insider buying |
| insider_net_buying | insider_net_buy_90 | +1 | insider | net open-market purchases vs trading volume |
| late_in_quarter / fresh_report | days_since_report | +1 / -1 | earnings | earnings-announcement premium (Frazzini & Lamont 2007) vs fresh-news drift |
| tone_continuation / tone_reversal | news_tone_7d | +1 / -1 | sentiment | news tone: underreaction (Tetlock 2007) or overreaction |
| attention_continuation / attention_reversal | news_attention | +1 / -1 | sentiment | attention spike: momentum or attention-driven overpricing (Barber & Odean 2008) |

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_lab_event_integration.py
import numpy as np
import pandas as pd

import run_signal_lab
from barstore.events.tables import TABLES, EventStore
from barstore.lab.catalog import EVENT_SIGNAL_NAMES, default_registry, full_registry
from barstore.lab.event_signals import EVENT_COLUMNS, load_event_tables
from barstore.lab.panel import build_lab_panel, load_adjusted_bars
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


def test_full_registry_adds_twelve_event_signals():
    base, full = default_registry(), full_registry()
    assert len(full) == len(base) + 12 == len(base) + len(EVENT_SIGNAL_NAMES)
    fams = {full.get(n).family for n in EVENT_SIGNAL_NAMES}
    assert fams == {"earnings", "insider", "sentiment"}
    assert set(EVENT_COLUMNS) <= set(full.columns())
    assert full.get("fresh_report").orientation == -1
    assert full.get("insider_net_buying").column == "insider_net_buy_90"


def _demo_with_events(tmp_path):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=3, years=3)
    store = BarStore(d)
    dates = sorted(store._read_table("bars")["date"].unique())
    rng = np.random.default_rng(0)
    earn = [[t, dates[i], dates[i], "before", float(rng.normal()), 0.5]
            for t in DEMO_TICKERS for i in range(70, len(dates), 63)]
    ins = [[t, dates[i], dates[i], str(k), "x", "Officer", "P", 100.0, 10.0]
           for k, t in enumerate(DEMO_TICKERS[:3]) for i in range(80, len(dates), 40)]
    es = EventStore(d)
    es.upsert("earnings", pd.DataFrame(earn, columns=TABLES["earnings"][0]))
    es.upsert("insider", pd.DataFrame(ins, columns=TABLES["insider"][0]))
    es.mark_covered("insider", DEMO_TICKERS)
    return d, store, dates


def test_build_lab_panel_carries_event_columns(tmp_path):
    d, store, dates = _demo_with_events(tmp_path)
    end = dates[-1]
    bars = load_adjusted_bars(store, DEMO_TICKERS, "0000-01-01", end)
    bench = store.benchmark("0000-01-01", end, as_of=end)
    panel = build_lab_panel(bars, bench, full_registry().columns(), min_price=1.0,
                            min_dollar_volume=0.0, events=load_event_tables(d))
    assert panel["eps_surprise"].notna().any()
    assert (panel["insider_buyers_90"] > 0).any()
    assert panel["news_tone_7d"].isna().all()          # no sentiment table


def test_run_scores_event_signals_when_tables_exist(tmp_path):
    d, _, _ = _demo_with_events(tmp_path)
    out = run_signal_lab.run(d, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None)
    res = out["results"]
    assert len(res) == len(full_registry()) * 12
    assert {"earnings_surprise", "insider_net_buying"} <= set(res["signal"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_lab_event_integration.py -v`
Expected: FAIL with `ImportError: cannot import name 'EVENT_SIGNAL_NAMES'`

- [ ] **Step 3: Implement**

In `src/barstore/lab/catalog.py`, replace the module docstring's first sentence with "The signal catalog: Phase-1 price/volume, lottery and liquidity signals (`default_registry`), plus Phase-2 earnings, insider and sentiment signals (`full_registry`), each with a declared orientation and the reason." Then append:

```python
# Phase 2 — event signals (columns from barstore.lab.event_signals)
_EVENT_ONE_WAY = [
    ("earnings_surprise", "eps_surprise", 1, "earnings",
     "post-earnings drift (Bernard & Thomas 1989)"),
    ("earnings_surprise_vs_price", "eps_surprise_price", 1, "earnings",
     "surprise scaled by price (SUE variant)"),
    ("earnings_reaction", "earnings_reaction", 1, "earnings",
     "announcement-return drift (Chan, Jegadeesh & Lakonishok 1996)"),
    ("insider_buying_30d", "insider_buyers_30", 1, "insider",
     "insider purchases predict returns (Lakonishok & Lee 2001)"),
    ("insider_buying_90d", "insider_buyers_90", 1, "insider", "clustered insider buying"),
    ("insider_net_buying", "insider_net_buy_90", 1, "insider",
     "net open-market purchases vs trading volume"),
]
# column -> (name if +1, name if -1, family, rationale)
_EVENT_BOTH_WAYS = {
    "days_since_report": ("late_in_quarter", "fresh_report", "earnings",
                          "earnings-announcement premium (Frazzini & Lamont 2007) vs "
                          "fresh-news drift"),
    "news_tone_7d": ("tone_continuation", "tone_reversal", "sentiment",
                     "news tone: underreaction (Tetlock 2007) or overreaction"),
    "news_attention": ("attention_continuation", "attention_reversal", "sentiment",
                       "attention spike: momentum or attention-driven overpricing "
                       "(Barber & Odean 2008)"),
}
EVENT_SIGNAL_NAMES: tuple[str, ...] = (
    tuple(n for n, *_ in _EVENT_ONE_WAY)
    + tuple(x for up, down, *_ in _EVENT_BOTH_WAYS.values() for x in (up, down)))


def full_registry() -> Registry:
    """Phase-1 signals plus the Phase-2 event signals."""
    reg = default_registry()
    for name, column, orientation, family, why in _EVENT_ONE_WAY:
        reg.register(Signal(name=name, family=family, orientation=orientation,
                            column=column, rationale=why))
    for column, (up, down, family, why) in _EVENT_BOTH_WAYS.items():
        reg.register(Signal(name=up, family=family, orientation=1, column=column,
                            rationale=why + " (higher is better)"))
        reg.register(Signal(name=down, family=family, orientation=-1, column=column,
                            rationale=why + " (lower is better)"))
    return reg
```

In `src/barstore/lab/panel.py`:
- add import `from barstore.lab.event_signals import EventTables, add_event_signals`
- add parameter `events: EventTables | None = None` at the end of `build_lab_panel`'s signature, and extend its docstring with: "`events`: earnings / insider / sentiment tables; when given, the event signal columns are added per chunk (barstore.lab.event_signals)."
- directly after `p = add_lab_signals(p, bench)` insert:

```python
        if events is not None:
            p = add_event_signals(p, events, bench)
```

In `scripts/run_signal_lab.py`:
- imports: `from barstore.lab.catalog import default_registry, full_registry` and `from barstore.lab.event_signals import load_event_tables`
- replace `reg = default_registry()` with:

```python
    events = load_event_tables(data_dir)
    if events is None:
        reg = default_registry()
        progress("no event tables — price signals only (run scripts/backfill_events.py)")
    else:
        reg = full_registry()
        progress(f"event tables: {len(events.earnings):,} earnings, "
                 f"{len(events.insider):,} insider ({len(events.insider_covered):,} tickers), "
                 f"{len(events.sentiment):,} sentiment ({len(events.sentiment_covered):,} tickers)")
```
- pass `events=events` to `build_lab_panel(...)`.
- update the module docstring line "No API calls." to "No API calls; reads the event tables when they exist."

- [ ] **Step 4: Run the full suite**

Run: `.venv/bin/python -m pytest -q`
Expected: all PASS (965 before this plan + the new tests). `tests/test_run_signal_lab.py::test_run_end_to_end_on_the_demo_store` still expects `len(default_registry()) * 12` because the demo store has no event tables.

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/catalog.py src/barstore/lab/panel.py scripts/run_signal_lab.py \
        tests/test_lab_event_integration.py
git commit -m "feat(lab): score earnings, insider and sentiment signals in the lab run"
```

---

### Task 8: Backfill, re-run, record (controller-run — real data and API quota)

This task runs against the real `data/` directory in the main checkout, after the branch is merged, and spends API quota. It is executed by the controller, not dispatched.

- [ ] **Step 1: Backfill.** From `/Users/ranakhan/ClaudeCodeTest/Agentic_Trading`:

```bash
set -a; source .env; set +a
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/backfill_events.py --reserve 20000
```

Expected: `earnings: complete` (~17 calls). Insider (~55k calls) and sentiment (~28k) complete on the same day only if quota allows; otherwise the log says `incomplete — budget reached; run again tomorrow`. Re-run on following days until all three report complete. Do not run the lab on partial insider/sentiment coverage: an uncovered ticker reads as NaN, so a partial run would score only the most liquid names.

- [ ] **Step 2: Sanity-check the tables.**

```bash
.venv/bin/python - <<'EOF'
import pandas as pd, json
for n in ("earnings", "insider", "sentiment"):
    df = pd.read_parquet(f"data/{n}.parquet")
    print(n, len(df), df["ticker"].nunique())
cov = json.load(open("data/events_coverage.json"))
print({k: len(v) for k, v in cov.items()})
e = pd.read_parquet("data/earnings.parquet")
print(e.assign(y=e.report_date.str[:4]).groupby("y").size().tail(17))
EOF
```

Expected: earnings rows in every year 2010-2026, insider covering ~5,000+ tickers, sentiment ~4,000+ tickers.

- [ ] **Step 3: Smoke run, then full run.**

```bash
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_signal_lab.py --years 3 --limit 300
BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_signal_lab.py --years 13
```

Expected: the smoke run logs the event-table line and finishes; the full run produces 612 tests (51 signals × 6 buckets × 2 sides) and `data/lab/runs/<date>.md`. Record runtime and peak memory (`/usr/bin/time -l`).

- [ ] **Step 4: Record the run** in `docs/DECISIONS.md` as a new dated entry: evidence (tests, dates, tickers, runtime), what passed per bucket and side, what did not (with near misses), consequences for Phase 3. Note that sentiment signals are judged on ~6 years (2021+), so buckets 6-7 cannot pass them by the history guard. Commit:

```bash
git add docs/DECISIONS.md
git commit -m "docs: signal lab Phase 2 run — earnings, insider, sentiment"
```
