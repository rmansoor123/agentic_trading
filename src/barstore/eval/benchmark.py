def buy_and_hold_return(benchmark_series) -> float:
    closes = benchmark_series.sort_values("date")["close"].tolist()
    if len(closes) < 2 or closes[0] <= 0:
        return 0.0
    return closes[-1] / closes[0] - 1.0


def verdict(strat_cagr: float, strat_sharpe: float,
            bench_cagr: float, bench_sharpe: float) -> str:
    if strat_cagr > bench_cagr and strat_sharpe >= bench_sharpe:
        return "BEATS BENCHMARK"
    return "DOES NOT BEAT BENCHMARK after costs and risk — not an edge."
