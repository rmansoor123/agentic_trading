# Risk Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the risk layer — pluggable position sizing, hard caps, stop levels, an account drawdown circuit breaker, sector concentration limits, and a `RiskManagedConstructor` that drops into the backtester's `PortfolioConstructor` interface.

**Architecture:** Small pure components (sizers, caps, stops, drawdown, concentration) composed by `RiskManagedConstructor`, which reads each signal's `as_of` and pulls volatility/sector from the `BarStore` it holds — so it satisfies the existing `target_weights(signals)` interface with no backtester change.

**Tech Stack:** Python 3.12+ · pandas (via BarStore) · pytest. Reuses `barstore` data/strategy/backtest layers.

See spec: `docs/superpowers/specs/2026-06-19-risk-module-design.md`.

---

## File Structure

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

## Task 1: Position sizers + scaffold

**Files:**
- Create: `src/barstore/risk/__init__.py` (empty)
- Create: `src/barstore/risk/sizing.py`
- Test: `tests/test_sizing.py`

- [ ] **Step 1: Create the empty package file**

```bash
mkdir -p src/barstore/risk
touch src/barstore/risk/__init__.py
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_sizing.py
import pytest
from barstore.risk.sizing import PositionSizer, FixedFractional, VolatilityTarget


def test_sizer_is_abstract():
    with pytest.raises(TypeError):
        PositionSizer()


def test_fixed_fractional_equal_weight():
    w = FixedFractional().weights(["A", "B", "C"], vols={})
    assert w == {"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}


def test_fixed_fractional_explicit_fraction():
    w = FixedFractional(fraction=0.1).weights(["A", "B"], vols={})
    assert w == {"A": 0.1, "B": 0.1}


def test_volatility_target_inverse_to_vol_normalized():
    # vols 1,2,4 with target 4 -> raw 4,2,1 -> normalized 4/7,2/7,1/7
    w = VolatilityTarget(target_vol=4.0).weights(["A", "B", "C"], {"A": 1.0, "B": 2.0, "C": 4.0})
    assert abs(w["A"] - 4 / 7) < 1e-9
    assert abs(w["B"] - 2 / 7) < 1e-9
    assert abs(w["C"] - 1 / 7) < 1e-9


def test_volatility_target_skips_zero_vol():
    w = VolatilityTarget(target_vol=1.0).weights(["A", "B"], {"A": 0.0, "B": 1.0})
    assert "A" not in w
    assert abs(w["B"] - 1.0) < 1e-9
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_sizing.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/risk/sizing.py
from abc import ABC, abstractmethod


class PositionSizer(ABC):
    @abstractmethod
    def weights(self, candidates: list[str], vols: dict[str, float]) -> dict[str, float]:
        """Map selected tickers to target weights (pre-cap)."""


class FixedFractional(PositionSizer):
    """Equal fraction per name (default 1/N). Ignores vols."""

    def __init__(self, fraction: float | None = None):
        self.fraction = fraction

    def weights(self, candidates, vols):
        if not candidates:
            return {}
        f = self.fraction if self.fraction is not None else 1.0 / len(candidates)
        return {t: f for t in candidates}


class VolatilityTarget(PositionSizer):
    """weightᵢ ∝ target_vol / volᵢ, normalized to sum 1. Lower vol -> larger weight."""

    def __init__(self, target_vol: float = 0.02):
        self.target_vol = target_vol

    def weights(self, candidates, vols):
        raw = {}
        for t in candidates:
            v = vols.get(t)
            if v and v > 0:
                raw[t] = self.target_vol / v
        total = sum(raw.values())
        if total <= 0:
            return {}
        return {t: w / total for t, w in raw.items()}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_sizing.py -q`
Expected: PASS (all five).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/risk/__init__.py src/barstore/risk/sizing.py tests/test_sizing.py
git commit -m "feat: position sizers (FixedFractional + VolatilityTarget)"
```

---

## Task 2: Exposure & position caps

**Files:**
- Create: `src/barstore/risk/caps.py`
- Test: `tests/test_caps.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_caps.py
from barstore.risk.caps import apply_caps


