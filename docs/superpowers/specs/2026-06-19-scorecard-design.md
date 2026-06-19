# Performance Evaluation Scorecard — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 6 of N — the honest scorecard over backtest results
**Source requirements:** Section 7 (REQ-7.1, 7.2, 7.3).
**Depends on:** sub-project 3 (`BacktestResult`: equity curve + trade log), sub-project 1 (`BarStore.benchmark`).

---

## 1. Scope

A `Scorecard` that turns a `BacktestResult` + the SPY benchmark into the honest metrics, a buy-and-hold comparison, and chart-ready series.

**In scope:**
- All REQ-7.1 metrics, **net of costs**: CAGR, Sharpe, Sortino, max drawdown, win rate, profit factor, avg win/avg loss, exposure, turnover.
- Buy-and-hold **SPY comparison** with a plain templated verdict (REQ-7.2).
- Equity-curve and drawdown **data series** (REQ-7.3) — rendering deferred to the report (#7) / web app.
- A small upstream change: the backtester's `equity_curve` gains an **`invested`** column so exposure is computable (backward-compatible).

**Out of scope:** chart image rendering (matplotlib/PNG) — the report and web app consume the series. Free-text narrative — the verdict is templated.

---

## 2. Components

- **`metrics.py`** (pure): `returns_from_equity(equity)`, `cagr(equity, ppy=252)`, `sharpe(returns, rf=0, ppy=252)`, `sortino(returns, rf=0, ppy=252)`, `max_drawdown(equity)`, `exposure(equity, invested)`, `turnover(total_notional, mean_equity)`.
- **`roundtrips.py`**: `round_trips(trade_log)` — FIFO-match SELLs against prior BUYs per ticker into realized P&L (commissions allocated per share); `win_rate`, `profit_factor`, `avg_win`, `avg_loss` over those P&Ls.
- **`benchmark.py`**: `buy_and_hold_return(benchmark_series)`; `verdict(strat_cagr, strat_sharpe, bench_cagr, bench_sharpe)`.
- **`scorecard.py`**: `Scorecard` dataclass + `from_result(result, benchmark_series, ppy=252, rf=0.0)` assembling everything, including `equity_series` and `drawdown_series` DataFrames.

---

## 3. Metric definitions (unambiguous)

- **Returns:** daily simple returns from the (net) equity curve.
- **CAGR:** `(equity[-1]/equity[0])**(ppy/n) − 1`, `n = len(equity)−1`.
- **Sharpe:** `mean(r − rf/ppy) / pstdev(r − rf/ppy) · √ppy` (population std; 0 if std 0).
- **Sortino:** same numerator, denominator = downside deviation `sqrt(mean(min(0, excess)²))`.
- **Max drawdown:** peak-to-trough on equity (same definition as the drawdown breaker).
- **Round-trip P&L:** FIFO; per matched lot `shares·(sell_price − buy_price) − allocated commissions`. **win_rate** = fraction P&L > 0; **profit_factor** = Σwins / |Σlosses| (`inf` if no losses and wins exist); **avg_win/avg_loss** = mean of positive/negative P&Ls.
- **Exposure:** `mean(invested/equity)` over the curve (equity > 0).
- **Turnover:** `Σ|shares·price| (all fills) / mean(equity)`.
- Everything is computed on the **net** equity curve — costs are already baked in by the engine.

---

## 4. Benchmark verdict (REQ-7.2)

Compute SPY buy-and-hold over the same window from `BarStore.benchmark` (already point-in-time total-return adjusted), plus its CAGR and Sharpe. Verdict is templated:
- **"BEATS BENCHMARK"** iff `strat_cagr > bench_cagr` **and** `strat_sharpe >= bench_sharpe`.
- otherwise **"DOES NOT BEAT BENCHMARK after costs and risk — not an edge."**

---

## 5. Upstream change (backtester)

`BacktestEngine` records `invested = Σ shares·close` alongside `equity` each day, so `equity_curve` becomes `[date, equity, invested]`. Backward-compatible: existing tests read the `equity` column and are unaffected; the new column enables exposure.

---

## 6. Testing

Golden, hand-computed, offline:
- `returns_from_equity([100,110,121]) == [0.1, 0.1]`.
- `cagr([100,110], ppy=1) == 0.1`.
- `sharpe([0.01,0.03], rf=0, ppy=1) == 2.0`; sortino against its formula on a known series.
- `max_drawdown([100,120,90]) == 0.25`.
- round-trips: buy 100@10 + sell 100@12 → +200; a winner+loser → win_rate 0.5, profit_factor 2.0, avg_win 200, avg_loss −100.
- `exposure([100,100], [50,100]) == 0.75`; `turnover(2000, 1000) == 2.0`.
- verdict both ways (beats / does not).
- engine: `equity_curve` has an `invested` column equal to held value.
- `Scorecard.from_result` end-to-end on a seeded backtest with a benchmark series.

---

## 7. File structure (proposed)

```
src/barstore/eval/
  __init__.py
  metrics.py
  roundtrips.py
  benchmark.py
  scorecard.py
src/barstore/backtest/engine.py   # modified: equity_curve gains `invested`
tests/
  test_metrics.py  test_roundtrips.py  test_benchmark_eval.py  test_scorecard.py
```

---

## 8. Out of scope / deferred

- Chart rendering (PNG/interactive) → report (#7) / web app.
- Rolling/var-based risk metrics, factor attribution of returns → future.
