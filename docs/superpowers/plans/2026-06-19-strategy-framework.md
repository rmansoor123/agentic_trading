# Strategy Framework + Baselines Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a pluggable `Strategy` framework with 3 hand-verifiable baseline strategies that read point-in-time data from `BarStore` and emit explainable buy/sell/hold signals with conviction.

**Architecture:** A `Strategy` interface operates over a universe snapshot (`{ticker: history}`) and returns `Signal`s. `PerTickerStrategy` handles per-ticker looping for MA-crossover and mean-reversion; momentum implements cross-sectional ranking directly. A `StrategyRegistry` makes strategies pluggable; a `StrategyRunner` is the single integration point with `BarStore`.

**Tech Stack:** Python 3.12+ · pandas/numpy · pytest. Reuses the existing `barstore` package and its data-layer fixture style.

See spec: `docs/superpowers/specs/2026-06-19-strategy-framework-design.md`.

---

## File Structure

```
src/barstore/strategy/
  __init__.py
  signal.py            # Signal dataclass + Direction constants
  base.py              # Strategy ABC + PerTickerStrategy
  registry.py          # StrategyRegistry
  runner.py            # StrategyRunner (BarStore integration)
  baselines/
    __init__.py
    ma_crossover.py    # MACrossover (per-ticker)
    mean_reversion.py  # MeanReversion (per-ticker)
    momentum.py        # Momentum (cross-sectional)
tests/
  test_signal.py  test_base.py  test_registry.py
  test_ma_crossover.py  test_mean_reversion.py  test_momentum.py  test_runner.py
```

**Conventions:** signals use the **adjusted** `close` column returned by `BarStore.history(...)`. Histories are pandas DataFrames with at least `date` and `close` columns. All dates are ISO `"YYYY-MM-DD"` strings.

---

## Task 1: Signal type + package scaffold

**Files:**
- Create: `src/barstore/strategy/__init__.py` (empty), `src/barstore/strategy/baselines/__init__.py` (empty)
- Create: `src/barstore/strategy/signal.py`
- Test: `tests/test_signal.py`

- [ ] **Step 1: Create empty package files**

```bash
mkdir -p src/barstore/strategy/baselines
touch src/barstore/strategy/__init__.py src/barstore/strategy/baselines/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_signal.py
from barstore.strategy.signal import Signal, Direction


def test_direction_constants():
    assert Direction.BUY == "BUY"
    assert Direction.SELL == "SELL"
    assert Direction.HOLD == "HOLD"


def test_signal_holds_fields():
    s = Signal(ticker="AAA", direction=Direction.BUY, conviction=80,
               rules={"spread_pct": 8.0}, strategy="ma_crossover", as_of="2020-01-06")
    assert s.ticker == "AAA"
    assert s.direction == "BUY"
    assert s.conviction == 80
    assert s.rules["spread_pct"] == 8.0
    assert s.strategy == "ma_crossover"
    assert s.as_of == "2020-01-06"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_signal.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'barstore.strategy.signal'`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/strategy/signal.py
from dataclasses import dataclass, field


class Direction:
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class Signal:
    ticker: str
    direction: str          # one of Direction.{BUY,SELL,HOLD}
    conviction: int         # 0-100
    rules: dict = field(default_factory=dict)   # rule name -> computed value
    strategy: str = ""
    as_of: str = ""
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_signal.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/barstore/strategy/__init__.py src/barstore/strategy/baselines/__init__.py src/barstore/strategy/signal.py tests/test_signal.py
git commit -m "feat: Signal type + Direction for strategy layer"
```

---

## Task 2: Strategy interface + PerTickerStrategy base

**Files:**
- Create: `src/barstore/strategy/base.py`
- Test: `tests/test_base.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_base.py
import pytest
import pandas as pd
from barstore.strategy.base import Strategy, PerTickerStrategy
from barstore.strategy.signal import Signal, Direction


def test_strategy_is_abstract():
    with pytest.raises(TypeError):
        Strategy()


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"

    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 50, {}, self.name, as_of)


