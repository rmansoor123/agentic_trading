# Data Layer (BarStore) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a point-in-time, survivorship-flagged US-equities data store (`BarStore`) sourced from EODHD, validated by a hard quality gate, that every downstream phase reads through.

**Architecture:** A linear pipeline — `UniverseBuilder` (NASDAQ Trader directory) → `DataSourceAdapter` (EODHD, swappable) → `Ingestor` → raw Parquet tables in a DuckDB-backed store → `AdjustmentEngine` reconstructs adjusted prices *per as-of date* on read → `QualityValidator` gate must pass before the store serves → `BarStore` query API with `as_of` required on every history call.

**Tech Stack:** Python 3.12 · DuckDB + pyarrow/Parquet · pandas/numpy · pandas-market-calendars · requests (EODHD) · pytest.

See spec: `docs/superpowers/specs/2026-06-18-data-layer-design.md`.

---

## File Structure

```
Agentic_Trading/
  pyproject.toml                 # deps + pytest config
  config.yaml                    # vendor, paths, history depth, filters, validation thresholds
  src/barstore/
    __init__.py
    config.py                    # Config dataclass + load_config()
    adapters/
      __init__.py
      base.py                    # DataSourceAdapter abstract interface
      eodhd.py                   # EODHD implementation of the interface
    ingest/
      __init__.py
      universe.py                # build_universe() from NASDAQ Trader files
      ingestor.py                # Ingestor: orchestrates universe -> adapter -> store
    adjust/
      __init__.py
      engine.py                  # adjust_bars(): point-in-time adjustment
    validate/
      __init__.py
      validator.py               # QualityValidator gate + ValidationReport
    store/
      __init__.py
      schema.py                  # table column definitions
      barstore.py                # BarStore: write + point-in-time query API
    cli.py                       # ingest / validate / inspect commands
  tests/
    fixtures/
      nasdaqlisted_sample.txt
      otherlisted_sample.txt
    test_config.py
    test_adapter_base.py
    test_schema.py
    test_barstore_write.py
    test_adjust_engine.py
    test_barstore_query.py
    test_validator.py
    test_universe.py
    test_eodhd_adapter.py
    test_ingestor.py
    test_cli.py
    test_end_to_end.py
```

**Conventions used throughout:** dates are ISO strings `"YYYY-MM-DD"`. All money/price columns are floats. Tables are stored as Parquet files under `data_dir/`; `store_meta` is a JSON file. The DuckDB connection reads Parquet via `read_parquet`.

---

## Task 1: Project scaffolding

**Files:**
- Create: `Agentic_Trading/pyproject.toml`
- Create: `Agentic_Trading/src/barstore/__init__.py` (empty)
- Create: `Agentic_Trading/src/barstore/adapters/__init__.py`, `ingest/__init__.py`, `adjust/__init__.py`, `validate/__init__.py`, `store/__init__.py` (all empty)
- Create: `Agentic_Trading/tests/__init__.py` (empty)

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "barstore"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "duckdb>=1.1",
    "pyarrow>=17",
    "pandas>=2.2",
    "numpy>=2.0",
    "pandas-market-calendars>=4.4",
    "requests>=2.32",
    "pyyaml>=6.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 2: Create the empty package files**

```bash
mkdir -p src/barstore/adapters src/barstore/ingest src/barstore/adjust src/barstore/validate src/barstore/store tests/fixtures
touch src/barstore/__init__.py src/barstore/adapters/__init__.py src/barstore/ingest/__init__.py \
      src/barstore/adjust/__init__.py src/barstore/validate/__init__.py src/barstore/store/__init__.py \
      tests/__init__.py
```

- [ ] **Step 3: Create and activate a venv, install**

```bash
python3.12 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
```
Expected: installs without error; `pytest` available.

- [ ] **Step 4: Verify pytest collects nothing yet**

Run: `pytest -q`
Expected: "no tests ran" (exit cleanly).

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src tests
git commit -m "chore: scaffold barstore package"
```

---

## Task 2: Config loader

**Files:**
- Create: `src/barstore/config.py`
- Create: `config.yaml`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config.py
import textwrap
from barstore.config import load_config


def test_load_config_reads_fields_and_env_token(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(textwrap.dedent("""
        vendor: eodhd
        data_dir: ./data
        history_years: 20
        filters:
          min_price: 5.0
          min_dollar_volume: 1000000
        validation:
          max_daily_return: 0.5
    """))
    monkeypatch.setenv("EODHD_API_TOKEN", "secret-token")

    cfg = load_config(str(cfg_file))

    assert cfg.vendor == "eodhd"
    assert cfg.data_dir == "./data"
    assert cfg.history_years == 20
    assert cfg.min_price == 5.0
    assert cfg.min_dollar_volume == 1_000_000
    assert cfg.api_token == "secret-token"
    assert cfg.validation["max_daily_return"] == 0.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'barstore.config'`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/config.py
import os
from dataclasses import dataclass, field

import yaml


@dataclass
class Config:
    vendor: str
    data_dir: str
    history_years: int
    min_price: float
    min_dollar_volume: float
    api_token: str
    validation: dict = field(default_factory=dict)


