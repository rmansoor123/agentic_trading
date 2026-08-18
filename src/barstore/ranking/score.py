from dataclasses import dataclass, field


@dataclass
class RankedScore:
    ticker: str
    composite_score: float
    rank: int
    direction: str                              # BUY / SELL / HOLD
    contributions: dict = field(default_factory=dict)   # strategy -> contribution
    rules: dict = field(default_factory=dict)           # strategy -> its Signal.rules (evidence)
    as_of: str = ""
