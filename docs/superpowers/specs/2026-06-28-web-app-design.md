# Web App (sub-project 9) — Design Spec

**Date:** 2026-06-28
**Status:** Approved (brainstorm complete)
**Goal:** A web UI to *see what the engine produces*. Runs the real, deterministic
engine on a synthetic demo dataset so the whole pipeline is visible and clickable
today — fully decoupled from the pending EODHD / vendor-data decision.

## Context

The engine (`src/barstore/`) is complete and tested (131 tests green): data layer,
strategy framework, backtester, ranking, risk, scorecard, daily report, paper trade.
There is no UI and the data store is empty. This sub-project adds the UI and a
synthetic dataset to drive it. The engine is **not modified**.

## Decisions (from brainstorm)

- **Data:** synthetic demo dataset; the real engine runs on it.
- **Stack:** FastAPI backend (thin) + React/Vite/TypeScript/Tailwind frontend.
- **Pages:** Today, Backtest, Scorecard, Paper, Strategies (all five).
- **Interactivity:** live engine, on-demand (pick dates/params, run backtests).

## Architecture

The engine stays untouched. The web app is a separate layer that imports it. Swapping
synthetic → real data later is just re-pointing `data_dir`.

```
Agentic_Trading/
  src/barstore/            engine, UNCHANGED
  webapp/
    backend/
      app.py               FastAPI app + routes (thin)
      service.py           engine wrappers
      demo_data.py         synthetic dataset generator
      schemas.py           Pydantic request/response models
      tests/               pytest + FastAPI TestClient
    frontend/              Vite + React + TS + Tailwind
  scripts/seed_demo.py     one command to build the synthetic store
```

**Data flow:** React → FastAPI route → `service.py` (constructs engine objects, calls
them) → dataclass `.to_dict()` → JSON → React renders. The backend holds no business
logic of its own; it is an adapter over the engine. Because the engine is
deterministic, "live on-demand" is calling it per request, with light in-memory
memoization on identical inputs.

## Synthetic data layer

`demo_data.py` generates a realistic fake dataset and writes it through the **same
`BarStore` write path a real ingest uses** (so it also validates the store):

- ~10 tickers + SPY benchmark; ~2 years of daily bars via seeded geometric Brownian
  motion (fixed seed → reproducible), with varied drift/volatility so rankings differ.
- A few corporate actions (one split, some dividends) so the adjustment engine runs.
- Writes bars, corporate actions, securities, benchmark, and store metadata; the
  existing `QualityValidator` marks it usable.
- Sets `survivorship_biased: true` (no synthetic delistings), so the UI demonstrates
  the honest warning banner.

`scripts/seed_demo.py` runs it into `./data`.

## Backend API

Thin routes over `service.py`:

| Method | Endpoint | Purpose |
|---|---|---|
| GET  | `/api/meta` | Store metadata: date range, vendor, benchmark, `survivorship_biased` |
| GET  | `/api/dates` | Available trading dates (Today date-picker) |
| GET  | `/api/strategies` | Registered strategies + params |
| GET  | `/api/today?as_of=&account_value=` | `ReportBuilder.build` → `DailyReport.to_dict()` |
| POST | `/api/backtest` | `{strategy, params, start, end, account_value}` → equity curve, drawdown, costs, scorecard (+ optional walk-forward/sensitivity) |
| GET  | `/api/scorecard?...` | Scorecard metrics + benchmark verdict vs SPY |
| GET  | `/api/paper/journal` | Paper-trade journal rows |
| POST | `/api/paper/record?as_of=` | Record that day's recommendations into the journal |
| GET  | `/api/paper/livescorecard` | Live scorecard (divergence) + per-rec outcomes |

Requests/responses typed with Pydantic (`schemas.py`).

## Frontend pages

Persistent left sidebar: Today / Backtest / Scorecard / Paper / Strategies.
Charts via Recharts. design-guide skill applied for spacing/typography/color.

- **Today** (flagship): green summary banner, survivorship warning chip when set,
  **master–detail** — ranked table left (rank·ticker·dir·score·size·stop), click a row
  → sticky right panel with strategy contribution breakdown (bar), stop, $size, recent
  return. Date-picker drives `as_of`.
- **Backtest:** form (strategy + params + date range + account value) → equity curve +
  drawdown chart, transaction-cost summary, resulting scorecard; walk-forward/
  sensitivity collapsible.
- **Scorecard:** metric cards (Sharpe, max drawdown, round-trips, CAGR) + benchmark
  verdict vs SPY stated plainly.
- **Paper:** journal table, "Record today" action, live scorecard divergence + outcomes.
- **Strategies:** cards — each registered strategy, description, tunable params.

Every page has explicit loading, error, and empty states.

## Error handling

`service.py` validates inputs (date in range, known strategy, sane params) and raises
typed errors → FastAPI maps to `422` (bad input) / `500` (engine failure) with a
structured `{error, detail}` body. Frontend shows a banner/toast and never renders
against partial data.

## Testing

- **Backend — TDD, thorough.** pytest fixture builds a tiny synthetic store; tests
  cover `service.py` wrappers and every endpoint via FastAPI `TestClient` (happy path +
  validation errors).
- **Frontend — light.** A Playwright smoke test loads each page against the running
  backend + synthetic data and asserts key elements render. No component-unit testing.

## Definition of done

`seed_demo.py` populates the store, backend tests green, and all five nav pages load
with real engine output, clickable in the browser.

## Out of scope (YAGNI)

Auth, persistence beyond the parquet store, real-time streaming, multi-user, deploying
to a server. This is a local viewer for a single user.
