# Per-Stock Indicator System — Design Spec

**Date:** 2026-08-22
**Status:** In review (brainstorm complete)
**Goal:** For any stock, compute a broad panel of **technical, fundamental, and
relative-strength indicators**, classify each as **bullish / bearish / neutral**
(transparent, config-driven thresholds), and surface them two ways: a **per-stock
analysis page** and **screening the universe by indicator flags**.

## Context
The EOD engine, screener, and real-time intraday leads are live on real data. We store
64 yr of bars and a fundamentals snapshot (4 fields). This adds an indicator layer that
answers "what's firing on this stock?" and "which stocks have these signals?" — all
computed from data we already have or already pay for (EODHD All-In-One).

## Decisions (from brainstorm)
- **Families (all four):** technical trend/momentum, technical volatility/volume,
  fundamental, relative strength & analyst.
- **Surfaces (both):** per-stock report + universe screening by indicator flags.
- **Flag model:** each indicator = value + **bullish/bearish/neutral** (config
  thresholds); "flagged" = non-neutral; per-stock **tally** (counts). No composite score.
- **Precompute + cache:** build a `ticker × indicator` table nightly; serve/screen from it.

## Architecture — precompute a table, serve + screen from cache
```
nightly (after the bar update):
  for every ticker: compute all indicators (bars + stored fundamentals) + classify flags
  -> data/indicators.parquet   (ticker, indicator, category, value, flag) long form

serving:
  per-stock report  -> that ticker's rows (instant)
  screening         -> filter the table by flags (instant)
```
Pure indicator math in `src/barstore/indicators/` (no web/IO, unit-tested on crafted
series); precompute + API + UI in `webapp/`.

## Components
| # | File | Responsibility |
|---|---|---|
| 1 | `src/barstore/adapters/eodhd.py` + `store/schema.py` | expand fundamentals fields (below) |
| 2 | `src/barstore/indicators/technical.py` | RSI, MACD, Bollinger, MA-cross, ADX, ATR, Stochastic, OBV, 52-wk position, momentum — pure funcs on a price df |
| 3 | `src/barstore/indicators/relative.py` | relative strength vs S&P + vs sector peers |
| 4 | `src/barstore/indicators/flags.py` | the catalog: each indicator = {name, category, compute(), classify()->flag} using config thresholds |
| 5 | `src/barstore/indicators/report.py` | `analyze(ctx) -> {indicators:[{name,category,value,flag}], tally}` |
| 6 | `webapp/backend/indicators_service.py` | precompute `indicators.parquet`; `analyze(ticker)`; `screen(flag filters)`; `catalog()` |
| 7 | `webapp/backend/app.py` | `/api/indicators/{ticker}`, `/api/indicators/screen`, `/api/indicators/catalog` |
| 8 | `webapp/frontend/src/pages/Analyze.tsx` | search ticker → indicator panel by category + tally; flag-screening controls |
| 9 | `config.yaml` `indicators:` block | all flag thresholds (single source of truth) |

## Fundamentals expansion (store these; EODHD All-In-One already returns them)
Add columns to `securities`: `pe` (Highlights.PERatio), `peg` (PEGRatio),
`pb` (Valuation.PriceBookMRQ), `ps` (Valuation.PriceSalesTTM),
`ev_ebitda` (Valuation.EnterpriseValueEbitda), `profit_margin` (Highlights.ProfitMargin),
`roe` (Highlights.ReturnOnEquityTTM), `dividend_yield` (Highlights.DividendYield),
`eps` (Highlights.EarningsShare), `eps_est_next_year` (Highlights.EPSEstimateNextYear),
`analyst_target` (Highlights.WallStreetTargetPrice). All nullable floats (0/None when
absent). `EODHDAdapter.fetch_metadata` returns them; `ingest_fundamentals` (only-missing)
writes them; existing securities writers/fixtures updated for the new columns.

