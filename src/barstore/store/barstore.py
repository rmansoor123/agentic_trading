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
