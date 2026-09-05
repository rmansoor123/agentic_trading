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

> **Every model decision — thresholds, factors, weights — is logged with its evidence
> in [`docs/DECISIONS.md`](docs/DECISIONS.md). Read that first to know WHY a number is
> what it is. This file says what exists; that one says what we measured.**

## Session state (2026-09-05)

Data current through **2026-09-04**. 104 live leads. Ledger: 672 journaled over 6 dates.
687 tests. Nightly runs weekdays 06:00 PT and keeps journaling and stamping on its own.

**Research page (`/research`)** — ask about any symbol and get every setup gate with
that name's actual value, its rank in each composite model, trade levels when it
qualifies, and how those setups have performed in the ledger. **On demand only**: a test
asserts a report writes nothing and does not change the lead count, because reports
generated in bulk would become a second unvalidated lead list.

**The number that matters: bucket 4 expectancy +0.207R** on 1,153 resolved leads across
2 years (Jul 2024 - Jun 2026), at the CURRENT configuration. Near the ~+0.2R a desk
wants, and at settings that were not tuned — the construction parameters are flat, so
the edge is in the setup rather than in fitting.

**Two changes proposed and both reverted today.** A stop-width change validated on 6
months (train +0.145 / test +0.141) was overturned by 2 years, where the curve is flat
from 0.75 to 2.5 ATR. A parameter sweep found nothing stable: every parameter showed the
same ~0.18R train/test gap, which was a regime difference, not a parameter effect.

Standing rule added: **a train/test split inside one market period is not sufficient.**
Prefer a longer sample over a cleaner split.

**Open, unchanged:** buckets 5-7 cannot be historically validated (fundamentals are a
current snapshot); buckets 0-1 produce nothing (`level` fires on every watchlist name
within 40 seconds of connecting, never tested from 09:30); nothing is sized
(`leads.risk.account_equity` is null); `/` still serves the legacy composite.

## Evidence ledger armed (2026-08-30) — the clock is running

`scripts/update_ledger.py` runs nightly after `precompute_leads`. **116 leads journaled
as of 2026-08-28**, 0 outcomes so far (no forward bars yet — correct, not a bug).

| when | what you will have |
|---|---|
| next session | first outcomes on bucket-2 leads (1-3 day horizon) |
| ~1 week | first closed trades, early hit rates |
| ~1 month | bucket-level expectancy worth reading |
| ~1 quarter | 63-day horizon filled, decay curves meaningful |

Check with `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/update_ledger.py` — it
prints expectancy by bucket and return by horizon once trades close.

**What the 2026-08-30 methodology work established.** Factor ICs are 0.005-0.023 with
ICIR ~0.1, well below the 0.02-0.05 / 0.5 references. Sector+size neutralisation made
things WORSE (helped 3 of 12 factors) — the signal is largely a sector/size effect.
Regime conditioning looked transformative in-sample and kept exactly ONE of four factors
under walk-forward, with the other three deriving the OPPOSITE sign out of sample. Two
changes shipped that day were reverted the same day by their own validation.

The lesson worth carrying: in-sample structure is easy to find, intuitively compelling,
and mostly spurious. Nothing ships now without a purged split.

## Horizon-bucket lead platform (2026-08-24) — where to pick up

Leads are now generated **per holding horizon**, nightly, and surfaced at `/horizons`.
A glossary of everything that goes into them is at `/glossary`.

**Architecture** — `src/barstore/horizons.py` is the single source of truth: 8 buckets
with their holding window (trading days, half-open), method, engine, stop band and
required metrics. The nightly derives its work from it, so adding a metric to a Horizon
is enough to get it computed. `metrics.py` computes 51 metrics for ~1,905 gated names in
~28s; `leads.py` turns them into trades (entry/stop/target/R:R/size), gates on R:R and a
per-sector cap, and writes `leads_by_bucket.parquet`.

| bucket | holding | method | state |
|---|---|---|---|
| 0 scalp / 1 day trade | intraday | setup | blocked on 1-min ingest + tick capture |
| 2 overnight | 1-3d | setup | live — oversold_bounce, strong_close_continuation |
| 3 micro_swing | 3-10d | setup | live — pullback_in_uptrend |
| 4 swing | 10-30d | setup | live — momentum_continuation, base_breakout |
| 5-7 position/extended/investment | 30d-6mo+ | composite | live — rank-normalised, sector-neutral |

**What is validated.** Thresholds were calibrated in-sample and then tested with a
PURGED walk-forward (`walkforward.py`, `scripts/validate_setups.py`). Fold-to-fold
threshold consistency is the trustworthy stability signal, not the neighbour-shape
measure. Survived out of sample: `volume_dryup <= 0.60` (5/5 folds) and bucket-2
`rsi <= 25` (5/5 folds). Did NOT survive: `range_contraction` (flips between opposite
extremes by regime), bucket-3 `rsi` (no edge, spread of 35), and `pct_52w` (every fold
preferred LOW values, contradicting base_breakout's gate). All recorded in `config.yaml`.

**Honest state.** Hit rates sit at 51-52% against a ~51% baseline. Two gates are
validated; the rest are unproven or contradicted. The platform is a good laboratory
that has run one honest experiment.

**Next, in order:**
1. **Factor evaluation suite** — IC, ICIR, decay by horizon, factor correlation. The
   open gap. Bucket 5 has seven momentum-family factors that may be one factor counted
   seven times; equal-weighting them silently triples momentum.
2. **Multiple-testing discipline** — ~30 sweeps were run; the bar should rise with the
   number of looks.
3. **Position sizing** — set `leads.risk.account_equity` in config.yaml and leads carry
   share counts and dollar risk. One value, currently null.
4. **Nightly timing** — the job starts 06:00 PT and takes ~63 min, finishing 10:12 ET,
   i.e. 42 minutes AFTER the open. Almost all of it is the legacy `refresh_report.py`
   and `precompute_scored_leads.py`; the new metrics+leads path takes 31 seconds.
   Retiring the legacy path fixes the timing and removes the old scorer.
5. **`/` still serves the OLD composite.** The landing page is the broken scorer;
   horizon leads live at `/horizons`. Kept deliberately for now.
6. `run_weekly.sh` exists but is **not scheduled** — fundamentals never auto-refresh.
7. Buckets 5-7 use a current fundamentals snapshot, so they cannot be historically
   validated; forward tracking is the honest route for them.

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
