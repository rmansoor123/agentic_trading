def stop_level(entry: float, pct: float, direction: str = "BUY") -> float:
    """Per-trade stop price. Long: entry·(1−pct). Short: entry·(1+pct)."""
    if direction == "SELL":
        return entry * (1 + pct)
    return entry * (1 - pct)
