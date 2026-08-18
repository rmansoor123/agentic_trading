from .score import RankedScore
from .combiner import ScoreCombiner
from ..strategy.signal import Direction


class Ranker:
    """Run strategies, build the signed-conviction matrix, apply a combiner, and
    return a deterministic sorted list[RankedScore]."""

    def __init__(self, runner, strategies, combiner: ScoreCombiner,
                 weights: dict[str, float], neutral_band: float = 0.0):
        self.runner = runner
        self.strategies = strategies
        self.combiner = combiner
        self.weights = weights
        self.neutral_band = neutral_band

    @staticmethod
    def _signed(sig) -> float:
        if sig.direction == Direction.BUY:
            return float(sig.conviction)
        if sig.direction == Direction.SELL:
            return -float(sig.conviction)
        return 0.0

    def rank(self, as_of: str) -> list[RankedScore]:
        matrix: dict[str, dict[str, float]] = {}
        rules: dict[str, dict[str, dict]] = {}
        for strat in self.strategies:
            for sig in self.runner.run(strat, as_of):
                matrix.setdefault(sig.ticker, {})[strat.name] = self._signed(sig)
                rules.setdefault(sig.ticker, {})[strat.name] = sig.rules

        combined = self.combiner.combine(matrix, self.weights)
        # deterministic order: composite desc, then ticker asc
        items = sorted(combined.items(), key=lambda kv: (-kv[1][0], kv[0]))

        out = []
        for rank, (ticker, (score, contribs)) in enumerate(items, start=1):
            net = sum(self.weights.get(s, 0.0) * matrix[ticker].get(s, 0.0)
                      for s in self.weights)
            if net > self.neutral_band:
                direction = Direction.BUY
            elif net < -self.neutral_band:
                direction = Direction.SELL
            else:
                direction = Direction.HOLD
            out.append(RankedScore(ticker, score, rank, direction, contribs,
                                   rules.get(ticker, {}), as_of))
        return out
