# Performance Evaluation Scorecard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the honest scorecard — net-of-cost performance metrics, FIFO trade stats, a buy-and-hold SPY verdict, and equity/drawdown series — over a `BacktestResult`.

**Architecture:** Pure metric functions (`metrics.py`), FIFO round-trip P&L (`roundtrips.py`), benchmark comparison (`benchmark.py`), assembled by a `Scorecard` dataclass (`scorecard.py`). A one-line backtester change adds an `invested` column to the equity curve so exposure is computable.

**Tech Stack:** Python 3.12+ · pandas · `statistics` stdlib · pytest. Reuses `barstore` backtest/data layers.

See spec: `docs/superpowers/specs/2026-06-19-scorecard-design.md`.

---

## File Structure

```
src/barstore/eval/
  __init__.py
  metrics.py       # returns/cagr/sharpe/sortino/max_drawdown/exposure/turnover
  roundtrips.py    # FIFO round-trip P&L + win_rate/profit_factor/avg_win/avg_loss
  benchmark.py     # buy_and_hold_return + verdict
  scorecard.py     # Scorecard dataclass + from_result
src/barstore/backtest/engine.py   # modified: equity_curve gains `invested`
tests/
  test_engine_invested.py  test_metrics.py  test_roundtrips.py
  test_benchmark_eval.py  test_scorecard.py
```

---

## Task 1: Backtester `invested` column

**Files:**
- Modify: `src/barstore/backtest/engine.py` (mark-to-market block)
- Test: `tests/test_engine_invested.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_engine_invested.py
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


def _bar(date, o, c):
    return {"ticker": "AAA", "date": date, "open": o, "high": max(o, c), "low": min(o, c),
            "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}


def test_equity_curve_has_invested_column(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([_bar("2020-01-02", 100, 100),
                                   _bar("2020-01-03", 100, 110)]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-03", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")
    assert "invested" in res.equity_curve.columns
    # day 1: all cash -> invested 0 ; day 2: bought 100 sh @100, close 110 -> invested 11000
    assert list(res.equity_curve["invested"]) == [0.0, 11000.0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_engine_invested.py -q`
Expected: FAIL — `'invested' not in columns` (KeyError or assertion).

- [ ] **Step 3: Modify the mark-to-market block in `engine.py`**

Replace the existing block:

```python
            # 2) mark to market at this day's CLOSE (carry last close over gaps)
            eq = cash + sum(
                sh * (cp(tk, d) if cp(tk, d) is not None else last_close.get(tk, 0.0))
                for tk, sh in positions.items())
            equity_curve.append({"date": d, "equity": eq})
            for tk in positions:
                c = cp(tk, d)
                if c is not None:
                    last_close[tk] = c
```

with:

```python
            # 2) mark to market at this day's CLOSE (carry last close over gaps)
            invested = sum(
                sh * (cp(tk, d) if cp(tk, d) is not None else last_close.get(tk, 0.0))
                for tk, sh in positions.items())
            eq = cash + invested
            equity_curve.append({"date": d, "equity": eq, "invested": invested})
            for tk in positions:
                c = cp(tk, d)
                if c is not None:
                    last_close[tk] = c
```

And update the `BacktestResult` construction's equity-curve columns:

```python
            equity_curve=pd.DataFrame(equity_curve, columns=["date", "equity", "invested"]),
```

- [ ] **Step 4: Run the test (and the existing engine tests) to verify pass**

Run: `pytest tests/test_engine_invested.py tests/test_engine.py -q`
Expected: PASS (new test + all existing engine tests still green — they read the `equity` column).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/backtest/engine.py tests/test_engine_invested.py
git commit -m "feat: backtester records daily invested value (enables exposure)"
```

---

## Task 2: Metrics

**Files:**
- Create: `src/barstore/eval/__init__.py` (empty)
- Create: `src/barstore/eval/metrics.py`
- Test: `tests/test_metrics.py`

- [ ] **Step 1: Create the empty package file**

```bash
mkdir -p src/barstore/eval
touch src/barstore/eval/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_metrics.py
from barstore.eval import metrics


