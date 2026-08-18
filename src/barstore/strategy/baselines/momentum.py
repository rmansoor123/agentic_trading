from ..base import Strategy
from ..signal import Signal, Direction


class Momentum(Strategy):
    """Cross-sectional relative strength: rank names by lookback return."""
    name = "momentum"

    def __init__(self, lookback: int = 252, top_pct: float = 0.2, bottom_pct: float = 0.2,
                 skip: int = 21):
        super().__init__(lookback=lookback, top_pct=top_pct, bottom_pct=bottom_pct, skip=skip)

    def generate(self, histories, as_of):
        rets = {}
        lb, skip = self.params["lookback"], self.params["skip"]
        for ticker, h in histories.items():
            closes = h.sort_values("date")["close"]
            if len(closes) < max(lb, skip) + 1:
                continue
            # 12-1 momentum: return from lb+1 bars ago to skip+1 bars ago, i.e. skip the
            # most recent `skip` bars (avoids short-term reversal). skip=0 -> plain return.
            start_px = float(closes.iloc[-(lb + 1)])
            end_px = float(closes.iloc[-(skip + 1)]) if skip > 0 else float(closes.iloc[-1])
            if start_px == 0:
                continue
            rets[ticker] = end_px / start_px - 1.0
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
