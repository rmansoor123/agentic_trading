# Composite Lead Score — Design Spec

**Date:** 2026-08-23
**Status:** Approved (brainstorm complete)
**Goal:** Rank the tradeable universe by a transparent, multi-factor **composite score**
built from professional-trader signals, attach a **confidence %** to each, and surface
**top-N as BUY leads / bottom-N as SELL leads** — with the score explainable factor-by-factor
and extensible so new signals can be added over time.

## Context
The leads engine currently ranks by a 3-strategy ensemble (momentum / MA-cross /
mean-reversion) and labels the *whole* universe BUY/SELL — which read as "everything is a
buy." We already compute a 22-indicator panel per ticker (`indicators.parquet`). This spec
turns that panel — plus a few marquee professional factors — into a single signed composite
score, ranks by it, and gates leads by confidence. The composite **becomes the primary
lead ranking**; the old ensemble net signal is folded in as one additional factor.

## Decisions (from brainstorm)
- **Foundation:** build on the existing 22-indicator panel (reuse), extended over time.
- **Confidence %:** blend of **agreement** (breadth of factors agreeing) + **strength**
  (magnitude percentile). No backtest required; upgradeable to calibrated hit-rate later.
- **Weighting:** config-driven **category weights, starting balanced**; tunable over time.
- **Composite becomes the primary leads ranking**; the legacy ensemble signal is one factor.
- **v1 adds 4 marquee factors** (trend template, multi-horizon momentum, RS percentile,
  volume-vs-average) on top of the 22; everything else reuses the panel.

## Factor catalog (v1)
Each factor has a fixed **orientation** (+1 = higher is bullish, −1 = lower is bullish) so
its sign matches the indicator flag the user already sees. Cross-sectional normalization
(below) supplies the magnitude. `[have]` = already computed; `[add]` = new in this spec.

| Category | Factor | Orientation | Source | have/add |
|---|---|---|---|---|
| trend | `trend_template` (px > 50 > 150 > 200-DMA & 200 rising) | + | bars | add |
| trend | `ma_cross` (50/200 spread) | + | panel | have |
| trend | `macd` (hist) | + | panel | have |
| trend | `adx_dir` (ADX × up/down) | + | panel | have |
| momentum | `mom_1m` `mom_3m` `mom_6m` `mom_12m` (ROC 21/63/126/252) | + | bars | add |
| momentum | `rs_percentile` (percentile of 12-1 momentum vs universe) | + | cross-sectional | add |
| momentum | `rs_spy` `rs_sector` | + | panel | have |
| momentum | `ensemble_signal` (legacy 3-strategy net) | + | ranker | have |
| volume | `obv_slope` | + | panel | have |
| volume | `vol_vs_avg` (20d avg vol ÷ 50d avg vol) | + | bars | add |
| volatility | `pct_52w` | + | panel | have |
| volatility | `rsi` | − | panel | have |
| volatility | `stochastic` | − | panel | have |
| volatility | `bollinger_pctb` | − | panel | have |
| value | `pe` `peg` `pb` `ps` `ev_ebitda` | − | panel | have |
| quality_growth | `roe` `profit_margin` `eps_growth` `dividend_yield` | + | panel | have |
| analyst | `analyst_upside` | + | panel | have |

