from .base import Strategy
from .signal import Signal

_EARLY = "1900-01-01"   # fetch all available history up to as_of


class StrategyRunner:
    """Single integration point with BarStore. Builds the point-in-time universe
    snapshot and invokes a strategy. Requires a validated store (the gate raises)."""

    def __init__(self, store, lookback: int, min_price: float | None = None,
                 min_dollar_volume: float | None = None):
        self.store = store
        self.lookback = lookback
        self.min_price = min_price
        self.min_dollar_volume = min_dollar_volume

    def run(self, strategy: Strategy, as_of: str) -> list[Signal]:
        tickers = self.store.universe(as_of, self.min_price, self.min_dollar_volume)
        histories = {t: self.store.history(t, _EARLY, as_of, as_of) for t in tickers}
        return strategy.generate(histories, as_of)
