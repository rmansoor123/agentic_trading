# Data Layer (`BarStore`) — Design Spec

**Date:** 2026-06-18
**Status:** Approved (design); pending implementation plan
**Sub-project:** 1 of N — the data foundation for the Quantitative Trading Recommendation System
**Source requirements:** Section 1 (DATA-1.1 … DATA-1.14) of the system requirements, plus the cross-cutting principles (human-in-the-loop, deterministic & reproducible, point-in-time correctness).

---

## 1. Context & roadmap

This is the **first sub-project** of a larger quantitative trading recommendation system. The system runs deterministic trading strategies over an equities data store and recommends ranked, risk-adjusted buy/sell signals to a human, who decides and executes. The system never auto-trades.

The full build order (each its own spec → plan → build cycle):

1. **Data layer / `BarStore`** ← *this spec*
2. Strategy interface + 3 baseline strategies
3. Backtesting engine (point-in-time, costs/slippage, walk-forward, sensitivity)
4. Model & ranking layer (composite scoring, optional ML)
5. Risk module (sizing, stops, drawdown breaker, concentration/correlation)
6. Performance evaluation + benchmark scorecard
7. Daily recommendation report
8. Paper-trade mode + live scorecard

The data layer is **not** a throwaway first step — it is the load-bearing foundation, deliberately shaped by what all seven downstream phases will demand of it (see §9).

### Key decisions (locked during brainstorming)

| Decision | Choice | Rationale |
|---|---|---|
| Data vendor | **EODHD** (prices, corporate actions, fundamentals, sector/industry) | Production-grade official API; cleanest *upgrade path* — survivorship-free data is a plan bump on the same vendor, not a re-integration. Pre-satisfies DATA-1.9 and optional DATA-1.14. |
| Universe list | **NASDAQ Trader symbol directory** (`nasdaqlisted.txt` + `otherlisted.txt`) | Free, official, daily list of all current NYSE/NASDAQ/AMEX listings. |
| Survivorship | **Survivors-only for Phase 0**, loudly flagged, schema upgradeable to delisted later | Accepted compromise per REQ-5.4. Current-tickers-only is survivorship-biased by construction; flagged and reversible. |
| Storage engine | **DuckDB + Parquet** | Columnar analytical scans match the backtest-heavy workload; embedded, reproducible, fast over 30M+ bars. Not a regression — the right tool, a step up in fitness from a row-store for this workload. |
| Language | **Python 3.12** | EODHD Python client; pandas/numpy/scikit-learn live downstream. |

> ⚠️ **SURVIVORSHIP-BIASED (Phase 0).** The universe contains only currently-listed names. Backtests run on this store will be optimistically biased and must be stamped accordingly. This is enforced via `store_meta.survivorship_biased = TRUE` and surfaced on every query.

---

## 2. Scope

**In scope:**
- Build the current US universe (NYSE/NASDAQ/AMEX) from the NASDAQ Trader directory.
- Ingest 15–20 yr daily OHLCV + adjusted close + splits/dividends + sector/industry from EODHD, behind a swappable adapter.
- Store raw **and** adjusted-on-demand series in DuckDB/Parquet, with provenance tags.
- A data-quality validation gate (DATA-1.11) that must pass before the store is usable.
- A point-in-time `BarStore` query API — the single interface every downstream sub-project reads through.
- A `SURVIVORSHIP-BIASED` flag in store metadata, surfaced on every query (REQ-5.4).

**Explicitly NOT in this sub-project:** strategies, signals, backtesting, ML, risk, reporting, live trading. Also out: actual delisted-name history (schema *supports* it; data not acquired yet).

---

## 3. Architecture

A linear pipeline of small, independently-testable units, each behind a clean interface:

