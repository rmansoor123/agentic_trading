import statistics


def returns_from_equity(equity: list[float]) -> list[float]:
    return [equity[i] / equity[i - 1] - 1.0 for i in range(1, len(equity))
            if equity[i - 1] != 0]


def cagr(equity: list[float], periods_per_year: int = 252) -> float:
    if len(equity) < 2 or equity[0] <= 0:
        return 0.0
    n = len(equity) - 1
    return (equity[-1] / equity[0]) ** (periods_per_year / n) - 1.0


def sharpe(returns: list[float], rf: float = 0.0, periods_per_year: int = 252) -> float:
    if len(returns) < 2:
        return 0.0
    rf_d = rf / periods_per_year
    excess = [r - rf_d for r in returns]
    sd = statistics.pstdev(excess)
    if sd == 0:
        return 0.0
    return (statistics.mean(excess) / sd) * (periods_per_year ** 0.5)


def sortino(returns: list[float], rf: float = 0.0, periods_per_year: int = 252) -> float:
    if not returns:
        return 0.0
    rf_d = rf / periods_per_year
    excess = [r - rf_d for r in returns]
    downside = [min(0.0, e) for e in excess]
    dd = (sum(d * d for d in downside) / len(downside)) ** 0.5
    if dd == 0:
        return 0.0
    return (statistics.mean(excess) / dd) * (periods_per_year ** 0.5)


def max_drawdown(equity: list[float]) -> float:
    if not equity:
        return 0.0
    peak, mdd = equity[0], 0.0
    for e in equity:
        peak = max(peak, e)
        if peak > 0:
            mdd = max(mdd, (peak - e) / peak)
    return mdd


def exposure(equity: list[float], invested: list[float]) -> float:
    vals = [inv / eq for inv, eq in zip(invested, equity) if eq > 0]
    return sum(vals) / len(vals) if vals else 0.0


def turnover(total_notional: float, mean_equity: float) -> float:
    return total_notional / mean_equity if mean_equity > 0 else 0.0
