# Backtesting Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an event-driven backtester that walks `as_of` forward, executes signal-driven trades at the next bar's open with costs/slippage, tracks a portfolio, and produces an equity curve + trade log — plus walk-forward, sensitivity, and min-trade harnesses.

**Architecture:** A `BacktestEngine` consumes a `StrategyRunner` (signals), a pluggable `PortfolioConstructor` (signals→target weights), and a `CostModel` (commission+slippage). It loops the BarStore-derived trading calendar: execute pending orders at each day's OPEN, mark-to-market at CLOSE, then generate next-day orders from that day's signals. No same-bar fills (REQ-5.1).

**Tech Stack:** Python 3.12+ · pandas/numpy · pytest. Reuses `barstore` (data + strategy layers).

See spec: `docs/superpowers/specs/2026-06-19-backtester-design.md`.

---

## File Structure

```
src/barstore/backtest/
  __init__.py
  cost.py              # CostModel
  portfolio.py         # PortfolioConstructor ABC + EqualWeightTopN
  engine.py            # BacktestEngine + BacktestResult (+ run_gross_and_net)
  walkforward.py       # walk_forward()
  sensitivity.py       # parameter_sensitivity() + is_significant()
tests/
  test_cost.py  test_portfolio.py  test_engine.py
  test_walkforward.py  test_sensitivity.py
```

**Conventions:** prices come from `BarStore.history(..., as_of=end)` (adjusted; Phase-0 convention — one consistent adjusted series for accounting, while *signal* decisions stay point-in-time via the runner's per-day `as_of`). The trading calendar is the sorted distinct `date`s in `bars` within `[start, end]`. Money is float; shares are int (whole-share fills).

---

## Task 1: CostModel + package scaffold

**Files:**
- Create: `src/barstore/backtest/__init__.py` (empty)
- Create: `src/barstore/backtest/cost.py`
- Test: `tests/test_cost.py`

- [ ] **Step 1: Create the empty package file**

```bash
mkdir -p src/barstore/backtest
touch src/barstore/backtest/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_cost.py
from barstore.backtest.cost import CostModel


def test_buy_and_sell_fills_apply_slippage():
    c = CostModel(commission_bps=10.0, slippage_bps=5.0)
    assert c.buy_fill(100.0) == 100.0 * (1 + 5.0 / 1e4)    # 100.05
    assert c.sell_fill(100.0) == 100.0 * (1 - 5.0 / 1e4)   # 99.95


def test_commission_is_bps_of_notional():
    c = CostModel(commission_bps=10.0, slippage_bps=0.0)
    assert c.commission(10000.0) == 10.0                   # 0.1% of 10000


def test_zero_model_has_no_costs():
    z = CostModel.zero()
    assert z.buy_fill(100.0) == 100.0
    assert z.sell_fill(100.0) == 100.0
    assert z.commission(10000.0) == 0.0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_cost.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/backtest/cost.py
from dataclasses import dataclass


@dataclass
class CostModel:
    commission_bps: float = 0.0
    slippage_bps: float = 0.0

    @classmethod
    def zero(cls) -> "CostModel":
        return cls(0.0, 0.0)

    def buy_fill(self, price: float) -> float:
        return price * (1 + self.slippage_bps / 1e4)

    def sell_fill(self, price: float) -> float:
        return price * (1 - self.slippage_bps / 1e4)

    def commission(self, notional: float) -> float:
        return abs(notional) * self.commission_bps / 1e4
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_cost.py -q`
Expected: PASS (all three).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/backtest/__init__.py src/barstore/backtest/cost.py tests/test_cost.py
git commit -m "feat: CostModel (commission + slippage) for backtester"
```

---

## Task 2: PortfolioConstructor + EqualWeightTopN

**Files:**
- Create: `src/barstore/backtest/portfolio.py`
- Test: `tests/test_portfolio.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_portfolio.py
import pytest
from barstore.backtest.portfolio import PortfolioConstructor, EqualWeightTopN
from barstore.strategy.signal import Signal, Direction


def _sig(ticker, direction, conviction):
    return Signal(ticker, direction, conviction, {}, "s", "2020-01-02")


def test_abc_cannot_instantiate():
    with pytest.raises(TypeError):
        PortfolioConstructor()


def test_top_n_picks_highest_conviction_buys_equal_weight():
    signals = [_sig("A", Direction.BUY, 90), _sig("B", Direction.BUY, 70),
               _sig("C", Direction.BUY, 80), _sig("D", Direction.SELL, 99)]
    w = EqualWeightTopN(2).target_weights(signals)
    assert w == {"A": 0.5, "C": 0.5}        # top-2 by conviction; SELL ignored


def test_fewer_buys_than_n_leaves_rest_in_cash():
    w = EqualWeightTopN(4).target_weights([_sig("A", Direction.BUY, 50)])
    assert w == {"A": 0.25}                  # 1/n each; remainder is cash


def test_no_buys_returns_empty():
    assert EqualWeightTopN(3).target_weights([_sig("A", Direction.HOLD, 0)]) == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_portfolio.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/backtest/portfolio.py
from abc import ABC, abstractmethod

from ..strategy.signal import Signal, Direction


class PortfolioConstructor(ABC):
    @abstractmethod
    def target_weights(self, signals: list[Signal]) -> dict[str, float]:
        """Map signals to target portfolio weights (sum <= 1.0; remainder = cash)."""


class EqualWeightTopN(PortfolioConstructor):
    """Long-only Phase-0 default: equal-weight the top-N BUY signals by conviction."""

    def __init__(self, n: int):
        self.n = n

    def target_weights(self, signals: list[Signal]) -> dict[str, float]:
        buys = [s for s in signals if s.direction == Direction.BUY]
        buys.sort(key=lambda s: s.conviction, reverse=True)
        top = buys[: self.n]
        if not top:
            return {}
        w = 1.0 / self.n
        return {s.ticker: w for s in top}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_portfolio.py -q`
Expected: PASS (all four).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/backtest/portfolio.py tests/test_portfolio.py
git commit -m "feat: PortfolioConstructor + EqualWeightTopN default"
```

---

## Task 3: BacktestEngine + BacktestResult

**Files:**
- Create: `src/barstore/backtest/engine.py`
- Test: `tests/test_engine.py`

The event loop: for each calendar date `d` — (1) execute pending orders at `d`'s OPEN, (2) mark-to-market at `d`'s CLOSE → equity point, (3) generate signals `as_of d` → pending orders for the next day. Orders generated on day `d` therefore fill on `d+1` (no same-bar fill). The first possible fill is `dates[1]`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_engine.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"
    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 100, {}, self.name, as_of)


