from dataclasses import dataclass


@dataclass
class CostModel:
    commission_bps: float = 0.0
    slippage_bps: float = 0.0

    @classmethod
    def zero(cls) -> "CostModel":
        return cls(0.0, 0.0)

    def buy_fill(self, price: float) -> float:
        return price * (1 + self.slippage_bps / 1e4)

    def sell_fill(self, price: float) -> float:
        return price * (1 - self.slippage_bps / 1e4)

    def commission(self, notional: float) -> float:
        return abs(notional) * self.commission_bps / 1e4