def test_clamps_each_weight_to_max_position():
    out = apply_caps({"A": 0.6, "B": 0.4}, max_position=0.4, max_total=1.0)
    assert out == {"A": 0.4, "B": 0.4}


def test_scales_book_down_when_over_total_exposure():
    out = apply_caps({"A": 0.5, "B": 0.5, "C": 0.5}, max_position=1.0, max_total=1.0)
    assert abs(sum(out.values()) - 1.0) < 1e-9
    assert abs(out["A"] - 1 / 3) < 1e-9


def test_no_change_when_within_limits():
    out = apply_caps({"A": 0.3, "B": 0.3}, max_position=0.5, max_total=1.0)
    assert out == {"A": 0.3, "B": 0.3}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_caps.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/risk/caps.py
def apply_caps(weights: dict[str, float], max_position: float,
               max_total: float) -> dict[str, float]:
    """Clamp each weight to max_position; scale the whole book down if the total
    exceeds max_total (REQ-6.1)."""
    capped = {t: min(w, max_position) for t, w in weights.items()}
    total = sum(capped.values())
    if total > max_total and total > 0:
        scale = max_total / total
        capped = {t: w * scale for t, w in capped.items()}
    return capped
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_caps.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/risk/caps.py tests/test_caps.py
git commit -m "feat: position & total-exposure caps"
```

---

## Task 3: Stop-loss level + drawdown circuit breaker

**Files:**
- Create: `src/barstore/risk/stops.py`
- Create: `src/barstore/risk/drawdown.py`
- Test: `tests/test_stops.py`
- Test: `tests/test_drawdown.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_stops.py
from barstore.risk.stops import stop_level


def test_long_stop_below_entry():
    assert stop_level(100.0, 0.05) == 95.0


def test_short_stop_above_entry():
    assert stop_level(100.0, 0.05, direction="SELL") == 105.0
```

```python
# tests/test_drawdown.py
from barstore.risk.drawdown import DrawdownBreaker


def test_current_drawdown_peak_to_trough():
    b = DrawdownBreaker(max_drawdown=0.5)
    assert abs(b.current_drawdown([100.0, 120.0, 90.0]) - 0.25) < 1e-9   # 120 -> 90


def test_should_halt_at_or_beyond_threshold():
    b = DrawdownBreaker(max_drawdown=0.2)
    assert b.should_halt([100.0, 80.0]) is True       # -20%
    assert b.should_halt([100.0, 90.0]) is False      # -10%


def test_empty_curve_no_halt():
    b = DrawdownBreaker(max_drawdown=0.2)
    assert b.current_drawdown([]) == 0.0
    assert b.should_halt([]) is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_stops.py tests/test_drawdown.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementations**

```python
# src/barstore/risk/stops.py
def stop_level(entry: float, pct: float, direction: str = "BUY") -> float:
    """Per-trade stop price. Long: entry·(1−pct). Short: entry·(1+pct)."""
    if direction == "SELL":
        return entry * (1 + pct)
    return entry * (1 - pct)
```

```python
# src/barstore/risk/drawdown.py
class DrawdownBreaker:
    """Account-level max-drawdown circuit breaker (REQ-6.2)."""

    def __init__(self, max_drawdown: float):
        self.max_drawdown = max_drawdown

    def current_drawdown(self, equity_curve: list[float]) -> float:
        if not equity_curve:
            return 0.0
        peak, dd = equity_curve[0], 0.0
        for e in equity_curve:
            peak = max(peak, e)
            if peak > 0:
                dd = max(dd, (peak - e) / peak)
        return dd

    def should_halt(self, equity_curve: list[float]) -> bool:
        return self.current_drawdown(equity_curve) >= self.max_drawdown
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_stops.py tests/test_drawdown.py -q`
Expected: PASS (all five).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/risk/stops.py src/barstore/risk/drawdown.py tests/test_stops.py tests/test_drawdown.py
git commit -m "feat: stop-loss level + drawdown circuit breaker"
```

---

## Task 4: Sector concentration limiter

**Files:**
- Create: `src/barstore/risk/concentration.py`
- Test: `tests/test_concentration.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_concentration.py
from barstore.risk.concentration import limit_by_sector