## Indicator catalog & flags (defaults; tunable in `indicators:`)
**Technical trend/momentum:** MA-cross 50/200 (50>200 bull), MACD hist (>0 bull),
RSI14 (<30 bull / >70 bear), ADX14+dir (>25 & >50MA bull / >25 & <50MA bear),
momentum 63d ROC (>+10% bull / <−10% bear).
**Technical volatility/volume:** Bollinger 20/2σ %B (<lower bull / >upper bear),
Stochastic 14/3 (<20 bull / >80 bear), 52-wk position (>0.85 bull / <0.15 bear),
OBV slope (rising bull / falling bear), ATR% (**context only** — vol regime, not counted).
**Fundamental:** P/E (<15 bull / >30 bear), PEG (<1 / >2), P/B (<1 / >5), P/S (<2 / >10),
EV/EBITDA (<10 / >20), profit margin (>15% / <0), ROE (>15% / <0),
dividend yield (>3% bull), EPS growth est (>10% / <0).
**Relative & analyst:** RS vs S&P 63d (>0 bull / <0 bear), RS vs sector peers
(>0 / <0), analyst target upside (>+15% bull / <−5% bear).
Per stock: **tally** = counts of bullish / bearish / neutral.

## API
- `GET /api/indicators/{ticker}` → `{ticker, as_of, tally, indicators:[{name,category,value,flag}]}`
- `GET /api/indicators/screen?flags=rsi:bullish,ma_cross:bullish&…` → tickers matching ALL
  requested indicator=flag pairs (+ optional min bullish/bearish counts) → list with tally.
- `GET /api/indicators/catalog` → indicator names, categories, descriptions, thresholds.

## UI — "Analyze" page (new sidebar entry)
- **Search** any ticker → panel grouped by category (Trend/Momentum, Volatility/Volume,
  Fundamental, Relative & Analyst); each row: indicator · value · flag chip
  (green/red/grey); header shows the **tally**.
- **Screen** controls: pick indicator+flag conditions (e.g. RSI bullish AND MA-cross
  bullish AND P/E bullish) → matching tickers table (with each name's tally); row → its panel.

## Maintenance
- **Nightly** (existing launchd 6 AM, after the bar update): recompute
  `indicators.parquet` from fresh bars + current fundamentals. Free (no API calls).
- **Weekly** (new scheduled job): refresh fundamentals (the 10×-cost endpoint,
  only-missing/rolling) so valuation fields stay fresh; then indicators recompute picks
  them up on the next nightly run.

## Error handling
- Ticker not found / insufficient history → per-indicator value null + flag "neutral"
  (n/a); report still returns with whatever computed. Screening skips nulls for a
  requested flag. Missing fundamentals → those fundamental flags neutral (n/a).

## Testing
- **Engine (TDD, deterministic):** each technical function on a crafted price series
  (known RSI/MACD/etc.); `classify()` thresholds (bullish/bearish/neutral boundaries);
  relative-strength vs a stub benchmark/peers; `analyze()` assembles panel + tally.
- **Backend:** precompute builds the table on the demo store; `analyze(ticker)` shape;
  `screen()` filters correctly; catalog endpoint.
- **Frontend:** Playwright smoke — search a ticker → panel + tally render; apply a flag
  screen → results update.

## Out of scope (v2 / later)
- **Sector-relative valuation** (P/E vs sector median) — v1 uses absolute bands.
- **Historical/point-in-time indicators** (indicators as-of past dates) — v1 is current.
- Additional indicators (Ichimoku, CCI, Williams %R, etc.) — the catalog is extensible.
- A weighted composite signal score — deliberately excluded (transparency).

## Open decisions (confirm at review)
1. **Momentum/RS window:** propose **63 trading days (~3 mo)**.
2. **New "Analyze" page** vs folding into the screener: propose a **dedicated Analyze page**
   (cleaner for a full per-stock panel) with flag-screening on it.
