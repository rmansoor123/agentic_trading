# Idea book — the user's own short-term trade ideas, tracked automatically

**Status:** approved 2026-12-06. Replaces the "Opp Leads" sheet of `Opportunity List.xlsx`.

## Purpose

A personal log of quick short-term trade ideas: the user enters a ticker, long or
short, and a bucket; the system records an entry price and measures how the idea did
at fixed checkpoints. It is a record of the user's ideas over time, not a comparison
with system leads.

## Decisions

| Topic | Decision |
|---|---|
| Measurement | Fixed checkpoints at 1, 2, 3, 5, 10 trading days. No exits to record. |
| Entry price | Logged before 09:30 ET on a session -> that day's open. Logged during or after the session -> that day's close. Logged on a non-session day -> next session's open. Excel imports use the close of the listed date. |
| Direction | Returns are signed: a short whose stock falls 2% scores +2%. Win = signed return > 0. |
| Benchmark | SPY return over the same window; `excess` = signed return - SPY return x direction sign. |
| Options buckets | Tracked on the underlying (Call Options = long, Put Options = short) until options data exists. |
| Buckets | Fid Cust, Fid Port, Trending, Speculative, Call Options, Put Options, Potential WL, IPOs, 1-3 % Swing Opp, Core positions. Editable from the page. |
| Validation | Ticker must have bars in the store. |
| Storage | `data/ideas.duckdb` (embedded database, short-lived connections so the nightly job and the web app never hold a lock at the same time). |

## Excel import (`Opp Leads` sheet, Aug 10 - Sep 23 2026)

- Layout: one block of rows per bucket (label in column A), one column per date (header row 29), tickers in the cells.
- Every daily listing is an idea (a ticker listed three days running = three ideas). The page offers a "first mention only" view.
- `Fid` -> `Fid Port`. `Trading Ideas` (empty) is skipped. Put Options are short; every other bucket long.
- `A/B/C` cells -> one idea per ticker. `GOOG/L` -> GOOG, GOOGL. Case is normalised. A parenthetical (`NKE (exp 1-2%)`) becomes the note.
- Unresolvable cells (`My stocks`, `AMC - Z`, `SAP??`, `RAM??`, tickers with no stored bars) are skipped and listed in the import report.
- Idempotent: an idea is keyed on (source, entry_date, bucket, ticker).

## Components

1. `src/barstore/ideas.py` — pure: entry-date resolution, checkpoint returns, scorecard stats.
2. `webapp/backend/ideas_service.py` — DuckDB schema and I/O; add / list / delete ideas, buckets, stamp outcomes, scorecard.
3. API — `GET/POST /api/ideas`, `DELETE /api/ideas/{id}`, `GET /api/ideas/scorecard`, `GET/POST /api/ideas/buckets`.
4. `scripts/import_opportunity_list.py` — the Excel importer with a skip report.
5. `scripts/update_ideas.py` — nightly outcome stamping, after the bar update in `run_nightly.sh`.
6. `/ideas` page — quick entry bar, scorecard (bucket x checkpoint: count, win rate, average return, average vs SPY; every listing / first mention toggle), filterable idea list.

## Tables

```
buckets(name PK, sort_order, active)
ideas(id PK, ticker, direction, bucket, entry_date, entry_basis, note, source, source_key UNIQUE, logged_at)
idea_outcomes(idea_id PK, entry_px, ret_1d..ret_10d, spy_1d..spy_10d, excess_1d..excess_10d, updated_at)
```

Returns are stored signed by direction; SPY returns are stored raw.