class SkipB(PerTickerStrategy):
    name = "skip_b"

    def signal_for(self, ticker, history, as_of):
        if ticker == "B":
            return None
        return Signal(ticker, Direction.HOLD, 0, {}, self.name, as_of)


def test_per_ticker_loops_over_histories_and_stores_params():
    histories = {"A": pd.DataFrame({"close": [1]}), "B": pd.DataFrame({"close": [1]})}
    sigs = AlwaysBuy(foo=3).generate(histories, "2020-01-06")
    assert {s.ticker for s in sigs} == {"A", "B"}
    assert all(s.direction == "BUY" for s in sigs)
    assert AlwaysBuy(foo=3).params["foo"] == 3


def test_per_ticker_skips_none_results():
    histories = {"A": pd.DataFrame({"close": [1]}), "B": pd.DataFrame({"close": [1]})}
    sigs = SkipB().generate(histories, "2020-01-06")
    assert {s.ticker for s in sigs} == {"A"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_base.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'barstore.strategy.base'`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/strategy/base.py
from abc import ABC, abstractmethod

import pandas as pd

from .signal import Signal


class Strategy(ABC):
    """Operates over a universe snapshot {ticker: history} as-of a date."""
    name: str = "strategy"

    def __init__(self, **params):
        self.params = params

    @abstractmethod
    def generate(self, histories: dict[str, pd.DataFrame], as_of: str) -> list[Signal]:
        ...


class PerTickerStrategy(Strategy):
    """Convenience base for strategies that decide one ticker at a time."""

    def generate(self, histories: dict[str, pd.DataFrame], as_of: str) -> list[Signal]:
        out = []
        for ticker, history in histories.items():
            sig = self.signal_for(ticker, history, as_of)
            if sig is not None:
                out.append(sig)
        return out

    @abstractmethod
    def signal_for(self, ticker: str, history: pd.DataFrame, as_of: str) -> Signal | None:
        ...
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_base.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/strategy/base.py tests/test_base.py
git commit -m "feat: Strategy interface + PerTickerStrategy base"
```

---

## Task 3: StrategyRegistry

**Files:**
- Create: `src/barstore/strategy/registry.py`
- Test: `tests/test_registry.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_registry.py
import pytest
import pandas as pd
from barstore.strategy.registry import StrategyRegistry
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction


class Dummy(PerTickerStrategy):
    name = "dummy"

    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.HOLD, 0, {}, self.name, as_of)


def test_register_get_and_names():
    reg = StrategyRegistry()
    reg.register(Dummy())
    assert reg.get("dummy").name == "dummy"
    assert reg.names() == ["dummy"]


def test_get_unknown_raises():
    reg = StrategyRegistry()
    with pytest.raises(KeyError):
        reg.get("nope")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_registry.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/strategy/registry.py
from .base import Strategy


class StrategyRegistry:
    """Register strategy instances by their `name`; look them up by name.

    Adding a strategy never edits the runner (REQ-2.2).
    """

    def __init__(self):
        self._reg: dict[str, Strategy] = {}

    def register(self, strategy: Strategy) -> None:
        self._reg[strategy.name] = strategy

    def get(self, name: str) -> Strategy:
        return self._reg[name]

    def names(self) -> list[str]:
        return sorted(self._reg)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_registry.py -q`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/strategy/registry.py tests/test_registry.py
git commit -m "feat: StrategyRegistry for pluggable strategies"
```

---

## Task 4: MA crossover baseline

**Files:**
- Create: `src/barstore/strategy/baselines/ma_crossover.py`
- Test: `tests/test_ma_crossover.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ma_crossover.py
import pandas as pd
from barstore.strategy.baselines.ma_crossover import MACrossover


def _hist(closes):
    return pd.DataFrame({"date": [f"2020-01-{i+1:02d}" for i in range(len(closes))],
                         "close": closes})


def test_buy_when_fast_above_slow_with_known_conviction():
    # closes 10..14; fast(2)=mean(13,14)=13.5; slow(4)=mean(11,12,13,14)=12.5
    # spread_pct = (13.5-12.5)/12.5*100 = 8.0; conviction = round(8.0*10)=80
    s = MACrossover(fast=2, slow=4, k=10.0)
    sig = s.signal_for("AAA", _hist([10, 11, 12, 13, 14]), "2020-01-05")
    assert sig.direction == "BUY"
    assert sig.conviction == 80
    assert sig.rules["fast_ma"] == 13.5
    assert sig.rules["slow_ma"] == 12.5


def test_sell_when_fast_below_slow():
    s = MACrossover(fast=2, slow=4, k=10.0)
    sig = s.signal_for("AAA", _hist([14, 13, 12, 11, 10]), "2020-01-05")
    assert sig.direction == "SELL"


def test_insufficient_history_returns_none():
    s = MACrossover(fast=2, slow=4)
    assert s.signal_for("AAA", _hist([10, 11, 12]), "2020-01-03") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ma_crossover.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/strategy/baselines/ma_crossover.py
from ..base import PerTickerStrategy
from ..signal import Signal, Direction


class MACrossover(PerTickerStrategy):
    """Fast MA vs slow MA. BUY when fast>slow, SELL when fast<slow."""
    name = "ma_crossover"

    def __init__(self, fast: int = 10, slow: int = 30, k: float = 10.0):
        super().__init__(fast=fast, slow=slow, k=k)

    def signal_for(self, ticker, history, as_of):
        closes = history.sort_values("date")["close"]
        if len(closes) < self.params["slow"]:
            return None
        fast_ma = float(closes.tail(self.params["fast"]).mean())
        slow_ma = float(closes.tail(self.params["slow"]).mean())
        spread_pct = (fast_ma - slow_ma) / slow_ma * 100.0
        conviction = int(min(100, round(abs(spread_pct) * self.params["k"])))
        if fast_ma > slow_ma:
            direction = Direction.BUY
        elif fast_ma < slow_ma:
            direction = Direction.SELL
        else:
            direction, conviction = Direction.HOLD, 0
        return Signal(ticker, direction, conviction,
                      {"fast_ma": round(fast_ma, 4), "slow_ma": round(slow_ma, 4),
                       "spread_pct": round(spread_pct, 4)}, self.name, as_of)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ma_crossover.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/strategy/baselines/ma_crossover.py tests/test_ma_crossover.py
git commit -m "feat: moving-average crossover baseline strategy"
```

---

## Task 5: Mean-reversion baseline

**Files:**
- Create: `src/barstore/strategy/baselines/mean_reversion.py`
- Test: `tests/test_mean_reversion.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_mean_reversion.py
import pandas as pd
from barstore.strategy.baselines.mean_reversion import MeanReversion


def _hist(closes):
    return pd.DataFrame({"date": [f"2020-01-{i+1:02d}" for i in range(len(closes))],
                         "close": closes})


def test_buy_when_two_sigma_below_mean():
    # window [10,10,10,10,5]: mean=9, std(ddof=0)=2, latest=5 -> z=-2.0
    s = MeanReversion(lookback=5, entry_z=2.0, k=25.0)
    sig = s.signal_for("AAA", _hist([10, 10, 10, 10, 5]), "2020-01-05")
    assert sig.direction == "BUY"
    assert sig.rules["z"] == -2.0
    assert sig.conviction == 50           # |z| * k = 2 * 25


def test_sell_when_two_sigma_above_mean():
    # window [10,10,10,10,15]: mean=11, std=2, latest=15 -> z=2.0
    s = MeanReversion(lookback=5, entry_z=2.0, k=25.0)
    sig = s.signal_for("AAA", _hist([10, 10, 10, 10, 15]), "2020-01-05")
    assert sig.direction == "SELL"


def test_hold_inside_band():
    # window [9,11,9,11,10]: mean=10, latest=10 -> z=0.0 (a four-equal window
    # like [10,10,10,10,X] always yields z=±2 exactly, so it must vary)
    s = MeanReversion(lookback=5, entry_z=2.0)
    sig = s.signal_for("AAA", _hist([9, 11, 9, 11, 10]), "2020-01-05")
    assert sig.direction == "HOLD"
    assert sig.conviction == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_mean_reversion.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/strategy/baselines/mean_reversion.py
from ..base import PerTickerStrategy
from ..signal import Signal, Direction


class MeanReversion(PerTickerStrategy):
    """Z-score of latest close vs its lookback window. BUY oversold, SELL overbought."""
    name = "mean_reversion"

    def __init__(self, lookback: int = 20, entry_z: float = 2.0, k: float = 25.0):
        super().__init__(lookback=lookback, entry_z=entry_z, k=k)

    def signal_for(self, ticker, history, as_of):
        closes = history.sort_values("date")["close"]
        lb = self.params["lookback"]
        if len(closes) < lb:
            return None
        window = closes.tail(lb)
        mean = float(window.mean())
        std = float(window.std(ddof=0))
        if std == 0:
            return None
        z = (float(closes.iloc[-1]) - mean) / std
        entry = self.params["entry_z"]
        if z <= -entry:
            direction = Direction.BUY
        elif z >= entry:
            direction = Direction.SELL
        else:
            direction = Direction.HOLD
        conviction = 0 if direction == Direction.HOLD else int(min(100, round(abs(z) * self.params["k"])))
        return Signal(ticker, direction, conviction,
                      {"z": round(z, 4), "mean": round(mean, 4), "std": round(std, 4)},
                      self.name, as_of)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_mean_reversion.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/strategy/baselines/mean_reversion.py tests/test_mean_reversion.py
git commit -m "feat: mean-reversion baseline strategy"
```

---

## Task 6: Momentum / relative-strength baseline (cross-sectional)

**Files:**
- Create: `src/barstore/strategy/baselines/momentum.py`
- Test: `tests/test_momentum.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_momentum.py
import pandas as pd
from barstore.strategy.baselines.momentum import Momentum


def _hist(start, end):
    return pd.DataFrame({"date": ["2020-01-01", "2020-01-02"], "close": [start, end]})


def test_ranks_top_buy_bottom_sell():
    # lookback=1 -> return = end/start - 1
    histories = {
        "A": _hist(10, 11),   # +10%
        "B": _hist(10, 12),   # +20%
        "C": _hist(10, 9),    # -10%
        "D": _hist(10, 13),   # +30%  (highest)
        "E": _hist(10, 8),    # -20%  (lowest)
    }
    sigs = {s.ticker: s for s in Momentum(lookback=1, top_pct=0.2, bottom_pct=0.2).generate(histories, "2020-01-02")}
    assert sigs["D"].direction == "BUY"
    assert sigs["D"].conviction == 100
    assert sigs["E"].direction == "SELL"
    assert sigs["E"].conviction == 100
    assert sigs["A"].direction == "HOLD"
    assert sigs["B"].direction == "HOLD"
    assert sigs["C"].direction == "HOLD"


def test_insufficient_history_excluded():
    histories = {"A": _hist(10, 11), "B": pd.DataFrame({"date": ["2020-01-01"], "close": [10]})}
    sigs = Momentum(lookback=1).generate(histories, "2020-01-02")
    assert {s.ticker for s in sigs} == {"A"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_momentum.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/strategy/baselines/momentum.py
from ..base import Strategy
from ..signal import Signal, Direction


class Momentum(Strategy):
    """Cross-sectional relative strength: rank names by lookback return."""
    name = "momentum"

    def __init__(self, lookback: int = 126, top_pct: float = 0.2, bottom_pct: float = 0.2):
        super().__init__(lookback=lookback, top_pct=top_pct, bottom_pct=bottom_pct)

    def generate(self, histories, as_of):
        rets = {}
        for ticker, h in histories.items():
            closes = h.sort_values("date")["close"]
            if len(closes) < self.params["lookback"] + 1:
                continue
            window = closes.tail(self.params["lookback"] + 1)
            rets[ticker] = float(window.iloc[-1]) / float(window.iloc[0]) - 1.0
        if not rets:
            return []

        ordered = sorted(rets.items(), key=lambda kv: kv[1])   # lowest return first
        n = len(ordered)
        signals = []
        for rank, (ticker, ret) in enumerate(ordered):
            pct = rank / (n - 1) if n > 1 else 0.5             # 0=lowest, 1=highest
            if pct >= 1 - self.params["top_pct"]:
                direction = Direction.BUY
            elif pct <= self.params["bottom_pct"]:
                direction = Direction.SELL
            else:
                direction = Direction.HOLD
            conviction = 0 if direction == Direction.HOLD else int(round(abs(pct - 0.5) * 200))
            signals.append(Signal(ticker, direction, conviction,
                           {"return": round(ret, 4), "rank_pct": round(pct, 4)}, self.name, as_of))
        return signals
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_momentum.py -q`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/strategy/baselines/momentum.py tests/test_momentum.py
git commit -m "feat: momentum/relative-strength baseline strategy"
```

---

## Task 7: StrategyRunner (BarStore integration)

**Files:**
- Create: `src/barstore/strategy/runner.py`
- Test: `tests/test_runner.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_runner.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover


def _seed_validated(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020-2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_runner_produces_signals_from_store(tmp_path):
    store = _seed_validated(tmp_path)
    runner = StrategyRunner(store, lookback=10)
    sigs = runner.run(MACrossover(fast=2, slow=4, k=10.0), as_of="2020-01-05")
    assert len(sigs) == 1
    assert sigs[0].ticker == "AAA"
    assert sigs[0].direction == "BUY"
    assert sigs[0].conviction == 80
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_runner.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/strategy/runner.py
from .base import Strategy
from .signal import Signal

_EARLY = "1900-01-01"   # fetch all available history up to as_of


class StrategyRunner:
    """Single integration point with BarStore. Builds the point-in-time universe
    snapshot and invokes a strategy. Requires a validated store (the gate raises)."""

    def __init__(self, store, lookback: int, min_price: float | None = None,
                 min_dollar_volume: float | None = None):
        self.store = store
        self.lookback = lookback
        self.min_price = min_price
        self.min_dollar_volume = min_dollar_volume

    def run(self, strategy: Strategy, as_of: str) -> list[Signal]:
        tickers = self.store.universe(as_of, self.min_price, self.min_dollar_volume)
        histories = {t: self.store.history(t, _EARLY, as_of, as_of) for t in tickers}
        return strategy.generate(histories, as_of)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_runner.py -q`
Expected: PASS.

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (data layer + strategy layer).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/strategy/runner.py tests/test_runner.py
git commit -m "feat: StrategyRunner integrating strategies with BarStore"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-2.1 Strategy interface returns signals w/ conviction + rules | 1 (Signal), 2 (interface) |
| REQ-2.2 pluggable, adding one doesn't touch the engine | 3 (registry), 7 (runner is strategy-agnostic) |
| REQ-2.3 three baselines (MA, momentum/RS, mean-reversion) | 4, 5, 6 |
| REQ-2.4 explicit declared parameters | 4, 5, 6 (`__init__` params), stored in `self.params` |
| §2 universe-level interface w/ per-ticker convenience | 2 (`Strategy` + `PerTickerStrategy`) |
| §3 runner reads point-in-time from BarStore, needs validation | 7 (uses `history(..., as_of)`; gate raises if unvalidated) |
| §4 adjusted prices used | 4,5,6 (consume `BarStore.history` adjusted close); 7 wires it |

---

## Self-review notes

- **Type consistency:** `Signal(ticker, direction, conviction, rules, strategy, as_of)` is constructed identically in Tasks 1,4,5,6. `Strategy.generate(histories, as_of)` and `PerTickerStrategy.signal_for(ticker, history, as_of)` signatures are used consistently in Tasks 2,4,5,6,7. `StrategyRegistry.{register,get,names}` consistent in Task 3. `StrategyRunner(store, lookback, min_price, min_dollar_volume).run(strategy, as_of)` consistent in Task 7.
- **No placeholders:** every step has runnable code, a command, and an expected result. Golden convictions are arithmetic-checked (MA 80, mean-reversion 50, momentum 100).
- **Math checks:** MA spread 8.0%→conv 80 (k=10); mean-reversion window `[10,10,10,10,5]`→mean 9, std 2, z −2.0→conv 50 (k=25); momentum 5 names, top/bottom 20%→only extremes signal, conv 100 at the ends.