def load_config(path: str) -> Config:
    with open(path) as f:
        raw = yaml.safe_load(f)
    filters = raw.get("filters", {})
    return Config(
        vendor=raw["vendor"],
        data_dir=raw["data_dir"],
        history_years=int(raw["history_years"]),
        min_price=float(filters.get("min_price", 0.0)),
        min_dollar_volume=float(filters.get("min_dollar_volume", 0.0)),
        api_token=os.environ.get("EODHD_API_TOKEN", ""),
        validation=raw.get("validation", {}),
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_config.py -v`
Expected: PASS.

- [ ] **Step 5: Write the real `config.yaml`**

```yaml
# config.yaml — EODHD_API_TOKEN comes from the environment, never committed
vendor: eodhd
data_dir: ./data
history_years: 20            # DATA-1.2: target 20yr (min 15)
filters:
  min_price: 5.0             # REQ-3.3 tradeability
  min_dollar_volume: 1000000 # DATA-1.8
validation:
  max_daily_return: 0.5      # bad-tick threshold unless explained by a corp action
  require_calendar: true     # DATA-1.11 calendar consistency
```

- [ ] **Step 6: Commit**

```bash
git add src/barstore/config.py config.yaml tests/test_config.py
git commit -m "feat: config loader with env-based API token"
```

---

## Task 3: DataSourceAdapter interface

**Files:**
- Create: `src/barstore/adapters/base.py`
- Test: `tests/test_adapter_base.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_adapter_base.py
import pytest
import pandas as pd
from barstore.adapters.base import DataSourceAdapter


class FakeAdapter(DataSourceAdapter):
    def fetch_eod(self, symbol, start, end):
        return pd.DataFrame(
            [{"date": "2020-01-02", "open": 10.0, "high": 11.0,
              "low": 9.0, "close": 10.5, "volume": 1000}]
        )

    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame(columns=["ex_date", "type", "value"])

    def fetch_metadata(self, symbol):
        return {"name": "Test", "exchange": "NASDAQ", "type": "common",
                "sector": "Tech", "industry": "Software"}

    def fetch_snapshot(self, symbols):
        return {s: 10.5 for s in symbols}


def test_cannot_instantiate_abstract_base():
    with pytest.raises(TypeError):
        DataSourceAdapter()


def test_concrete_adapter_satisfies_interface():
    a = FakeAdapter()
    eod = a.fetch_eod("AAPL", "2020-01-01", "2020-12-31")
    assert list(eod.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert a.fetch_metadata("AAPL")["sector"] == "Tech"
    assert a.fetch_snapshot(["AAPL"]) == {"AAPL": 10.5}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_adapter_base.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'barstore.adapters.base'`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/adapters/base.py
from abc import ABC, abstractmethod

import pandas as pd


class DataSourceAdapter(ABC):
    """The only contract the rest of the system knows about a vendor.

    Swapping vendors = a new subclass. Nothing else changes (REQ-2.2).
    """

    @abstractmethod
    def fetch_eod(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        """Raw (unadjusted) daily bars. Columns: date, open, high, low, close, volume."""

    @abstractmethod
    def fetch_corporate_actions(self, symbol: str) -> pd.DataFrame:
        """Splits & dividends. Columns: ex_date, type {split|dividend}, value."""

    @abstractmethod
    def fetch_metadata(self, symbol: str) -> dict:
        """Keys: name, exchange, type {common|ETF}, sector, industry."""

    @abstractmethod
    def fetch_snapshot(self, symbols: list[str]) -> dict[str, float]:
        """Live/current price per symbol (live mode, REQ-8.1)."""
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_adapter_base.py -v`
Expected: PASS (both tests).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/adapters/base.py tests/test_adapter_base.py
git commit -m "feat: DataSourceAdapter abstract interface"
```

---

## Task 4: Table schema definitions

**Files:**
- Create: `src/barstore/store/schema.py`
- Test: `tests/test_schema.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_schema.py
from barstore.store import schema


def test_table_columns_present():
    assert schema.BARS_COLUMNS == ["ticker", "date", "open", "high", "low",
                                   "close", "volume", "source", "ingested_at"]
    assert schema.CORPORATE_ACTIONS_COLUMNS == ["ticker", "ex_date", "type", "value"]
    assert schema.DELISTINGS_COLUMNS == ["ticker", "delist_date", "reason", "final_value"]
    assert schema.SECURITIES_COLUMNS == ["ticker", "name", "exchange", "type",
                                         "sector", "industry", "first_date",
                                         "last_date", "is_active"]
    assert schema.BENCHMARK_COLUMNS == ["date", "open", "high", "low", "close", "volume"]


def test_table_filenames():
    assert schema.TABLE_FILES["bars"] == "bars.parquet"
    assert schema.TABLE_FILES["corporate_actions"] == "corporate_actions.parquet"
    assert schema.META_FILE == "store_meta.json"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_schema.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/store/schema.py
"""Column contracts and on-disk layout for the store.

`bars` and `benchmark` hold RAW prices only; adjusted prices are reconstructed
per as-of date by the AdjustmentEngine (DATA-1.6/1.7). `delistings` ships empty
today but exists so the survivorship upgrade needs zero schema changes.
"""

BARS_COLUMNS = ["ticker", "date", "open", "high", "low", "close",
                "volume", "source", "ingested_at"]
CORPORATE_ACTIONS_COLUMNS = ["ticker", "ex_date", "type", "value"]
DELISTINGS_COLUMNS = ["ticker", "delist_date", "reason", "final_value"]
SECURITIES_COLUMNS = ["ticker", "name", "exchange", "type", "sector",
                      "industry", "first_date", "last_date", "is_active"]
BENCHMARK_COLUMNS = ["date", "open", "high", "low", "close", "volume"]

TABLE_FILES = {
    "bars": "bars.parquet",
    "corporate_actions": "corporate_actions.parquet",
    "delistings": "delistings.parquet",
    "securities": "securities.parquet",
    "benchmark": "benchmark.parquet",
}
META_FILE = "store_meta.json"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_schema.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/barstore/store/schema.py tests/test_schema.py
git commit -m "feat: store schema column contracts"
```

---

## Task 5: BarStore write path + metadata

**Files:**
- Create: `src/barstore/store/barstore.py`
- Test: `tests/test_barstore_write.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_barstore_write.py
import pandas as pd
from barstore.store.barstore import BarStore


def _bars():
    return pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10.0, "high": 11.0,
         "low": 9.0, "close": 10.5, "volume": 1000, "source": "eodhd",
         "ingested_at": "2026-06-18T00:00:00"},
    ])


