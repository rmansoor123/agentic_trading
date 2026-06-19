import json
import os

import duckdb
import pandas as pd

from . import schema
from ..adjust.engine import adjust_bars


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
    def set_meta(self, universe_asof: str, history_range: str, vendor: str,
                 benchmark_symbol: str = "SPY") -> None:
        meta = {
            "universe_asof": universe_asof,
            "history_range": history_range,
            "vendor": vendor,
            "benchmark_symbol": benchmark_symbol,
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
        # UPGRADE TOUCH-POINT (survivorship): when delisted names are added,
        # also exclude any ticker whose delist_date <= as_of here.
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
        self._require_validated()
        rows = self._read_table("securities")
        rows = rows[rows["ticker"] == ticker]
        return {} if rows.empty else rows.iloc[0].to_dict()

    def benchmark(self, start: str, end: str, as_of: str) -> pd.DataFrame:
        self._require_validated()
        b = self._read_table("benchmark")
        if b.empty:
            return b
        # Total-return (DATA-1.10): point-in-time adjust the benchmark using its
        # own corporate actions (stored under the benchmark symbol), exactly like
        # any security. adjust_bars already clamps to date <= as_of.
        sym = self.store_meta().get("benchmark_symbol", "SPY")
        actions = self._read_table("corporate_actions")
        actions = actions[actions["ticker"] == sym]
        adj = adjust_bars(b, actions, as_of)
        return adj[(adj["date"] >= start) & (adj["date"] <= end)].reset_index(drop=True)

    def current_snapshot(self, tickers: list[str], adapter) -> dict[str, float]:
        # Intentionally NOT gated by _require_validated(): this is the live-mode
        # path (REQ-8.1) and reads the live adapter, not the validated store.
        return adapter.fetch_snapshot(tickers)
