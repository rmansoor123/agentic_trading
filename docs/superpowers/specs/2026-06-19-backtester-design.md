# Backtesting Engine — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 3 of N — the event-driven backtester, where backtest honesty lives
**Source requirements:** Section 5 (REQ-5.1 … REQ-5.6) of the system requirements.
**Depends on:** Sub-project 1 (`BarStore`, point-in-time data) and sub-project 2 (`Strategy` + `StrategyRunner`, signals).

---

## 1. Scope

Build the **event-driven simulation engine** plus the harnesses that make a backtest trustworthy.

**In scope:**
- A `BacktestEngine` that walks `as_of` forward day by day, turns signals into trades, applies costs/slippage, tracks a portfolio, and produces an equity curve + trade log.
- A pluggable `PortfolioConstructor` interface with an `EqualWeightTopN` default (real risk sizing arrives in sub-project #5 via the same interface).
- A `CostModel` (commission + slippage); results reported **gross AND net** (REQ-5.2).
- **Walk-forward / out-of-sample** evaluation (REQ-5.3).
- **Parameter-sensitivity** sweep (REQ-5.5).
- **Minimum-trade-count** significance guard (REQ-5.6).

**Out of scope:**
- Full risk-adjusted scorecard — Sharpe, Sortino, profit factor, win rate, turnover — and equity/drawdown charts → sub-project #6 (Section 7). This engine emits net return, max drawdown, and trade count, which is enough for walk-forward to compare windows.
- Real volatility/risk-based position sizing, stops, drawdown circuit-breaker → sub-project #5 (Section 6).
- Shorting — Phase 0 is long-only.

---

## 2. The rigor heart: execution timing (REQ-5.1, no look-ahead)

Enforced in code, because this is the #1 source of fake backtest profit:

- Signals for day `t` are computed from data **through `t`'s close** — via `StrategyRunner.run(strategy, as_of=t)`, which is already point-in-time safe (only data with `date <= t`, only corporate actions known by `t`).
- The resulting trades execute at the **next session's OPEN (`t+1`)** — never the same bar. A signal can never fill at a price it already saw.
- The portfolio is marked-to-market at each day's **close** to build the equity curve.

A look-ahead guard test asserts a signal generated from `t`'s close cannot produce a fill at `t`'s price.

**Known Phase-0 convention (accounting adjustment basis):** fill/mark prices come from one consistent adjusted series (`history(..., as_of=end)`). The *decision* side is strictly point-in-time (the runner adjusts `as_of=d`), so the strategy can never see the future — REQ-5.1 holds for decisions. Using a single consistent adjusted basis for *accounting* is the standard backtest approach and keeps the equity curve continuous across splits (verified by a split-in-window test); the alternative of re-adjusting per day with a fixed share count would inject fake split discontinuities. The fully point-in-time-correct accounting (raw prices + explicit share/cash corporate-action events in the portfolio) is a documented future refinement, relevant only once the survivorship-free, corporate-action-rich dataset is in use.

---

## 3. Components & data flow

```
BacktestEngine.run(strategy, constructor, cost_model, start, end, rebalance="daily")
        │  trading_dates = BarStore-derived calendar within [start, end]
        │  for each rebalance date t (except the last):
        │      signals = StrategyRunner.run(strategy, as_of=t)
        │      targets = constructor.target_weights(signals)        # {ticker: weight}
        │      execute Δ(current → targets) at t+1 OPEN via cost_model
        │      mark-to-market at t close → equity point
        ▼
   BacktestResult {
       equity_curve: DataFrame[date, equity],
       trade_log:    DataFrame[date, ticker, side, shares, price, commission],
       net_return: float, max_drawdown: float, num_trades: int, total_costs: float,
   }
```

- **`PortfolioConstructor`** (ABC): `target_weights(signals: list[Signal]) -> dict[str, float]`. Weights sum to ≤ 1.0 (remainder = cash).
  - **`EqualWeightTopN(n)`** default: keep BUY signals, rank by conviction desc, take top `n`, weight `1/n` each. SELL/HOLD → 0 (long-only Phase 0). Fewer than `n` BUYs → weight what exists, rest cash.
- **`CostModel(commission_bps, slippage_bps)`**: buy fill = `price * (1 + slippage_bps/1e4)`, sell fill = `price * (1 - slippage_bps/1e4)`; commission = `abs(notional) * commission_bps/1e4`. A `CostModel.zero()` returns a no-cost model.
- **Gross vs net (REQ-5.2):** run the simulation twice — once with the real `cost_model`, once with `CostModel.zero()` — and report both; net is the headline. Share sizing uses the **pre-cost** price (`int(equity·w // open)`), so the gross and net runs take the *identical share path* and costs differ only in cash — making gross − net a clean cost attribution rather than two divergent simulations.
- **Gap handling:** a held name missing a bar on a date is valued at its **carried-forward last known close**, never $0, so gaps/halts don't inject a fake drawdown.
- **Trading calendar:** the sorted distinct `date`s present in `BarStore` bars within `[start, end]` (the data layer already validated calendar consistency). Execution at `t+1` uses the next date in this list.
- **Portfolio accounting:** cash + share positions; equity = cash + Σ(shares × close). Marked at each close. Trades change cash by `∓(shares × fill) − commission`.

---

## 4. Honesty harnesses

- **Walk-forward / OOS (REQ-5.3):** `walk_forward(engine, strategy_factory, splits)` runs the engine on each `(in_sample, out_of_sample)` window and returns per-window `BacktestResult`s, with IS and OOS reported **separately**. Phase 0 supports an explicit list of date splits (a single IS/OOS split is the minimal case). No parameter optimization here — that is the ranking layer (#4); this proves the OOS-separation machinery.
- **Parameter-sensitivity (REQ-5.5):** `parameter_sensitivity(strategy_factory, param_grid, engine, start, end, metric)` runs the backtest across each parameter combination and returns the chosen metric (default net return) per combo, plus a `fragile` flag when performance collapses outside a narrow setting (configurable dispersion threshold).
- **Minimum-trade-count (REQ-5.6):** `is_significant(result, min_trades)` returns False when `result.num_trades < min_trades`; the sensitivity/walk-forward reporters surface this so an under-traded "winner" is never trusted.

---

## 5. Testing

Golden tests on tiny synthetic series with hand-computed expected outcomes:
- **Fills at t+1 open:** a 2-name, few-day series where a known BUY on day `t` fills at day `t+1`'s open at a known price; assert the trade log and resulting cash/shares.
- **Equity curve & net return:** hand-compute the mark-to-market path and final net return for a tiny run.
- **Cost drag:** assert exact commission + slippage on a single round-trip; assert gross > net by exactly the cost total.
- **Look-ahead guard:** assert no fill ever occurs at the signal bar's own price.
- **Walk-forward:** assert IS and OOS windows cover the right dates and are reported separately.
- **Sensitivity:** assert the sweep returns one metric per combo and flags a fragile (single-setting) result.
- **Min-trades:** assert the guard rejects a result below threshold.

All offline — synthetic `BarStore` fixtures, no network, no token.

---

## 6. File structure (proposed)

```
src/barstore/backtest/
  __init__.py
  cost.py              # CostModel
  portfolio.py         # PortfolioConstructor ABC + EqualWeightTopN
  engine.py            # BacktestEngine + BacktestResult
  walkforward.py       # walk_forward()
  sensitivity.py       # parameter_sensitivity() + is_significant()
tests/
  test_cost.py  test_portfolio.py  test_engine.py
  test_walkforward.py  test_sensitivity.py
```

---

## 7. Out of scope / deferred

- Sharpe/Sortino/profit factor/win rate/turnover, equity & drawdown charts, benchmark comparison rendering → sub-project #6.
- Volatility-target / risk-based sizing, per-trade stops, account-level drawdown circuit-breaker → sub-project #5 (plugs into `PortfolioConstructor` / the engine loop).
- Shorting, intraday fills, partial fills, market-impact models → not in Phase 0.