def _store(tmp_path, bars):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame(bars))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof=bars[-1]["date"], history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def _bar(date, o, c):
    return {"ticker": "AAA", "date": date, "open": o, "high": max(o, c), "low": min(o, c),
            "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}


def test_buys_next_open_and_tracks_equity(tmp_path):
    # d1 o100 c100 ; d2 o100 c110 ; d3 o110 c120
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100),
                              _bar("2020-01-03", 100, 110),
                              _bar("2020-01-06", 110, 120)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    assert list(res.equity_curve["equity"]) == [10000.0, 11000.0, 12000.0]
    assert abs(res.net_return - 0.2) < 1e-9
    assert res.num_trades == 1
    assert res.max_drawdown == 0.0
    # the single fill is on d2 (next open after the d1 signal), 100 shares @ 100
    row = res.trade_log.iloc[0]
    assert row["date"] == "2020-01-03" and row["side"] == "BUY"
    assert row["shares"] == 100 and row["price"] == 100.0


def test_no_lookahead_single_day_cannot_fill(tmp_path):
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    assert res.num_trades == 0                       # a day-1 signal has no next bar to fill at
    assert list(res.equity_curve["equity"]) == [10000.0]


def test_gross_beats_net_by_costs(tmp_path):
    # 2-day flat series isolates the buy commission: d1 o100 c100 ; d2 o100 c100
    store = _store(tmp_path, [_bar("2020-01-02", 100, 100), _bar("2020-01-03", 100, 100)])
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    gross, net = eng.run_gross_and_net(AlwaysBuy(), EqualWeightTopN(1),
                                       CostModel(commission_bps=10.0, slippage_bps=0.0),
                                       "2020-01-01", "2020-12-31")
    assert gross.net_return == 0.0                   # flat, no costs
    assert net.total_costs == 10.0                   # 0.1% of a 10000 buy
    assert net.net_return < gross.net_return
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_engine.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/backtest/engine.py
from dataclasses import dataclass

