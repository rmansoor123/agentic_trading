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
