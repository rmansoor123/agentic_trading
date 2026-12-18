# Intraday strategy lab — design (2026-12-17)

**Question:** do any of seven intraday strategies make money on the 46-name live watchlist,
out of sample, by the same strict standard the daily signal lab uses?

**Data:** `data/intraday_hist/<TICKER>.parquet` — EODHD 1-minute bars, Dec 2021 – Dec 2026,
including pre/post market. Bars are labelled by their **start** minute (the 09:30 bar holds
the opening auction; verified against the daily open). Timestamps are UTC epoch seconds and
are converted to America/New_York with DST, so the regular session is bars 09:30–15:59 ET
(390 bars) in both summer and winter. The vendor's intraday prices are **not split-adjusted**:
prices before each split ex-date in `data/corporate_actions.parquet` are divided by the split
ratio (volume multiplied). Dividends are not adjusted (a few bps on ex-dates).

Day hygiene: a session is kept only if it has ≥ 300 of its 390 regular bars and a 09:30 bar
(drops half-days and broken days). Missing minutes carry the last close forward with zero
volume. Previous close = the prior session's last regular bar close (half-days included).
Session "close" for exits = the 15:59 bar's close.

## Simulation rules (all strategies)

* A signal uses only bars that have **closed**; entry is the **next bar's open**. Signals
  defined on the opening print (gap) therefore enter at 09:31.
* Exits: stop / target / time or the session close. No overnight unless the strategy says so
  (#7's next-close variant). A bar touching both stop and target counts as the **stop**.
  A stop gapped through fills at the bar open.
* Returns in bps of entry (side-signed); R = return ÷ (|entry − stop| ÷ entry) where a stop
  exists. No costs or sizing (out of scope by the user's standing instruction).

## Pre-registered grids (fixed before the first run)

| # | Strategy | Grid (combos) |
|---|---|---|
| 1 | Opening-range breakout: first close outside the OR (long above / short below) before 15:00; stop = other side of OR | OR {5, 15, 30} min × OR relative volume {any, ≥ 1.5× its 20-day same-minute average} × exit {close, 2R target} = 12 |
| 2 | Gap fade / gap-and-go: gap = 09:30 open vs prior close | \|gap\| {1–2%, 2–4%, > 4%} × mode {fade, go} × confirm {none → enter 09:31; 15-min → enter 09:45 only if the first 15 min moved the strategy's way} = 12; exit close |
| 3 | VWAP: *reclaim* = close back across VWAP after ≥ N bars on the other side (trade the cross); *reject* = after ≥ N bars on one side, a bar touches VWAP and closes back (trade away from VWAP). First event 10:00–15:00 | pattern {reclaim, reject} × N {15, 30, 60} × stop {none, 0.5 × daily ATR14} = 12; exit close |
| 4 | Stock vs its sector/theme ETF: spread = stock return − ETF return since prior close, at time T | T {10:00, 10:30, 12:00} × \|spread\| ≥ {1%, 2%} × mode {continue: long leader / short laggard, revert: the opposite} = 12; exit close |
| 5 | Lead-lag: leader's last-N-minute return (if \|r\| ≥ θ) → trade the follower the same way for the next N minutes, non-overlapping blocks 09:45–15:30 | direction {mega → index: MAGS/SMH/NVDA → SPY/QQQ; index → mega: SPY/QQQ → MAGS/SMH/NVDA} × N {5, 15} × θ {0.10%, 0.25%} = 8 |
| 6 | Intraday momentum (Gao-Han-Li-Zhou): sign of prior close → 10:00 return predicts 15:30 → close | \|r1\| ≥ {0, 0.5%, 1%} × universe {ETFs, stocks} × also require 15:00–15:30 to agree {no, yes} = 12 |
| 7 | Entry timing for reversal shorts after a big up day (prior day ≥ X × ATR14) | X {1.5, 2.5} × entry {09:31 open, first VWAP loss after 09:45, first close below the 15-min OR low} × exit {close, next session close} = 12 |

Sector map for #4 (stocks only): NVDA, AVGO, MU, TSM, SNDK → SMH; AAPL, MSFT, ORCL → XLK;
AMZN, TSLA → XLY; META, GOOG → XLC; BA, BE → XLI (Bloom Energy is GICS Industrials);
BTI → XLP; SPCX, ANT → QQQ (short histories, no clean sector ETF).

## Evaluation (lab discipline)

* **Train** Dec 2021 – Dec 2024: the only period used to choose each strategy's combo
  (highest day-aggregated t among combos with ≥ 60 trading days of trades).
* **Test** Jan 2025 – Dec 2026: untouched; the verdict reads only the train-chosen combo.
  Every combo's test numbers are reported too, for transparency.
* **t** is on day-aggregated returns: per trading day the mean trade return, then
  mean ÷ (sd ÷ √days) — trades on the same day are correlated, so trades are not counted
  as independent.
* **Pass** (all required, test period): t ≥ 3; mean > 0 on SPY-up days and on SPY-down days;
  positive in ≥ 3 of the 4 test half-years; and beats its baseline — the same ticker, side,
  entry minute and exit minute taken on every day of the period (the signal's unconditional
  twin). Trades/day is reported so it's clear how often each fires.

## Build

`src/barstore/intraday_lab/` — `data.py` (load + DST + split adjust → per-ticker session
arrays), `sim.py` (one-trade simulator), `strategies.py` (7 generators), `evaluate.py`
(stats, selection, verdict), `report.py` (markdown). `scripts/run_intraday_lab.py`
(`--strategies`, `--names`) writes `data/intraday_lab/runs/<date>.md` and
`<date>_trades.parquet`. Deterministic; no LLM anywhere.

Tests: DST session slicing (winter and summer 09:30 = bar 0), no-lookahead (signal at bar t
enters at t+1 open), stop-before-target on an ambiguous bar, day-aggregated t, train/test
split, split adjustment.