import pandas as pd

from .cost import CostModel
from .portfolio import PortfolioConstructor
from ..strategy.base import Strategy


@dataclass
class BacktestResult:
    equity_curve: pd.DataFrame      # columns: date, equity
    trade_log: pd.DataFrame         # columns: date, ticker, side, shares, price, commission
    net_return: float
    max_drawdown: float
    num_trades: int
    total_costs: float


def _max_drawdown(equities: list[float]) -> float:
    if not equities:
        return 0.0
    peak, mdd = equities[0], 0.0
    for e in equities:
        peak = max(peak, e)
        if peak > 0:
            mdd = max(mdd, (peak - e) / peak)
    return mdd


class BacktestEngine:
    def __init__(self, runner, initial_cash: float = 100000.0):
        self.runner = runner
        self.initial_cash = initial_cash

    def _price_panel(self, start: str, end: str):
        store = self.runner.store
        bars = store._read_table("bars")
        bars = bars[(bars["date"] >= start) & (bars["date"] <= end)]
        dates = sorted(bars["date"].unique())
        panel = {}
        for ticker in bars["ticker"].unique():
            h = store.history(ticker, start, end, as_of=end)   # adjusted (Phase-0 convention)
            panel[ticker] = {r["date"]: (float(r["open"]), float(r["close"]))
                             for _, r in h.iterrows()}
        return dates, panel

    def run(self, strategy: Strategy, constructor: PortfolioConstructor,
            cost_model: CostModel, start: str, end: str) -> BacktestResult:
        dates, panel = self._price_panel(start, end)
        cash = self.initial_cash
        positions: dict[str, int] = {}
        equity_curve, trade_log = [], []
        total_costs = 0.0
        pending: dict[str, float] | None = None

        def op(tk, d):
            return panel.get(tk, {}).get(d, (None, None))[0]

        def cp(tk, d):
            return panel.get(tk, {}).get(d, (None, None))[1]

        for i, d in enumerate(dates):
            # 1) execute pending orders at this day's OPEN
            if pending is not None:
                equity_open = cash + sum(sh * (op(tk, d) or 0.0) for tk, sh in positions.items())
                desired: dict[str, int] = {}
                for tk, w in pending.items():
                    px = op(tk, d)
                    if px is None or px <= 0:
                        continue
                    fill = cost_model.buy_fill(px)
                    desired[tk] = int((equity_open * w) // fill) if fill > 0 else 0
                # sells / reductions first (free up cash)
                for tk in list(positions.keys()):
                    px = op(tk, d)
                    if px is None:
                        continue
                    target = desired.get(tk, 0)
                    if target < positions[tk]:
                        sh = positions[tk] - target
                        fill = cost_model.sell_fill(px)
                        comm = cost_model.commission(sh * fill)
                        cash += sh * fill - comm
                        total_costs += comm + sh * (px - fill)
                        trade_log.append({"date": d, "ticker": tk, "side": "SELL",
                                          "shares": sh, "price": fill, "commission": comm})
                        positions[tk] = target
                        if positions[tk] == 0:
                            del positions[tk]
                # buys / increases
                for tk, target in desired.items():
                    cur = positions.get(tk, 0)
                    if target > cur:
                        sh = target - cur
                        px = op(tk, d)
                        fill = cost_model.buy_fill(px)
                        comm = cost_model.commission(sh * fill)
                        cash -= sh * fill + comm
                        total_costs += comm + sh * (fill - px)
                        trade_log.append({"date": d, "ticker": tk, "side": "BUY",
                                          "shares": sh, "price": fill, "commission": comm})
                        positions[tk] = cur + sh
                pending = None

            # 2) mark to market at this day's CLOSE
            eq = cash + sum(sh * (cp(tk, d) or 0.0) for tk, sh in positions.items())
            equity_curve.append({"date": d, "equity": eq})

            # 3) generate signals as_of d -> pending for next open (skip the last day)
            if i < len(dates) - 1:
                signals = self.runner.run(strategy, as_of=d)
                pending = constructor.target_weights(signals)

        equities = [e["equity"] for e in equity_curve]
        net_return = equities[-1] / self.initial_cash - 1.0 if equities else 0.0
        return BacktestResult(
            equity_curve=pd.DataFrame(equity_curve, columns=["date", "equity"]),
            trade_log=pd.DataFrame(trade_log,
                                   columns=["date", "ticker", "side", "shares", "price", "commission"]),
            net_return=net_return,
            max_drawdown=_max_drawdown(equities),
            num_trades=len(trade_log),
            total_costs=total_costs,
        )

    def run_gross_and_net(self, strategy, constructor, cost_model, start, end):
        gross = self.run(strategy, constructor, CostModel.zero(), start, end)
        net = self.run(strategy, constructor, cost_model, start, end)
        return gross, net
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_engine.py -v`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/backtest/engine.py tests/test_engine.py
git commit -m "feat: BacktestEngine (next-open fills, costs, equity curve)"
```

---

## Task 4: Walk-forward / out-of-sample harness

**Files:**
- Create: `src/barstore/backtest/walkforward.py`
- Test: `tests/test_walkforward.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_walkforward.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.backtest.walkforward import walk_forward


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"
    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 100, {}, self.name, as_of)


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": d, "open": 100, "high": 100, "low": 100,
         "close": 100, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for d in ["2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07"]
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-07", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_walk_forward_reports_is_and_oos_separately(tmp_path):
    eng = BacktestEngine(StrategyRunner(_store(tmp_path), lookback=10), initial_cash=10000.0)
    splits = [("2020-01-01", "2020-01-03", "2020-01-06", "2020-01-31")]
    results = walk_forward(eng, lambda: AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), splits)
    assert len(results) == 1
    is_curve = results[0]["in_sample"].equity_curve
    oos_curve = results[0]["out_of_sample"].equity_curve
    assert list(is_curve["date"]) == ["2020-01-02", "2020-01-03"]
    assert list(oos_curve["date"]) == ["2020-01-06", "2020-01-07"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_walkforward.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/backtest/walkforward.py
def walk_forward(engine, build_strategy, constructor, cost_model, splits):
    """Run engine on each (is_start, is_end, oos_start, oos_end) split; report IS and
    OOS separately so in-sample-only winners are exposed (REQ-5.3).

    `build_strategy` is a zero-arg factory returning a fresh Strategy per window.
    """
    results = []
    for is_start, is_end, oos_start, oos_end in splits:
        strat = build_strategy()
        is_res = engine.run(strat, constructor, cost_model, is_start, is_end)
        oos_res = engine.run(strat, constructor, cost_model, oos_start, oos_end)
        results.append({"in_sample": is_res, "out_of_sample": oos_res})
    return results
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_walkforward.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/barstore/backtest/walkforward.py tests/test_walkforward.py
git commit -m "feat: walk-forward out-of-sample harness"
```

---

## Task 5: Parameter sensitivity + min-trade guard

**Files:**
- Create: `src/barstore/backtest/sensitivity.py`
- Test: `tests/test_sensitivity.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_sensitivity.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine, BacktestResult
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.backtest.sensitivity import parameter_sensitivity, is_significant


class Toggle(PerTickerStrategy):
    """BUYs only when active=True, else always HOLD (no trades)."""
    name = "toggle"
    def __init__(self, active=True):
        super().__init__(active=active)
    def signal_for(self, ticker, history, as_of):
        d = Direction.BUY if self.params["active"] else Direction.HOLD
        return Signal(ticker, d, 100, {}, self.name, as_of)


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": d, "open": 100, "high": 130, "low": 100,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for d, c in [("2020-01-02", 100), ("2020-01-03", 110), ("2020-01-06", 120)]
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_is_significant_threshold():
    res = BacktestResult(pd.DataFrame(), pd.DataFrame(), 0.1, 0.0, 3, 0.0)
    assert is_significant(res, min_trades=3) is True
    assert is_significant(res, min_trades=5) is False


def test_sensitivity_returns_metric_per_combo_and_flags_fragile(tmp_path):
    eng = BacktestEngine(StrategyRunner(_store(tmp_path), lookback=10), initial_cash=10000.0)
    report = parameter_sensitivity(
        lambda **p: Toggle(**p),
        grid=[{"active": True}, {"active": False}],
        engine=eng, constructor=EqualWeightTopN(1), cost_model=CostModel.zero(),
        start="2020-01-01", end="2020-12-31",
    )
    assert len(report.metrics) == 2
    # active=True profits on the uptrend; active=False never trades -> 0.0
    vals = sorted(report.metrics.values())
    assert vals[0] == 0.0 and vals[1] > 0.0
    assert report.fragile is True            # collapses outside one setting
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_sensitivity.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/backtest/sensitivity.py
from dataclasses import dataclass


@dataclass
class SensitivityReport:
    metrics: dict           # frozenset(param items) -> metric value
    fragile: bool           # True if performance collapses outside a narrow setting


def is_significant(result, min_trades: int) -> bool:
    """REQ-5.6: refuse to trust a result with too few trades."""
    return result.num_trades >= min_trades


def parameter_sensitivity(build_strategy, grid, engine, constructor, cost_model,
                          start, end, metric=lambda r: r.net_return, threshold: float = 0.5):
    """Run the backtest across each parameter combo; report the metric per combo and
    flag a fragile (single-setting) result (REQ-5.5).

    `grid` is a list of param dicts. `build_strategy(**combo)` returns a Strategy.
    """
    metrics = {}
    for combo in grid:
        strat = build_strategy(**combo)
        res = engine.run(strat, constructor, cost_model, start, end)
        metrics[frozenset(combo.items())] = metric(res)

    vals = list(metrics.values())
    spread = max(vals) - min(vals)
    scale = max((abs(v) for v in vals), default=0.0)
    fragile = scale > 0 and spread > threshold * scale
    return SensitivityReport(metrics=metrics, fragile=fragile)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_sensitivity.py -q`
Expected: PASS (both).

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (data + strategy + backtest layers).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/backtest/sensitivity.py tests/test_sensitivity.py
git commit -m "feat: parameter-sensitivity sweep + min-trade significance guard"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-5.1 point-in-time / no look-ahead (next-open fills) | 3 (event loop; `test_no_lookahead_single_day_cannot_fill`) |
| REQ-5.2 transaction costs + slippage, gross AND net | 1 (CostModel), 3 (`run_gross_and_net`) |
| REQ-5.3 walk-forward / out-of-sample | 4 |
| REQ-5.4 survivorship flag | inherited from `BarStore` (data layer); engine reads the same store |
| REQ-5.5 parameter-sensitivity | 5 (`parameter_sensitivity`, `fragile`) |
| REQ-5.6 minimum trade count | 5 (`is_significant`) |
| §2 next-bar-open execution | 3 |
| §3 pluggable PortfolioConstructor + EqualWeightTopN | 2 |
| §3 equity curve + trade log + net return + max DD + trade count | 3 (BacktestResult) |

---

## Self-review notes

- **Type consistency:** `BacktestEngine(runner, initial_cash).run(strategy, constructor, cost_model, start, end) -> BacktestResult` and `.run_gross_and_net(...)` used identically in Tasks 3,4,5. `CostModel(commission_bps, slippage_bps)` / `.zero()` / `.buy_fill` / `.sell_fill` / `.commission` consistent (Tasks 1,3). `EqualWeightTopN(n).target_weights(signals)` consistent (Tasks 2,3,4,5). `BacktestResult` fields (`equity_curve, trade_log, net_return, max_drawdown, num_trades, total_costs`) used identically in Tasks 3,5.
- **No placeholders:** every step ships runnable code + command + expected result.
- **Hand-computed goldens:** engine 3-day run → equity `[10000, 11000, 12000]`, net `0.2`, 1 trade (fill on `2020-01-03` @ 100, 100 shares); cost run → `total_costs == 10.0` (0.1% of 10000), gross `0.0` > net; single-day run → 0 trades (look-ahead guard).
- **Phase-0 pricing convention** (`as_of=end` adjusted panel for accounting) is documented in Conventions; signal decisions remain point-in-time via the runner.