def test_returns_from_equity():
    assert metrics.returns_from_equity([100, 110, 121]) == [0.1, 0.1]


def test_cagr():
    assert abs(metrics.cagr([100, 110], periods_per_year=1) - 0.1) < 1e-9


def test_sharpe_known_series():
    # returns [0.01, 0.03]: mean 0.02, pstdev 0.01, ppy 1 -> 2.0
    assert abs(metrics.sharpe([0.01, 0.03], rf=0.0, periods_per_year=1) - 2.0) < 1e-9


def test_sortino_matches_formula():
    # returns [0.04, -0.02], ppy 1: mean 0.01, downside dev sqrt(0.0002)
    expected = 0.01 / (0.0002 ** 0.5)
    assert abs(metrics.sortino([0.04, -0.02], rf=0.0, periods_per_year=1) - expected) < 1e-9


def test_max_drawdown():
    assert abs(metrics.max_drawdown([100, 120, 90]) - 0.25) < 1e-9


def test_exposure():
    assert abs(metrics.exposure([100, 100], [50, 100]) - 0.75) < 1e-9


def test_turnover():
    assert metrics.turnover(2000.0, 1000.0) == 2.0
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_metrics.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/eval/metrics.py
import statistics


def returns_from_equity(equity: list[float]) -> list[float]:
    return [equity[i] / equity[i - 1] - 1.0 for i in range(1, len(equity))
            if equity[i - 1] != 0]


def cagr(equity: list[float], periods_per_year: int = 252) -> float:
    if len(equity) < 2 or equity[0] <= 0:
        return 0.0
    n = len(equity) - 1
    return (equity[-1] / equity[0]) ** (periods_per_year / n) - 1.0


def sharpe(returns: list[float], rf: float = 0.0, periods_per_year: int = 252) -> float:
    if len(returns) < 2:
        return 0.0
    rf_d = rf / periods_per_year
    excess = [r - rf_d for r in returns]
    sd = statistics.pstdev(excess)
    if sd == 0:
        return 0.0
    return (statistics.mean(excess) / sd) * (periods_per_year ** 0.5)


def sortino(returns: list[float], rf: float = 0.0, periods_per_year: int = 252) -> float:
    if not returns:
        return 0.0
    rf_d = rf / periods_per_year
    excess = [r - rf_d for r in returns]
    downside = [min(0.0, e) for e in excess]
    dd = (sum(d * d for d in downside) / len(downside)) ** 0.5
    if dd == 0:
        return 0.0
    return (statistics.mean(excess) / dd) * (periods_per_year ** 0.5)


def max_drawdown(equity: list[float]) -> float:
    if not equity:
        return 0.0
    peak, mdd = equity[0], 0.0
    for e in equity:
        peak = max(peak, e)
        if peak > 0:
            mdd = max(mdd, (peak - e) / peak)
    return mdd


def exposure(equity: list[float], invested: list[float]) -> float:
    vals = [inv / eq for inv, eq in zip(invested, equity) if eq > 0]
    return sum(vals) / len(vals) if vals else 0.0


def turnover(total_notional: float, mean_equity: float) -> float:
    return total_notional / mean_equity if mean_equity > 0 else 0.0
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_metrics.py -q`
Expected: PASS (all seven).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/eval/__init__.py src/barstore/eval/metrics.py tests/test_metrics.py
git commit -m "feat: performance metrics (cagr/sharpe/sortino/dd/exposure/turnover)"
```

---

## Task 3: FIFO round-trips & trade stats

