# Agentic Trading — Roadmap

A deterministic, human-in-the-loop quant recommendation system. Two invariants hold
across everything below: **human-in-the-loop** (it recommends; it never auto-trades)
and **deterministic & auditable** (no LLM in the decision path — all signals come from
transparent algorithm/model code; same data + config → identical output).

## Status snapshot (2026-08)
- ✅ Engine (8 sub-projects): data layer, strategy framework, backtester, ranking,
  risk, scorecard, daily report, paper-trade — 162 tests green.
- ✅ Web app (5 pages) — currently on synthetic demo data.
- ✅ **Real historical data ingested** — 8,324 tickers, 22.3M daily bars, ~64 yr
  (1962→2026), splits/dividends, SPY benchmark; in `./data_full` (not yet swapped in).
- ✅ Store read-path perf pass — `universe()` 90s → ~1s.
- ⏸️ **Backtesting paused** by user (accuracy testing deferred); Backtest/Scorecard pages gated on the full dataset.
- ✅ **Data current + self-updating** — bulk-EOD daily updater + nightly launchd (weekday 6 AM).
- ✅ **Real-time intraday leads (sub-project 10) BUILT** — feed abstraction (ReplayFeed + EODHD WebSocket), 4 signals, permanent leads journal, SSE Live page, human-gated purge. Verified end-to-end in **replay**; **live WebSocket confirmation pending a weekday market session**.
- ✅ **Per-stock indicator system (sub-project 11) BUILT** — ~22 technical/fundamental/relative indicators per ticker, each flagged bullish/bearish/neutral via config thresholds (`indicators:` block), no composite score. Pure math in `src/barstore/indicators/` (technical, relative, flags catalog + `analyze`), precomputed to `data/indicators.parquet` by `IndicatorsService`, served via `/api/indicators/{ticker}|/screen|/catalog`, and surfaced on a new **Analyze** page (per-stock panel + tally + flag screening). Expanded stored fundamentals (pe/peg/pb/ps/ev_ebitda/profit_margin/roe/dividend_yield/eps/eps_est_next_year/analyst_target). Nightly precompute wired into `run_nightly.sh`; budget-bounded **weekly fundamentals refresh** (`run_weekly.sh` + launchd). Verified end-to-end on real data (technical/relative fire; fundamentals populate after the first weekly refresh).

## Build sequence (each step is greenlit and built one at a time)

1. **Cached daily leads on real data** — precompute the daily report as a batch,
   cache it, serve instantly; swap real data into the app. *(next)*
2. **Gate the backtest/scorecard pages** — mark "pending on full dataset" so nothing
   hangs while backtest perf is paused.
3. **Daily updater + scheduler** — fetch the latest EOD each evening, append, re-run
   precompute → fresh leads every morning, automatically.
4. **Design sub-project 10: real-time / intraday leads** (brainstorm → spec).
5. **Build real-time / intraday leads** —
   5a. WebSocket client (stream EODHD real-time for a watchlist)
   5b. Watchlist funnel (daily report → today's candidates → stream just those)
   5c. Intraday signals + **leads journal** (every lead logged, for accuracy)
   5d. End-of-day **human-gated purge** of the transient intraday cache (leads kept)
   5e. Live-leads UI
6. **Accuracy foundation** *(when backtesting un-pauses)* — see the two hard
   prerequisites below.
7. **Live trading / execution** *(eventual)* — broker integration (e.g. Alpaca),
   order management, reconciliation; leads stay human-approved.

## Signal & model research — the edge track (DO NOT LOSE THIS)

The current 3 baselines (MA-crossover, mean-reversion, momentum) are **textbook
placeholders, not proven edge** — they exist to exercise the pipeline and set a
benchmark. Real value comes from better signals/models, *validated honestly*. Menu,
roughly increasing sophistication:

1. **Richer technical signals** — RSI, MACD, Bollinger, breakouts, ATR-based stops,
   volatility-regime filters. Cheap and transparent; crowded/weak edge.
2. **Cross-sectional factor models** — combine momentum (12-1), low-volatility,
   quality, value, size into a composite rank. Bread-and-butter quant equity.
   *Value/quality need fundamentals (EODHD All-In-One $99/mo).*
3. **Statistical arbitrage** — cointegration / pairs / mean-reversion baskets.
4. **Machine learning** (roadmap REQ-4.2/4.3, leakage-controlled) — engineered
   features → model (e.g. gradient-boosted trees) → predict forward return / up-
   probability → rank. Powerful but treacherous (leakage, overfitting, regime shift).
5. **Meta-labeling / regime filters** — only act on signals in favorable conditions.

**Non-negotiable guardrails for this track** (they're what keep it honest):
- **Walk-forward out-of-sample validation** — never in-sample fit; the walk-forward
  harness already exists to validate every model candidate.
- **Honest scorecard** — net-of-cost metrics + the brutal vs-SPY verdict; a model
  earns its place only by beating buy-and-hold after costs and risk.
- **Survivorship-free data** — add delisted/dead tickers before trusting any
  historical result (survivors-only backtests are systematically optimistic).
- **Backtest performance** — vectorize the signal/report layer so iterating on models
  is fast (today a 64-yr backtest is hours). Prereq to real research.
- **Determinism preserved** — models are code, versioned and reproducible; no LLM in
  the pick.

Intraday leads (step 5) use **timescale-appropriate algos** — VWAP deviation, opening-
range breakouts, intraday momentum/reversal, volume spikes — same framework, different
signals.

## The honest north star
Everything above the "edge track" is building the *lab*. The actual experiment —
*do the signals have durable edge?* — is answered only by the edge track + its
guardrails. Don't stack real-time or live-execution layers on signals whose edge is
unproven.
