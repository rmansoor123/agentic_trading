from dataclasses import dataclass, field


class Direction:
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class Signal:
    ticker: str
    direction: str          # one of Direction.{BUY,SELL,HOLD}
    conviction: int         # 0-100
    rules: dict = field(default_factory=dict)   # rule name -> computed value
    strategy: str = ""
    as_of: str = ""
