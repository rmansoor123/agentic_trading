# Professional Leads View — Design Spec

**Date:** 2026-08-17
**Status:** In review (brainstorm complete)
**Goal:** Turn the rudimentary Today page into a **professional leads screener** for
traders: fundamentals-aware screening (market cap, sector), rich per-lead metrics, a
**deterministic rationale** for every signal, and actionable trade levels
(entry/stop/target). Built on the precompute-and-cache architecture already in place.

## Context
The daily report works on real data (8,324 tickers, 64 yr) and is precomputed + cached
for instant serving. But it's a flat ranked list: 0–200 raw scores, 0.0% weights (all
2,190 buys diluted), blank sector, no market cap, no "why." This spec makes it
professional-grade. Prerequisite: **EODHD All-In-One ($99.99)** upgrade for fundamentals.

## Requirements (from brainstorm)
- **Screening** by: market cap (from/to + presets), sector/industry, direction &
  conviction, liquidity & price — AND-combined, instant.
- **Rich per-lead metrics** — fundamentals + technicals + liquidity + 52w range.
- **Deterministic rationale** — plain-language "why," from the actual signal math
  (no LLM in the decision path).
- **Trade levels** — Entry / Stop / **Target** (R-multiple) + risk-based size.
- **Professional UI** — substance-forward (not just terminal aesthetic).

## Architecture — precompute once, screen on read
```
1. Fundamentals ingest  -> securities gains market_cap, shares_outstanding, sector, industry
2. Rationale engine     -> propagate Signal.rules -> Recommendation; build evidence strings
3. Precompute enrich    -> cached report carries fundamentals + technicals + rationale + levels
4. Screening API        -> GET /api/leads?<filters> filters the cached report (instant)
5. Professional UI      -> Today page becomes the screener: filter bar + table + security card
```

## Component 1 — Fundamentals ingest
- **Schema extension:** `SECURITIES_COLUMNS` gains `market_cap`, `shares_outstanding`
  (float, nullable). `sector`/`industry` already exist — now populated.
- **Ingest:** a fundamentals pass (EODHD `fundamentals/{ticker}` → General.Sector,
  General.Industry, Highlights.MarketCapitalization, SharesStats.SharesOutstanding).
  Run as a batch (~8,324 calls) like the backfill; resumable; degrades gracefully on
  missing fields. Fundamentals are **current** (point-in-time historical market cap is
  out of scope) — accurate for today's leads.
- Market cap is stored raw; the app formats ($2.8T / $410B / $850M).

## Component 2 — Rationale engine (deterministic)
- Today `Signal.rules` (fast_ma/slow_ma/spread_pct; z/mean/std; return/rank_pct) are
  **dropped** at the ranking step. Change: propagate `rules` from `Signal` → `Ranker` →
  `RankedScore` → `Recommendation` (a contained thread-through; each carries a
  `{strategy: rules}` map).
- **`rationale.py`** turns rules + conviction into evidence, one line per strategy,
  with a strength label (**strong** ≥70 · **moderate** 40–69 · **weak** <40):
  - Momentum: `Momentum · strong · top 8% by 12-1 momentum (+34%)`
  - Trend:    `Trend · 10-day MA 4.2% above 30-day MA (uptrend)`
  - Mean-rev: `Mean-reversion · neutral · z-score −0.3 (near fair value)`
  - **Synthesis line** from the dominant contributions: "Primarily a momentum + trend
    buy; reversion neutral."
- The table's compact **Drivers** cell derives from the same (`Mom ▲92 · Trend ▲`).

## Component 3 — Precompute enrichment
The cached daily report gains, per name: `market_cap`, `sector`, `industry`,
`shares_outstanding`, `dollar_volume`, `week52_high/low` + position, `volatility_20d`,
`rationale` (lines + synthesis), and trade `levels` (entry/stop/target/risk).
Computed once at precompute; everything downstream reads the cache.

## Component 4 — Screening API
`GET /api/leads` with query params, applied to the cached report (instant):
`mcap_min`, `mcap_max`, `sectors` (csv), `direction` (all|buy|sell), `min_score`
(0–100), `min_price`, `min_dollar_volume`. Returns filtered, ranked leads + a
`match_count`. `/api/sectors` returns the sector list for the dropdown. Filters are
AND-combined; empty/missing filter = no constraint.