**Files:**
- Create: `src/barstore/eval/roundtrips.py`
- Test: `tests/test_roundtrips.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_roundtrips.py
import pandas as pd
from barstore.eval import roundtrips


def _log(rows):
    return pd.DataFrame(rows, columns=["date", "ticker", "side", "shares", "price", "commission"])


def test_round_trip_pnl_single():
    log = _log([
        {"date": "2020-01-02", "ticker": "A", "side": "BUY", "shares": 100, "price": 10.0, "commission": 0.0},
        {"date": "2020-01-03", "ticker": "A", "side": "SELL", "shares": 100, "price": 12.0, "commission": 0.0},
    ])
    assert roundtrips.round_trips(log) == [200.0]      # 100 * (12 - 10)


def test_win_rate_profit_factor_avg():
    log = _log([
        {"date": "2020-01-02", "ticker": "A", "side": "BUY", "shares": 100, "price": 10.0, "commission": 0.0},
        {"date": "2020-01-03", "ticker": "A", "side": "SELL", "shares": 100, "price": 12.0, "commission": 0.0},
        {"date": "2020-01-02", "ticker": "B", "side": "BUY", "shares": 100, "price": 10.0, "commission": 0.0},
        {"date": "2020-01-03", "ticker": "B", "side": "SELL", "shares": 100, "price": 9.0, "commission": 0.0},
    ])
    trips = roundtrips.round_trips(log)
    assert sorted(trips) == [-100.0, 200.0]
    assert roundtrips.win_rate(trips) == 0.5
    assert roundtrips.profit_factor(trips) == 2.0
    assert roundtrips.avg_win(trips) == 200.0
    assert roundtrips.avg_loss(trips) == -100.0


def test_commission_reduces_pnl():
    log = _log([
        {"date": "2020-01-02", "ticker": "A", "side": "BUY", "shares": 100, "price": 10.0, "commission": 5.0},
        {"date": "2020-01-03", "ticker": "A", "side": "SELL", "shares": 100, "price": 12.0, "commission": 5.0},
    ])
    assert roundtrips.round_trips(log) == [190.0]      # 200 - 5 - 5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_roundtrips.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/eval/roundtrips.py
from collections import deque


def round_trips(trade_log) -> list[float]:
    """FIFO-match SELLs against prior BUYs per ticker; return realized P&L per matched
    lot, with per-share commissions from both legs subtracted."""
    lots: dict[str, deque] = {}
    pnls = []
    rows = trade_log.sort_values("date").to_dict("records") if len(trade_log) else []
    for r in rows:
        tk, side = r["ticker"], r["side"]
        sh, px, comm = int(r["shares"]), float(r["price"]), float(r["commission"])
        lots.setdefault(tk, deque())
        if side == "BUY":
            cps = comm / sh if sh else 0.0
            lots[tk].append([sh, px, cps])
        elif side == "SELL":
            sell_cps = comm / sh if sh else 0.0
            remaining = sh
            while remaining > 0 and lots[tk]:
                lot = lots[tk][0]
                matched = min(remaining, lot[0])
                pnl = matched * (px - lot[1]) - matched * lot[2] - matched * sell_cps
                pnls.append(pnl)
                lot[0] -= matched
                remaining -= matched
                if lot[0] == 0:
                    lots[tk].popleft()
    return pnls


def win_rate(pnls: list[float]) -> float:
    if not pnls:
        return 0.0
    return sum(1 for p in pnls if p > 0) / len(pnls)


def profit_factor(pnls: list[float]) -> float:
    wins = sum(p for p in pnls if p > 0)
    losses = sum(-p for p in pnls if p < 0)
    if losses == 0:
        return float("inf") if wins > 0 else 0.0
    return wins / losses


def avg_win(pnls: list[float]) -> float:
    w = [p for p in pnls if p > 0]
    return sum(w) / len(w) if w else 0.0


def avg_loss(pnls: list[float]) -> float:
    losing = [p for p in pnls if p < 0]
    return sum(losing) / len(losing) if losing else 0.0
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_roundtrips.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/eval/roundtrips.py tests/test_roundtrips.py
git commit -m "feat: FIFO round-trip P&L + trade stats"
```

---

## Task 4: Benchmark comparison & verdict

