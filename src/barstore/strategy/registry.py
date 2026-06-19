from .base import Strategy


class StrategyRegistry:
    """Register strategy instances by their `name`; look them up by name.

    Adding a strategy never edits the runner (REQ-2.2).
    """

    def __init__(self):
        self._reg: dict[str, Strategy] = {}

    def register(self, strategy: Strategy) -> None:
        self._reg[strategy.name] = strategy

    def get(self, name: str) -> Strategy:
        return self._reg[name]

    def names(self) -> list[str]:
        return sorted(self._reg)
