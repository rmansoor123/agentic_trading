from ..base import PerTickerStrategy
from ..signal import Signal, Direction


class MACrossover(PerTickerStrategy):
    """Fast MA vs slow MA. BUY when fast>slow, SELL when fast<slow."""
    name = "ma_crossover"

    def __init__(self, fast: int = 10, slow: int = 30, k: float = 10.0):
        super().__init__(fast=fast, slow=slow, k=k)

    def signal_for(self, ticker, history, as_of):
        closes = history.sort_values("date")["close"]
        if len(closes) < self.params["slow"]:
            return None
        fast_ma = float(closes.tail(self.params["fast"]).mean())
        slow_ma = float(closes.tail(self.params["slow"]).mean())
        spread_pct = (fast_ma - slow_ma) / slow_ma * 100.0
        conviction = int(min(100, round(abs(spread_pct) * self.params["k"])))
        if fast_ma > slow_ma:
            direction = Direction.BUY
        elif fast_ma < slow_ma:
            direction = Direction.SELL
        else:
            direction, conviction = Direction.HOLD, 0
        return Signal(ticker, direction, conviction,
                      {"fast_ma": round(fast_ma, 4), "slow_ma": round(slow_ma, 4),
                       "spread_pct": round(spread_pct, 4)}, self.name, as_of)
