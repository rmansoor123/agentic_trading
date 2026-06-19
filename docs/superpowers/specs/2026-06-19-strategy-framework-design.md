# Strategy Framework + Baseline Strategies — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 2 of N — the strategy layer on top of `BarStore`
**Source requirements:** Section 2 (REQ-2.1 … REQ-2.4) of the system requirements.
**Depends on:** Sub-project 1 (`BarStore`, merged 2026-06-19) — reads point-in-time data through its query API.

---

## 1. Scope

Build the **strategy framework + 3 hand-verifiable baseline strategies**. Nothing else.

**In scope:**
- A `Strategy` interface (REQ-2.1) + a `PerTickerStrategy` convenience base.
- A `Signal` type carrying direction, conviction, and the rules that fired.
- 3 baselines (REQ-2.3): moving-average crossover, momentum/relative-strength, mean-reversion.
- A `StrategyRegistry` so strategies are pluggable without touching the runner (REQ-2.2).
- Explicitly declared parameters per strategy (REQ-2.4).
- A thin `StrategyRunner` that loads point-in-time data from `BarStore` and produces signals for a given `as_of` date.

**Out of scope (later sub-projects):** composite scoring / cross-strategy ranking (#4), backtesting (#3), risk sizing & stops (#5), reporting (#7). A strategy here emits **raw** signals — it does not rank across strategies or size positions.

---

## 2. Key design decision: interface granularity

The baselines include **relative-strength**, which is inherently *cross-sectional* (rank a name against peers), unlike MA-crossover and mean-reversion which are *per-ticker*. To express both with one interface, **`Strategy` operates over the whole universe at once**:

```python
class Strategy(ABC):
    name: str
    params: dict
    def generate(self, histories: dict[str, pd.DataFrame], as_of: str) -> list[Signal]: ...
```

Per-ticker strategies subclass `PerTickerStrategy`, which loops over `histories` and calls a `signal_for(ticker, history, as_of) -> Signal | None` hook — so MA-crossover and mean-reversion stay a few lines each. The relative-strength strategy implements `generate` directly to rank cross-sectionally. Rejected alternative: a per-ticker-only interface — simpler, but cannot express relative strength without a bolt-on.

---

## 3. Components & data flow

```
BarStore.universe(as_of[, filters])   ──▶  list of tradeable tickers
BarStore.history(ticker, ..., as_of)  ──▶  per-ticker point-in-time bars
        (assembled by StrategyRunner) ──▶  histories: {ticker: DataFrame}
                                              │
                  StrategyRegistry.get(name) ──▶ Strategy.generate(histories, as_of)
                                              ▼
                                        list[Signal]
```

- **`Signal`** (dataclass): `ticker, direction {BUY|SELL|HOLD}, conviction (int 0–100), rules (dict[str, float]), strategy (str), as_of (str)`. The `rules` map records the computed values that drove the call (e.g. `{"fast_ma": 12.1, "slow_ma": 11.4, "spread_pct": 6.1}`), making every signal explainable (REQ-2.1; foreshadows REQ-4.4).
- **`Strategy` / `PerTickerStrategy`** — the interface + per-ticker convenience base.
- **`StrategyRegistry`** — register by name, look up by name, list available. Adding a strategy never edits the runner (REQ-2.2).
- **`StrategyRunner`** — given a `BarStore`, an `as_of` date, a lookback window, and optional universe filters: builds `histories` and invokes a strategy, returning its signals. This is the single integration point with the data layer; it requires the store to be validated (the gate raises otherwise).

---

## 4. The three baselines

Each declares parameters explicitly (REQ-2.4) so they can be swept later (REQ-5.5). Signals use **adjusted** prices (DATA-1.7). Conviction is a deterministic map from rule strength onto 0–100, clamped.

1. **Moving-average crossover** (per-ticker). Params: `fast`, `slow`. Rule: `fast_ma > slow_ma` → BUY, `<` → SELL, insufficient history → HOLD. Conviction scales with the normalized spread `|fast_ma − slow_ma| / slow_ma` (e.g. `min(100, round(spread_pct * k))`).
2. **Momentum / relative-strength** (cross-sectional). Params: `lookback`, `top_pct`, `bottom_pct`. Compute each name's `lookback`-day total return; rank across the universe. Top `top_pct` → BUY, bottom `bottom_pct` → SELL, else HOLD. Conviction = percentile rank distance from the median (0 at median → 100 at the extremes).
3. **Mean-reversion** (per-ticker). Params: `lookback`, `entry_z`. Compute the z-score of the latest close vs its `lookback` mean/std. `z ≤ −entry_z` → BUY (oversold), `z ≥ +entry_z` → SELL (overbought), else HOLD. Conviction scales with `|z|` beyond the threshold.

A name with insufficient history for a strategy's window yields no signal (or HOLD), never a crash.

---

## 5. Testing

Each strategy gets golden tests on tiny synthetic series with hand-computed expected direction **and** conviction (e.g. a clean fast-over-slow crossover → BUY at a known conviction; a name 2σ below its mean → BUY from mean-reversion). The registry is tested for register/lookup/pluggability. The runner is tested against a small seeded-and-validated `BarStore` (reusing the data-layer fixture style), asserting it produces the expected signals end-to-end. All offline — no network, no live token.

---

## 6. File structure (proposed)

```
src/barstore/strategy/
  __init__.py
  signal.py            # Signal dataclass + Direction
  base.py              # Strategy ABC + PerTickerStrategy
  registry.py          # StrategyRegistry
  runner.py            # StrategyRunner (BarStore integration)
  baselines/
    __init__.py
    ma_crossover.py
    momentum.py
    mean_reversion.py
tests/
  test_signal.py
  test_registry.py
  test_ma_crossover.py
  test_momentum.py
  test_mean_reversion.py
  test_runner.py
```

(Lives under the existing `barstore` package for now; if the system later splits into multiple packages, the strategy layer is already self-contained behind its own interfaces.)

---

## 7. Out of scope / deferred

- Cross-strategy composite scoring, z-score combination, rank aggregation, ML — sub-project #4.
- Backtesting / walk-forward / costs — sub-project #3.
- Position sizing, stops, drawdown breaker — sub-project #5.
- Daily report rendering — sub-project #7.