def test_caps_per_sector_dropping_lowest_ranked():
    # ranked best-first; all Tech, max 2 -> keep the first two
    kept = limit_by_sector(["A", "B", "C"], {"A": "Tech", "B": "Tech", "C": "Tech"}, 2)
    assert kept == ["A", "B"]


def test_respects_distinct_sectors():
    kept = limit_by_sector(
        ["A", "B", "C"], {"A": "Tech", "B": "Energy", "C": "Tech"}, max_per_sector=1)
    assert kept == ["A", "B"]            # C dropped: Tech already full


def test_unknown_sector_grouped_together():
    kept = limit_by_sector(["A", "B"], {}, max_per_sector=1)
    assert kept == ["A"]                 # both UNKNOWN -> only one kept
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_concentration.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/risk/concentration.py
def limit_by_sector(ranked_tickers: list[str], sector_of: dict[str, str],
                    max_per_sector: int) -> list[str]:
    """Walk tickers in rank order (best first); keep at most max_per_sector per
    sector, dropping the rest (REQ-6.3)."""
    counts: dict[str, int] = {}
    kept = []
    for t in ranked_tickers:
        sector = sector_of.get(t, "UNKNOWN")
        if counts.get(sector, 0) < max_per_sector:
            kept.append(t)
            counts[sector] = counts.get(sector, 0) + 1
    return kept
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_concentration.py -q`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/risk/concentration.py tests/test_concentration.py
git commit -m "feat: sector concentration limiter"
```

---

## Task 5: RiskManagedConstructor

**Files:**
- Create: `src/barstore/risk/constructor.py`
- Test: `tests/test_risk_constructor.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_risk_constructor.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.signal import Signal, Direction
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    rows = []
    for tk, sector in [("AAA", "Tech"), ("BBB", "Tech"), ("CCC", "Energy")]:
        for i, c in enumerate([10, 11, 12, 13, 14]):
            rows.append({"ticker": tk, "date": f"2020-01-{i+1:02d}", "open": c, "high": c,
                         "low": c, "close": c, "volume": 100000, "source": "eodhd",
                         "ingested_at": "t"})
    store.write_bars(pd.DataFrame(rows))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "A", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True},
        {"ticker": "BBB", "name": "B", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True},
        {"ticker": "CCC", "name": "C", "exchange": "NYSE", "type": "common", "sector": "Energy",
         "industry": "Oil", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True},
    ]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def _buy(ticker, conviction):
    return Signal(ticker, Direction.BUY, conviction, {}, "s", "2020-01-05")


def test_fixed_fractional_equal_weights_with_caps(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional(), max_position=1.0, max_total=1.0)
    w = rmc.target_weights([_buy("AAA", 90), _buy("CCC", 80)])
    assert abs(w["AAA"] - 0.5) < 1e-9 and abs(w["CCC"] - 0.5) < 1e-9


def test_position_cap_clamps(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional(), max_position=0.3, max_total=1.0)
    w = rmc.target_weights([_buy("AAA", 90), _buy("CCC", 80)])
    assert w["AAA"] == 0.3 and w["CCC"] == 0.3       # each 0.5 clamped to 0.3


def test_sector_limit_drops_lowest_ranked_in_full_sector(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional(), max_position=1.0,
                                 max_total=1.0, max_per_sector=1)
    # AAA(90) & BBB(70) are both Tech; max 1/sector -> BBB dropped; CCC(80) Energy kept
    w = rmc.target_weights([_buy("AAA", 90), _buy("BBB", 70), _buy("CCC", 80)])
    assert set(w) == {"AAA", "CCC"}


def test_no_buys_returns_empty(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional())
    assert rmc.target_weights([Signal("AAA", Direction.HOLD, 0, {}, "s", "2020-01-05")]) == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_risk_constructor.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/risk/constructor.py
from ..backtest.portfolio import PortfolioConstructor
from ..strategy.signal import Direction
from .sizing import PositionSizer
from .caps import apply_caps
from .concentration import limit_by_sector

_EARLY = "1900-01-01"


class RiskManagedConstructor(PortfolioConstructor):
    """Drop-in PortfolioConstructor: BUYs -> sector limit -> sizing -> caps -> weights.
    Reads each signal's as_of and pulls volatility/sector from the BarStore."""

    def __init__(self, store, sizer: PositionSizer, max_position: float = 1.0,
                 max_total: float = 1.0, max_per_sector: int | None = None,
                 vol_window: int = 20):
        self.store = store
        self.sizer = sizer
        self.max_position = max_position
        self.max_total = max_total
        self.max_per_sector = max_per_sector
        self.vol_window = vol_window

    def _vol(self, ticker: str, as_of: str) -> float:
        h = self.store.history(ticker, _EARLY, as_of, as_of)
        closes = h.sort_values("date")["close"].tail(self.vol_window + 1)
        rets = closes.pct_change().dropna()
        return float(rets.std(ddof=0)) if len(rets) > 0 else 0.0

    def target_weights(self, signals):
        buys = [s for s in signals if s.direction == Direction.BUY]
        if not buys:
            return {}
        buys.sort(key=lambda s: s.conviction, reverse=True)
        as_of = buys[0].as_of
        ranked = [s.ticker for s in buys]

        if self.max_per_sector is not None:
            sector_of = {t: self.store.metadata(t).get("sector", "UNKNOWN") for t in ranked}
            ranked = limit_by_sector(ranked, sector_of, self.max_per_sector)

        vols = {t: self._vol(t, as_of) for t in ranked}
        weights = self.sizer.weights(ranked, vols)
        return apply_caps(weights, self.max_position, self.max_total)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_risk_constructor.py -v`
