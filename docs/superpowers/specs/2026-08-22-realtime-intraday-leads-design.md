# Real-Time Intraday Leads (Sub-project 10) — Design Spec

**Date:** 2026-08-22
**Status:** In review (brainstorm complete)
**Goal:** Stream real-time prices for a focused daily watchlist and surface **intraday
leads** (alerts) the moment they trigger — human-reviewed, deterministic, and
budget-safe — while keeping the system's core principles (no LLM in the decision path,
human-in-the-loop, auditable).

## Context
The EOD engine + professional screener are live on real data and self-update nightly.
This adds the *intraday* layer: during the trading day, watch the day's best candidates
tick-by-tick and alert on notable events. Real-time comes via EODHD's **WebSocket**
(streaming, not per-tick metered against the 100k/day REST quota), so frequency is
tick-level and cost is bounded by the ~50-symbols-per-connection limit — hence a
watchlist funnel.

## Decisions (from brainstorm)
- **Lead triggers (all four):** daily entry/stop/target cross, opening-range breakout,
  VWAP/momentum, volume surge.
- **Watchlist:** auto-seed from the daily screener's top-N BUYs, with manual add/remove;
  capped at the connection limit (~50).
- **Feed:** a single interface with **ReplayFeed** (replays stored bars as ticks — for
  off-hours dev/test/demo) and **LiveFeed** (EODHD WebSocket).
- **Transport to browser:** Server-Sent Events (one-way push).
- **Storage:** transient intraday state (memory + on-disk day buffer) → **human-gated
  EOD purge**; the **leads journal is permanent** (audit/accuracy record).
- **Accuracy evaluator for intraday leads is out of scope (v2).**

## Architecture — feed abstraction, one pipeline
Everything downstream is identical whether ticks come from the live market or a replay:
```
IntradayFeed (yields ticks {ticker, ts, price, volume})
├── ReplayFeed → replays recent stored bars at a configurable speed (off-hours)
└── LiveFeed   → EODHD WebSocket (subscribe to watchlist, real-time push)

feed → IntradayState (per ticker) → Signals (4) → Lead → journal + SSE push + UI
```
**Pure domain logic in `src/barstore/intraday/`** (feed/state/signals/leads) — no web
infra, unit-tested deterministically via ReplayFeed. **Live service + SSE + UI in
`webapp/`** (mirrors the screener split).

## Components
| # | File | Responsibility |
|---|---|---|
| 1 | `src/barstore/intraday/feed.py` | `IntradayFeed` interface, `ReplayFeed`, `LiveFeed` (WebSocket) |
| 2 | `src/barstore/intraday/state.py` | per-ticker rolling state: 1-min bars, running VWAP, opening range, day volume, last price |
| 3 | `src/barstore/intraday/signals.py` | 4 pluggable signals; each `(state, context) -> Lead | None` with dedup |
| 4 | `src/barstore/intraday/leads.py` | `Lead` dataclass + `IntradayLeadJournal` (permanent parquet append) |
| 5 | `webapp/backend/intraday_service.py` | `IntradayService`: lifecycle, background asyncio task, watchlist, SSE pub/sub, purge |
| 6 | `webapp/backend/app.py` (routes) | `/api/intraday/{start,stop,status,watchlist,leads,stream,purge}` |
| 7 | `webapp/frontend/src/pages/Live.tsx` + components | control bar, live watchlist, live leads feed, purge |

## Signals (params from `config.yaml` `intraday:` block; defaults shown)
Each fires once per distinct condition/day (re-arming where noted). A `Lead` carries a
`snapshot` (VWAP, OR levels, day volume, daily levels) for audit + later evaluation.

- **LevelCross** — uses the ticker's daily **entry/stop/target** (from the cached daily
  report). Fires on cross of entry (setup), stop (risk), or target. Once per level.
- **OpeningRangeBreakout** — captures high/low of the first `opening_range_minutes: 30`.
  After the window, fires on break **above OR-high** (long) / **below OR-low** (short).
  Once per side.
- **VWAPMomentum** — running VWAP = Σ(price·vol)/Σ(vol). Fires on VWAP **reclaim**
  (below→above) / **loss** (above→below), or an intraday move ≥ `momentum_pct: 0.03`.
  Re-arms on state flip.
- **VolumeSurge** — today's volume pace vs the ticker's trailing avg daily volume (from
  the store). Fires when pace ≥ `volume_surge_mult: 2.0`× normal. Once/day (re-arm hourly).

## Storage & purge
```
1. In-memory intraday state    per-ticker, rebuilt each session
2. data/intraday/<date>.parquet the day's 1-min watchlist bars (context/charts)  ← PURGED
3. data/intraday_leads.parquet  every lead + snapshot                            ← PERMANENT
```
- **`purge` is human-gated:** deletes `data/intraday/<date>.parquet` + clears memory on
  explicit request. **Never** auto-runs; **never** touches the EOD store, benchmark, or
  the leads journal.

## Live service & transport
- `IntradayService` runs one asyncio background task consuming the feed; per tick it
  updates state, runs the 4 signals, and for each `Lead` appends to the journal + pushes
  to all SSE subscriber queues + updates the live price.
- **Controls:** `start(source, watchlist?)` (seeds watchlist from screener top-N when
  omitted), `stop()`, `set_watchlist(add/remove)`, `purge_today()`, `status()`.
- **SSE** (`GET /api/intraday/stream`): `StreamingResponse` async-generator per
  subscriber, fed by an `asyncio.Queue`; emits `{"type":"lead"|"price", ...}`.
- New dependency: **`websockets`** (LiveFeed only), added to the `web` extra. ReplayFeed
  and everything else need nothing new.

## UI — new "Live" page (added to sidebar)
- **Control bar:** Start/Stop, source toggle (Replay/Live), status pill.
- **Watchlist panel:** streamed names with live price / %chg / VWAP / day-volume;
  auto-seeded from the screener; add/remove for manual override.
- **Live leads feed:** reverse-chronological, new leads pop in via SSE (ticker · time ·
  signal badge · direction · plain-language detail), color-coded.
- **Purge button:** "Purge today's intraday cache" (with confirm).
- Client uses `EventSource`; `lead` events prepend to the feed, `price` events update rows.

## Error handling
- Feed disconnect (LiveFeed) → log + auto-reconnect with backoff; SSE clients stay open.
- Bad/malformed tick → skipped, isolated (never kills the stream).
- Start when already running → no-op with current status. Purge with nothing to purge → ok.
- Off market hours, LiveFeed yields nothing (expected); ReplayFeed always works.

## Testing
- **Domain (TDD, deterministic via ReplayFeed):** VWAP/opening-range/day-volume math;
  each signal fed a crafted tick sequence asserts the correct lead fires **and dedups**;
  journal append/persist.
- **Backend:** start/stop/status; watchlist seed + manual override; a replay run produces
  leads; **purge deletes the day buffer but keeps the journal**.
- **Frontend:** Playwright smoke in **replay mode** (runs any time) — start → watchlist
  renders → a lead appears → purge works.

## Out of scope (v2 / later)
- Intraday **outcome evaluator** (did the leads work?) — logged now, evaluated later
  (edge track).
- Streaming **>50 symbols** (multiple WebSocket connections).
- Auto start/stop on a market-hours schedule (v1 is manual start/stop; replay always on).
- Intraday charts beyond live price (the buffer supports them later).

## Open decisions (confirm at review)
1. **Watchlist size** default (top-N): propose **25** (well under the ~50 cap, focused).
2. **Replay speed** default for demos: propose **60× real-time** (a day replays in minutes).
