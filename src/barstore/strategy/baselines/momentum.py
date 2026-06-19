from ..base import Strategy
from ..signal import Signal, Direction


class Momentum(Strategy):
    """Cross-sectional relative strength: rank names by lookback return."""
    name = "momentum"

    def __init__(self, lookback: int = 126, top_pct: float = 0.2, bottom_pct: float = 0.2):
        super().__init__(lookback=lookback, top_pct=top_pct, bottom_pct=bottom_pct)

    def generate(self, histories, as_of):
        rets = {}
        for ticker, h in histories.items():
            closes = h.sort_values("date")["close"]
            if len(closes) < self.params["lookback"] + 1:
                continue
            window = closes.tail(self.params["lookback"] + 1)
            rets[ticker] = float(window.iloc[-1]) / float(window.iloc[0]) - 1.0
        if not rets:
            return []

        ordered = sorted(rets.items(), key=lambda kv: kv[1])   # lowest return first
        n = len(ordered)
        signals = []
        for rank, (ticker, ret) in enumerate(ordered):
            pct = rank / (n - 1) if n > 1 else 0.5             # 0=lowest, 1=highest
            if pct >= 1 - self.params["top_pct"]:
                direction = Direction.BUY
            elif pct <= self.params["bottom_pct"]:
                direction = Direction.SELL
            else:
                direction = Direction.HOLD
            conviction = 0 if direction == Direction.HOLD else int(round(abs(pct - 0.5) * 200))
            signals.append(Signal(ticker, direction, conviction,
                           {"return": round(ret, 4), "rank_pct": round(pct, 4)}, self.name, as_of))
        return signals
