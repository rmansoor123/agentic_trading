from abc import ABC, abstractmethod

from ..strategy.signal import Signal, Direction


class PortfolioConstructor(ABC):
    @abstractmethod
    def target_weights(self, signals: list[Signal]) -> dict[str, float]:
        """Map signals to target portfolio weights (sum <= 1.0; remainder = cash)."""


class EqualWeightTopN(PortfolioConstructor):
    """Long-only Phase-0 default: equal-weight the top-N BUY signals by conviction."""

    def __init__(self, n: int):
        self.n = n

    def target_weights(self, signals: list[Signal]) -> dict[str, float]:
        buys = [s for s in signals if s.direction == Direction.BUY]
        buys.sort(key=lambda s: s.conviction, reverse=True)
        top = buys[: self.n]
        if not top:
            return {}
        w = 1.0 / self.n
        return {s.ticker: w for s in top}
