# Dual-Model Scoring Rebuild — Design Spec

**Date:** 2026-08-23
**Status:** Superseded by `2026-08-23-horizon-scoring-platform-design.md` — the defect
analysis and scoring math below still stand; the trend/reversion model split does not (it
turned out to be a horizon artifact), and the `require_sector` universe gate was wrong.
**Supersedes:** the scoring math in `2026-08-23-composite-lead-score-design.md` (the
factor catalog, service/API/cache split, and explainability goals carry over).

**Goal:** Replace the single composite score with **two independently-scored models**
(trend and reversion) over a **filtered operating-company universe**, using
**rank normalization** and a **multiplicative confidence** — so that leads reflect broad
factor agreement rather than data outliers, and high confidence is scarce and meaningful.

## Context — why the current composite fails

Measured on `data/scored_leads.parquet` (5,920 names, `as_of 2026-08-21`):

```
composite:  p1 = -0.438   median = +0.005   p99 = +0.472   max = +7.107
|composite| > 1.0 :  23 names (0.39%)
confidence: median 57.3  |  914 names >= 80
```

Six concrete defects, each addressed by this spec:

1. **No outlier control.** `_zscores` uses raw population z. Observed max |z|: `mom_1m`
   75.9, `mom_6m` 75.2, `mom_3m` 65.8, `ma_cross` 51.4, `pb` 48.5. A category score is the
   *mean* of its factors, so one extreme value carries the composite. The top BUY (APM,
   `market_cap = 0`, composite 7.107) is a single momentum artifact. Fat tails also inflate
   every factor's σ, compressing the rest of the universe into the ±0.47 band.
2. **Uninvestable universe.** No liquidity, market-cap, or instrument-type gate. The #2 SELL
   was **SOXS**, a 3x leveraged inverse ETF. Three of six surfaced leads had `market_cap = 0`.
3. **Circular confidence.** `strength` = percentile rank of `|composite|`, so the top-ranked
   name scores ~1.0 *by construction*. It measures extremity within the run, not likelihood.
4. **Confidence decoupled from ranking.** SUPX (`agreement = 1.00`, `confidence 99.9`) — the
   textbook high-conviction setup — ranks 12th by `|composite|`, behind the outliers.
5. **Contradictory theories averaged together.** `mom_1m/3m/6m` are `+1` (rising = bullish)
   while `rsi`, `stochastic`, `bollinger_pctb` are `-1` (rising = bearish). The same price
   move scores bullish and bearish at once; the terms cancel, flattening the distribution.
6. **No sector neutralization.** `pe`/`pb`/`ps` ranked across all sectors, so "cheap" largely
   means "is a bank."

## Decisions (from brainstorm)

- **Two models, surfaced separately.** Every name is scored by both; a lead is tagged with
  the model that fired. Never average opposing theories into one number.
- **One engine, two model specs.** The math is identical per model — only the factor set,
  orientations, and category weights differ. `MODEL_SPECS` is data; `score_universe` runs
  once per model. A third model is data, not code.
- **Operating companies only.** Require a sector plus market-cap/liquidity floors. Drops
  ETFs, CEFs, preferreds, and shells. Sector-neutralization is only defined on this set.
- **Rank normalization everywhere**, not winsorized z. Scale-free, outlier-immune by
  construction, no threshold to tune.
- **Multiplicative confidence** (geometric mean of four terms). Drop `strength`.
- **Scope:** this spec is the scoring rebuild plus the `/api/leads` and Today-page changes
  it forces. The per-symbol Analyze panel and `/api/scoring/catalog` are the agreed
  follow-up, specced separately.

## Universe gate

Applied in `ScoringService` before any factor is computed. Config-driven.

| Rule | Default | Rationale |
|---|---|---|
| `require_sector` | `true` | Proxy for "operating company." 3,507 of 5,920 names have no sector — overwhelmingly ETFs/CEFs/preferreds. Also a precondition for sector-neutral ranking. |
| `min_market_cap` | `300_000_000` | Excludes shells and microcaps whose fundamentals are absent or unreliable. |
| `min_dollar_volume` | `5_000_000` | Tradeable without moving the price. |
| `min_price` | `5` | Excludes sub-$5 names. Currently non-binding — something upstream already filters. |

The rules are a conjunction. Measured individually on today's table: 2,413 names have a
sector, 3,057 clear the market-cap floor, 4,209 clear the liquidity floor. Survivors are
therefore bounded above by **2,413 of 5,920**, and the true figure lands somewhat below it —
the implementation reports the exact number rather than assuming one. The gated-out count is
reported by `precompute` so a sudden change in universe size is visible rather than silent.

## The two models

Orientation `+1` = higher is bullish for *that model*; `-1` = lower is bullish.

### Trend model — "strength persists" (18 factors, 6 categories)