`atr_pct` stays context-only (volatility regime), not scored. Deferred factors (need data
we don't store yet): analyst **estimate revisions**, **earnings surprise** — later.

## Scoring math (explainable by construction)
For a given `as_of`, over the whole tradeable universe:
1. **Raw values:** compute each factor's raw value per ticker (`factors.py`). Missing/None
   (e.g., no fundamentals, insufficient history) → excluded for that ticker (treated neutral).
2. **Cross-sectional normalize:** for each factor, z-score its raw values across the universe
   (population std; std=0 → 0), then multiply by the factor's **orientation** → `signed_z`
   (positive = bullish). `rs_percentile` is itself the cross-sectional percentile of 12-1
   momentum, mapped to [−1, +1].
3. **Category score:** mean of the category's available `signed_z` values.
4. **Composite:** `Σ category_weight × category_score` (weights from `config.yaml`,
   normalized to sum to 1; start balanced).
5. **Contributions:** keep each factor's `signed_z` and each category's weighted contribution
   for the explainability panel.

## Direction & ranking
- `direction = BUY` if composite > 0, `SELL` if < 0 (sign of the composite).
- Rank by composite descending. **Top-N (default 25) → BUY leads; bottom-N → SELL leads.**
- Only leads with `confidence ≥ min_confidence` (config, default 0) are actionable.
- Existing screener filters (market-cap, sector, liquidity) still apply, before top-N.

## Confidence %
```
agreement = (# factors whose signed_z sign matches the composite sign, |signed_z| ≥ neutral_z)
            / (# non-neutral factors)
strength  = percentile rank of |composite| across the universe        # 0..1
confidence = 100 × (agreement_weight · agreement + strength_weight · strength)
```
`neutral_z`, `agreement_weight`, `strength_weight` come from config (defaults 0.25, 0.5, 0.5).
High confidence = many factors agree AND the signal is strong relative to the market that day.

## Explainability (per lead)
Each lead carries: `composite_score`, `confidence`, `direction`, `category_scores`
(per-category signed value), `top_contributors` (largest +/− factor contributions), and
`agreement` ("X of N factors agree"). The UI shows these so the ranking is never a black box.

## Architecture — components
| # | File | Responsibility |
|---|---|---|
| 1 | `src/barstore/scoring/factors.py` | pure: per-ticker raw factor values (trend_template, mom_1m/3m/6m/12m, vol_vs_avg; reuse `indicators.technical` for the rest) |
| 2 | `src/barstore/scoring/composite.py` | pure: cross-sectional normalize → orientation → category aggregate → composite + confidence + contributions over a universe matrix |
| 3 | `webapp/backend/scoring_service.py` | build the universe factor matrix (reuse the store + `IndicatorsService` plumbing), score, rank top-N/bottom-N, cache `data/scored_leads.parquet`, `screen(filters)` |
| 4 | `webapp/backend/app.py` | `/api/leads` served from the scored-leads cache (keeps existing filters); response gains score/confidence/breakdown |
| 5 | `config.yaml` `scoring:` block | category weights, confidence blend, `neutral_z`, `top_n`, `min_confidence`, new-factor params |
| 6 | `webapp/frontend` (Today + SecurityCard) | show composite score, confidence %, category breakdown, top contributors; rank by composite |
| 7 | `scripts/precompute_scored_leads.py` + `run_nightly.sh` | nightly precompute of the scored-leads table |

Pure factor/composite math in `src/barstore/scoring/` (unit-tested on crafted universes);
service + API + UI in `webapp/`. Mirrors the indicator system's engine/web split.

## Config (`scoring:` block)
```yaml
scoring:
  category_weights: {trend: 1.0, momentum: 1.0, volume: 1.0, volatility: 1.0,
                     value: 1.0, quality_growth: 1.0, analyst: 1.0}
  confidence: {agreement_weight: 0.5, strength_weight: 0.5, neutral_z: 0.25}
  top_n: 25
  min_confidence: 0
  factors:
    trend_template: {ma: [50, 150, 200]}
    momentum: {horizons: [21, 63, 126, 252]}
    vol_vs_avg: {short: 20, long: 50}
    rs_percentile: {window: 252, skip: 21}   # 12-1 momentum
```

## API
- `GET /api/leads?...&top_n=25&min_confidence=0` → `{as_of, total_matches, match_count, leads:[...]}`
  where each lead adds `composite_score`, `confidence`, `direction`, `category_scores`,
  `top_contributors`, `agreement`. Existing filters (mcap/sector/direction/liquidity) preserved.
- `GET /api/scoring/config` → the active `scoring:` block (read-only, for the UI).

## Relationship to the existing engine
- The composite **replaces the ensemble as the primary leads ranking**. The 3-strategy
  ensemble net signal is retained as the `ensemble_signal` factor (momentum category), so
  none of its logic is thrown away.
- The daily-report builder and backtest/scorecard (gated) are unchanged; only the leads
  ranking source changes to the scored-leads cache.

## Error handling
- Insufficient history / missing fundamentals → that factor is neutral for the ticker
  (excluded from its category mean and from agreement's denominator); the lead still scores
  on its available factors.
- Empty universe / no cache → `screen` triggers a precompute (mirrors indicators), else 400.
- A factor that throws is isolated (treated neutral) so one bad factor never voids a lead.

## Testing
- **Engine (pure, TDD):** each new factor on crafted series (trend_template stack ordering;
  multi-horizon momentum equals period return; vol_vs_avg ratio); `composite` on a crafted
  universe matrix — orientation signs, category weighting, composite = Σ, confidence bounds
  (0–100), agreement counting, missing-factor neutrality.
- **Backend:** `scoring_service` builds the table on the demo store; top-N/bottom-N split;
  `screen` filters; `/api/leads` response shape includes score/confidence/breakdown.
- **Frontend:** Playwright smoke — leads render with score + confidence + breakdown; sorting
  by composite; top-N BUY / bottom-N SELL.

## How it improves over time
Adding a signal = add a function to `factors.py`, list it in the catalog with an orientation,
and give its category a weight. Normalization, composite, confidence, ranking, and the UI
pick it up automatically. When a validated backtester exists, category/factor weights and the
confidence blend can be *learned* instead of set — the same structure, better parameters.

## Out of scope (later)
- Learned/optimized weights and calibrated-hit-rate confidence (needs the validated backtester).
- Analyst estimate-revision & earnings-surprise factors (need data not yet stored).
- Intraday composite (this is the EOD daily-leads score).
- Sector-relative normalization of factors (v1 normalizes across the whole universe).