## Component 5 — Professional UI (Today → screener)
- **Filter bar** — market-cap presets (Mega >$200B · Large $10–200B · Mid $2–10B ·
  Small $300M–2B · Micro <$300M) + from/to; sector multi-select; direction toggle;
  min-score slider; min price/$vol. Live match count + Reset. Filter state URL-encoded.
- **Leads table** — columns: `# · Ticker/Name · Sector · Mkt Cap · Dir · Score(0–100) ·
  Price · Drivers · Recent · Stop`. Sortable; row click → card.
- **Security card** — Header (ticker/name/sector›industry/dir/score); Snapshot (price,
  mkt cap, shares, $vol, 52w range marker, 20d vol); **Why** (rationale lines +
  synthesis); Contributions bars; **Trade levels** (Entry/Stop/Target with %, R:R, and
  risk-based size).

## Criteria & methodology (documented; professional-aligned)
The exact, tunable criteria (defaults):

| Criterion | Default | Notes |
|---|---|---|
| Momentum | **12-1**: 252-day return skipping last 21 days; top/bottom 20% | Aligned to industry standard (was 6-mo no-skip) |
| Trend (MA) | fast 10 / slow 30 crossover; conviction ∝ spread% | Baseline; richer trend on edge-track |
| Mean-reversion | z-score vs 20-day mean; ±2σ entry | ≈ Bollinger-band reversion (standard) |
| Ensemble | weighted sum of signed convictions; weights 1/1/1 | |
| Score display | normalized 0–100 = clamp(|composite|/N_strategies) | |
| Stop | 8% below entry | |
| Target | Entry + 2R where R = entry − stop (2:1 reward:risk) | |
| Position size | risk-based: shares = floor(account × 1% / (entry − stop)) | Pro sizing; fixes the 2,190-buy dilution |
| Default filters | price ≥ $5, $vol ≥ $1M | tradeability |

**Honesty note:** momentum is now the professional 12-1 convention; trend (MA
crossover) and mean-reversion (z-score/Bollinger) are legitimate but *baseline* —
refinements (time-series momentum, MACD/ADX, residual/pairs reversion, factor models,
ML) live on the ROADMAP "edge track" and require the paused accuracy work to validate.

## Configurability (how criteria change over time)
- **Single source of truth:** a new `criteria:` block in the existing `config.yaml`
  holds every value in the table above (strategy params, weights, stop %, target R,
  risk-per-trade, default filters). Strategies/service read from it instead of
  hardcoded defaults.
- **Discoverable:** the Strategies page renders the current criteria (read-only, v1).
- **To change:** edit `criteria.yaml` (or ask) → re-run precompute. Future: an in-app
  tuning panel that edits criteria and triggers recompute.

## Error handling
- Missing fundamentals for a ticker → market_cap/sector null; it's excluded from a
  market-cap filter only when that filter is active (nulls don't match a range).
- Screening validates numeric ranges; bad input → 422 with a clear message.

## Testing
- **Engine:** rule propagation (Signal→Recommendation), rationale builder outputs,
  risk-based sizing, target math, momentum 12-1 formula. TDD.
- **Backend:** fundamentals ingest (stub adapter), screening filters (each axis +
  combined) against a fixture cache, /api/leads + /api/sectors via TestClient.
- **Frontend:** Playwright smoke — filters change the count, card renders rationale.

## Out of scope (deferred)
- Point-in-time historical market cap; earnings-calendar-aware leads (data is there
  post-upgrade, but its own feature).
- In-app criteria editing (read-only display in v1).
- Trend/mean-reversion refinements, factor models, ML — ROADMAP edge track.
- Options data — separate future track.

## Open decisions (confirm at review)
1. **Momentum → 12-1** (recommended, baked in) vs keep 6-mo no-skip.
2. **Target = 2R** default — good, or different R / ATR-based?
3. **Risk-per-trade = 1%** for sizing — good default?
