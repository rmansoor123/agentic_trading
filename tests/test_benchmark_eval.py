import pandas as pd
from barstore.eval import benchmark


def test_buy_and_hold_return():
    series = pd.DataFrame({"date": ["2020-01-02", "2020-01-03"], "close": [100.0, 110.0]})
    assert abs(benchmark.buy_and_hold_return(series) - 0.1) < 1e-9


def test_verdict_beats_requires_cagr_and_sharpe():
    assert benchmark.verdict(0.20, 1.5, 0.10, 1.0) == "BEATS BENCHMARK"


def test_verdict_does_not_beat_when_sharpe_lower():
    v = benchmark.verdict(0.20, 0.8, 0.10, 1.0)
    assert "DOES NOT BEAT BENCHMARK" in v


def test_verdict_does_not_beat_when_cagr_lower():
    v = benchmark.verdict(0.05, 2.0, 0.10, 1.0)
    assert "DOES NOT BEAT BENCHMARK" in v
