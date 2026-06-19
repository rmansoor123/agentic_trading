from abc import ABC, abstractmethod

import pandas as pd

from .signal import Signal


class Strategy(ABC):
    """Operates over a universe snapshot {ticker: history} as-of a date."""
    name: str = "strategy"

    def __init__(self, **params):
        self.params = params

    @abstractmethod
    def generate(self, histories: dict[str, pd.DataFrame], as_of: str) -> list[Signal]:
        ...


class PerTickerStrategy(Strategy):
    """Convenience base for strategies that decide one ticker at a time."""

    def generate(self, histories: dict[str, pd.DataFrame], as_of: str) -> list[Signal]:
        out = []
        for ticker, history in histories.items():
            sig = self.signal_for(ticker, history, as_of)
            if sig is not None:
                out.append(sig)
        return out

    @abstractmethod
    def signal_for(self, ticker: str, history: pd.DataFrame, as_of: str) -> Signal | None:
        ...
