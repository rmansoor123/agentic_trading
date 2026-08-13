from datetime import date, timedelta

from .base import Strategy
from .signal import Signal

_EARLY = "1900-01-01"   # fetch all available history up to as_of
# Point-in-time signals only need recent history (the deepest baseline lookback is
# ~126 trading days). Loading ~3 calendar years instead of 60+ makes the daily report
# on a full real universe tractable while comfortably covering every strategy window.
_SIGNAL_LOOKBACK_DAYS = 1100


def signal_window_start(as_of: str) -> str:
    try:
        return (date.fromisoformat(as_of) - timedelta(days=_SIGNAL_LOOKBACK_DAYS)).isoformat()
    except ValueError:
        return _EARLY


class StrategyRunner:
    """Single integration point with BarStore. Builds the point-in-time universe
    snapshot and invokes a strategy. Requires a validated store (the gate raises)."""

    def __init__(self, store, lookback: int, min_price: float | None = None,
                 min_dollar_volume: float | None = None):
        self.store = store
        self.lookback = lookback
        self.min_price = min_price
        self.min_dollar_volume = min_dollar_volume
        self._hist_asof: str | None = None
        self._histories: dict | None = None

    def _snapshot(self, as_of: str) -> dict:
        """Point-in-time universe histories as-of a date. Memoized per as_of so an
        ensemble of N strategies over the same date builds histories once, not N times."""
        if self._hist_asof != as_of:
            start = signal_window_start(as_of)
            tickers = self.store.universe(as_of, self.min_price, self.min_dollar_volume)
            self._histories = {t: self.store.history(t, start, as_of, as_of) for t in tickers}
            self._hist_asof = as_of
        return self._histories

    def run(self, strategy: Strategy, as_of: str) -> list[Signal]:
        return strategy.generate(self._snapshot(as_of), as_of)