Expected: PASS (all four).

- [ ] **Step 5: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS (data + strategy + backtest + ranking + risk).

- [ ] **Step 6: Commit**

```bash
git add src/barstore/risk/constructor.py tests/test_risk_constructor.py
git commit -m "feat: RiskManagedConstructor (drop-in PortfolioConstructor)"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| REQ-6.1 sizing (fixed-fractional + volatility-targeted) | 1 |
| REQ-6.1 hard max position + max total exposure | 2 (apply_caps), 5 (wired) |
| REQ-6.2 per-trade stop-loss | 3 (stop_level) |
| REQ-6.2 account max-drawdown circuit breaker | 3 (DrawdownBreaker) |
| REQ-6.3 concentration / correlation awareness | 4 (limit_by_sector), 5 (wired) |
| §2 plugs into PortfolioConstructor unchanged (uses Signal.as_of) | 5 |
| REQ-3.2 stop level available per recommendation | 3 (consumed by report #7) |

---

## Self-review notes

- **Type consistency:** `PositionSizer.weights(candidates, vols)` used identically in Tasks 1, 5. `apply_caps(weights, max_position, max_total)` consistent (Tasks 2, 5). `limit_by_sector(ranked_tickers, sector_of, max_per_sector)` consistent (Tasks 4, 5). `RiskManagedConstructor(store, sizer, max_position, max_total, max_per_sector, vol_window)` matches its usage. `RiskManagedConstructor` subclasses the existing `PortfolioConstructor` and implements `target_weights(signals)` — the exact interface the backtester calls.
- **No placeholders:** every step ships runnable code + command + expected result.
- **Hand-computed goldens:** fixed-fractional `1/3` each; vol-target `4/7, 2/7, 1/7`; caps clamp `0.6→0.4` and scale `1.5→1.0`; stop `100·0.95=95`; drawdown `120→90 = 25%`; sector cap drops the lowest-ranked name in a full sector.
