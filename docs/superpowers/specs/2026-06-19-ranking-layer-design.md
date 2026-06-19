# Model & Ranking Layer — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 4 of N — composite scoring & ranking on top of the strategy layer
**Source requirements:** Section 4 (REQ-4.1, 4.4, 4.5) + the ranked-output requirement of Section 3 (REQ-3.1).
**Depends on:** sub-projects 1 (`BarStore`), 2 (`Strategy`/`StrategyRunner`/`Signal`).

---

## 1. Scope

Combine multiple strategies' signals into **one deterministic, attributable composite score per security**, and produce a **ranked list**.

**In scope:**
- A pluggable `ScoreCombiner` interface with **all three** REQ-4.1 methods: weighted ensemble, z-score combination, rank aggregation.
- A `RankedScore` output type carrying the score, rank, direction, and **per-strategy contributions** (REQ-4.4, no black box).
- A `Ranker` orchestrator: runs strategies via `StrategyRunner`, builds the signal matrix, applies a combiner, returns the sorted list.
- Explicit, configurable per-strategy weights and combiner choice (config).
- Determinism: identical inputs+config → identical ranking (REQ-4.5).

**Deferred (own later sub-project):** optional ML models (REQ-4.2) and the standalone feature library (REQ-4.3) — these need leakage-controlled training/validation and aren't worth building unused now. **Out (→ #5):** position sizing / stops attached to ranked names.

---

## 2. Data flow

```
For each registered strategy → StrategyRunner.run(strategy, as_of) → per-ticker signals
        │  build signal matrix:  {ticker: {strategy_name: signed_conviction}}
        │     signed_conviction = +conviction (BUY), -conviction (SELL), 0 (HOLD / no signal)
        ▼
   ScoreCombiner.combine(matrix, weights) → {ticker: (composite_score, contributions)}
        ▼
   Ranker: derive direction from net weighted signed conviction; sort by composite_score
           (desc, deterministic tiebreak by ticker) → list[RankedScore]
```

---

## 3. The three combiners (pluggable `ScoreCombiner` ABC)

Signature: `combine(matrix: dict[str, dict[str, float]], weights: dict[str, float]) -> dict[str, tuple[float, dict]]` returning, per ticker, `(composite_score, {strategy: contribution})`. A strategy with no signal for a ticker contributes 0. **Higher composite_score = better** for all three (so the `Ranker` always sorts descending).

1. **`WeightedEnsemble`** (default): `score = Σ weightₛ · signed_convictionₛ`; contribution = `weightₛ · signed_convictionₛ`. Keeps magnitude, most human-readable.
2. **`ZScoreCombiner`**: per strategy, cross-sectionally z-score the signed convictions across the universe (population std; std=0 → z=0); `score = Σ weightₛ · zₛ`; contribution = `weightₛ · zₛ`. Normalizes scale differences.
3. **`RankAggregation`**: per strategy, order tickers by signed conviction descending (deterministic tiebreak by ticker) and award points `N − index` (best gets `N`, worst gets `1`); `score = Σ weightₛ · pointsₛ`; contribution = `weightₛ · pointsₛ`. Robust to scale/outliers; discards magnitude. (Points, not raw rank, so higher = better stays consistent.)

---

## 4. Components

- **`RankedScore`** dataclass: `ticker, composite_score (float), rank (int, 1-based), direction (BUY/SELL/HOLD), contributions (dict[str, float]), as_of (str)`.
- **`ScoreCombiner`** ABC + the three implementations.
- **`Ranker`**: `Ranker(runner, strategies, combiner, weights, neutral_band=0.0)`; `rank(as_of) -> list[RankedScore]`. Builds the matrix, computes per-ticker **net = Σ weightₛ·signed_convictionₛ** for direction (BUY if net>neutral_band, SELL if net<−neutral_band, else HOLD), gets composite scores from the combiner, sorts descending with a deterministic `(-score, ticker)` key, assigns 1-based ranks. Direction is decoupled from the ranking score so it stays meaningful even under rank aggregation (whose scores are all positive).
- **Config:** combiner choice + per-strategy weights in `config.yaml`.

Determinism: no randomness anywhere; dict iteration is over explicit `weights`/sorted keys; ties broken by ticker. Same inputs+config → identical list (REQ-4.5).

---

## 5. Testing

Golden tests with hand-computed values for **each** combiner:
- **WeightedEnsemble:** `{AAPL:{ma:80, mom:60, mr:-40}}`, weights `{ma:.5, mom:.3, mr:.2}` → score `50`, contributions `{ma:40, mom:18, mr:-8}`.
- **ZScore:** `{AAA:{s:80}, BBB:{s:20}}`, weights `{s:1}` → mean 50, std 30 → score AAA `1.0`, BBB `-1.0`.
- **RankAggregation:** `{AAA:{s:80}, BBB:{s:50}, CCC:{s:20}}`, weights `{s:1}` → points AAA `3`, BBB `2`, CCC `1`.
- **Determinism:** rank twice → identical order and scores.
- **Ranker integration:** seeded+validated `BarStore` + a real strategy (MA crossover) on an uptrend → top-ranked name is BUY at rank 1, contributions present.

All offline.

---

## 6. File structure (proposed)

```
src/barstore/ranking/
  __init__.py
  score.py             # RankedScore
  combiner.py          # ScoreCombiner ABC + WeightedEnsemble + ZScoreCombiner + RankAggregation
  ranker.py            # Ranker orchestrator
tests/
  test_ranked_score.py  test_combiner_weighted.py  test_combiner_zscore.py
  test_combiner_rank.py  test_ranker.py
```

---

## 7. Out of scope / deferred

- ML models predicting forward risk-adjusted return / signal quality (REQ-4.2) — separate leakage-controlled sub-project (walk-forward from #3 already exists to validate it).
- Standalone point-in-time feature library (REQ-4.3) — built with the ML sub-project.
- Position sizing, stops, exposure caps on ranked names → sub-project #5.
