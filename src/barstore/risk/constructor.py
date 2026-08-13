from ..backtest.portfolio import PortfolioConstructor
from ..strategy.signal import Direction
from ..strategy.runner import signal_window_start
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
        h = self.store.history(ticker, signal_window_start(as_of), as_of, as_of)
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