```
NASDAQ Trader dir ──▶ [UniverseBuilder] ──▶ universe list
                                                  │
                  EODHD API ──▶ [DataSourceAdapter] ──┤  (swappable: EODHD today, vendor X later)
                                                  ▼
                                          [Ingestor] ── raw bars + corp actions + metadata
                                                  ▼
                                          [AdjustmentEngine] ── builds point-in-time adjusted series
                                                  ▼
                                          [QualityValidator] ── GATE: refuses bad data (DATA-1.11)
                                                  ▼
                                    DuckDB + Parquet  ◀── [BarStore write]
                                                  ▼
                                       [BarStore query API]  ◀── every downstream sub-project reads here
```

- **`DataSourceAdapter`** — the only component that knows about EODHD. Swapping vendors = a new adapter, nothing else changes (REQ-2.2 adapter discipline applied to data). A future **live-feed adapter** serves `current_snapshot` for live mode (REQ-8.1).
- **`QualityValidator`** is a hard gate, not a warning — the store will not serve data that fails (DATA-1.11 "refuses to run").
- **`BarStore`** exposes only point-in-time-safe queries, so downstream code physically cannot ask for data that leaks the future.

---

## 4. Data schema

Stored as Parquet tables, queried via DuckDB. Designed so the *delisted* upgrade later needs **zero schema changes** — the tables already have the columns; they are simply empty of delisted rows today.

- **`bars`** — one row per (ticker, date): `date, open, high, low, close, volume` (**raw, unadjusted**) + `source`, `ingested_at`. Raw only — adjustments are derived, never baked in (DATA-1.7, "never double-adjust").
- **`corporate_actions`** — `ticker, ex_date, type {split|dividend}, value` (split ratio or cash dividend). Separate and queryable (DATA-1.5).
- **`delistings`** — `ticker, delist_date, reason, final_value`. **Empty today**, present for the upgrade (DATA-1.5).
- **`securities`** — reference metadata: `ticker, name, exchange, type {common|ETF}, sector, industry, first_date, last_date, is_active` (DATA-1.9).
- **`benchmark`** — SPY total-return series, same shape as `bars` (DATA-1.10).
- **`store_meta`** — single row of provenance/state: `universe_asof, history_range, survivorship_biased = TRUE, last_validated_at, vendor` (DATA-1.13 + the REQ-5.4 flag).

Average daily dollar volume (DATA-1.8) is **computed point-in-time at query time** from raw price × raw volume — never stored as a frozen number, so it is always correct as-of any date.

---

## 5. Point-in-time adjustment mechanics (make-or-break)

The rule (DATA-1.6): *a query as-of date T must return prices adjusted using only splits/dividends known on-or-before T* — never the fully-adjusted series computed with today's knowledge.

**Mechanism:** store **raw prices forever** plus a table of corporate actions with ex-dates. The `AdjustmentEngine` computes adjusted prices **on demand, relative to an as-of date**, applying only actions with `ex_date ≤ as_of`:

- A backtest standing at 2015 sees prices adjusted for splits up to 2015 — *not* a 2020 split that had not yet happened.
- "Today's" fully-adjusted series is simply the special case `as_of = today`.

This makes look-ahead-via-adjustment **structurally impossible**: the adjusted series does not exist as stored data — it is always reconstructed for a specific as-of point. Both raw and adjusted are available (DATA-1.7): signals/returns use adjusted, liquidity filters use raw dollar volume.

---

## 6. `BarStore` query API surface

The single contract every downstream sub-project codes against. Defining rule: **`as_of` is a required, explicit parameter on every history-returning method** — no way to call the API and accidentally get future-leaking data. In live mode, `as_of` defaults to today.

```
universe(as_of, min_price=None, min_dollar_volume=None)  → tickers tradeable as-of that date
history(ticker, start, end, as_of, adjusted=True)        → point-in-time OHLCV DataFrame
bar(ticker, date, as_of)                                 → single point-in-time bar
dollar_volume(ticker, as_of, window=20)                  → ADV, computed as-of (DATA-1.8)
corporate_actions(ticker, as_of)                         → splits/divs known by as_of
metadata(ticker)                                         → sector/industry/type (DATA-1.9)
benchmark(start, end, as_of)                             → SPY series (DATA-1.10)
current_snapshot(tickers)                                → live prices, live mode (REQ-8.1)
store_meta()  /  is_survivorship_biased()                → provenance + the REQ-5.4 flag
```