| Category | Factors | Orientation |
|---|---|---|
| `trend` | `trend_template`, `ma_cross`, `macd`, `adx_dir` | + |
| `momentum` | `mom_1m`, `mom_3m`, `mom_6m`, `rs_percentile`, `rs_spy`, `rs_sector`, `ensemble_signal` | + |
| `volume` | `obv_slope`, `vol_vs_avg` | + |
| `position` | `pct_52w` | + |
| `quality_growth` | `roe`, `profit_margin`, `eps_growth` | + |
| `analyst` | `analyst_upside` | + |

Value factors are deliberately **excluded** from the trend model: trending names are
typically expensive, so a `-1` value term would fight the thesis rather than confirm it.

### Reversion model — "extremes revert" (14 factors, 5 categories)

| Category | Factors | Orientation |
|---|---|---|
| `oversold` | `rsi`, `stochastic`, `bollinger_pctb` | − |
| `reversal` | `mom_1m`, `pct_52w` | − |
| `value` | `pe`, `peg`, `pb`, `ps`, `ev_ebitda` | − |
| `quality_guard` | `roe`, `profit_margin` | + |
| `income_analyst` | `dividend_yield`, `analyst_upside` | + |

`quality_guard` is a falling-knife filter — cheap *and* profitable, not merely cheap.

**`mom_1m` and `pct_52w` appear in both models with opposite orientations.** This is the
point of the split, not an inconsistency: 12-1 momentum and short-term (1-month) reversal
are both documented effects operating on different horizons. Averaging them into one score
is what produced the dead center; scoring them under separate theories does not.

`atr_pct` remains context-only (volatility regime), not scored.

## Scoring math

For a given `as_of`, over the gated universe, **per model**:

1. **Raw values** — as today (`factors.py` + the indicator panel + the cached ensemble
   score). Missing → the factor is absent for that ticker, not zero.
2. **Rank-normalize** each factor to `[-1, 1]`: average ranks for ties, then
   `(avg_pos / (n - 1)) * 2 - 1`. This is the existing `_percentiles` helper, now applied to
   every factor rather than only `rs_percentile`. `n <= 1` → `0`.
   - `rs_percentile` is itself a percentile of 12-1 momentum, so it is ranked twice. This is
     a no-op — the rank of a rank is the same rank — and the factor is kept as-is rather
     than special-cased.
   - **Sector-neutral** for categories in `sector_neutral_categories` (`value`,
     `quality_growth`, `quality_guard`): rank within the ticker's sector.
     Sectors with fewer than `min_sector_size` (default 10) members fall back to global
     ranking, so a two-name sector cannot manufacture ±1.
   - Multiply by orientation → `signed`, in `[-1, 1]`.
3. **Category score** = mean of the `signed` values present in that category.
4. **Composite** = `Σ(w_c × cat_c) / Σ(w_c for categories WITH DATA)`.
   Dividing by present weight only — not total weight — is a change from today, where
   missing categories silently shrink the score toward zero. Missing data is now handled
   explicitly by the `coverage` term in confidence rather than hidden in the score.

### Confidence

Four terms, each in `[0, 1]`, combined as a **geometric mean**:

```
confidence = 100 × (agreement × breadth × coverage × diversification) ^ (1/4)
```

| Term | Definition |
|---|---|
| `agreement` | share of *active* factors (`|signed| >= neutral_band`, default 0.2) whose sign matches the composite sign. No active factors → 0. |
| `breadth` | share of categories-with-data whose category score matches the composite sign. Counts categories, not factors, so seven momentum factors cannot masquerade as breadth. |
| `coverage` | factors with data ÷ factors in the model spec. Penalizes names missing fundamentals. |
| `diversification` | `1 − (max|cᵢ| / Σ|cᵢ|)`, where `cᵢ` is factor *i*'s additive contribution to the composite. `Σ|cᵢ| = 0` → `0`. A ticker with exactly one contributing factor scores `0` here, and therefore `0` confidence — intended: one factor is not evidence. |

