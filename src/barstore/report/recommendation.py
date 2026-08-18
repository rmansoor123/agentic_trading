from dataclasses import dataclass, asdict, field


@dataclass
class Recommendation:
    ticker: str
    direction: str
    rank: int
    score: float
    contributions: dict          # strategy -> contribution (traceability)
    current_price: float
    suggested_weight: float
    suggested_dollars: float
    stop: float | None
    recent_return: float
    rules: dict = field(default_factory=dict)   # strategy -> Signal.rules (evidence)


@dataclass
class DailyReport:
    as_of: str
    summary: str
    risk_status: str             # "within limits" | "breached"
    survivorship_biased: bool
    recommendations: list

    def to_dict(self) -> dict:
        return {
            "as_of": self.as_of,
            "summary": self.summary,
            "risk_status": self.risk_status,
            "survivorship_biased": self.survivorship_biased,
            "recommendations": [asdict(r) for r in self.recommendations],
        }
