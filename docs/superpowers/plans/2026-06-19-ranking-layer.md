# Model & Ranking Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Combine the strategies' signals into one deterministic, attributable composite score per security and produce a ranked list, with three pluggable combination methods.

**Architecture:** A `ScoreCombiner` ABC with three implementations (weighted ensemble, z-score, rank aggregation) operates on a signed-conviction matrix `{ticker: {strategy: value}}` and returns `{ticker: (score, contributions)}`. A `Ranker` runs strategies via `StrategyRunner`, builds the matrix, applies a combiner, derives direction from net weighted signed conviction, and returns a sorted `list[RankedScore]`.

**Tech Stack:** Python 3.12+ · pandas (only via upstream) · pytest. Reuses `barstore` data/strategy layers.

See spec: `docs/superpowers/specs/2026-06-19-ranking-layer-design.md`.

---

## File Structure

```
src/barstore/ranking/
  __init__.py
  score.py             # RankedScore dataclass
  combiner.py          # ScoreCombiner ABC + WeightedEnsemble + ZScoreCombiner + RankAggregation
  ranker.py            # Ranker orchestrator
tests/
  test_ranked_score.py  test_combiner_weighted.py  test_combiner_zscore.py
  test_combiner_rank.py  test_ranker.py
```

**Conventions:** the signal matrix is `{ticker: {strategy_name: signed_conviction}}` where signed_conviction is `+conviction` (BUY), `-conviction` (SELL), `0` (HOLD/absent). Combiners return `{ticker: (composite_score, {strategy: contribution})}`. Higher composite_score = better for all three (Ranker sorts descending).

---

## Task 1: RankedScore + ScoreCombiner ABC + scaffold

**Files:**
- Create: `src/barstore/ranking/__init__.py` (empty)
- Create: `src/barstore/ranking/score.py`
- Create: `src/barstore/ranking/combiner.py` (ABC only this task)
- Test: `tests/test_ranked_score.py`

- [ ] **Step 1: Create the empty package file**

```bash
mkdir -p src/barstore/ranking
touch src/barstore/ranking/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_ranked_score.py
import pytest
from barstore.ranking.score import RankedScore
from barstore.ranking.combiner import ScoreCombiner


def test_ranked_score_fields():
    rs = RankedScore(ticker="AAA", composite_score=50.0, rank=1, direction="BUY",
                     contributions={"ma": 40.0}, as_of="2020-01-06")
    assert rs.ticker == "AAA"
    assert rs.composite_score == 50.0
    assert rs.rank == 1
    assert rs.direction == "BUY"
    assert rs.contributions["ma"] == 40.0
    assert rs.as_of == "2020-01-06"


def test_combiner_is_abstract():
    with pytest.raises(TypeError):
        ScoreCombiner()
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_ranked_score.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write the implementations**

```python
# src/barstore/ranking/score.py
from dataclasses import dataclass, field


@dataclass
class RankedScore:
    ticker: str
    composite_score: float
    rank: int
    direction: str                              # BUY / SELL / HOLD
    contributions: dict = field(default_factory=dict)   # strategy -> contribution
    as_of: str = ""
```

```python
# src/barstore/ranking/combiner.py
from abc import ABC, abstractmethod


class ScoreCombiner(ABC):
    """Combine a signed-conviction matrix into a composite score per ticker.

    matrix:  {ticker: {strategy_name: signed_conviction}}
    weights: {strategy_name: weight}
    returns: {ticker: (composite_score, {strategy_name: contribution})}
    Higher composite_score = better (the Ranker sorts descending).
    """

    @abstractmethod
    def combine(self, matrix: dict[str, dict[str, float]],
                weights: dict[str, float]) -> dict[str, tuple[float, dict]]:
        ...
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_ranked_score.py -q`
Expected: PASS (both).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/ranking/__init__.py src/barstore/ranking/score.py src/barstore/ranking/combiner.py tests/test_ranked_score.py
git commit -m "feat: RankedScore + ScoreCombiner ABC"
```