The geometric mean means **any term at zero zeroes the whole score**, and a weak term cannot
be carried by a strong one — the failure mode of the current additive blend. Worked example
on today's data: a name with `agreement 0.85, breadth 0.83, coverage 0.90, diversification
0.85` scores **≈86**; APM (`agreement 0.69`, one dominant factor, no fundamentals) scores
**≈46** instead of its current 84.6.

**Acceptance criterion, not a promise:** the implementation must report the resulting
confidence distribution. If `confidence >= 80` is still not scarce (today: 914 names, 15% of
the universe), `neutral_band` and the term definitions get tuned before this ships.

### Direction and lead selection

`BUY` if composite > 0, `SELL` if < 0, `HOLD` at exactly 0 — per model. For the reversion
model, `SELL` means overbought/expensive. Leads are the top-N by score within each model
after the `min_confidence` filter.

## Interfaces

### Config (`config.yaml`, replaces the current `scoring:` block)

```yaml
scoring:
  universe:
    require_sector: true
    min_market_cap: 300000000
    min_dollar_volume: 5000000
    min_price: 5
  normalize:
    sector_neutral_categories: [value, quality_growth, quality_guard]
    min_sector_size: 10
  confidence:
    neutral_band: 0.2
  models:
    trend:
      category_weights: {trend: 1.0, momentum: 1.0, volume: 0.5,
                         position: 0.5, quality_growth: 0.5, analyst: 0.5}
    reversion:
      category_weights: {oversold: 1.0, reversal: 1.0, value: 1.0,
                         quality_guard: 0.5, income_analyst: 0.5}
  top_n: 25
  min_confidence: 0
```

Weights are a **reasoned prior, not a fit**: each model's defining categories at 1.0,
confirmation categories at 0.5. Fitting them requires forward returns and is out of scope
until backtesting resumes.

### Engine (`src/barstore/scoring/composite.py`)

```
MODEL_SPECS: dict[str, list[tuple[name, category, orientation]]]
score_universe(matrix, model_spec, category_weights, conf, sectors) -> {
    ticker: {score, confidence, direction, category_scores,
             contributions, agreement, breadth, coverage, diversification}
}
```

Pure — no IO, no config reads. The `norm` field leaves the spec tuple: every factor is
rank-normalized now. `sectors` (ticker → sector) is passed in for sector-neutral ranking.

### Cache (`data/scored_leads.parquet`)

One row per surviving ticker. Shared metadata columns as today, plus per-model columns
prefixed `trend_` and `reversion_`: `_score`, `_confidence`, `_direction`, `_agreement`,
`_breadth`, `_coverage`, `_diversification`, `_category_scores`, `_top_contributors`.
The `composite_score` / `confidence` columns are **removed**, not kept alongside.

### API (`GET /api/leads`)

Existing filters (`top_n`, `min_confidence`, `sectors`, `mcap_min`, `mcap_max`,
`direction`) apply to both models; a new optional `model=trend|reversion` narrows to one.

```json
{
  "as_of": "2026-08-21",
  "universe_size": 2287,
  "models": {
    "trend":     {"total_matches": 0, "match_count": 0, "leads": []},
    "reversion": {"total_matches": 0, "match_count": 0, "leads": []}
  }
}
```

Each lead carries the existing metadata (sector, market cap, stop, target, sizing) plus
`model`, `score`, `confidence`, `direction`, `agreement`, `breadth`, `coverage`,
`diversification`, `category_scores`, `top_contributors`.

### Frontend

`Today.tsx` renders two labelled lead groups (Trend / Reversion). `SecurityCard.tsx` shows
the model tag and the four confidence terms behind the headline number, so a low score is
self-explaining. `api.ts` types follow the response above.

## Testing

TDD per repo convention — failing test first, then implementation.

**Pure math** (`tests/test_scoring_composite.py`):
rank normalization incl. ties and `n <= 1`; sector-neutral grouping and the
`min_sector_size` fallback; category mean over present factors; composite dividing by
*present* weight; each confidence term in isolation; geometric-mean combination; zero
propagation (any term 0 → confidence 0); direction at exactly 0; both model specs score
without error on a synthetic matrix.

**Service** (`webapp/backend/tests/test_scoring_service.py`):
universe gate drops no-sector / sub-threshold names and reports the count; both models
land in one cache row; `screen` filters and top-N per model; missing cache raises.

**API** (`webapp/backend/tests/test_scoring_api.py`):
response shape above; `model=` narrowing; filters applied to both models.

**Frontend:** `npm run build` (typecheck) plus the existing `leads.spec.ts` updated to the
two-group layout.

**Manual verification on the real store** — required before the change is considered done:
report universe size before/after the gate, the score distribution per model, and the
confidence distribution against the scarcity criterion above.

## Risks and non-goals

- **The universe shrinks from 5,920 to ~2,400.** Fewer leads, and no ETF leads at all. This
  is intended; if you later want index/sector ETFs traded on the trend model, that is a
  separate change to the gate.
- **`/api/leads` changes shape again**, breaking any consumer of `composite_score`. The
  frontend is updated in the same change; there are no other consumers.
- **Neither model is validated.** This spec fixes construction defects — outliers,
  universe, contradictory theories, circular confidence. It does not establish edge.
  Whether either model predicts forward returns is answered only by the paused backtest
  work, and no claim to the contrary should be made in the UI.
- **Weights remain unfitted.** A reasoned prior is still a prior.
- **Confidence is not a probability.** It measures how well the evidence agrees, not
  historical hit rate. Calibration to realized outcomes needs forward returns.