`is_survivorship_biased()` returns `True` today, and `store_meta()` carries the warning — so the future backtester/reporter can stamp every output automatically without threading the flag through by hand.

---

## 7. Quality-validation gate (DATA-1.11)

A hard gate that runs after ingestion. The store is only marked usable (`store_meta.last_validated_at` set) if it passes. `BarStore` **refuses to serve** unvalidated data — "refuses to run", enforced in code.

**Checks:**
- Trading-calendar consistency against the official NYSE calendar (`pandas-market-calendars`).
- No missing trading days (gaps flagged).
- No zero/negative prices.
- OHLC sanity (`high ≥ low`; high/low bracket open/close).
- Bad-tick / outlier detection (extreme single-day moves not explained by a corporate action).
- Non-negative volume.
- Mixed-source ranges flagged (DATA-1.13).

**Per-ticker quarantine (default):** a name that fails is flagged and excluded with a reason in the validation report, rather than failing the entire ingest — one bad ticker does not block thousands of good ones. Thresholds configurable.

---

## 8. Stack, structure & testing

**Stack:** Python 3.12 · EODHD (`requests`/client) · `pandas`/`numpy` · DuckDB + `pyarrow`/Parquet · `pandas-market-calendars` · `pytest`. Config in a single `config.yaml` (vendor, paths, history depth, validation thresholds, filters) — no magic numbers in code (REQ-2.4 spirit).

**Structure:** small, single-purpose modules behind interfaces:
```
adapters/   # EODHD adapter + the DataSourceAdapter interface (+ future live-feed adapter)
ingest/     # UniverseBuilder, Ingestor
adjust/     # AdjustmentEngine (point-in-time)
validate/   # QualityValidator (the gate)
store/      # BarStore (write + query API)
config/     # config.yaml loader
cli         # run ingest / validate / inspect
```

**Testing:** each unit tested in isolation. The point-in-time adjustment and the validation gate get the heaviest coverage (golden-case fixtures — a known 2:1 split, a known dividend — asserting the as-of reconstruction is exact). A small synthetic fixture dataset so tests never hit the live EODHD API.

---

## 9. How the foundation serves downstream phases

| Downstream phase | What the data layer provides |
|---|---|
| Strategies / signals | Point-in-time history windows per ticker via `BarStore.history(..., as_of)`. |
| Backtesting | Point-in-time guarantees + survivorship flag + clean trading calendar built into the store, so the backtester cannot accidentally cheat. |
| ML | Adjusted point-in-time series + clean calendar → leak-free features and walk-forward splits. |
| Risk | Volatility inputs, average dollar volume (DATA-1.8), sector/industry (DATA-1.9) for correlation grouping. |
| Reporting | Benchmark series (SPY) + current-price snapshot as first-class. |
| Live / signal mode | Same `BarStore` interface serves historical bars **and** a live snapshot — live feed is just another adapter (REQ-8.1), avoiding backtest-vs-live drift. |

---

## 10. Out of scope / deferred

- Delisted-name history (survivorship-free universe) — schema-ready, data not acquired. Upgrade = EODHD plan bump + flip the flag.
- Point-in-time fundamentals (DATA-1.14) — only when value/quality factors are added downstream.
- Intraday data, options data — out of scope for the system entirely (Phase 2+ / never per requirements).
- Everything in build-order steps 2–8 — separate sub-projects.

---

## 11. Open items to confirm before/at implementation

- Exact EODHD plan tier and confirmed current pricing (live lookup was deferred during brainstorming).
- History depth target: minimum 15 yr, target 20 yr (DATA-1.2) — set in `config.yaml`.
- Whether to store the full universe (~6,000+ names) or pre-filter at ingest by a minimum liquidity threshold. *Recommended: store broad, filter at query time via `universe(...)`.*
