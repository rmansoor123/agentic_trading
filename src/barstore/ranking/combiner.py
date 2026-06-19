from abc import ABC, abstractmethod


class ScoreCombiner(ABC):
    """Combine a signed-conviction matrix into a composite score per ticker.

    matrix:  {ticker: {strategy_name: signed_conviction}}
    weights: {strategy_name: weight}
    returns: {ticker: (composite_score, {strategy_name: contribution})}
    Higher composite_score = better (the Ranker sorts descending).
    """

    @abstractmethod
    def combine(self, matrix: dict[str, dict[str, float]],
                weights: dict[str, float]) -> dict[str, tuple[float, dict]]:
        ...


class WeightedEnsemble(ScoreCombiner):
    """score = Σ weightₛ · signed_convictionₛ. Most human-readable; keeps magnitude."""

    def combine(self, matrix, weights):
        out = {}
        for ticker, row in matrix.items():
            contribs = {s: weights.get(s, 0.0) * row.get(s, 0.0) for s in weights}
            out[ticker] = (sum(contribs.values()), contribs)
        return out


class ZScoreCombiner(ScoreCombiner):
    """Per strategy, z-score signed convictions across the universe (population std;
    std=0 -> z=0), then score = Σ weightₛ · zₛ. Normalizes scale differences."""

    def combine(self, matrix, weights):
        tickers = list(matrix)
        stats = {}
        for s in weights:
            vals = [matrix[t].get(s, 0.0) for t in tickers]
            mean = sum(vals) / len(vals) if vals else 0.0
            var = sum((v - mean) ** 2 for v in vals) / len(vals) if vals else 0.0
            stats[s] = (mean, var ** 0.5)
        out = {}
        for t in tickers:
            contribs = {}
            for s in weights:
                mean, std = stats[s]
                z = (matrix[t].get(s, 0.0) - mean) / std if std > 0 else 0.0
                contribs[s] = weights.get(s, 0.0) * z
            out[t] = (sum(contribs.values()), contribs)
        return out


class RankAggregation(ScoreCombiner):
    """Per strategy, order tickers by signed conviction desc (tiebreak by ticker) and
    award points N - index (best gets N). score = Σ weightₛ · pointsₛ. Higher = better."""

    def combine(self, matrix, weights):
        tickers = list(matrix)
        n = len(tickers)
        points = {s: {} for s in weights}
        for s in weights:
            ordered = sorted(tickers, key=lambda t: (-matrix[t].get(s, 0.0), t))
            for i, t in enumerate(ordered):
                points[s][t] = n - i
        out = {}
        for t in tickers:
            contribs = {s: weights.get(s, 0.0) * points[s][t] for s in weights}
            out[t] = (sum(contribs.values()), contribs)
        return out