---

## Task 2: WeightedEnsemble combiner

**Files:**
- Modify: `src/barstore/ranking/combiner.py` (append class)
- Test: `tests/test_combiner_weighted.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_combiner_weighted.py
from barstore.ranking.combiner import WeightedEnsemble


def test_weighted_ensemble_score_and_contributions():
    matrix = {"AAPL": {"ma": 80.0, "mom": 60.0, "mr": -40.0}}
    weights = {"ma": 0.5, "mom": 0.3, "mr": 0.2}
    out = WeightedEnsemble().combine(matrix, weights)
    score, contribs = out["AAPL"]
    assert abs(score - 50.0) < 1e-9                 # 40 + 18 - 8
    assert abs(contribs["ma"] - 40.0) < 1e-9
    assert abs(contribs["mom"] - 18.0) < 1e-9
    assert abs(contribs["mr"] - (-8.0)) < 1e-9


def test_missing_strategy_contributes_zero():
    out = WeightedEnsemble().combine({"AAA": {"ma": 50.0}}, {"ma": 1.0, "mom": 1.0})
    score, contribs = out["AAA"]
    assert contribs["mom"] == 0.0
    assert score == 50.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_combiner_weighted.py -q`
Expected: FAIL — `ImportError: cannot import name 'WeightedEnsemble'`.

- [ ] **Step 3: Append the implementation to `combiner.py`**

```python
# append to src/barstore/ranking/combiner.py


class WeightedEnsemble(ScoreCombiner):
    """score = Σ weightₛ · signed_convictionₛ. Most human-readable; keeps magnitude."""

    def combine(self, matrix, weights):
        out = {}
        for ticker, row in matrix.items():
            contribs = {s: weights.get(s, 0.0) * row.get(s, 0.0) for s in weights}
            out[ticker] = (sum(contribs.values()), contribs)
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_combiner_weighted.py -q`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/ranking/combiner.py tests/test_combiner_weighted.py
git commit -m "feat: WeightedEnsemble combiner (default)"
```

---

## Task 3: ZScoreCombiner

**Files:**
- Modify: `src/barstore/ranking/combiner.py` (append class)
- Test: `tests/test_combiner_zscore.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_combiner_zscore.py
from barstore.ranking.combiner import ZScoreCombiner


def test_zscore_normalizes_within_strategy():
    # one strategy "s": AAA=80, BBB=20 -> mean 50, population std 30 -> z = +1, -1
    matrix = {"AAA": {"s": 80.0}, "BBB": {"s": 20.0}}
    out = ZScoreCombiner().combine(matrix, {"s": 1.0})
    assert abs(out["AAA"][0] - 1.0) < 1e-9
    assert abs(out["BBB"][0] - (-1.0)) < 1e-9
    assert abs(out["AAA"][1]["s"] - 1.0) < 1e-9


def test_zero_std_gives_zero_z():
    matrix = {"AAA": {"s": 50.0}, "BBB": {"s": 50.0}}
    out = ZScoreCombiner().combine(matrix, {"s": 1.0})
    assert out["AAA"][0] == 0.0
    assert out["BBB"][0] == 0.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_combiner_zscore.py -q`
Expected: FAIL — `ImportError`.

- [ ] **Step 3: Append the implementation to `combiner.py`**

```python
# append to src/barstore/ranking/combiner.py


