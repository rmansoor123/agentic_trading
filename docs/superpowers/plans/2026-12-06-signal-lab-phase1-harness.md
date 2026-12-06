# Signal Lab Phase 1 — Testing Harness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Score every registered signal, for every holding-period bucket (2-7) and each side (long/short), against a fixed out-of-sample pass bar, on 10 years of split-adjusted history — producing the first honest scorecard. Leads are not changed in this phase.

**Architecture:** A new package `src/barstore/lab/`: a registry of declared signals, a panel builder (adjusted bars -> existing metrics + new lottery/liquidity signals + forward returns at every bucket horizon), leg measurement (top/bottom 20% vs the average stock), statistics and the pass bar, redundancy pruning, and persistence. A script runs it end to end and the weekly job schedules it.

**Tech Stack:** Python 3.13, pandas, numpy, pytest. Existing modules reused: `barstore.calibration` (`build_panel`, `add_professional`, `attach_forward_returns`, `_roll`), `barstore.factoreval.factor_correlation`, `barstore.sessions`, `barstore.store.barstore.BarStore`.

**Spec:** `docs/superpowers/specs/2026-12-06-signal-lab-design.md` (sections 1, 2 and build-order step 1).

## Global Constraints

- Prices are split- and dividend-ADJUSTED (`BarStore.history(..., as_of=end)`). The older `scripts/evaluate_factors.py` read raw bars; do not copy that.
- Only trading sessions (`sessions.session_coverage >= sessions.MIN_COVERAGE`) — vendor holiday stub rows are dropped.
- Universe per date: adjusted close >= $5 and 20-day mean dollar volume >= $1,000,000. Common stocks only (`securities.type == "common"`).
- Forward return = enter at the NEXT open, exit at the close `h` sessions later (`attach_forward_returns`).
- Forward returns winsorised at the 1st/99th percentile per date before averaging.
- Long leg = top 20% by `orientation x value`; short leg = bottom 20%, sign-flipped so a short win is positive. Excess = leg mean minus the universe mean that day.
- Ranks use only data known on the date (never condition on whether a forward return exists).
- Pass bar: 5 chronological periods with a gap of `horizon + 5` sessions at each boundary, >= 4 of 5 periods positive; Newey-West t (lag = horizon) >= 3.0; up-market and down-market means both > 0 with >= 60 dates each ("up" = SPY trailing 63-day return > 0); a passing signal more than 0.8 rank-correlated (oriented) with a stronger passing signal in the same bucket/side is marked redundant.
- Orientation is declared, never fitted. Ambiguous metrics are registered twice (both orientations), and both count as tests.
- Bucket horizons — main: b2 2d, b3 5d, b4 21d, b5 63d, b6 126d, b7 252d; robustness: b2 1d,3d; b3 3d,10d; b4 10d,30d; b5 42d,90d; b6 90d,180d; b7 180d.
- Outputs live under `data/lab/` (gitignored with the rest of `data/`).
- Run tests with `.venv/bin/python -m pytest` from the repo root (`pyproject.toml` sets `pythonpath = ["src", "webapp/backend", "scripts"]`).

---

## File Structure

| file | responsibility |
|---|---|
| `src/barstore/lab/__init__.py` | package marker |
| `src/barstore/lab/registry.py` | `Signal`, `Registry`, `BUCKET_HORIZONS`, `ALL_HORIZONS`, `SIDES`, `FAMILIES` |
| `src/barstore/lab/catalog.py` | `default_registry()` — every Phase-1 signal with its declared orientation and rationale |
| `src/barstore/lab/price_signals.py` | `add_lab_signals()` — max_ret_21, ivol_63, skew_63, log_dollar_volume |
| `src/barstore/lab/panel.py` | `load_adjusted_bars`, `market_regime`, `prepare_returns`, `build_lab_panel` |
| `src/barstore/lab/legs.py` | `signal_ranks`, `leg_series` |
| `src/barstore/lab/verdict.py` | `PassBar`, `newey_west_t`, `period_means`, `regime_means`, `Verdict`, `judge` |
| `src/barstore/lab/evaluate.py` | `evaluate_signal`, `evaluate_all`, `prune_redundant` |
| `src/barstore/lab/report.py` | `save_run`, `status_changes`, `append_status_log`, `render_summary` |
| `scripts/run_signal_lab.py` | end-to-end run (`run()` + CLI) |
| `scripts/run_weekly.sh` | schedule the run |
| tests | `tests/test_lab_registry.py`, `tests/test_lab_catalog.py`, `tests/test_lab_price_signals.py`, `tests/test_lab_panel.py`, `tests/test_lab_legs.py`, `tests/test_lab_verdict.py`, `tests/test_lab_evaluate.py`, `tests/test_lab_report.py`, `tests/test_run_signal_lab.py` |

---

### Task 1: Registry and bucket horizons

**Files:**
- Create: `src/barstore/lab/__init__.py`, `src/barstore/lab/registry.py`
- Test: `tests/test_lab_registry.py`

**Interfaces:**
- Produces: `Signal(name: str, family: str, orientation: int, column: str, rationale: str)` (frozen); `Registry.register(sig) -> Signal`, `Registry.get(name) -> Signal`, `Registry.all() -> list[Signal]`, `Registry.columns() -> list[str]`, `len(Registry)`; `BUCKET_HORIZONS: dict[int, tuple[int, tuple[int, ...]]]`; `ALL_HORIZONS: tuple[int, ...]`; `SIDES = ("long", "short")`; `FAMILIES`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_registry.py
import pytest

from barstore.lab.registry import (ALL_HORIZONS, BUCKET_HORIZONS, Registry, SIDES,
                                   Signal)


def _sig(name="s", orientation=1, family="price_volume", column="c"):
    return Signal(name=name, family=family, orientation=orientation, column=column,
                  rationale="why")


def test_bucket_horizons_match_the_spec():
    assert BUCKET_HORIZONS == {2: (2, (1, 3)), 3: (5, (3, 10)), 4: (21, (10, 30)),
                               5: (63, (42, 90)), 6: (126, (90, 180)), 7: (252, (180,))}
    assert ALL_HORIZONS == (1, 2, 3, 5, 10, 21, 30, 42, 63, 90, 126, 180, 252)
    assert SIDES == ("long", "short")


def test_signal_rejects_bad_orientation_and_family():
    with pytest.raises(ValueError):
        _sig(orientation=0)
    with pytest.raises(ValueError):
        _sig(family="astrology")