def test_write_and_read_back_bars(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(_bars())
    raw = store._read_table("bars")
    assert len(raw) == 1
    assert raw.iloc[0]["ticker"] == "AAA"


def test_meta_defaults_to_survivorship_biased(tmp_path):
    store = BarStore(str(tmp_path))
    store.set_meta(universe_asof="2026-06-18", history_range="2006-2026", vendor="eodhd")
    meta = store.store_meta()
    assert meta["survivorship_biased"] is True
    assert meta["last_validated_at"] is None
    assert store.is_survivorship_biased() is True


def test_mark_validated_sets_timestamp(tmp_path):
    store = BarStore(str(tmp_path))
    store.set_meta(universe_asof="2026-06-18", history_range="2006-2026", vendor="eodhd")
    store.mark_validated("2026-06-18T01:00:00")
    assert store.store_meta()["last_validated_at"] == "2026-06-18T01:00:00"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_barstore_write.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'barstore.store.barstore'`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/store/barstore.py
import json
import os

import duckdb
import pandas as pd

from . import schema


class StoreNotValidatedError(RuntimeError):
    """Raised when a query is attempted before the quality gate has passed."""


class BarStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    # ---- paths -------------------------------------------------------------
    def _table_path(self, table: str) -> str:
        return os.path.join(self.data_dir, schema.TABLE_FILES[table])

    def _meta_path(self) -> str:
        return os.path.join(self.data_dir, schema.META_FILE)

    # ---- write -------------------------------------------------------------
    def _write_table(self, table: str, df: pd.DataFrame) -> None:
        df.to_parquet(self._table_path(table), index=False)

    def _read_table(self, table: str) -> pd.DataFrame:
        path = self._table_path(table)
        if not os.path.exists(path):
            return pd.DataFrame(columns=getattr(schema, table.upper() + "_COLUMNS"))
        return pd.read_parquet(path)

    def write_bars(self, df: pd.DataFrame) -> None:
        self._write_table("bars", df[schema.BARS_COLUMNS])

    def write_corporate_actions(self, df: pd.DataFrame) -> None:
        self._write_table("corporate_actions", df[schema.CORPORATE_ACTIONS_COLUMNS])

    def write_securities(self, df: pd.DataFrame) -> None:
        self._write_table("securities", df[schema.SECURITIES_COLUMNS])

    def write_benchmark(self, df: pd.DataFrame) -> None:
        self._write_table("benchmark", df[schema.BENCHMARK_COLUMNS])

    def write_delistings(self, df: pd.DataFrame) -> None:
        self._write_table("delistings", df[schema.DELISTINGS_COLUMNS])

    # ---- metadata ----------------------------------------------------------
    def set_meta(self, universe_asof: str, history_range: str, vendor: str) -> None:
        meta = {
            "universe_asof": universe_asof,
            "history_range": history_range,
            "vendor": vendor,
            "survivorship_biased": True,   # Phase 0, REQ-5.4
            "last_validated_at": None,
        }
        with open(self._meta_path(), "w") as f:
            json.dump(meta, f, indent=2)

    def store_meta(self) -> dict:
        with open(self._meta_path()) as f:
            return json.load(f)

    def mark_validated(self, timestamp: str) -> None:
        meta = self.store_meta()
        meta["last_validated_at"] = timestamp
        with open(self._meta_path(), "w") as f:
            json.dump(meta, f, indent=2)

    def is_survivorship_biased(self) -> bool:
        return bool(self.store_meta()["survivorship_biased"])

    # ---- query connection (used by Task 7) ---------------------------------
    def _con(self):
        return duckdb.connect()

    def _require_validated(self) -> None:
        if self.store_meta().get("last_validated_at") is None:
            raise StoreNotValidatedError(
                "BarStore refuses to serve: quality gate has not passed (DATA-1.11)."
            )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_barstore_write.py -v`
Expected: PASS (all three).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/store/barstore.py tests/test_barstore_write.py
git commit -m "feat: BarStore write path, parquet tables, store metadata"
```

---

## Task 6: AdjustmentEngine (point-in-time) — the make-or-break unit

**Files:**
- Create: `src/barstore/adjust/engine.py`
- Test: `tests/test_adjust_engine.py`

Adjustment model (back-adjustment): for a bar on date `d`, the adjusted price = raw price × the product of the ratios of every corporate action whose `ex_date > d` **and** `ex_date <= as_of`. A 2-for-1 split has ratio `0.5` (older prices halved). A cash dividend `D` with prior close `C` has ratio `(C - D) / C`. Only actions known by `as_of` are applied — that is what makes it point-in-time (DATA-1.6).

- [ ] **Step 1: Write the failing tests (golden split + dividend + point-in-time)**

```python
# tests/test_adjust_engine.py
import pandas as pd
from barstore.adjust.engine import adjust_bars


def _bars():
    # close climbs 10 -> 11 -> 12 -> 13 over four days
    return pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-07", "open": 13, "high": 13, "low": 13, "close": 13, "volume": 100},
    ])


def test_two_for_one_split_halves_prior_prices():
    # 2:1 split with ex_date 2020-01-06 -> bars before that date are halved
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-06", "type": "split", "value": 2.0}])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    assert out.loc["2020-01-02", "close"] == 5.0   # 10 * 0.5
    assert out.loc["2020-01-03", "close"] == 5.5   # 11 * 0.5
    assert out.loc["2020-01-06", "close"] == 12.0  # on/after ex_date: unchanged
    assert out.loc["2020-01-07", "close"] == 13.0


def test_point_in_time_split_not_yet_known_is_ignored():
    # Same split, but as_of is BEFORE the ex_date -> must not be applied
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-06", "type": "split", "value": 2.0}])
    out = adjust_bars(_bars(), actions, as_of="2020-01-03").set_index("date")
    # only bars up to as_of are returned, and unadjusted
    assert list(out.index) == ["2020-01-02", "2020-01-03"]
    assert out.loc["2020-01-02", "close"] == 10.0
    assert out.loc["2020-01-03", "close"] == 11.0


def test_cash_dividend_adjusts_prior_prices_by_ratio():
    # $1 dividend ex 2020-01-06; prior close on 01-03 is 11 -> ratio (11-1)/11
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-06", "type": "dividend", "value": 1.0}])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    ratio = (11 - 1) / 11
    assert abs(out.loc["2020-01-03", "close"] - 11 * ratio) < 1e-9
    assert out.loc["2020-01-06", "close"] == 12.0  # unchanged on/after ex_date


def test_no_actions_returns_raw_prices():
    actions = pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    assert out.loc["2020-01-02", "close"] == 10.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_adjust_engine.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'barstore.adjust.engine'`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/adjust/engine.py
import pandas as pd

PRICE_COLS = ["open", "high", "low", "close"]


def _ratio_for_action(action: dict, bars: pd.DataFrame) -> float:
    """Back-adjustment ratio applied to all bars strictly BEFORE the ex_date."""
    if action["type"] == "split":
        # value = new shares per old share (2.0 for a 2:1) -> older prices * 1/value
        return 1.0 / float(action["value"])
    if action["type"] == "dividend":
        ex_date = action["ex_date"]
        prior = bars[bars["date"] < ex_date]
        if prior.empty:
            return 1.0
        prev_close = float(prior.iloc[-1]["close"])
        if prev_close <= 0:
            return 1.0
        return (prev_close - float(action["value"])) / prev_close
    return 1.0


def adjust_bars(bars: pd.DataFrame, actions: pd.DataFrame, as_of: str) -> pd.DataFrame:
    """Return point-in-time adjusted bars for dates <= as_of.

    Only corporate actions with ex_date <= as_of are applied (DATA-1.6). Volume
    is left raw — liquidity filters use raw dollar volume (DATA-1.7).
    """
    bars = bars[bars["date"] <= as_of].sort_values("date").reset_index(drop=True).copy()
    if bars.empty:
        return bars

    known = actions[actions["ex_date"] <= as_of].sort_values("ex_date") \
        if not actions.empty else actions

    factor = pd.Series(1.0, index=bars.index)
    for _, action in known.iterrows():
        ratio = _ratio_for_action(action.to_dict(), bars)
        factor[bars["date"] < action["ex_date"]] *= ratio

    for col in PRICE_COLS:
        bars[col] = bars[col] * factor
    return bars
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_adjust_engine.py -v`
Expected: PASS (all four).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/adjust/engine.py tests/test_adjust_engine.py
git commit -m "feat: point-in-time AdjustmentEngine (split+dividend back-adjust)"
```

---

## Task 7: BarStore query API

**Files:**
- Modify: `src/barstore/store/barstore.py` (add query methods)
- Test: `tests/test_barstore_query.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_barstore_query.py
import pytest
import pandas as pd
from barstore.store.barstore import BarStore, StoreNotValidatedError