class ZScoreCombiner(ScoreCombiner):
    """Per strategy, z-score signed convictions across the universe (population std;
    std=0 -> z=0), then score = Σ weightₛ · zₛ. Normalizes scale differences."""

    def combine(self, matrix, weights):
        tickers = list(matrix)
        stats = {}
        for s in weights:
            vals = [matrix[t].get(s, 0.0) for t in tickers]
            mean = sum(vals) / len(vals) if vals else 0.0
            var = sum((v - mean) ** 2 for v in vals) / len(vals) if vals else 0.0
            stats[s] = (mean, var ** 0.5)
        out = {}
        for t in tickers:
            contribs = {}
            for s in weights:
                mean, std = stats[s]
                z = (matrix[t].get(s, 0.0) - mean) / std if std > 0 else 0.0
                contribs[s] = weights.get(s, 0.0) * z
            out[t] = (sum(contribs.values()), contribs)
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_combiner_zscore.py -q`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/ranking/combiner.py tests/test_combiner_zscore.py
git commit -m "feat: ZScoreCombiner"
```

---

## Task 4: RankAggregation

**Files:**
- Modify: `src/barstore/ranking/combiner.py` (append class)
- Test: `tests/test_combiner_rank.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_combiner_rank.py
from barstore.ranking.combiner import RankAggregation


def test_rank_aggregation_awards_points_high_is_better():
    # one strategy "s": AAA=80, BBB=50, CCC=20 -> points 3, 2, 1 (n - index)
    matrix = {"AAA": {"s": 80.0}, "BBB": {"s": 50.0}, "CCC": {"s": 20.0}}
    out = RankAggregation().combine(matrix, {"s": 1.0})
    assert out["AAA"][0] == 3.0
    assert out["BBB"][0] == 2.0
    assert out["CCC"][0] == 1.0
    assert out["AAA"][1]["s"] == 3.0


def test_rank_aggregation_ties_broken_by_ticker_deterministically():
    matrix = {"BBB": {"s": 50.0}, "AAA": {"s": 50.0}}   # tie on value
    out = RankAggregation().combine(matrix, {"s": 1.0})
    # tie broken by ticker ascending -> AAA ordered first -> higher points
    assert out["AAA"][0] == 2.0
    assert out["BBB"][0] == 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_combiner_rank.py -q`
Expected: FAIL — `ImportError`.

- [ ] **Step 3: Append the implementation to `combiner.py`**

```python
# append to src/barstore/ranking/combiner.py


class RankAggregation(ScoreCombiner):
    """Per strategy, order tickers by signed conviction desc (tiebreak by ticker) and
    award points N - index (best gets N). score = Σ weightₛ · pointsₛ. Higher = better."""

    def combine(self, matrix, weights):
        tickers = list(matrix)
        n = len(tickers)
        points = {s: {} for s in weights}
        for s in weights:
            ordered = sorted(tickers, key=lambda t: (-matrix[t].get(s, 0.0), t))
            for i, t in enumerate(ordered):
                points[s][t] = n - i
        out = {}
        for t in tickers:
            contribs = {s: weights.get(s, 0.0) * points[s][t] for s in weights}
            out[t] = (sum(contribs.values()), contribs)
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_combiner_rank.py -q`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/ranking/combiner.py tests/test_combiner_rank.py
git commit -m "feat: RankAggregation combiner"
```

---

## Task 5: Ranker orchestrator

**Files:**
- Create: `src/barstore/ranking/ranker.py`
- Test: `tests/test_ranker.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ranker.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.ranking.combiner import WeightedEnsemble
from barstore.ranking.ranker import Ranker


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_ranker_ranks_with_attribution(tmp_path):
    runner = StrategyRunner(_store(tmp_path), lookback=10)
    strat = MACrossover(fast=2, slow=4, k=10.0)            # AAA uptrend -> BUY conviction 80
    ranker = Ranker(runner, [strat], WeightedEnsemble(), {"ma_crossover": 1.0})
    ranked = ranker.rank(as_of="2020-01-05")
    assert len(ranked) == 1
    rs = ranked[0]
    assert rs.ticker == "AAA"
    assert rs.rank == 1
    assert rs.direction == "BUY"
    assert abs(rs.composite_score - 80.0) < 1e-9          # 1.0 * signed conviction 80
    assert abs(rs.contributions["ma_crossover"] - 80.0) < 1e-9


