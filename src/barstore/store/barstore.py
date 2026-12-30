import json
import os

import duckdb
import numpy as np
import pandas as pd

from . import schema
from ..adjust.engine import adjust_bars
from ..splits import true_actions


class StoreNotValidatedError(RuntimeError):
    """Raised when a query is attempted before the quality gate has passed."""


class BarStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        # In-memory read caches. The store is written rarely (ingest) and read
        # heavily (queries), so tables are cached on first read and invalidated on
        # write. `_bars_index` maps ticker -> (lo, hi) positional range into the
        # date-sorted cached bars, so per-ticker access is a cheap slice instead of
        # a full 22M-row scan.
        self._cache: dict[str, pd.DataFrame] = {}
        self._bars_index: dict[str, tuple[int, int]] | None = None
        self._meta_cache: dict | None = None
        self._raw_actions: dict[str, pd.DataFrame] | None = None      # by ticker, as the vendor states them
        self._true_actions: dict[str, pd.DataFrame] = {}              # by ticker, in the shares of their day

    # ---- paths -------------------------------------------------------------
    def _table_path(self, table: str) -> str:
        return os.path.join(self.data_dir, schema.TABLE_FILES[table])

    def _meta_path(self) -> str:
        return os.path.join(self.data_dir, schema.META_FILE)

    # ---- write (invalidate caches; next read reloads from disk) ------------
    def _write_table(self, table: str, df: pd.DataFrame) -> None:
        df.to_parquet(self._table_path(table), index=False)
        self._cache.pop(table, None)
        if table == "bars":
            self._bars_index = None
        if table in ("bars", "corporate_actions"):
            self._raw_actions, self._true_actions = None, {}

    def _read_table(self, table: str) -> pd.DataFrame:
        if table in self._cache:
            return self._cache[table]
        path = self._table_path(table)
        if not os.path.exists(path):
            df = pd.DataFrame(columns=getattr(schema, table.upper() + "_COLUMNS"))
        else:
            df = pd.read_parquet(path)
        self._cache[table] = df
        return df

    def write_bars(self, df: pd.DataFrame) -> None:
        self._write_table("bars", df[schema.BARS_COLUMNS])

    def write_corporate_actions(self, df: pd.DataFrame) -> None:
        self._write_table("corporate_actions", df[schema.CORPORATE_ACTIONS_COLUMNS])

    def write_securities(self, df: pd.DataFrame) -> None:
        # Tolerate callers that omit the newer fundamentals columns (pe, peg,
        # ...): fill any missing schema column with 0.0 rather than raising, so
        # existing securities writers and fixtures keep working while the
        # valuation fields are populated only where available.
        df = df.copy()
        for col in schema.SECURITIES_COLUMNS:
            if col not in df.columns:
                df[col] = 0.0
        self._write_table("securities", df[schema.SECURITIES_COLUMNS])

    def write_benchmark(self, df: pd.DataFrame) -> None:
        self._write_table("benchmark", df[schema.BENCHMARK_COLUMNS])

    def write_delistings(self, df: pd.DataFrame) -> None:
        self._write_table("delistings", df[schema.DELISTINGS_COLUMNS])

    # ---- per-ticker bars index (built once, cached) ------------------------
    def _ensure_bars_index(self) -> dict[str, tuple[int, int]]:
        if self._bars_index is not None:
            return self._bars_index
        bars = self._read_table("bars")
        if bars.empty:
            self._bars_index = {}
            return self._bars_index
        # Sort once by (ticker, date) and cache the sorted frame so each ticker's
        # rows are a contiguous, date-ordered slice.
        bars = bars.sort_values(["ticker", "date"], kind="stable").reset_index(drop=True)
        self._cache["bars"] = bars
        tickers = bars["ticker"].to_numpy()
        changes = np.flatnonzero(tickers[1:] != tickers[:-1]) + 1
        bounds = np.concatenate(([0], changes, [len(tickers)]))
        self._bars_index = {tickers[bounds[i]]: (int(bounds[i]), int(bounds[i + 1]))
                            for i in range(len(bounds) - 1)}
        return self._bars_index

    def _ticker_bars(self, ticker: str) -> pd.DataFrame:
        """This ticker's bars, date-sorted (cheap slice of the cached frame)."""
        idx = self._ensure_bars_index()
        bars = self._read_table("bars")
        rng = idx.get(ticker)
        if rng is None:
            return bars.iloc[0:0]
        return bars.iloc[rng[0]:rng[1]]

    def actions_as_traded(self, ticker: str) -> pd.DataFrame:
        """This ticker's splits and dividends to set against its as-traded bars. The vendor states dividends in today's
        shares, so each is put back into the shares of its day (splits.true_actions)."""
        if self._raw_actions is None:
            ca = self._read_table("corporate_actions")
            self._raw_actions = {t: g for t, g in ca.groupby("ticker")} if len(ca) else {}
        if ticker not in self._true_actions:
            mine = self._raw_actions.get(ticker)
            self._true_actions[ticker] = self._read_table("corporate_actions").iloc[0:0] if mine is None else true_actions(self._ticker_bars(ticker), mine)
        return self._true_actions[ticker]

    # ---- metadata (cached; tiny file read on every query otherwise) --------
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
        self._meta_cache = None

    def store_meta(self) -> dict:
        if self._meta_cache is None:
            with open(self._meta_path()) as f:
                self._meta_cache = json.load(f)
        return self._meta_cache

    def mark_validated(self, timestamp: str) -> None:
        meta = dict(self.store_meta())
        meta["last_validated_at"] = timestamp
        with open(self._meta_path(), "w") as f:
            json.dump(meta, f, indent=2)
        self._meta_cache = None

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
        g = self._ticker_bars(ticker)
        bars = g[(g["date"] >= start) & (g["date"] <= end)]
        if not adjusted:
            return bars[bars["date"] <= as_of].sort_values("date").reset_index(drop=True)
        return adjust_bars(bars, self.actions_as_traded(ticker), as_of)

    def bar(self, ticker: str, date: str, as_of: str) -> dict | None:
        h = self.history(ticker, date, date, as_of)
        return None if h.empty else h.iloc[0].to_dict()

    def dollar_volume(self, ticker: str, as_of: str, window: int = 20) -> float:
        self._require_validated()
        g = self._ticker_bars(ticker)
        recent = g[g["date"] <= as_of].tail(window)   # g is already date-sorted
        if recent.empty:
            return 0.0
        return float((recent["close"] * recent["volume"]).mean())  # RAW (DATA-1.7)

    def universe(self, as_of: str, min_price: float | None = None,
                 min_dollar_volume: float | None = None) -> list[str]:
        self._require_validated()
        idx = self._ensure_bars_index()
        bars = self._read_table("bars")
        # UPGRADE TOUCH-POINT (survivorship): when delisted names are added,
        # also exclude any ticker whose delist_date <= as_of here.
        out = []
        for t in sorted(idx):
            lo, hi = idx[t]
            g = bars.iloc[lo:hi]
            g = g[g["date"] <= as_of]
            if g.empty:
                continue
            last = g.iloc[-1]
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
        adj = adjust_bars(b, true_actions(b, actions[actions["ticker"] == sym]), as_of)
        return adj[(adj["date"] >= start) & (adj["date"] <= end)].reset_index(drop=True)

    def current_snapshot(self, tickers: list[str], adapter) -> dict[str, float]:
        # Intentionally NOT gated by _require_validated(): this is the live-mode
        # path (REQ-8.1) and reads the live adapter, not the validated store.
        return adapter.fetch_snapshot(tickers)
