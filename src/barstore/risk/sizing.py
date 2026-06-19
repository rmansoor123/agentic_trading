from abc import ABC, abstractmethod


class PositionSizer(ABC):
    @abstractmethod
    def weights(self, candidates: list[str], vols: dict[str, float]) -> dict[str, float]:
        """Map selected tickers to target weights (pre-cap)."""


class FixedFractional(PositionSizer):
    """Equal fraction per name (default 1/N). Ignores vols."""

    def __init__(self, fraction: float | None = None):
        self.fraction = fraction

    def weights(self, candidates, vols):
        if not candidates:
            return {}
        f = self.fraction if self.fraction is not None else 1.0 / len(candidates)
        return {t: f for t in candidates}


class VolatilityTarget(PositionSizer):
    """weightᵢ ∝ target_vol / volᵢ, normalized to sum 1. Lower vol -> larger weight."""

    def __init__(self, target_vol: float = 0.02):
        self.target_vol = target_vol

    def weights(self, candidates, vols):
        raw = {}
        for t in candidates:
            v = vols.get(t)
            if v and v > 0:
                raw[t] = self.target_vol / v
        total = sum(raw.values())
        if total <= 0:
            return {}
        return {t: w / total for t, w in raw.items()}