**Files:**
- Create: `src/barstore/eval/benchmark.py`
- Test: `tests/test_benchmark_eval.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_benchmark_eval.py
import pandas as pd
from barstore.eval import benchmark


def test_buy_and_hold_return():
    series = pd.DataFrame({"date": ["2020-01-02", "2020-01-03"], "close": [100.0, 110.0]})
    assert abs(benchmark.buy_and_hold_return(series) - 0.1) < 1e-9


def test_verdict_beats_requires_cagr_and_sharpe():
    assert benchmark.verdict(0.20, 1.5, 0.10, 1.0) == "BEATS BENCHMARK"


def test_verdict_does_not_beat_when_sharpe_lower():
    v = benchmark.verdict(0.20, 0.8, 0.10, 1.0)
    assert "DOES NOT BEAT BENCHMARK" in v


def test_verdict_does_not_beat_when_cagr_lower():
    v = benchmark.verdict(0.05, 2.0, 0.10, 1.0)
    assert "DOES NOT BEAT BENCHMARK" in v
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_benchmark_eval.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/eval/benchmark.py
def buy_and_hold_return(benchmark_series) -> float:
    closes = benchmark_series.sort_values("date")["close"].tolist()
    if len(closes) < 2 or closes[0] <= 0:
        return 0.0
    return closes[-1] / closes[0] - 1.0


def verdict(strat_cagr: float, strat_sharpe: float,
            bench_cagr: float, bench_sharpe: float) -> str:
    if strat_cagr > bench_cagr and strat_sharpe >= bench_sharpe:
        return "BEATS BENCHMARK"
    return "DOES NOT BEAT BENCHMARK after costs and risk — not an edge."
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_benchmark_eval.py -q`
Expected: PASS (all four).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/eval/benchmark.py tests/test_benchmark_eval.py
git commit -m "feat: benchmark buy-and-hold return + verdict"
```

---

## Task 5: Scorecard assembly

**Files:**
- Create: `src/barstore/eval/scorecard.py`
- Test: `tests/test_scorecard.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_scorecard.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.base import PerTickerStrategy
from barstore.strategy.signal import Signal, Direction
from barstore.backtest.engine import BacktestEngine
from barstore.backtest.portfolio import EqualWeightTopN
from barstore.backtest.cost import CostModel
from barstore.eval.scorecard import Scorecard


class AlwaysBuy(PerTickerStrategy):
    name = "always_buy"
    def signal_for(self, ticker, history, as_of):
        return Signal(ticker, Direction.BUY, 100, {}, self.name, as_of)