def test_ranker_is_deterministic(tmp_path):
    runner = StrategyRunner(_store(tmp_path), lookback=10)
    ranker = Ranker(runner, [MACrossover(fast=2, slow=4, k=10.0)],
                    WeightedEnsemble(), {"ma_crossover": 1.0})
    a = ranker.rank(as_of="2020-01-05")
    b = ranker.rank(as_of="2020-01-05")
    assert [(r.ticker, r.composite_score, r.rank) for r in a] == \
           [(r.ticker, r.composite_score, r.rank) for r in b]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ranker.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write the implementation**

```python
# src/barstore/ranking/ranker.py
from .score import RankedScore
from .combiner import ScoreCombiner
from ..strategy.signal import Direction


class Ranker:
    """Run strategies, build the signed-conviction matrix, apply a combiner, and
    return a deterministic sorted list[RankedScore]."""

    def __init__(self, runner, strategies, combiner: ScoreCombiner,
                 weights: dict[str, float], neutral_band: float = 0.0):
        self.runner = runner
        self.strategies = strategies
        self.combiner = combiner
        self.weights = weights
        self.neutral_band = neutral_band

    @staticmethod
    def _signed(sig) -> float:
        if sig.direction == Direction.BUY:
            return float(sig.conviction)
        if sig.direction == Direction.SELL:
            return -float(sig.conviction)
        return 0.0

    def rank(self, as_of: str) -> list[RankedScore]:
        matrix: dict[str, dict[str, float]] = {}
        for strat in self.strategies:
            for sig in self.runner.run(strat, as_of):
                matrix.setdefault(sig.ticker, {})[strat.name] = self._signed(sig)

        combined = self.combiner.combine(matrix, self.weights)
        # deterministic order: composite desc, then ticker asc
        items = sorted(combined.items(), key=lambda kv: (-kv[1][0], kv[0]))

        out = []
        for rank, (ticker, (score, contribs)) in enumerate(items, start=1):
            net = sum(self.weights.get(s, 0.0) * matrix[ticker].get(s, 0.0)
                      for s in self.weights)
            if net > self.neutral_band:
                direction = Direction.BUY
            elif net < -self.neutral_band:
                direction = Direction.SELL
            else:
                direction = Direction.HOLD
            out.append(RankedScore(ticker, score, rank, direction, contribs, as_of))
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ranker.py -v`
Expected: PASS (both).

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (data + strategy + backtest + ranking layers).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/ranking/ranker.py tests/test_ranker.py
git commit -m "feat: Ranker orchestrator (matrix -> combiner -> ranked list)"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-4.1 composite scoring via weighted ensemble / z-score / rank aggregation | 2, 3, 4 |
| REQ-4.1 explicit configurable weights | 2,3,4 (`weights` arg), 5 (Ranker holds them) |
| REQ-4.4 attributable output (per-strategy contributions) | 1 (`contributions`), 2,3,4 (each returns contribs), 5 (carried into RankedScore) |
| REQ-4.5 deterministic / reproducible | 4 (tiebreak), 5 (sorted order; `test_ranker_is_deterministic`) |
| REQ-3.1 ranked list across universe by composite score | 5 (Ranker) |
| §2 signed-conviction matrix; direction from net | 5 |

---

## Self-review notes

- **Type consistency:** `ScoreCombiner.combine(matrix, weights) -> {ticker: (score, contribs)}` is identical across Tasks 1–4 and consumed that way in Task 5. `RankedScore(ticker, composite_score, rank, direction, contributions, as_of)` constructed consistently (Tasks 1, 5). `Ranker(runner, strategies, combiner, weights, neutral_band).rank(as_of)` consistent (Task 5).
- **No placeholders:** every step has runnable code + command + expected result.
- **Hand-computed goldens:** ensemble `0.5·80+0.3·60+0.2·(−40)=50`; z-score `(80,20)→±1`; rank-aggregation points `3/2/1` + ticker tiebreak; Ranker `1.0·80=80`, rank 1, BUY.
