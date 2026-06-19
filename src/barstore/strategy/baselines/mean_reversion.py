from ..base import PerTickerStrategy
from ..signal import Signal, Direction


class MeanReversion(PerTickerStrategy):
    """Z-score of latest close vs its lookback window. BUY oversold, SELL overbought."""
    name = "mean_reversion"

    def __init__(self, lookback: int = 20, entry_z: float = 2.0, k: float = 25.0):
        super().__init__(lookback=lookback, entry_z=entry_z, k=k)

    def signal_for(self, ticker, history, as_of):
        closes = history.sort_values("date")["close"]
        lb = self.params["lookback"]
        if len(closes) < lb:
            return None
        window = closes.tail(lb)
        mean = float(window.mean())
        std = float(window.std(ddof=0))
        if std == 0:
            return None
        z = (float(closes.iloc[-1]) - mean) / std
        entry = self.params["entry_z"]
        if z <= -entry:
            direction = Direction.BUY
        elif z >= entry:
            direction = Direction.SELL
        else:
            direction = Direction.HOLD
        conviction = 0 if direction == Direction.HOLD else int(min(100, round(abs(z) * self.params["k"])))
        return Signal(ticker, direction, conviction,
                      {"z": round(z, 4), "mean": round(mean, 4), "std": round(std, 4)},
                      self.name, as_of)
