import pandas as pd
import pytest

from barstore.config import load_config
from barstore.indicators.flags import analyze, IndicatorContext


@pytest.fixture
def THRESH():
    return load_config("config.yaml").indicators


def _rising(n=260):
    return pd.DataFrame({"open": range(1, n), "high": range(2, n + 1),
                         "low": range(0, n - 1), "close": range(1, n),
                         "volume": [1000] * (n - 1)})


_FUND = {"pe": 10.0, "roe": 0.25, "dividend_yield": 0.04, "analyst_target": 300.0,
         "peg": 0.5, "pb": 0.8, "ps": 1.0, "ev_ebitda": 8.0, "profit_margin": 0.2,
         "eps": 5, "eps_est_next_year": 6}


def test_analyze_has_all_categories_and_tally(THRESH):
    ctx = IndicatorContext(_rising(), _FUND, bench_return=0.0, sector_return=0.0)
    out = analyze(ctx, THRESH)
    cats = {i["category"] for i in out["indicators"]}
    assert {"trend", "volatility", "fundamental", "relative"} <= cats
    total = out["tally"]["bullish"] + out["tally"]["bearish"] + out["tally"]["neutral"]
    assert total == len(out["indicators"])
    pe = next(i for i in out["indicators"] if i["name"] == "pe")
    assert pe["flag"] == "bullish"


def test_atr_is_neutral(THRESH):
    ctx = IndicatorContext(_rising(), _FUND, bench_return=0.0, sector_return=0.0)
    out = analyze(ctx, THRESH)
    atr = next(i for i in out["indicators"] if i["name"] == "atr_pct")
    assert atr["flag"] == "neutral"


def test_missing_fundamentals_are_neutral(THRESH):
    ctx = IndicatorContext(_rising(), {}, bench_return=0.0, sector_return=0.0)
    out = analyze(ctx, THRESH)
    pe = next(i for i in out["indicators"] if i["name"] == "pe")
    assert pe["flag"] == "neutral" and pe["value"] is None


def test_rich_pe_is_bearish(THRESH):
    ctx = IndicatorContext(_rising(), {**_FUND, "pe": 45.0}, bench_return=0.0,
                           sector_return=0.0)
    out = analyze(ctx, THRESH)
    pe = next(i for i in out["indicators"] if i["name"] == "pe")
    assert pe["flag"] == "bearish"