def test_registry_registers_lists_and_rejects_duplicates():
    r = Registry()
    r.register(_sig("a", column="x"))
    r.register(_sig("b", orientation=-1, column="x"))
    r.register(_sig("c", column="y"))
    assert [s.name for s in r.all()] == ["a", "b", "c"]
    assert r.get("b").orientation == -1
    assert r.columns() == ["x", "y"]
    assert len(r) == 3
    with pytest.raises(ValueError):
        r.register(_sig("a"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_registry.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/__init__.py
"""Signal lab — which signals predict returns, per holding-period bucket and side."""
```

```python
# src/barstore/lab/registry.py
"""What a signal is, and the horizon each bucket is judged at.

A signal reads one panel column and declares, from economics and before any test, which
way it should work: orientation +1 means a higher value should outperform, -1 that it
should underperform. Orientation is never fitted. A metric whose direction is genuinely
ambiguous (RSI: momentum or reversal?) is registered twice, once each way, and both count
as tests — that is what the t >= 3 bar pays for.
"""
from __future__ import annotations

from dataclasses import dataclass

FAMILIES = ("price_volume", "earnings", "insider", "lottery", "liquidity", "sentiment",
            "relative")
SIDES = ("long", "short")

# bucket -> (main horizon, robustness horizons), in trading sessions
BUCKET_HORIZONS: dict[int, tuple[int, tuple[int, ...]]] = {
    2: (2, (1, 3)),
    3: (5, (3, 10)),
    4: (21, (10, 30)),
    5: (63, (42, 90)),
    6: (126, (90, 180)),
    7: (252, (180,)),
}
ALL_HORIZONS: tuple[int, ...] = tuple(sorted(
    {h for main, rob in BUCKET_HORIZONS.values() for h in (main, *rob)}))


@dataclass(frozen=True)
class Signal:
    name: str
    family: str
    orientation: int
    column: str
    rationale: str

    def __post_init__(self):
        if self.orientation not in (1, -1):
            raise ValueError(f"{self.name}: orientation must be +1 or -1")
        if self.family not in FAMILIES:
            raise ValueError(f"{self.name}: unknown family {self.family!r}")


class Registry:
    def __init__(self):
        self._signals: dict[str, Signal] = {}

    def register(self, sig: Signal) -> Signal:
        if sig.name in self._signals:
            raise ValueError(f"duplicate signal {sig.name!r}")
        self._signals[sig.name] = sig
        return sig

    def get(self, name: str) -> Signal:
        return self._signals[name]

    def all(self) -> list[Signal]:
        return list(self._signals.values())

    def columns(self) -> list[str]:
        return sorted({s.column for s in self._signals.values()})

    def __len__(self) -> int:
        return len(self._signals)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_registry.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/__init__.py src/barstore/lab/registry.py tests/test_lab_registry.py
git commit -m "feat(lab): signal registry and per-bucket horizons"
```

---

### Task 2: New price-derived signals (lottery and liquidity)

**Files:**
- Create: `src/barstore/lab/price_signals.py`
- Test: `tests/test_lab_price_signals.py`

**Interfaces:**
- Consumes: `barstore.calibration._roll(df, col, window, how, minp=None)` (grouped rolling by `ticker`).
- Produces: `add_lab_signals(df: DataFrame, bench: DataFrame) -> DataFrame` — input has `ticker, date, close, volume` (any other columns kept); `bench` has `date, close`. Adds `max_ret_21`, `ivol_63`, `skew_63`, `log_dollar_volume`. Output sorted by `ticker, date`, index reset, no `_`-prefixed columns.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_price_signals.py
import numpy as np
import pandas as pd
import pytest

from barstore.lab.price_signals import add_lab_signals


def _frame(closes: dict[str, np.ndarray], volume=1000.0):
    n = len(next(iter(closes.values())))
    dates = pd.bdate_range("2024-01-01", periods=n).strftime("%Y-%m-%d")
    rows = [pd.DataFrame({"ticker": t, "date": dates, "close": c, "volume": volume})
            for t, c in closes.items()]
    return pd.concat(rows, ignore_index=True), dates


def test_max_ret_21_is_the_largest_daily_return_in_the_window():
    rng = np.random.default_rng(1)
    r = rng.normal(0, 0.01, 80)
    r[70] = 0.30
    px = 100 * np.cumprod(1 + r)
    df, dates = _frame({"AAA": px})
    bench = pd.DataFrame({"date": dates, "close": px})
    out = add_lab_signals(df, bench).set_index("date")
    assert out.loc[dates[75], "max_ret_21"] == pytest.approx(0.30, rel=1e-9)
    assert out.loc[dates[10], "max_ret_21"] != out.loc[dates[10], "max_ret_21"]  # NaN: < 15 obs


def test_ivol_is_zero_for_a_pure_market_multiple_and_matches_noise_otherwise():
    rng = np.random.default_rng(2)
    m = rng.normal(0, 0.01, 400)
    noise = rng.normal(0, 0.02, 400)
    mkt = 100 * np.cumprod(1 + m)
    lev = 100 * np.cumprod(1 + 2 * m)
    idio = 100 * np.cumprod(1 + m + noise)
    df, dates = _frame({"LEV": lev, "IDIO": idio})
    bench = pd.DataFrame({"date": dates, "close": mkt})
    out = add_lab_signals(df, bench)
    last = out[out["date"] == dates[-1]].set_index("ticker")["ivol_63"]
    assert last["LEV"] == pytest.approx(0.0, abs=1e-6)
    assert last["IDIO"] == pytest.approx(0.02 * np.sqrt(252), rel=0.25)


def test_skew_is_positive_for_right_tailed_returns():
    r = np.full(100, -0.002)
    r[::10] = 0.05
    px = 100 * np.cumprod(1 + r)
    df, dates = _frame({"AAA": px})
    out = add_lab_signals(df, pd.DataFrame({"date": dates, "close": px}))
    assert out["skew_63"].iloc[-1] > 1.0


def test_log_dollar_volume_and_no_bleed_between_tickers():
    df, dates = _frame({"AAA": np.full(30, 10.0), "BBB": np.full(30, 20.0)}, volume=500.0)
    out = add_lab_signals(df, pd.DataFrame({"date": dates, "close": np.full(30, 1.0)}))
    a = out[out["ticker"] == "AAA"].reset_index(drop=True)
    b = out[out["ticker"] == "BBB"].reset_index(drop=True)
    assert a["log_dollar_volume"].iloc[-1] == pytest.approx(np.log(10.0 * 500.0))
    assert b["log_dollar_volume"].iloc[-1] == pytest.approx(np.log(20.0 * 500.0))
    assert np.isnan(b["max_ret_21"].iloc[0])          # BBB's first row sees no AAA data
    assert not any(c.startswith("_") for c in out.columns)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_price_signals.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.price_signals'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/price_signals.py
"""Signals derivable from prices that the metric library does not have yet.

Lottery family — stocks that behave like lottery tickets have a long record of
underperforming, which makes them short candidates:
  * max_ret_21: largest single-day return in the last 21 sessions (Bali, Cakici &
    Whitelaw 2011, "MAX").
  * ivol_63: idiosyncratic volatility — the part of daily-return variance SPY does not
    explain, annualised (Ang, Hodrick, Xing & Zhang 2006).
  * skew_63: skewness of daily returns (Boyer, Mitton & Vorkink 2010).
Liquidity family:
  * log_dollar_volume: log of 20-day mean close x volume. Measured ICIR -0.49
    (docs/DECISIONS.md, 2026-09-08) — the illiquidity premium.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.calibration import _roll

_TD = 252


def add_lab_signals(df: pd.DataFrame, bench: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["ticker", "date"]).reset_index(drop=True)
    df["_r"] = df.groupby("ticker", sort=False)["close"].pct_change()

    df["max_ret_21"] = _roll(df, "_r", 21, "max", minp=15)
    df["skew_63"] = _roll(df, "_r", 63, "skew", minp=40)

    m = bench[["date", "close"]].drop_duplicates("date").sort_values("date")
    m = m.assign(_m=m["close"].pct_change())[["date", "_m"]]
    df = df.merge(m, on="date", how="left").sort_values(["ticker", "date"]) \
        .reset_index(drop=True)
    both = df["_r"].notna() & df["_m"].notna()
    df["_rr"] = df["_r"].where(both)
    df["_mm"] = df["_m"].where(both)
    df["_rm"] = df["_rr"] * df["_mm"]
    df["_r2"] = df["_rr"] ** 2
    df["_m2"] = df["_mm"] ** 2
    w, mp = 63, 40
    er = _roll(df, "_rr", w, "mean", minp=mp)
    em = _roll(df, "_mm", w, "mean", minp=mp)
    erm = _roll(df, "_rm", w, "mean", minp=mp)
    er2 = _roll(df, "_r2", w, "mean", minp=mp)
    em2 = _roll(df, "_m2", w, "mean", minp=mp)
    var_r = er2 - er ** 2
    var_m = em2 - em ** 2
    cov = erm - er * em
    beta = cov / var_m.replace(0, np.nan)
    resid = (var_r - beta * cov).clip(lower=0)          # var_r - beta^2 var_m
    df["ivol_63"] = np.sqrt(resid * _TD)

    df["_dv"] = (df["close"] * df["volume"]).replace(0, np.nan)
    df["log_dollar_volume"] = np.log(_roll(df, "_dv", 20, "mean", minp=15))

    return df.drop(columns=[c for c in df.columns if c.startswith("_")])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_price_signals.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/price_signals.py tests/test_lab_price_signals.py
git commit -m "feat(lab): lottery and liquidity signals from prices"
```

---

### Task 3: The Phase-1 signal catalog

**Files:**
- Create: `src/barstore/lab/catalog.py`
- Test: `tests/test_lab_catalog.py`

**Interfaces:**
- Consumes: `Registry`, `Signal` (Task 1).
- Produces: `default_registry() -> Registry`; `AMBIGUOUS_COLUMNS: tuple[str, ...]` (columns registered in both orientations).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_catalog.py
from collections import Counter

from barstore.lab.catalog import AMBIGUOUS_COLUMNS, default_registry


def test_catalog_has_unique_names_and_both_orientations_for_ambiguous_metrics():
    reg = default_registry()
    assert len(reg) == 39          # 23 one-way + 8 ambiguous x 2
    by_col: dict[str, set[int]] = {}
    for s in reg.all():
        by_col.setdefault(s.column, set()).add(s.orientation)
    for col in AMBIGUOUS_COLUMNS:
        assert by_col[col] == {1, -1}, col


def test_catalog_covers_the_new_families():
    fams = Counter(s.family for s in default_registry().all())
    assert fams["lottery"] == 3 and fams["liquidity"] == 1
    assert fams["price_volume"] >= 30


def test_lottery_signals_are_declared_as_underperformers():
    reg = default_registry()
    for name in ("max_daily_return", "idiosyncratic_vol", "return_skew"):
        assert reg.get(name).orientation == -1


def test_exact_duplicate_column_is_not_registered():
    # dist_52w_high is stored as an exact copy of drawdown_from_high
    assert "dist_52w_high" not in default_registry().columns()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_catalog.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.catalog'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/catalog.py
"""The Phase-1 signal catalog: every price/volume metric the panel produces, plus the
new lottery and liquidity signals, each with a declared orientation and the reason.

Exact duplicates are left out (dist_52w_high is drawdown_from_high under another name).
Near-duplicates stay in: the redundancy step keeps the stronger of any two passing
signals correlated above 0.8, which is a measured decision rather than a guess.
"""
from __future__ import annotations

from barstore.lab.registry import Registry, Signal

# (name, column, orientation, family, rationale)
_ONE_WAY = [
    ("reversal_1d", "ret_1d", -1, "price_volume", "short-term reversal (Jegadeesh 1990)"),
    ("reversal_5d", "ret_5d", -1, "price_volume", "one-week reversal"),
    ("reversal_10d", "ret_10d", -1, "price_volume", "two-week reversal"),
    ("ma_cross_trend", "ma_cross", 1, "price_volume", "50/200-day trend"),
    ("near_52w_high", "pct_52w", 1, "price_volume", "52-week-high anchoring (George & Hwang 2004)"),
    ("shallow_drawdown", "drawdown_from_high", 1, "price_volume", "names near their highs keep leading"),
    ("off_the_lows", "dist_52w_low", 1, "price_volume", "distance above the 52-week low"),
    ("trend_slope", "trend_slope", 1, "price_volume", "63-day log-price slope"),
    ("trend_quality", "trend_r2", 1, "price_volume", "smooth trends persist"),
    ("ma_slope", "ma_slope", 1, "price_volume", "rising long average"),
    ("di_spread", "di_spread", 1, "price_volume", "directional movement"),
    ("low_atr", "atr_pct", -1, "price_volume", "low-volatility anomaly (Baker, Bradley & Wurgler 2011)"),
    ("low_realized_vol", "realized_vol", -1, "price_volume", "low-volatility anomaly"),
    ("low_downside_vol", "downside_vol", -1, "price_volume", "low downside risk"),
    ("calm_vs_own_history", "vol_percentile", -1, "price_volume", "volatility low for this name"),
    ("narrow_bands", "bollinger_width", -1, "price_volume", "compressed volatility"),
    ("low_beta", "beta", -1, "price_volume", "betting against beta (Frazzini & Pedersen 2014)"),
    ("money_flow", "chaikin_money_flow", 1, "price_volume", "accumulation"),
    ("up_volume", "up_down_volume_ratio", 1, "price_volume", "volume on up days"),
    ("max_daily_return", "max_ret_21", -1, "lottery", "MAX effect (Bali, Cakici & Whitelaw 2011)"),
    ("idiosyncratic_vol", "ivol_63", -1, "lottery", "idiosyncratic-volatility puzzle (Ang et al. 2006)"),
    ("return_skew", "skew_63", -1, "lottery", "lottery preference (Boyer, Mitton & Vorkink 2010)"),
    ("illiquidity", "log_dollar_volume", -1, "liquidity", "illiquidity premium (Amihud 2002); ICIR -0.49 measured 2026-09-08"),
]

# column -> (name if +1, name if -1, rationale)
_BOTH_WAYS = {
    "rsi": ("rsi_strength", "rsi_reversal", "RSI: momentum or mean reversion"),
    "clv": ("strong_close", "weak_close", "close location in the day's range"),
    "pullback_20d": ("near_20d_high", "deep_pullback", "pullback from the 20-day high"),
    "range_contraction": ("range_expanding", "range_contracting", "5-day vs 20-day range"),
    "volume_dryup": ("volume_rising", "volume_drying_up", "5-day vs 20-day volume"),
    "money_flow_index": ("mfi_strength", "mfi_reversal", "money flow index"),
    "ret_3d": ("follow_through_3d", "reversal_3d", "3-day return"),
    "squeeze_percentile": ("bands_wide_vs_history", "bands_tight_vs_history", "band width vs own year"),
}
AMBIGUOUS_COLUMNS: tuple[str, ...] = tuple(_BOTH_WAYS)


def default_registry() -> Registry:
    reg = Registry()
    for name, column, orientation, family, why in _ONE_WAY:
        reg.register(Signal(name=name, family=family, orientation=orientation,
                            column=column, rationale=why))
    for column, (up, down, why) in _BOTH_WAYS.items():
        reg.register(Signal(name=up, family="price_volume", orientation=1, column=column,
                            rationale=why + " (higher is better)"))
        reg.register(Signal(name=down, family="price_volume", orientation=-1, column=column,
                            rationale=why + " (lower is better)"))
    return reg
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_catalog.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/catalog.py tests/test_lab_catalog.py
git commit -m "feat(lab): phase-1 signal catalog with declared orientations"
```

---

### Task 4: The lab panel

**Files:**
- Create: `src/barstore/lab/panel.py`
- Test: `tests/test_lab_panel.py`

**Interfaces:**
- Consumes: `build_panel(bars)`, `add_professional(df, bench)`, `attach_forward_returns(panel, horizons)` from `barstore.calibration`; `add_lab_signals` (Task 2); `ALL_HORIZONS` (Task 1); `default_registry` (Task 3) in tests.
- Produces:
  - `load_adjusted_bars(store, tickers, start, end, sessions=None) -> DataFrame[ticker, date, open, high, low, close, volume]`
  - `market_regime(bench, window=63) -> Series` indexed by date, values `"up"`/`"down"`
  - `prepare_returns(panel, horizons) -> DataFrame` adding `w_fwd_{h}` (winsorised forward return) and `mkt_{h}` (universe mean of `w_fwd_{h}` that date)
  - `build_lab_panel(bars, bench, columns, horizons=ALL_HORIZONS, min_price=5.0, min_dollar_volume=1e6, chunk=500) -> DataFrame` with `ticker, date, regime, <columns>, fwd_{h}d, w_fwd_{h}, mkt_{h}`, universe rows only.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_panel.py
import numpy as np
import pandas as pd
import pytest

from barstore.lab.catalog import default_registry
from barstore.lab.panel import (build_lab_panel, load_adjusted_bars, market_regime,
                                prepare_returns)
from barstore.store.barstore import BarStore
from demo_data import DEMO_TICKERS, generate_demo_store


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("lab"))
    generate_demo_store(d, seed=11, years=3)
    store = BarStore(d)
    end = store.store_meta()["history_range"].split("..")[1]
    bars = load_adjusted_bars(store, DEMO_TICKERS, "0000-01-01", end)
    bench = store.benchmark("0000-01-01", end, as_of=end)
    return bars, bench


def test_load_adjusted_bars_shape_and_session_filter(demo):
    bars, _ = demo
    assert list(bars.columns) == ["ticker", "date", "open", "high", "low", "close", "volume"]
    assert set(bars["ticker"]) == set(DEMO_TICKERS)


def test_market_regime_marks_trailing_63_day_direction():
    dates = pd.bdate_range("2024-01-01", periods=130).strftime("%Y-%m-%d")
    close = np.r_[np.linspace(100, 120, 65), np.linspace(120, 90, 65)]
    reg = market_regime(pd.DataFrame({"date": dates, "close": close}))
    assert reg.loc[dates[64]] == "up" and reg.loc[dates[129]] == "down"
    assert dates[10] not in reg.index


def test_prepare_returns_winsorises_and_takes_the_universe_mean():
    dates = ["2024-01-02"] * 200
    fwd = np.linspace(-0.5, 0.5, 200)
    p = pd.DataFrame({"date": dates, "ticker": [f"T{i}" for i in range(200)], "fwd_1d": fwd})
    out = prepare_returns(p, horizons=(1,))
    w = out["w_fwd_1"]
    assert w.min() == pytest.approx(np.quantile(fwd, 0.01))
    assert w.max() == pytest.approx(np.quantile(fwd, 0.99))
    assert out["mkt_1"].iloc[0] == pytest.approx(w.mean())


def test_build_lab_panel_has_every_catalog_column_and_universe_rows_only(demo):
    bars, bench = demo
    cols = default_registry().columns()
    panel = build_lab_panel(bars, bench, cols, horizons=(1, 5), min_price=1.0,
                            min_dollar_volume=0.0, chunk=4)
    missing = [c for c in cols if c not in panel.columns]
    assert missing == []
    assert {"regime", "fwd_1d", "w_fwd_1", "mkt_1", "fwd_5d"} <= set(panel.columns)
    assert panel["regime"].dropna().isin(["up", "down"]).all()
    # forward return enters at the next open
    t = panel[panel["ticker"] == DEMO_TICKERS[0]].sort_values("date").reset_index(drop=True)
    b = bars[bars["ticker"] == DEMO_TICKERS[0]].set_index("date")
    d = t["date"].iloc[300]
    dates = list(b.index)
    i = dates.index(d)
    expected = b["close"].iloc[i + 1] / b["open"].iloc[i + 1] - 1
    assert t["fwd_1d"].iloc[300] == pytest.approx(expected, rel=1e-5)


def test_build_lab_panel_applies_the_universe_gate(demo):
    bars, bench = demo
    panel = build_lab_panel(bars, bench, ["atr_pct"], horizons=(1,), min_price=1e9,
                            min_dollar_volume=0.0)
    assert panel.empty
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_panel.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.panel'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/panel.py
"""The lab panel: one row per (ticker, date) inside the tradeable universe, carrying
every signal column and the forward return at every bucket horizon.

Built from split- and dividend-ADJUSTED bars. The panel is computed in ticker chunks
(rolling metrics are per ticker) and reduced to universe rows and the needed columns as
float32 straight away, so 10 years of the full market fits in memory.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.calibration import add_professional, attach_forward_returns, build_panel
from barstore.lab.price_signals import add_lab_signals
from barstore.lab.registry import ALL_HORIZONS

_BAR_COLS = ["ticker", "date", "open", "high", "low", "close", "volume"]


def load_adjusted_bars(store, tickers, start: str, end: str,
                       sessions: set[str] | None = None) -> pd.DataFrame:
    frames = []
    for t in tickers:
        h = store.history(t, start, end, as_of=end)
        if not h.empty:
            frames.append(h[_BAR_COLS])
    if not frames:
        return pd.DataFrame(columns=_BAR_COLS)
    bars = pd.concat(frames, ignore_index=True)
    if sessions is not None:
        bars = bars[bars["date"].isin(sessions)]
    return bars.reset_index(drop=True)


def market_regime(bench: pd.DataFrame, window: int = 63) -> pd.Series:
    """'up' where SPY's trailing `window`-session return is positive, else 'down'."""
    b = bench.drop_duplicates("date").sort_values("date").set_index("date")["close"]
    trail = (b / b.shift(window) - 1).dropna()
    return trail.map(lambda x: "up" if x > 0 else "down")


def prepare_returns(panel: pd.DataFrame, horizons, lo: float = 0.01,
                    hi: float = 0.99) -> pd.DataFrame:
    for h in horizons:
        col = f"fwd_{h}d"
        q = panel.groupby("date")[col].quantile([lo, hi]).unstack()
        low = panel["date"].map(q[lo])
        high = panel["date"].map(q[hi])
        w = panel[col].clip(lower=low, upper=high).astype("float32")
        panel[f"w_fwd_{h}"] = w
        panel[f"mkt_{h}"] = w.groupby(panel["date"]).transform("mean").astype("float32")
    return panel


def build_lab_panel(bars: pd.DataFrame, bench: pd.DataFrame, columns: list[str],
                    horizons=ALL_HORIZONS, min_price: float = 5.0,
                    min_dollar_volume: float = 1e6, chunk: int = 500) -> pd.DataFrame:
    fwd_cols = [f"fwd_{h}d" for h in horizons]
    keep = ["ticker", "date", *columns, *fwd_cols]
    tickers = bars["ticker"].unique()
    parts = []
    for i in range(0, len(tickers), chunk):
        b = bars[bars["ticker"].isin(tickers[i:i + chunk])]
        p = build_panel(b)
        if p.empty:
            continue
        p = add_professional(p, bench)
        p = add_lab_signals(p, bench)
        p = attach_forward_returns(p, horizons)
        missing = [c for c in columns if c not in p.columns]
        if missing:
            raise KeyError(f"panel has no column(s) {missing}")
        dv = (p["close"] * p["volume"])
        dv20 = dv.groupby(p["ticker"], sort=False).transform(
            lambda s: s.rolling(20, min_periods=15).mean())
        universe = (p["close"] >= min_price) & (dv20 >= min_dollar_volume)
        p = p.loc[universe, keep]
        num = [c for c in keep if c not in ("ticker", "date")]
        p[num] = p[num].astype("float32")
        parts.append(p)
    if not parts:
        return pd.DataFrame(columns=["regime", *keep])
    panel = pd.concat(parts, ignore_index=True)
    panel["regime"] = panel["date"].map(market_regime(bench))
    return prepare_returns(panel, horizons)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_panel.py -v`
Expected: 5 passed. If `test_build_lab_panel_has_every_catalog_column...` reports a missing column, the catalog names a column `add_professional` does not produce — fix the catalog entry to the real column name (check `PROFESSIONAL_FACTORS` in `src/barstore/calibration.py`), do not add a fake column.

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/panel.py tests/test_lab_panel.py
git commit -m "feat(lab): adjusted, universe-gated panel with forward returns per bucket horizon"
```

---

### Task 5: Leg measurement

**Files:**
- Create: `src/barstore/lab/legs.py`
- Test: `tests/test_lab_legs.py`

**Interfaces:**
- Consumes: panel columns `date`, `<column>`, `w_fwd_{h}`, `mkt_{h}` (Task 4).
- Produces:
  - `signal_ranks(panel, column, orientation, min_names=20) -> Series` aligned to `panel.index`: percentile rank (0-1] of `orientation x value` within each date; NaN where the value is missing or the date has fewer than `min_names` values.
  - `leg_series(panel, ranks, horizon, quantile=0.2) -> DataFrame` indexed by date with columns `long`, `short` (excess vs universe mean; short sign-flipped).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_legs.py
import numpy as np
import pandas as pd
import pytest

from barstore.lab.legs import leg_series, signal_ranks


def _panel(n_dates=3, n_names=50, seed=0, predictive=True):
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(n_dates):
        sig = rng.normal(size=n_names)
        fwd = (0.01 * sig if predictive else 0) + rng.normal(0, 0.001, n_names)
        for i in range(n_names):
            rows.append({"date": f"2024-01-{d + 1:02d}", "ticker": f"T{i}",
                         "sig": sig[i], "w_fwd_1": fwd[i]})
    p = pd.DataFrame(rows)
    p["mkt_1"] = p.groupby("date")["w_fwd_1"].transform("mean")
    return p


def test_predictive_signal_wins_on_both_legs():
    p = _panel()
    legs = leg_series(p, signal_ranks(p, "sig", 1), horizon=1)
    assert (legs["long"] > 0).all() and (legs["short"] > 0).all()
    assert len(legs) == 3


def test_wrong_orientation_loses_on_both_legs():
    p = _panel()
    legs = leg_series(p, signal_ranks(p, "sig", -1), horizon=1)
    assert (legs["long"] < 0).all() and (legs["short"] < 0).all()


def test_leg_is_top_fifth_minus_universe_mean():
    p = _panel(n_dates=1)
    ranks = signal_ranks(p, "sig", 1)
    legs = leg_series(p, ranks, horizon=1)
    top = p[ranks > 0.8]
    assert legs["long"].iloc[0] == pytest.approx(top["w_fwd_1"].mean() - p["w_fwd_1"].mean())


def test_thin_dates_are_skipped_and_ranks_ignore_missing_forward_returns():
    p = _panel(n_dates=2)
    p.loc[(p["date"] == "2024-01-02") & (p.index % 50 >= 10), "sig"] = np.nan   # 10 names left
    ranks = signal_ranks(p, "sig", 1, min_names=20)
    assert ranks[p["date"] == "2024-01-02"].isna().all()
    # a missing forward return does not change anyone's rank
    p2 = p.copy()
    p2.loc[0, "w_fwd_1"] = np.nan
    assert signal_ranks(p2, "sig", 1).equals(ranks)
    assert list(leg_series(p, ranks, horizon=1).index) == ["2024-01-01"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_legs.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.legs'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/legs.py
"""Long and short legs of a signal: how its top and bottom fifth did against the
average stock in the universe, date by date.

Ranks are computed once per signal from what was known on the date — whether a name
later has a forward return (it may delist) must not change where it ranked.
"""
from __future__ import annotations

import pandas as pd


def signal_ranks(panel: pd.DataFrame, column: str, orientation: int,
                 min_names: int = 20) -> pd.Series:
    score = orientation * panel[column].astype("float64")
    valid = score.notna()
    counts = valid.groupby(panel["date"]).transform("sum")
    ranks = score.groupby(panel["date"]).rank(pct=True)
    return ranks.where(valid & (counts >= min_names))


def leg_series(panel: pd.DataFrame, ranks: pd.Series, horizon: int,
               quantile: float = 0.2) -> pd.DataFrame:
    excess = (panel[f"w_fwd_{horizon}"] - panel[f"mkt_{horizon}"]).astype("float64")
    ok = ranks.notna() & excess.notna()
    top = ok & (ranks > 1 - quantile)
    bottom = ok & (ranks <= quantile)
    long = excess[top].groupby(panel.loc[top, "date"]).mean()
    short = -excess[bottom].groupby(panel.loc[bottom, "date"]).mean()
    return pd.DataFrame({"long": long, "short": short}).sort_index()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_legs.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/legs.py tests/test_lab_legs.py
git commit -m "feat(lab): long/short leg excess vs the average stock"
```

---

### Task 6: Statistics and the pass bar

**Files:**
- Create: `src/barstore/lab/verdict.py`
- Test: `tests/test_lab_verdict.py`

**Interfaces:**
- Produces:
  - `PassBar(min_t=3.0, n_periods=5, min_positive_periods=4, embargo=5, min_regime_dates=60)` (frozen dataclass)
  - `newey_west_t(x: Series, lag: int) -> float` (NaN when fewer than 30 values)
  - `period_means(series: Series, n_periods: int, gap: int) -> list[float]`
  - `regime_means(series: Series, regime: Series) -> dict[str, tuple[float, int]]` keys `"up"`, `"down"`
  - `Verdict` dataclass: `n_dates, mean, t, periods, positive_periods, up_mean, up_n, down_mean, down_n, passed, reasons`
  - `judge(series: Series, horizon: int, regime: Series, bar: PassBar = PassBar()) -> Verdict`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_verdict.py
import math

import numpy as np
import pandas as pd
import pytest

from barstore.lab.verdict import (PassBar, judge, newey_west_t, period_means,
                                  regime_means)


def _dates(n):
    return pd.bdate_range("2015-01-01", periods=n).strftime("%Y-%m-%d")


def _regime(n):
    d = _dates(n)
    return pd.Series(np.where(np.arange(n) % 2 == 0, "up", "down"), index=d)


def test_newey_west_with_zero_lag_is_mean_over_its_standard_error():
    x = pd.Series(np.random.default_rng(0).normal(0.1, 1.0, 500))
    e = x - x.mean()
    expected = x.mean() / math.sqrt((e @ e / len(x)) / len(x))
    assert newey_west_t(x, 0) == pytest.approx(expected)


def test_newey_west_shrinks_t_for_overlapping_returns():
    rng = np.random.default_rng(1)
    shocks = rng.normal(0.02, 1.0, 2000)
    overlapped = pd.Series(np.convolve(shocks, np.ones(20) / 20, mode="valid"))
    assert abs(newey_west_t(overlapped, 20)) < abs(newey_west_t(overlapped, 0))
    assert math.isnan(newey_west_t(pd.Series([1.0] * 10), 1))


def test_period_means_drop_a_gap_before_each_boundary():
    s = pd.Series(np.arange(100, dtype=float), index=_dates(100))
    m = period_means(s, n_periods=5, gap=5)
    assert m[0] == pytest.approx(np.mean(np.arange(0, 15)))     # 0..19 minus last 5
    assert m[4] == pytest.approx(np.mean(np.arange(80, 100)))   # last block keeps all


def test_regime_means_split_by_date():
    s = pd.Series(np.arange(10, dtype=float), index=_dates(10))
    r = regime_means(s, _regime(10))
    assert r["up"] == (pytest.approx(4.0), 5) and r["down"] == (pytest.approx(5.0), 5)


def test_judge_passes_a_strong_consistent_signal():
    n = 1500
    s = pd.Series(np.random.default_rng(2).normal(0.004, 0.01, n), index=_dates(n))
    v = judge(s, horizon=2, regime=_regime(n))
    assert v.passed and v.reasons == [] and v.positive_periods == 5 and v.t > 3


def test_judge_reports_each_failure():
    n = 1500
    rng = np.random.default_rng(3)
    weak = pd.Series(rng.normal(0.0002, 0.01, n), index=_dates(n))
    v = judge(weak, horizon=2, regime=_regime(n))
    assert not v.passed and any(r.startswith("t ") for r in v.reasons)

    one_sided = pd.Series(np.where(np.arange(n) % 2 == 0, 0.02, -0.004)
                          + rng.normal(0, 0.001, n), index=_dates(n))
    v = judge(one_sided, horizon=2, regime=_regime(n))
    assert any("down-market" in r for r in v.reasons)

    short = pd.Series(rng.normal(0.004, 0.01, 200), index=_dates(200))
    v = judge(short, horizon=21, regime=_regime(200))
    assert any("history" in r for r in v.reasons)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_verdict.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.verdict'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/verdict.py
"""Does a leg pass? Four tests, all required (spec section 2):

1. >= 4 of 5 chronological periods positive, with a gap of horizon + embargo sessions
   cut from the end of each period so no forward window spans two periods.
2. Newey-West t >= 3.0 with lag = horizon (overlapping holding periods make naive t
   overstate confidence; 3.0 rather than 2.0 because hundreds of tests are run).
3. Positive in up-market AND down-market dates, each with >= 60 dates.
(4. Redundancy is decided across signals in evaluate.prune_redundant.)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PassBar:
    min_t: float = 3.0
    n_periods: int = 5
    min_positive_periods: int = 4
    embargo: int = 5
    min_regime_dates: int = 60


def newey_west_t(x: pd.Series, lag: int) -> float:
    v = pd.Series(x).dropna().to_numpy(dtype="float64")
    n = len(v)
    if n < 30:
        return float("nan")
    e = v - v.mean()
    s = e @ e / n
    L = min(lag, n - 1)
    for k in range(1, L + 1):
        s += 2 * (1 - k / (L + 1)) * (e[k:] @ e[:-k] / n)
    se = math.sqrt(s / n) if s > 0 else 0.0
    return float(v.mean() / se) if se > 0 else float("nan")


def period_means(series: pd.Series, n_periods: int, gap: int) -> list[float]:
    s = series.dropna().sort_index()
    blocks = np.array_split(np.arange(len(s)), n_periods)
    out = []
    for i, idx in enumerate(blocks):
        if i < n_periods - 1:
            idx = idx[:max(0, len(idx) - gap)]
        out.append(float(s.iloc[idx].mean()) if len(idx) else float("nan"))
    return out


def regime_means(series: pd.Series, regime: pd.Series) -> dict[str, tuple[float, int]]:
    s = series.dropna()
    r = regime.reindex(s.index)
    out = {}
    for k in ("up", "down"):
        part = s[r == k]
        out[k] = (float(part.mean()) if len(part) else float("nan"), int(len(part)))
    return out


@dataclass
class Verdict:
    n_dates: int
    mean: float
    t: float
    periods: list[float]
    positive_periods: int
    up_mean: float
    up_n: int
    down_mean: float
    down_n: int
    passed: bool
    reasons: list[str] = field(default_factory=list)


def judge(series: pd.Series, horizon: int, regime: pd.Series,
          bar: PassBar = PassBar()) -> Verdict:
    s = series.dropna().sort_index()
    reasons = []
    gap = horizon + bar.embargo
    if len(s) < bar.n_periods * gap * 2:
        reasons.append(f"too little history ({len(s)} dates for a {horizon}-day horizon)")
    t = newey_west_t(s, horizon)
    if not (t >= bar.min_t):
        reasons.append(f"t {t:.2f} < {bar.min_t}")
    periods = period_means(s, bar.n_periods, gap)
    pos = sum(1 for p in periods if p > 0)
    if pos < bar.min_positive_periods:
        reasons.append(f"{pos}/{bar.n_periods} periods positive")
    rm = regime_means(s, regime)
    for k in ("up", "down"):
        mean, n = rm[k]
        if n < bar.min_regime_dates:
            reasons.append(f"only {n} {k}-market dates")
        elif not mean > 0:
            reasons.append(f"{k}-market mean {mean:+.4%}")
    return Verdict(n_dates=len(s), mean=float(s.mean()) if len(s) else float("nan"),
                   t=t, periods=periods, positive_periods=pos,
                   up_mean=rm["up"][0], up_n=rm["up"][1],
                   down_mean=rm["down"][0], down_n=rm["down"][1],
                   passed=not reasons, reasons=reasons)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_verdict.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/verdict.py tests/test_lab_verdict.py
git commit -m "feat(lab): Newey-West t, period and regime tests, the pass bar"
```

---

### Task 7: Evaluate every signal x bucket x side, and prune redundancy

**Files:**
- Create: `src/barstore/lab/evaluate.py`
- Test: `tests/test_lab_evaluate.py`

**Interfaces:**
- Consumes: `signal_ranks`, `leg_series` (Task 5); `judge`, `newey_west_t`, `PassBar` (Task 6); `BUCKET_HORIZONS`, `SIDES`, `Registry`, `Signal` (Task 1); `barstore.factoreval.factor_correlation(panel, factors, min_names=50)`.
- Produces:
  - `RESULT_COLUMNS: list[str]` = `["signal", "family", "column", "orientation", "bucket", "side", "horizon", "n_dates", "mean", "t", "periods", "positive_periods", "up_mean", "up_n", "down_mean", "down_n", "robustness", "passed", "reasons"]` (`periods` list[float], `robustness` JSON string `{"h": {"mean": x, "t": y}}`, `reasons` "; "-joined string)
  - `evaluate_signal(panel, sig, regime, bar=PassBar()) -> list[dict]` (one dict per bucket x side, 12 total)
  - `evaluate_all(panel, registry, bar=PassBar(), progress=None) -> DataFrame[RESULT_COLUMNS]`
  - `prune_redundant(results, panel, registry, threshold=0.8, sample_every=5) -> DataFrame`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_evaluate.py
import json

import numpy as np
import pandas as pd

from barstore.lab.evaluate import RESULT_COLUMNS, evaluate_all, prune_redundant
from barstore.lab.registry import ALL_HORIZONS, Registry, Signal


def _panel(n_dates=700, n_names=60, seed=5):
    """Signal A and its near-copy A2 predict the next return; B independently does too;
    N is noise. Every horizon column carries the same next-period return."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2016-01-01", periods=n_dates).strftime("%Y-%m-%d")
    frames = []
    for i, d in enumerate(dates):
        a = rng.normal(size=n_names)
        b = rng.normal(size=n_names)
        fwd = 0.004 * a + 0.004 * b + rng.normal(0, 0.01, n_names)
        frames.append(pd.DataFrame({
            "date": d, "ticker": [f"T{k}" for k in range(n_names)],
            "a": a, "a2": a + rng.normal(0, 0.05, n_names), "b": b,
            "noise": rng.normal(size=n_names), "fwd": fwd,
            "regime": "up" if i % 2 == 0 else "down"}))
    p = pd.concat(frames, ignore_index=True)
    for h in ALL_HORIZONS:
        p[f"w_fwd_{h}"] = p["fwd"]
        p[f"mkt_{h}"] = p.groupby("date")["fwd"].transform("mean")
    return p


def _registry():
    r = Registry()
    for name, col in (("A", "a"), ("A2", "a2"), ("B", "b"), ("N", "noise")):
        r.register(Signal(name=name, family="price_volume", orientation=1, column=col,
                          rationale="test"))
    return r


def test_evaluate_all_returns_one_row_per_signal_bucket_side():
    res = evaluate_all(_panel(), _registry())
    assert list(res.columns) == RESULT_COLUMNS
    assert len(res) == 4 * 6 * 2
    row = res[(res["signal"] == "B") & (res["bucket"] == 2) & (res["side"] == "long")].iloc[0]
    assert row["horizon"] == 2 and row["passed"]
    rob = json.loads(row["robustness"])
    assert set(rob) == {"1", "3"} and rob["1"]["t"] > 3


def test_noise_fails_and_long_horizons_fail_for_lack_of_history():
    res = evaluate_all(_panel(), _registry())
    noise = res[(res["signal"] == "N") & (res["bucket"] == 2)]
    assert not noise["passed"].any()
    b7 = res[(res["signal"] == "B") & (res["bucket"] == 7)]
    assert not b7["passed"].any() and b7["reasons"].str.contains("history").all()


def test_near_duplicate_is_pruned_keeping_the_stronger():
    res = evaluate_all(_panel(), _registry())
    b2 = res[(res["bucket"] == 2) & (res["side"] == "long")].set_index("signal")
    passed = set(b2.index[b2["passed"]])
    assert "B" in passed
    assert len(passed & {"A", "A2"}) == 1
    loser = ({"A", "A2"} - passed).pop()
    assert "redundant with" in b2.loc[loser, "reasons"]


def test_prune_redundant_is_a_no_op_with_one_passer():
    res = pd.DataFrame([{**{c: None for c in RESULT_COLUMNS}, "signal": "A", "bucket": 2,
                         "side": "long", "passed": True, "t": 5.0, "reasons": ""}])
    out = prune_redundant(res, _panel(n_dates=40), _registry())
    assert out["passed"].tolist() == [True]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_evaluate.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.evaluate'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/evaluate.py
"""Run the pass bar for every registered signal, at every bucket's horizon, on each side.

A signal is ranked once per date (from what was known then) and that ranking is reused
for every horizon. The main horizon decides pass/fail; the robustness horizons are
reported alongside so a signal that only works at one exact holding period is visible.
"""
from __future__ import annotations

import json

import pandas as pd

from barstore.factoreval import factor_correlation
from barstore.lab.legs import leg_series, signal_ranks
from barstore.lab.registry import BUCKET_HORIZONS, SIDES, Registry, Signal
from barstore.lab.verdict import PassBar, judge, newey_west_t

RESULT_COLUMNS = ["signal", "family", "column", "orientation", "bucket", "side", "horizon",
                  "n_dates", "mean", "t", "periods", "positive_periods", "up_mean", "up_n",
                  "down_mean", "down_n", "robustness", "passed", "reasons"]


def evaluate_signal(panel: pd.DataFrame, sig: Signal, regime: pd.Series,
                    bar: PassBar = PassBar()) -> list[dict]:
    ranks = signal_ranks(panel, sig.column, sig.orientation)
    legs: dict[int, pd.DataFrame] = {}

    def leg(h: int) -> pd.DataFrame:
        if h not in legs:
            legs[h] = leg_series(panel, ranks, h)
        return legs[h]

    rows = []
    for bucket, (main, robust) in BUCKET_HORIZONS.items():
        for side in SIDES:
            v = judge(leg(main)[side], main, regime, bar)
            rob = {str(h): {"mean": float(leg(h)[side].mean()),
                            "t": newey_west_t(leg(h)[side], h)} for h in robust}
            rows.append({
                "signal": sig.name, "family": sig.family, "column": sig.column,
                "orientation": sig.orientation, "bucket": bucket, "side": side,
                "horizon": main, "n_dates": v.n_dates, "mean": v.mean, "t": v.t,
                "periods": v.periods, "positive_periods": v.positive_periods,
                "up_mean": v.up_mean, "up_n": v.up_n, "down_mean": v.down_mean,
                "down_n": v.down_n, "robustness": json.dumps(rob), "passed": v.passed,
                "reasons": "; ".join(v.reasons)})
    return rows


def prune_redundant(results: pd.DataFrame, panel: pd.DataFrame, registry: Registry,
                    threshold: float = 0.8, sample_every: int = 5) -> pd.DataFrame:
    """Within each bucket/side, a passing signal correlated above `threshold` (oriented
    rank correlation) with a stronger passing signal is marked redundant."""
    out = results.copy()
    dates = sorted(panel["date"].unique())[::sample_every]
    sample = panel[panel["date"].isin(set(dates))]
    for (bucket, side), grp in out[out["passed"]].groupby(["bucket", "side"]):
        if len(grp) < 2:
            continue
        names = grp.sort_values("t", ascending=False)["signal"].tolist()
        oriented = pd.DataFrame({"date": sample["date"]})
        for n in names:
            s = registry.get(n)
            oriented[n] = s.orientation * sample[s.column].astype("float64")
        corr = factor_correlation(oriented, names, min_names=50)
        kept: list[str] = []
        for n in names:
            dup = [k for k in kept if not corr.empty and corr.loc[n, k] > threshold]
            if dup:
                i = out.index[(out["signal"] == n) & (out["bucket"] == bucket)
                              & (out["side"] == side)][0]
                out.at[i, "passed"] = False
                note = f"redundant with {dup[0]} (rho {corr.loc[n, dup[0]]:.2f})"
                out.at[i, "reasons"] = "; ".join(x for x in (out.at[i, "reasons"], note) if x)
            else:
                kept.append(n)
    return out


def evaluate_all(panel: pd.DataFrame, registry: Registry, bar: PassBar = PassBar(),
                 progress=None) -> pd.DataFrame:
    regime = panel.groupby("date")["regime"].first()
    rows = []
    sigs = registry.all()
    for i, sig in enumerate(sigs, start=1):
        rows.extend(evaluate_signal(panel, sig, regime, bar))
        if progress:
            progress(i, len(sigs), sig.name)
    results = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    return prune_redundant(results, panel, registry)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_evaluate.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/evaluate.py tests/test_lab_evaluate.py
git commit -m "feat(lab): evaluate every signal per bucket and side; prune redundancy"
```

---

### Task 8: Results, status log and summary

**Files:**
- Create: `src/barstore/lab/report.py`
- Test: `tests/test_lab_report.py`

**Interfaces:**
- Consumes: `RESULT_COLUMNS` (Task 7).
- Produces:
  - `save_run(results, lab_dir, run_date) -> str` — writes `lab_dir/results.parquet` (latest) and `lab_dir/runs/<run_date>.parquet`; returns the latest path.
  - `status_changes(prev: DataFrame | None, cur: DataFrame, run_date: str) -> DataFrame[signal, bucket, side, old, new, run_date, t, reasons]` — status is `"validated"` if `passed` else `"candidate"`; with no `prev`, every validated row is a change from `"none"`.
  - `append_status_log(changes, lab_dir) -> int` — appends to `lab_dir/status_log.parquet`, returns rows appended.
  - `render_summary(results, run_date, meta: dict) -> str` — Markdown.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lab_report.py
import os

import pandas as pd

from barstore.lab.evaluate import RESULT_COLUMNS
from barstore.lab.report import append_status_log, render_summary, save_run, status_changes


def _res(passed_a=True, passed_b=False):
    base = {c: None for c in RESULT_COLUMNS}
    rows = [
        {**base, "signal": "A", "family": "lottery", "bucket": 2, "side": "short",
         "horizon": 2, "mean": 0.003, "t": 4.1, "positive_periods": 5, "periods": [0.1] * 5,
         "up_mean": 0.002, "down_mean": 0.004, "passed": passed_a, "reasons": ""},
        {**base, "signal": "B", "family": "price_volume", "bucket": 4, "side": "long",
         "horizon": 21, "mean": 0.001, "t": 2.4, "positive_periods": 3, "periods": [0.1] * 5,
         "up_mean": 0.001, "down_mean": -0.001, "passed": passed_b,
         "reasons": "t 2.40 < 3.0; down-market mean -0.1000%"},
    ]
    return pd.DataFrame(rows, columns=RESULT_COLUMNS)


def test_save_run_writes_latest_and_history(tmp_path):
    p = save_run(_res(), str(tmp_path), "2026-12-06")
    assert os.path.exists(p)
    assert os.path.exists(tmp_path / "runs" / "2026-12-06.parquet")
    assert len(pd.read_parquet(p)) == 2


def test_status_changes_first_run_and_later_runs():
    first = status_changes(None, _res(), "2026-12-06")
    assert first[["signal", "old", "new"]].values.tolist() == [["A", "none", "validated"]]
    later = status_changes(_res(), _res(passed_a=False, passed_b=True), "2026-12-13")
    got = {(r.signal, r.old, r.new) for r in later.itertuples()}
    assert got == {("A", "validated", "candidate"), ("B", "candidate", "validated")}
    assert status_changes(_res(), _res(), "2026-12-13").empty


def test_append_status_log_accumulates(tmp_path):
    assert append_status_log(status_changes(None, _res(), "d1"), str(tmp_path)) == 1
    assert append_status_log(status_changes(_res(), _res(False, True), "d2"), str(tmp_path)) == 2
    assert len(pd.read_parquet(tmp_path / "status_log.parquet")) == 3


def test_render_summary_lists_passers_and_near_misses():
    md = render_summary(_res(), "2026-12-06", {"tests": 2, "dates": 2500, "years": 10,
                                               "tickers": 3000})
    assert "# Signal lab run 2026-12-06" in md
    assert "Bucket 2" in md and "A" in md and "short" in md
    assert "Near misses" in md and "B" in md
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_lab_report.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'barstore.lab.report'`

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/lab/report.py
"""Persist a lab run, record every status change, and write a readable summary."""
from __future__ import annotations

import os

import pandas as pd

_LOG_COLS = ["signal", "bucket", "side", "old", "new", "run_date", "t", "reasons"]


def _status(df: pd.DataFrame) -> pd.Series:
    return df["passed"].map(lambda p: "validated" if p else "candidate")


def save_run(results: pd.DataFrame, lab_dir: str, run_date: str) -> str:
    os.makedirs(os.path.join(lab_dir, "runs"), exist_ok=True)
    latest = os.path.join(lab_dir, "results.parquet")
    results.to_parquet(latest, index=False)
    results.to_parquet(os.path.join(lab_dir, "runs", f"{run_date}.parquet"), index=False)
    return latest


def status_changes(prev: pd.DataFrame | None, cur: pd.DataFrame, run_date: str) -> pd.DataFrame:
    key = ["signal", "bucket", "side"]
    now = cur[key + ["t", "reasons"]].assign(new=_status(cur))
    if prev is None or prev.empty:
        now["old"] = "none"
    else:
        before = prev[key].assign(old=_status(prev))
        now = now.merge(before, on=key, how="left")
        now["old"] = now["old"].fillna("none")
    changed = now[(now["old"] != now["new"]) & ~((now["old"] == "none") & (now["new"] == "candidate"))]
    return changed.assign(run_date=run_date)[_LOG_COLS].reset_index(drop=True)


def append_status_log(changes: pd.DataFrame, lab_dir: str) -> int:
    if changes.empty:
        return 0
    os.makedirs(lab_dir, exist_ok=True)
    path = os.path.join(lab_dir, "status_log.parquet")
    log = pd.concat([pd.read_parquet(path), changes], ignore_index=True) \
        if os.path.exists(path) else changes
    log.to_parquet(path, index=False)
    return len(changes)


def _pct(x) -> str:
    return "—" if x is None or x != x else f"{x * 100:+.2f}%"


def render_summary(results: pd.DataFrame, run_date: str, meta: dict) -> str:
    lines = [f"# Signal lab run {run_date}", "",
             f"{meta.get('tests', len(results))} tests (signal x bucket x side) over "
             f"{meta.get('dates', '?')} dates, {meta.get('years', '?')} years, "
             f"{meta.get('tickers', '?')} tickers. Pass bar: t >= 3, >= 4/5 periods, "
             "positive in up and down markets, not redundant.", ""]
    passed = results[results["passed"]]
    lines.append(f"**{len(passed)} passed.**")
    lines.append("")
    for bucket in sorted(results["bucket"].dropna().unique()):
        lines.append(f"## Bucket {int(bucket)}")
        for side in ("long", "short"):
            p = passed[(passed["bucket"] == bucket) & (passed["side"] == side)] \
                .sort_values("t", ascending=False)
            if p.empty:
                lines.append(f"- {side}: no validated signal")
                continue
            lines.append(f"- {side}:")
            for r in p.itertuples():
                lines.append(f"  - `{r.signal}` ({r.family}) t {r.t:.2f}, mean {_pct(r.mean)} "
                             f"per trade vs average stock, {r.positive_periods}/5 periods, "
                             f"up {_pct(r.up_mean)} / down {_pct(r.down_mean)}")
        lines.append("")
    near = results[~results["passed"] & (results["t"] >= 2.0)].sort_values("t", ascending=False)
    lines.append("## Near misses (t >= 2, failed another test)")
    if near.empty:
        lines.append("none")
    for r in near.head(15).itertuples():
        lines.append(f"- `{r.signal}` bucket {r.bucket} {r.side}: t {r.t:.2f} — {r.reasons}")
    return "\n".join(lines) + "\n"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_lab_report.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add src/barstore/lab/report.py tests/test_lab_report.py
git commit -m "feat(lab): persist runs, log status changes, markdown summary"
```

---

### Task 9: End-to-end run, weekly schedule, first real scorecard

**Files:**
- Create: `scripts/run_signal_lab.py`
- Modify: `scripts/run_weekly.sh` (append one step)
- Modify: `docs/DECISIONS.md` (append the first run's findings)
- Test: `tests/test_run_signal_lab.py`

**Interfaces:**
- Consumes: everything above; `BarStore`, `barstore.sessions`.
- Produces: `run(data_dir, years=10.0, limit=None, min_price=5.0, min_dollar_volume=1e6, out_dir=None, progress=print) -> dict` with keys `results` (DataFrame), `summary` (str), `summary_path`, `changes` (int).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_run_signal_lab.py
import os

import run_signal_lab
from barstore.lab.catalog import default_registry
from demo_data import generate_demo_store


def test_run_end_to_end_on_the_demo_store(tmp_path):
    data = str(tmp_path / "data")
    generate_demo_store(data, seed=3, years=3)
    out = run_signal_lab.run(data, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None)
    res = out["results"]
    assert len(res) == len(default_registry()) * 12
    assert os.path.exists(os.path.join(data, "lab", "results.parquet"))
    assert os.path.exists(out["summary_path"])
    assert out["summary"].startswith("# Signal lab run")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_run_signal_lab.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'run_signal_lab'`

- [ ] **Step 3: Write the script**

```python
# scripts/run_signal_lab.py
"""Signal lab — score every signal for every bucket (2-7) and side, on adjusted history.

Weekly (run_weekly.sh). Writes data/lab/results.parquet, data/lab/runs/<date>.parquet,
data/lab/runs/<date>.md and appends status changes to data/lab/status_log.parquet.
No API calls.

    BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_signal_lab.py [--years 10] [--limit N]
"""
from __future__ import annotations

import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore import sessions                                    # noqa: E402
from barstore.lab.catalog import default_registry               # noqa: E402
from barstore.lab.evaluate import evaluate_all                  # noqa: E402
from barstore.lab.panel import build_lab_panel, load_adjusted_bars   # noqa: E402
from barstore.lab.report import (append_status_log, render_summary,  # noqa: E402
                                 save_run, status_changes)
from barstore.store.barstore import BarStore                    # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOOKBACK_SESSIONS = 300        # warm-up for 252-day rolling metrics


def run(data_dir: str, years: float = 10.0, limit: int | None = None,
        min_price: float = 5.0, min_dollar_volume: float = 1e6,
        out_dir: str | None = None, progress=print) -> dict:
    t0 = time.time()
    store = BarStore(data_dir)
    lab_dir = out_dir or os.path.join(data_dir, "lab")
    bars_all = store._read_table("bars")
    cov = sessions.session_coverage(bars_all)
    days = sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist())
    end = days[-1]
    n_eval = int(years * 252)
    eval_start = days[max(0, len(days) - n_eval)]
    load_start = days[max(0, len(days) - n_eval - _LOOKBACK_SESSIONS)]

    secs = store._read_table("securities")
    common = set(secs.loc[secs["type"] == "common", "ticker"])
    tickers = sorted(t for t in store._ensure_bars_index() if t in common)
    if limit:
        tickers = tickers[:limit]
    progress(f"loading adjusted bars for {len(tickers)} tickers {load_start}..{end}")
    bars = load_adjusted_bars(store, tickers, load_start, end, sessions=set(days))
    bench = store.benchmark(load_start, end, as_of=end)

    reg = default_registry()
    progress(f"building panel ({len(bars):,} bars)")
    panel = build_lab_panel(bars, bench, reg.columns(), min_price=min_price,
                            min_dollar_volume=min_dollar_volume)
    panel = panel[panel["date"] >= eval_start].reset_index(drop=True)
    progress(f"panel: {len(panel):,} ticker-days, {panel['date'].nunique():,} dates "
             f"({time.time() - t0:.0f}s)")

    results = evaluate_all(panel, reg,
                           progress=lambda i, n, name: progress(f"  [{i}/{n}] {name}"))
    prev_path = os.path.join(lab_dir, "results.parquet")
    prev = pd.read_parquet(prev_path) if os.path.exists(prev_path) else None
    run_date = end
    save_run(results, lab_dir, run_date)
    changes = append_status_log(status_changes(prev, results, run_date), lab_dir)
    summary = render_summary(results, run_date, {
        "tests": len(results), "dates": int(panel["date"].nunique()), "years": years,
        "tickers": int(panel["ticker"].nunique())})
    summary_path = os.path.join(lab_dir, "runs", f"{run_date}.md")
    with open(summary_path, "w") as f:
        f.write(summary)
    progress(f"done in {time.time() - t0:.0f}s — {int(results['passed'].sum())} passed, "
             f"{changes} status change(s); summary {summary_path}")
    return {"results": results, "summary": summary, "summary_path": summary_path,
            "changes": changes}


def main() -> int:
    args = sys.argv[1:]
    years = float(args[args.index("--years") + 1]) if "--years" in args else 10.0
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    data_dir = os.environ.get("BARSTORE_DATA_DIR", os.path.join(ROOT, "data"))
    out = run(data_dir, years=years, limit=limit)
    print()
    print(out["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_run_signal_lab.py -v`
Expected: 1 passed

- [ ] **Step 5: Schedule it weekly**

Append to `scripts/run_weekly.sh`, before the final `echo "=== ... weekly done ==="` line:

```bash
# signal lab: score every signal for every bucket and side (docs/superpowers/specs/2026-12-06-signal-lab-design.md)
.venv/bin/python scripts/run_signal_lab.py --years 10       >> "$LOG" 2>&1
```

- [ ] **Step 6: Quick real-data smoke run**

Run: `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_signal_lab.py --years 2 --limit 300`
Expected: completes, prints a summary, writes `data/lab/results.parquet`. Note the elapsed time.

- [ ] **Step 7: Full run**

Run: `BARSTORE_DATA_DIR=./data .venv/bin/python scripts/run_signal_lab.py --years 10` (run in the background; expected tens of minutes)
Expected: `data/lab/runs/<date>.md` with per-bucket long/short passers and near misses.

- [ ] **Step 8: Record the findings**

Append a `## <date> — Signal lab, first run` entry to `docs/DECISIONS.md`: tests run, what passed per bucket and side (copy the passers from the summary), notable failures (especially the legacy-style signals the current setups use: `strong_close`, `deep_pullback`, `near_52w_high`, `reversal_*`), and the note that this run used adjusted prices whereas the 2026-08-30 factor evaluation used raw bars.

- [ ] **Step 9: Run the full suite and commit**

Run: `.venv/bin/python -m pytest -q`
Expected: all pass.

```bash
git add scripts/run_signal_lab.py scripts/run_weekly.sh tests/test_run_signal_lab.py docs/DECISIONS.md
git commit -m "feat(lab): end-to-end signal lab run, weekly schedule, first scorecard"
```