def _bar(date, o, c):
    return {"ticker": "AAA", "date": date, "open": o, "high": max(o, c), "low": min(o, c),
            "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}


def test_scorecard_from_result(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([_bar("2020-01-02", 100, 100),
                                   _bar("2020-01-03", 100, 110),
                                   _bar("2020-01-06", 110, 120)]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    eng = BacktestEngine(StrategyRunner(store, lookback=10), initial_cash=10000.0)
    res = eng.run(AlwaysBuy(), EqualWeightTopN(1), CostModel.zero(), "2020-01-01", "2020-12-31")

    bench_series = pd.DataFrame({"date": ["2020-01-02", "2020-01-06"], "close": [100.0, 105.0]})
    sc = Scorecard.from_result(res, bench_series, periods_per_year=1, rf=0.0)

    assert abs(sc.net_return - 0.2) < 1e-9
    assert sc.num_trades == 1
    assert abs(sc.benchmark_return - 0.05) < 1e-9       # SPY 100 -> 105
    assert sc.max_drawdown == 0.0
    assert list(sc.equity_series["equity"]) == [10000.0, 11000.0, 12000.0]
    assert list(sc.drawdown_series["drawdown"]) == [0.0, 0.0, 0.0]
    assert isinstance(sc.verdict, str)
    assert sc.exposure > 0.0                              # capital was deployed
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_scorecard.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/eval/scorecard.py
from dataclasses import dataclass

import pandas as pd

from . import metrics, roundtrips
from . import benchmark as bench


def _drawdown_series(equity_curve: pd.DataFrame) -> pd.DataFrame:
    rows, peak = [], None
    for _, r in equity_curve.iterrows():
        e = float(r["equity"])
        peak = e if peak is None else max(peak, e)
        dd = (peak - e) / peak if peak > 0 else 0.0
        rows.append({"date": r["date"], "drawdown": dd})
    return pd.DataFrame(rows, columns=["date", "drawdown"])


@dataclass
class Scorecard:
    cagr: float
    sharpe: float
    sortino: float
    max_drawdown: float
    win_rate: float
    profit_factor: float
    avg_win: float
    avg_loss: float
    exposure: float
    turnover: float
    net_return: float
    num_trades: int
    benchmark_return: float
    verdict: str
    equity_series: pd.DataFrame
    drawdown_series: pd.DataFrame

    @classmethod
    def from_result(cls, result, benchmark_series, periods_per_year: int = 252,
                    rf: float = 0.0) -> "Scorecard":
        ec = result.equity_curve
        equity = [float(x) for x in ec["equity"]]
        invested = [float(x) for x in ec["invested"]] if "invested" in ec.columns else [0.0] * len(equity)
        rets = metrics.returns_from_equity(equity)
        trips = roundtrips.round_trips(result.trade_log)

        strat_cagr = metrics.cagr(equity, periods_per_year)
        strat_sharpe = metrics.sharpe(rets, rf, periods_per_year)

        b_closes = benchmark_series.sort_values("date")["close"].tolist()
        b_cagr = metrics.cagr(b_closes, periods_per_year)
        b_sharpe = metrics.sharpe(metrics.returns_from_equity(b_closes), rf, periods_per_year)

        total_notional = (float((result.trade_log["shares"] * result.trade_log["price"]).sum())
                          if len(result.trade_log) else 0.0)
        mean_equity = sum(equity) / len(equity) if equity else 0.0

        return cls(
            cagr=strat_cagr,
            sharpe=strat_sharpe,
            sortino=metrics.sortino(rets, rf, periods_per_year),
            max_drawdown=metrics.max_drawdown(equity),
            win_rate=roundtrips.win_rate(trips),
            profit_factor=roundtrips.profit_factor(trips),
            avg_win=roundtrips.avg_win(trips),
            avg_loss=roundtrips.avg_loss(trips),
            exposure=metrics.exposure(equity, invested),
            turnover=metrics.turnover(total_notional, mean_equity),
            net_return=result.net_return,
            num_trades=result.num_trades,
            benchmark_return=bench.buy_and_hold_return(benchmark_series),
            verdict=bench.verdict(strat_cagr, strat_sharpe, b_cagr, b_sharpe),
            equity_series=ec[["date", "equity"]].copy(),
            drawdown_series=_drawdown_series(ec),
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_scorecard.py -v`
Expected: PASS.

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (data + strategy + backtest + ranking + risk + eval).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/eval/scorecard.py tests/test_scorecard.py
git commit -m "feat: Scorecard assembling metrics + benchmark verdict + series"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-7.1 CAGR/Sharpe/Sortino/maxDD/exposure/turnover, net | 2 (+5 assembles) |
| REQ-7.1 win rate / profit factor / avg win-loss | 3 (+5) |
| REQ-7.1 exposure needs invested | 1 (engine), 2 (`exposure`), 5 |
| REQ-7.2 buy-and-hold SPY comparison + plain verdict | 4 (+5) |
| REQ-7.3 equity-curve + drawdown series | 5 (`equity_series`, `drawdown_series`) |

---

## Self-review notes

- **Type consistency:** `metrics.*` signatures used identically in Tasks 2 and 5. `roundtrips.round_trips/win_rate/profit_factor/avg_win/avg_loss` consistent (Tasks 3, 5). `benchmark.buy_and_hold_return/verdict` consistent (Tasks 4, 5). `Scorecard.from_result(result, benchmark_series, periods_per_year, rf)` matches its test. The engine change (Task 1) adds `invested` which Task 5 consumes.
- **No placeholders:** every step ships runnable code + command + expected result.
- **Hand-computed goldens:** returns `[0.1,0.1]`; cagr `0.1` (ppy 1); sharpe `2.0`; sortino vs formula; maxDD `0.25`; round-trips `200`, win_rate `0.5`, profit_factor `2.0`; exposure `0.75`; turnover `2.0`; benchmark `0.05`; full scorecard net `0.2`.
