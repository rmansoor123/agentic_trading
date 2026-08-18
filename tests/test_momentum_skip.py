"""Task 4: momentum uses the 12-1 convention (skips the most recent `skip` bars)."""
import pandas as pd
import pytest

from barstore.strategy.baselines.momentum import Momentum
from barstore.strategy.signal import Direction


def _hist(dates, closes):
    return pd.DataFrame({"date": dates, "close": closes})


def test_momentum_12_1_ignores_recent_crash():
    n = 300
    dates = pd.bdate_range("2019-01-01", periods=n).strftime("%Y-%m-%d").tolist()
    rising = [100.0 + i for i in range(n)]           # steadily rising
    crashed = rising[:]
    for j in range(n - 21, n):                       # sharp crash in the last 21 bars
        crashed[j] = rising[n - 22] * 0.4
    histories = {"AAA": _hist(dates, crashed), "BBB": _hist(dates, [100.0] * n)}

    sigs = {s.ticker: s for s in
            Momentum(lookback=252, skip=21, top_pct=0.5, bottom_pct=0.5).generate(histories, dates[-1])}

    # 12-1 measures to skip+1 bars ago -> ends BEFORE the crash -> return stays positive
    assert sigs["AAA"].rules["return"] > 0
    assert sigs["AAA"].direction == Direction.BUY


def test_momentum_skip_zero_uses_latest_bar():
    n = 300
    dates = pd.bdate_range("2019-01-01", periods=n).strftime("%Y-%m-%d").tolist()
    closes = [100.0 + i for i in range(n)]
    histories = {"AAA": _hist(dates, closes), "BBB": _hist(dates, [100.0] * n)}
    sigs = {s.ticker: s for s in
            Momentum(lookback=252, skip=0, top_pct=0.5, bottom_pct=0.5).generate(histories, dates[-1])}
    # skip=0 -> return uses the very last bar: (399/100 - 1)
    expected = closes[-1] / closes[-(252 + 1)] - 1.0
    assert sigs["AAA"].rules["return"] == pytest.approx(expected, rel=1e-3)  # rules rounded to 4dp
