# Risk Module — Design Spec

**Date:** 2026-06-19
**Status:** Approved (design); pending implementation plan
**Sub-project:** 5 of N — risk management on top of ranking + backtester
**Source requirements:** Section 6 (REQ-6.1, 6.2, 6.3); also supplies the stop level for REQ-3.2.
**Depends on:** sub-projects 1 (`BarStore`), 2 (`Signal`), 3 (`PortfolioConstructor` interface), 4 (ranked signals feed it).

---

## 1. Scope

**In scope:**
- Pluggable position sizing — `FixedFractional` and `VolatilityTarget` (both first-class; choice is explicit in config, neither privileged).
- Hard caps: max position weight per name, max total exposure (REQ-6.1).
- Per-trade stop-loss level calculator (REQ-3.2 / 6.2).
- Account-level max-drawdown circuit breaker (REQ-6.2).
- Sector-based concentration limiter (REQ-6.3).
- `RiskManagedConstructor` — implements the existing `PortfolioConstructor` interface and is the real drop-in for the backtester (replaces `EqualWeightTopN`).

**Out of scope (downstream):** the *enforcement loops* — applying stops bar-by-bar and halting on the drawdown breach in the live recommendation flow — wire into the report (#7) and paper/live mode (#8). #5 builds the reusable components they call. Return-correlation clustering is a future refinement (sector grouping now).

---

## 2. Key integration insight (no interface change)

`Signal` already carries `as_of`. So `RiskManagedConstructor.target_weights(signals)` reads the date from the signals and pulls volatility/sector from the `BarStore` it holds — it plugs into the **existing** `target_weights(signals)` interface from #3 unchanged. The backtester is not reopened.

---

## 3. Components

1. **`PositionSizer` ABC** — `weights(candidates: list[str], vols: dict[str, float]) -> dict[str, float]`.
   - **`FixedFractional(fraction=None)`** — equal `fraction` per name (default `1/len(candidates)`); ignores `vols`.
   - **`VolatilityTarget(target_vol)`** — `rawᵢ = target_vol / volᵢ` for `volᵢ > 0`, normalized to sum 1. Lower-vol names get more; each contributes similar risk.
2. **`apply_caps(weights, max_position, max_total)`** — clamp each weight to `max_position`; if Σ exceeds `max_total`, scale the whole book down proportionally (REQ-6.1).
3. **`stop_level(entry, pct, direction="BUY")`** — long: `entry·(1−pct)`; short: `entry·(1+pct)`. Per-trade stop for each recommendation (REQ-3.2 / 6.2). ATR-based stop noted as a future option.
4. **`DrawdownBreaker(max_drawdown)`** — `current_drawdown(equity_curve)` (peak-to-trough) and `should_halt(equity_curve)` (True once drawdown ≥ threshold) — the account-level circuit breaker (REQ-6.2).
5. **`limit_by_sector(ranked_tickers, sector_of, max_per_sector)`** — walks tickers in rank order, keeps at most `max_per_sector` per sector, drops the rest — so the book isn't many of the same bet (REQ-6.3). Uses `BarStore` sector metadata (DATA-1.9).
6. **`RiskManagedConstructor(PortfolioConstructor)`** — `__init__(store, sizer, max_position=1.0, max_total=1.0, max_per_sector=None, vol_window=20)`; `target_weights(signals)`: select BUYs (rank by conviction) → optional sector limit → estimate per-name volatility from `BarStore` returns → size via `sizer` → `apply_caps` → target weights.

---

## 4. Data flow

```
ranked signals → select BUYs (by conviction) → limit_by_sector (sector caps, REQ-6.3)
       → PositionSizer.weights (vols from BarStore, REQ-6.1) → apply_caps (REQ-6.1)
       → target weights → BacktestEngine (drop-in PortfolioConstructor)

stop_level + DrawdownBreaker → consumed by the report / live flow (#7, #8)
```

---

## 5. Testing

Golden, hand-computed, offline:
- **FixedFractional:** 3 names → `1/3` each.
- **VolatilityTarget:** vols `1, 2, 4`, target `4` → raw `4, 2, 1` → normalized `4/7, 2/7, 1/7`.
- **apply_caps:** `{A:0.6, B:0.4}`, max_position `0.4` → `{A:0.4, B:0.4}`; `{A:0.5,B:0.5,C:0.5}`, max_total `1.0` → scaled to sum `1.0`.
- **stop_level:** `(100, 0.05)` → `95.0`; SELL → `105.0`.
- **DrawdownBreaker:** curve `[100, 80]` → drawdown `0.2`, `should_halt` True at threshold `0.2`; `[100, 90]` → False.
- **limit_by_sector:** ranked `[A,B,C]` all Tech, max `2` → `[A,B]`; mixed sectors honored.
- **RiskManagedConstructor:** seeded+validated `BarStore`, BUY signals → expected capped weights; integration through `BacktestEngine` produces a run.

---

## 6. File structure (proposed)

```
src/barstore/risk/
  __init__.py
  sizing.py            # PositionSizer ABC + FixedFractional + VolatilityTarget
  caps.py              # apply_caps()
  stops.py             # stop_level()
  drawdown.py          # DrawdownBreaker
  concentration.py     # limit_by_sector()
  constructor.py       # RiskManagedConstructor(PortfolioConstructor)
tests/
  test_sizing.py  test_caps.py  test_stops.py  test_drawdown.py
  test_concentration.py  test_risk_constructor.py
```

---

## 7. Out of scope / deferred

- Bar-by-bar stop enforcement and drawdown-halt enforcement in the live flow → report (#7) + paper/live (#8).
- Return-correlation-based concentration (vs sector grouping) → future refinement.
- ATR-based stops → future option (percent-based now).