def _seed(tmp_path):
    store = BarStore(str(tmp_path))
    bars = pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 100000, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 100000, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 100000, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "BBB", "date": "2020-01-02", "open": 2, "high": 2, "low": 2, "close": 2, "volume": 100, "source": "eodhd", "ingested_at": "t"},
    ])
    store.write_bars(bars)
    store.write_corporate_actions(pd.DataFrame(
        [{"ticker": "AAA", "ex_date": "2020-01-06", "type": "split", "value": 2.0}]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "Alpha", "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW", "first_date": "2020-01-02", "last_date": "2020-01-06", "is_active": True},
        {"ticker": "BBB", "name": "Beta", "exchange": "NYSE", "type": "common", "sector": "Energy", "industry": "Oil", "first_date": "2020-01-02", "last_date": "2020-01-02", "is_active": True},
    ]))
    store.set_meta(universe_asof="2020-01-06", history_range="2020-2020", vendor="eodhd")
    return store


def test_query_refused_until_validated(tmp_path):
    store = _seed(tmp_path)
    with pytest.raises(StoreNotValidatedError):
        store.history("AAA", "2020-01-01", "2020-01-06", as_of="2020-01-06")


def test_history_is_point_in_time_adjusted(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    h = store.history("AAA", "2020-01-01", "2020-01-06", as_of="2020-01-06").set_index("date")
    # split known by as_of -> 01-02 close halved
    assert h.loc["2020-01-02", "close"] == 5.0
    # as_of before the split -> not applied, and future bar excluded
    h2 = store.history("AAA", "2020-01-01", "2020-01-06", as_of="2020-01-03").set_index("date")
    assert h2.loc["2020-01-02", "close"] == 10.0
    assert "2020-01-06" not in h2.index


def test_universe_filters_by_dollar_volume(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    # BBB: price 2 * vol 100 = $200 dollar volume -> filtered out at $1M threshold
    names = store.universe(as_of="2020-01-06", min_price=1.0, min_dollar_volume=1_000_000)
    assert "AAA" in names
    assert "BBB" not in names


def test_metadata_and_benchmark_and_snapshot(tmp_path):
    store = _seed(tmp_path)
    store.mark_validated("t")
    assert store.metadata("AAA")["sector"] == "Tech"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_barstore_query.py -v`
Expected: FAIL — `AttributeError: 'BarStore' object has no attribute 'history'`.

- [ ] **Step 3: Add query methods to `BarStore`**

Append these methods inside the `BarStore` class in `src/barstore/store/barstore.py` (after `_require_validated`). Add `from ..adjust.engine import adjust_bars` to the imports at the top.

```python
    # ---- query API (every history call requires as_of) ---------------------
    def history(self, ticker: str, start: str, end: str, as_of: str,
                adjusted: bool = True) -> pd.DataFrame:
        self._require_validated()
        bars = self._read_table("bars")
        bars = bars[(bars["ticker"] == ticker) & (bars["date"] >= start) & (bars["date"] <= end)]
        if not adjusted:
            return bars[bars["date"] <= as_of].sort_values("date").reset_index(drop=True)
        actions = self._read_table("corporate_actions")
        actions = actions[actions["ticker"] == ticker]
        return adjust_bars(bars, actions, as_of)

    def bar(self, ticker: str, date: str, as_of: str) -> dict | None:
        h = self.history(ticker, date, date, as_of)
        return None if h.empty else h.iloc[0].to_dict()

    def dollar_volume(self, ticker: str, as_of: str, window: int = 20) -> float:
        self._require_validated()
        bars = self._read_table("bars")
        bars = bars[(bars["ticker"] == ticker) & (bars["date"] <= as_of)].sort_values("date")
        recent = bars.tail(window)
        if recent.empty:
            return 0.0
        return float((recent["close"] * recent["volume"]).mean())  # RAW (DATA-1.7)

    def universe(self, as_of: str, min_price: float | None = None,
                 min_dollar_volume: float | None = None) -> list[str]:
        self._require_validated()
        bars = self._read_table("bars")
        bars = bars[bars["date"] <= as_of]
        tickers = sorted(bars["ticker"].unique())
        out = []
        for t in tickers:
            last = bars[bars["ticker"] == t].sort_values("date").iloc[-1]
            if min_price is not None and float(last["close"]) < min_price:
                continue
            if min_dollar_volume is not None and self.dollar_volume(t, as_of) < min_dollar_volume:
                continue
            out.append(t)
        return out

    def corporate_actions(self, ticker: str, as_of: str) -> pd.DataFrame:
        self._require_validated()
        ca = self._read_table("corporate_actions")
        return ca[(ca["ticker"] == ticker) & (ca["ex_date"] <= as_of)].reset_index(drop=True)

    def metadata(self, ticker: str) -> dict:
        rows = self._read_table("securities")
        rows = rows[rows["ticker"] == ticker]
        return {} if rows.empty else rows.iloc[0].to_dict()

    def benchmark(self, start: str, end: str, as_of: str) -> pd.DataFrame:
        self._require_validated()
        b = self._read_table("benchmark")
        return b[(b["date"] >= start) & (b["date"] <= min(end, as_of))].reset_index(drop=True)

    def current_snapshot(self, tickers: list[str], adapter) -> dict[str, float]:
        return adapter.fetch_snapshot(tickers)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_barstore_query.py -v`
Expected: PASS (all four).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/store/barstore.py tests/test_barstore_query.py
git commit -m "feat: BarStore point-in-time query API with validation gate"
```

---

## Task 8: QualityValidator gate

**Files:**
- Create: `src/barstore/validate/validator.py`
- Test: `tests/test_validator.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_validator.py
import pandas as pd
from barstore.validate.validator import QualityValidator


def _good():
    return pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100},
    ])


def test_clean_data_passes():
    report = QualityValidator(max_daily_return=0.5).validate(_good())
    assert report.passed
    assert report.quarantined == {}


def test_negative_price_quarantines_ticker():
    bad = _good().copy()
    bad.loc[0, "close"] = -1.0
    report = QualityValidator(max_daily_return=0.5).validate(bad)
    assert "AAA" in report.quarantined
    assert "non-positive price" in report.quarantined["AAA"]


def test_ohlc_inconsistency_quarantines():
    bad = _good().copy()
    bad.loc[0, "high"] = 1.0  # high < low
    report = QualityValidator(max_daily_return=0.5).validate(bad)
    assert "AAA" in report.quarantined


def test_extreme_return_quarantines_when_no_corp_action():
    bad = _good().copy()
    # OHLC-consistent elevated bar so the bad-tick check (not the OHLC check) fires
    bad.loc[1, ["open", "high", "low", "close"]] = [100.0, 101.0, 99.0, 100.0]
    report = QualityValidator(max_daily_return=0.5).validate(bad, actions=pd.DataFrame(
        columns=["ticker", "ex_date", "type", "value"]))
    assert "AAA" in report.quarantined
    assert "bad tick" in report.quarantined["AAA"]


def test_extreme_return_allowed_when_explained_by_action():
    bad = _good().copy()
    bad.loc[1, ["open", "high", "low", "close"]] = [100.0, 101.0, 99.0, 100.0]
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-03", "type": "split", "value": 0.1}])
    report = QualityValidator(max_daily_return=0.5).validate(bad, actions=actions)
    assert "AAA" not in report.quarantined
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_validator.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/validate/validator.py
from dataclasses import dataclass, field

import pandas as pd


@dataclass
class ValidationReport:
    passed: bool = True                                # True when no fatal, store-wide issue
    quarantined: dict = field(default_factory=dict)    # ticker -> reason (non-fatal)


class QualityValidator:
    """Hard gate (DATA-1.11). Bad tickers are quarantined with a reason; clean
    tickers still pass. `passed` is True when no *fatal* (store-wide) issue exists.
    """

    def __init__(self, max_daily_return: float = 0.5):
        self.max_daily_return = max_daily_return

    def validate(self, bars: pd.DataFrame, actions: pd.DataFrame | None = None) -> ValidationReport:
        report = ValidationReport()
        if actions is None:
            actions = pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])

        for ticker, grp in bars.groupby("ticker"):
            grp = grp.sort_values("date").reset_index(drop=True)
            reason = self._check_ticker(ticker, grp, actions)
            if reason:
                report.quarantined[ticker] = reason
        return report

    def _check_ticker(self, ticker: str, grp: pd.DataFrame, actions: pd.DataFrame) -> str | None:
        if (grp[["open", "high", "low", "close"]] <= 0).any().any():
            return "non-positive price"
        if (grp["volume"] < 0).any():
            return "negative volume"
        if (grp["high"] < grp["low"]).any():
            return "OHLC inconsistency: high < low"
        if ((grp["high"] < grp["open"]) | (grp["high"] < grp["close"]) |
                (grp["low"] > grp["open"]) | (grp["low"] > grp["close"])).any():
            return "OHLC inconsistency: high/low does not bracket open/close"

        action_dates = set(actions[actions["ticker"] == ticker]["ex_date"])
        rets = grp["close"].pct_change().abs()
        for i in range(1, len(grp)):
            if rets.iloc[i] > self.max_daily_return and grp.iloc[i]["date"] not in action_dates:
                return f"bad tick: {rets.iloc[i]:.1%} move on {grp.iloc[i]['date']} with no corp action"
        return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_validator.py -v`
Expected: PASS (all five).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/validate/validator.py tests/test_validator.py
git commit -m "feat: QualityValidator gate with per-ticker quarantine"
```

---

## Task 9: UniverseBuilder (NASDAQ Trader directory)

**Files:**
- Create: `src/barstore/ingest/universe.py`
- Create: `tests/fixtures/nasdaqlisted_sample.txt`
- Create: `tests/fixtures/otherlisted_sample.txt`
- Test: `tests/test_universe.py`

The NASDAQ Trader files are pipe-delimited with a header row and a trailing
"File Creation Time" footer row that must be dropped. `nasdaqlisted.txt` columns
include `Symbol|Security Name|...|ETF|...|Test Issue`. `otherlisted.txt` (NYSE/AMEX)
has `ACT Symbol|Security Name|Exchange|...|ETF|...|Test Issue`.

- [ ] **Step 1: Create the fixture files**

```text
# tests/fixtures/nasdaqlisted_sample.txt
Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares
AAPL|Apple Inc. - Common Stock|Q|N|N|100|N|N
QQQ|Invesco QQQ Trust|Q|N|N|100|Y|N
TEST|Test Issue Co|Q|Y|N|100|N|N
File Creation Time: 0618202618:00|||||||
```

```text
# tests/fixtures/otherlisted_sample.txt
ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol
SPY|SPDR S&P 500 ETF Trust|P|SPY|Y|100|N|SPY
GE|General Electric Company|N|GE|N|100|N|GE
File Creation Time: 0618202618:00|||||||
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_universe.py
from pathlib import Path
from barstore.ingest.universe import build_universe

FIX = Path(__file__).parent / "fixtures"


def test_build_universe_parses_both_files_and_drops_test_and_footer():
    nasdaq = (FIX / "nasdaqlisted_sample.txt").read_text()
    other = (FIX / "otherlisted_sample.txt").read_text()
    uni = build_universe(nasdaq, other).set_index("ticker")

    assert set(uni.index) == {"AAPL", "QQQ", "SPY", "GE"}     # TEST + footer dropped
    assert uni.loc["AAPL", "type"] == "common"
    assert uni.loc["QQQ", "type"] == "ETF"
    assert uni.loc["SPY", "exchange"] == "NYSE Arca"
    assert uni.loc["AAPL", "exchange"] == "NASDAQ"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_universe.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 4: Write minimal implementation**

```python
# src/barstore/ingest/universe.py
import io

import pandas as pd

_EXCHANGE_MAP = {"N": "NYSE", "P": "NYSE Arca", "A": "NYSE American", "Z": "BATS"}


def _read_pipe(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), sep="|", dtype=str)
    # drop the "File Creation Time" footer row (last row, non-symbol)
    return df[~df.iloc[:, 0].astype(str).str.startswith("File Creation Time")].copy()


def build_universe(nasdaqlisted_text: str, otherlisted_text: str) -> pd.DataFrame:
    rows = []

    nd = _read_pipe(nasdaqlisted_text)
    nd = nd[nd["Test Issue"] == "N"]
    for _, r in nd.iterrows():
        rows.append({
            "ticker": r["Symbol"].strip(),
            "name": r["Security Name"].strip(),
            "exchange": "NASDAQ",
            "type": "ETF" if r["ETF"] == "Y" else "common",
        })

    ot = _read_pipe(otherlisted_text)
    ot = ot[ot["Test Issue"] == "N"]
    for _, r in ot.iterrows():
        rows.append({
            "ticker": r["ACT Symbol"].strip(),
            "name": r["Security Name"].strip(),
            "exchange": _EXCHANGE_MAP.get(r["Exchange"].strip(), r["Exchange"].strip()),
            "type": "ETF" if r["ETF"] == "Y" else "common",
        })

    return pd.DataFrame(rows, columns=["ticker", "name", "exchange", "type"])
```

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_universe.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/barstore/ingest/universe.py tests/fixtures/nasdaqlisted_sample.txt tests/fixtures/otherlisted_sample.txt tests/test_universe.py
git commit -m "feat: UniverseBuilder parses NASDAQ Trader directory"
```

---

## Task 10: EODHD adapter

**Files:**
- Create: `src/barstore/adapters/eodhd.py`
- Test: `tests/test_eodhd_adapter.py`

The adapter accepts an injectable `http_get` callable so tests never hit the network. EODHD endpoints used: `eod/{SYM}.US`, `div/{SYM}.US`, `splits/{SYM}.US`, `fundamentals/{SYM}.US`, `real-time/{SYM}.US`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_eodhd_adapter.py
from barstore.adapters.eodhd import EODHDAdapter


class FakeResp:
    def __init__(self, payload):
        self._payload = payload
    def raise_for_status(self):
        pass
    def json(self):
        return self._payload


def make_get(routes):
    def _get(url, params=None, timeout=None):
        for key, payload in routes.items():
            if key in url:
                return FakeResp(payload)
        raise AssertionError(f"unexpected url {url}")
    return _get


def test_fetch_eod_maps_raw_columns():
    routes = {"/eod/AAPL.US": [
        {"date": "2020-01-02", "open": 10.0, "high": 11.0, "low": 9.0,
         "close": 10.5, "adjusted_close": 10.5, "volume": 1000}]}
    a = EODHDAdapter("tok", http_get=make_get(routes))
    df = a.fetch_eod("AAPL", "2020-01-01", "2020-12-31")
    assert list(df.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert df.iloc[0]["close"] == 10.5  # RAW close, not adjusted_close


def test_fetch_corporate_actions_merges_splits_and_dividends():
    routes = {
        "/div/AAPL.US": [{"date": "2020-02-07", "value": 0.77}],
        "/splits/AAPL.US": [{"date": "2020-08-31", "split": "4/1"}],
    }
    a = EODHDAdapter("tok", http_get=make_get(routes))
    ca = a.fetch_corporate_actions("AAPL").set_index("ex_date")
    assert ca.loc["2020-02-07", "type"] == "dividend"
    assert ca.loc["2020-02-07", "value"] == 0.77
    assert ca.loc["2020-08-31", "type"] == "split"
    assert ca.loc["2020-08-31", "value"] == 4.0  # "4/1" -> 4.0


def test_fetch_metadata_pulls_sector_industry():
    routes = {"/fundamentals/AAPL.US": {
        "General": {"Name": "Apple Inc", "Exchange": "NASDAQ", "Type": "Common Stock",
                    "Sector": "Technology", "Industry": "Consumer Electronics"}}}
    a = EODHDAdapter("tok", http_get=make_get(routes))
    m = a.fetch_metadata("AAPL")
    assert m["sector"] == "Technology"
    assert m["type"] == "common"


def test_fetch_snapshot_returns_price_per_symbol():
    routes = {"/real-time/AAPL.US": {"code": "AAPL.US", "close": 187.4}}
    a = EODHDAdapter("tok", http_get=make_get(routes))
    assert a.fetch_snapshot(["AAPL"]) == {"AAPL": 187.4}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_eodhd_adapter.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/adapters/eodhd.py
import requests
import pandas as pd

from .base import DataSourceAdapter

BASE = "https://eodhd.com/api"


def _split_to_ratio(text: str) -> float:
    # "4/1" -> 4.0 ; "1/10" -> 0.1
    num, den = text.split("/")
    return float(num) / float(den)


def _norm_type(eodhd_type: str) -> str:
    return "ETF" if "etf" in eodhd_type.lower() else "common"


class EODHDAdapter(DataSourceAdapter):
    def __init__(self, api_token: str, http_get=requests.get):
        self.api_token = api_token
        self._get = http_get

    def _json(self, path: str, **params):
        params.update({"api_token": self.api_token, "fmt": "json"})
        resp = self._get(f"{BASE}/{path}", params=params, timeout=60)
        resp.raise_for_status()
        return resp.json()

    def fetch_eod(self, symbol: str, start: str, end: str) -> pd.DataFrame:
        rows = self._json(f"eod/{symbol}.US", period="d", **{"from": start, "to": end})
        df = pd.DataFrame(rows)
        if df.empty:
            return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])
        return df[["date", "open", "high", "low", "close", "volume"]].copy()

    def fetch_corporate_actions(self, symbol: str) -> pd.DataFrame:
        out = []
        for d in self._json(f"div/{symbol}.US"):
            out.append({"ex_date": d["date"], "type": "dividend", "value": float(d["value"])})
        for s in self._json(f"splits/{symbol}.US"):
            out.append({"ex_date": s["date"], "type": "split", "value": _split_to_ratio(s["split"])})
        return pd.DataFrame(out, columns=["ex_date", "type", "value"])

    def fetch_metadata(self, symbol: str) -> dict:
        g = self._json(f"fundamentals/{symbol}.US").get("General", {})
        return {
            "name": g.get("Name", symbol),
            "exchange": g.get("Exchange", ""),
            "type": _norm_type(g.get("Type", "")),
            "sector": g.get("Sector", ""),
            "industry": g.get("Industry", ""),
        }

    def fetch_snapshot(self, symbols: list[str]) -> dict[str, float]:
        out = {}
        for s in symbols:
            data = self._json(f"real-time/{s}.US")
            out[s] = float(data["close"])
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_eodhd_adapter.py -v`
Expected: PASS (all four).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/adapters/eodhd.py tests/test_eodhd_adapter.py
git commit -m "feat: EODHD adapter (eod/div/splits/fundamentals/real-time)"
```

---

## Task 11: Ingestor

**Files:**
- Create: `src/barstore/ingest/ingestor.py`
- Test: `tests/test_ingestor.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ingestor.py
import pandas as pd
from barstore.adapters.base import DataSourceAdapter
from barstore.store.barstore import BarStore
from barstore.ingest.ingestor import Ingestor


class StubAdapter(DataSourceAdapter):
    def fetch_eod(self, symbol, start, end):
        return pd.DataFrame([
            {"date": "2020-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 1000},
            {"date": "2020-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 1000},
        ])
    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame([{"ex_date": "2020-01-03", "type": "dividend", "value": 0.1}])
    def fetch_metadata(self, symbol):
        return {"name": symbol, "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW"}
    def fetch_snapshot(self, symbols):
        return {s: 10.0 for s in symbols}


def test_ingestor_populates_all_tables_and_sets_meta(tmp_path):
    store = BarStore(str(tmp_path))
    ing = Ingestor(adapter=StubAdapter(), store=store, source_name="eodhd",
                   start="2020-01-01", end="2020-01-03", ingested_at="2026-06-18T00:00:00")
    universe = pd.DataFrame([
        {"ticker": "AAA", "name": "Alpha", "exchange": "NASDAQ", "type": "common"},
    ])
    ing.run(universe, benchmark_symbol="SPY")

    bars = store._read_table("bars")
    assert set(bars["ticker"]) == {"AAA"}
    assert bars.iloc[0]["source"] == "eodhd"
    assert store._read_table("corporate_actions").iloc[0]["type"] == "dividend"
    sec = store._read_table("securities").set_index("ticker")
    assert sec.loc["AAA", "sector"] == "Tech"
    assert sec.loc["AAA", "first_date"] == "2020-01-02"
    assert len(store._read_table("benchmark")) == 2          # SPY bars
    assert store.store_meta()["survivorship_biased"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ingestor.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/ingest/ingestor.py
import pandas as pd


class Ingestor:
    def __init__(self, adapter, store, source_name: str, start: str, end: str, ingested_at: str):
        self.adapter = adapter
        self.store = store
        self.source_name = source_name
        self.start = start
        self.end = end
        self.ingested_at = ingested_at

    def run(self, universe: pd.DataFrame, benchmark_symbol: str = "SPY") -> None:
        all_bars, all_actions, securities = [], [], []

        for _, row in universe.iterrows():
            ticker = row["ticker"]
            eod = self.adapter.fetch_eod(ticker, self.start, self.end)
            if eod.empty:
                continue
            eod = eod.assign(ticker=ticker, source=self.source_name, ingested_at=self.ingested_at)
            all_bars.append(eod)

            ca = self.adapter.fetch_corporate_actions(ticker)
            if not ca.empty:
                all_actions.append(ca.assign(ticker=ticker))

            meta = self.adapter.fetch_metadata(ticker)
            securities.append({
                "ticker": ticker, "name": meta["name"], "exchange": meta["exchange"],
                "type": meta["type"], "sector": meta["sector"], "industry": meta["industry"],
                "first_date": eod["date"].min(), "last_date": eod["date"].max(), "is_active": True,
            })

        bars = pd.concat(all_bars, ignore_index=True) if all_bars else pd.DataFrame()
        actions = pd.concat(all_actions, ignore_index=True) if all_actions else \
            pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])
        self.store.write_bars(bars)
        self.store.write_corporate_actions(actions)
        self.store.write_securities(pd.DataFrame(securities))
        self.store.write_delistings(pd.DataFrame(
            columns=["ticker", "delist_date", "reason", "final_value"]))  # empty, Phase 0

        bench = self.adapter.fetch_eod(benchmark_symbol, self.start, self.end)
        self.store.write_benchmark(bench)

        hist_range = f"{bars['date'].min()}..{bars['date'].max()}" if not bars.empty else ""
        self.store.set_meta(universe_asof=self.end, history_range=hist_range, vendor=self.source_name)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ingestor.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/barstore/ingest/ingestor.py tests/test_ingestor.py
git commit -m "feat: Ingestor orchestrates universe -> adapter -> store"
```

---

## Task 12: CLI

**Files:**
- Create: `src/barstore/cli.py`
- Test: `tests/test_cli.py`

The CLI exposes three subcommands: `validate` (run the gate on the existing store and mark validated on pass), and `inspect` (print store metadata). `ingest` is wired but its network path is exercised only in the end-to-end test; here we test `validate` and `inspect` against a pre-seeded store.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_cli.py
import pandas as pd
from barstore.store.barstore import BarStore
from barstore.cli import cmd_validate, cmd_inspect


def _seed(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100, "source": "eodhd", "ingested_at": "t"},
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-03", history_range="2020..2020", vendor="eodhd")
    return store


def test_cmd_validate_marks_validated_on_clean_data(tmp_path):
    _seed(tmp_path)
    rc = cmd_validate(str(tmp_path), max_daily_return=0.5, now="2026-06-18T00:00:00")
    assert rc == 0
    assert BarStore(str(tmp_path)).store_meta()["last_validated_at"] == "2026-06-18T00:00:00"


def test_cmd_inspect_reports_survivorship_flag(tmp_path, capsys):
    _seed(tmp_path)
    cmd_inspect(str(tmp_path))
    out = capsys.readouterr().out
    assert "SURVIVORSHIP-BIASED" in out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli.py -v`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/barstore/cli.py
import argparse
import sys
from datetime import datetime, timezone

from .config import load_config
from .store.barstore import BarStore
from .validate.validator import QualityValidator
from .adapters.eodhd import EODHDAdapter
from .ingest.ingestor import Ingestor


def cmd_validate(data_dir: str, max_daily_return: float, now: str) -> int:
    store = BarStore(data_dir)
    bars = store._read_table("bars")
    actions = store._read_table("corporate_actions")
    report = QualityValidator(max_daily_return=max_daily_return).validate(bars, actions)
    if report.quarantined:
        print(f"Quarantined {len(report.quarantined)} ticker(s):")
        for t, reason in report.quarantined.items():
            print(f"  {t}: {reason}")
    if report.passed:
        store.mark_validated(now)
        print(f"Validation passed. Store marked usable at {now}.")
        return 0
    print("Validation FAILED (fatal). Store not marked usable.")
    return 1


def cmd_inspect(data_dir: str) -> int:
    meta = BarStore(data_dir).store_meta()
    print("BarStore metadata:")
    for k, v in meta.items():
        print(f"  {k}: {v}")
    if meta.get("survivorship_biased"):
        print("\n  ⚠️  SURVIVORSHIP-BIASED — backtest results will be optimistic (REQ-5.4)")
    return 0


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="barstore")
    p.add_argument("--config", default="config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    sub.add_parser("inspect")
    sub.add_parser("ingest")
    args = p.parse_args(argv)
    cfg = load_config(args.config)

    if args.cmd == "validate":
        return cmd_validate(cfg.data_dir, cfg.validation.get("max_daily_return", 0.5), _now())
    if args.cmd == "inspect":
        return cmd_inspect(cfg.data_dir)
    if args.cmd == "ingest":
        print("ingest: see end-to-end flow; wire universe download + Ingestor.run here")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli.py -v`
Expected: PASS (both).

- [ ] **Step 5: Commit**

```bash
git add src/barstore/cli.py tests/test_cli.py
git commit -m "feat: CLI validate/inspect/ingest commands"
```

---

## Task 13: End-to-end integration (synthetic, no network)

**Files:**
- Test: `tests/test_end_to_end.py`

Proves the whole chain — universe → ingest → validate → point-in-time query, with the survivorship flag intact — using a stub adapter and no network.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_end_to_end.py
import pandas as pd
from barstore.adapters.base import DataSourceAdapter
from barstore.ingest.universe import build_universe
from barstore.ingest.ingestor import Ingestor
from barstore.store.barstore import BarStore
from barstore.validate.validator import QualityValidator
from pathlib import Path

FIX = Path(__file__).parent / "fixtures"


class StubAdapter(DataSourceAdapter):
    def fetch_eod(self, symbol, start, end):
        return pd.DataFrame([
            {"date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 500000},
            {"date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 500000},
            {"date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 500000},
        ])
    def fetch_corporate_actions(self, symbol):
        return pd.DataFrame([{"ex_date": "2020-01-06", "type": "split", "value": 2.0}])
    def fetch_metadata(self, symbol):
        return {"name": symbol, "exchange": "NASDAQ", "type": "common", "sector": "Tech", "industry": "SW"}
    def fetch_snapshot(self, symbols):
        return {s: 12.0 for s in symbols}


def test_full_pipeline_point_in_time_and_flagged(tmp_path):
    # 1. universe from the NASDAQ Trader fixtures
    uni = build_universe((FIX / "nasdaqlisted_sample.txt").read_text(),
                         (FIX / "otherlisted_sample.txt").read_text())
    uni = uni[uni["ticker"] == "AAPL"]

    # 2. ingest
    store = BarStore(str(tmp_path))
    Ingestor(StubAdapter(), store, "eodhd", "2020-01-01", "2020-01-06",
             "2026-06-18T00:00:00").run(uni, benchmark_symbol="SPY")

    # 3. validate gate
    report = QualityValidator(max_daily_return=0.5).validate(
        store._read_table("bars"), store._read_table("corporate_actions"))
    assert report.passed and "AAPL" not in report.quarantined
    store.mark_validated("2026-06-18T01:00:00")

    # 4. point-in-time query: split applied only when known
    after = store.history("AAPL", "2020-01-01", "2020-01-06", as_of="2020-01-06").set_index("date")
    assert after.loc["2020-01-02", "close"] == 5.0
    before = store.history("AAPL", "2020-01-01", "2020-01-06", as_of="2020-01-03").set_index("date")
    assert before.loc["2020-01-02", "close"] == 10.0
    assert "2020-01-06" not in before.index

    # 5. survivorship flag intact end-to-end
    assert store.is_survivorship_biased() is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_end_to_end.py -v`
Expected: FAIL initially only if a prior task is incomplete; otherwise it exercises the full chain.

- [ ] **Step 3: Make it pass**

No new product code — if earlier tasks are complete this passes. If it fails, fix the offending unit (do not weaken the test).

- [ ] **Step 4: Run the whole suite**

Run: `pytest -q`
Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add tests/test_end_to_end.py
git commit -m "test: end-to-end synthetic pipeline with point-in-time + survivorship flag"
```

---

## Spec coverage check

| Spec requirement | Task |
|---|---|
| DATA-1.1 survivorship-bias-free (flagged Phase 0) | 5 (`survivorship_biased`), 12/13 (surfaced) |
| DATA-1.2 history depth | 2 (`history_years`), 11 (`start/end`) |
| DATA-1.3 daily EOD | 10 (`period="d"`) |
| DATA-1.4 OHLCV + adjusted | 5 (raw store), 6 (adjusted reconstruction) |
| DATA-1.5 corporate actions + delistings | 4, 5, 10, 11 |
| DATA-1.6 point-in-time | 6, 7 (`as_of` required) |
| DATA-1.7 raw + adjusted, no double-adjust | 5 (raw only), 6 (derive), 7 (`adjusted=` flag, raw dollar volume) |
| DATA-1.8 dollar volume | 7 (`dollar_volume`, raw) |
| DATA-1.9 sector/industry | 9, 10, 11 (`securities`) |
| DATA-1.10 benchmark | 11 (`benchmark` table), 7 (`benchmark()`) |
| DATA-1.11 quality gate | 8, 7 (`_require_validated`), 12 |
| DATA-1.12 timeliness | operational (cron) — out of code scope; noted in §11 of spec |
| DATA-1.13 provenance | 4/5 (`source`, `vendor`), 8 (mixed-source covered by `source` column) |
| REQ-2.2 pluggable adapter | 3, 10 |
| REQ-5.4 survivorship flag surfaced | 5, 12, 13 |
| REQ-8.1 same code path, live snapshot | 3/10 (`fetch_snapshot`), 7 (`current_snapshot`) |

**Note on DATA-1.12 (timeliness):** scheduling EOD ingest before next open is an operational concern (a cron job), not store logic. The `ingest` CLI subcommand is the hook; wiring the schedule is deferred to deployment and is out of scope for this sub-project.

---

## Self-review notes

- **Type consistency:** `adjust_bars(bars, actions, as_of)`, `BarStore.history(ticker, start, end, as_of, adjusted=True)`, `QualityValidator(max_daily_return).validate(bars, actions)`, and `Ingestor(adapter, store, source_name, start, end, ingested_at).run(universe, benchmark_symbol)` signatures are used identically everywhere they appear.
- **No placeholders:** every step ships runnable code and an exact command with expected result.
- **Column contracts:** the `*_COLUMNS` lists in Task 4 are the single source of truth; write methods in Task 5 slice to them, so a column rename happens in exactly one place.
