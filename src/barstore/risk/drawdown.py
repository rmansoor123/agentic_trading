class DrawdownBreaker:
    """Account-level max-drawdown circuit breaker (REQ-6.2)."""

    def __init__(self, max_drawdown: float):
        self.max_drawdown = max_drawdown

    def current_drawdown(self, equity_curve: list[float]) -> float:
        if not equity_curve:
            return 0.0
        peak, dd = equity_curve[0], 0.0
        for e in equity_curve:
            peak = max(peak, e)
            if peak > 0:
                dd = max(dd, (peak - e) / peak)
        return dd

    def should_halt(self, equity_curve: list[float]) -> bool:
        return self.current_drawdown(equity_curve) >= self.max_drawdown
