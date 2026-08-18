"""Task 8: technicals + precompute enrichment."""
import pandas as pd
import pytest

from enrich import technicals
from demo_data import generate_demo_store
from service import EngineService


def test_technicals_rising_series():
    dates = pd.bdate_range("2023-01-01", periods=300).strftime("%Y-%m-%d")
    closes = [100 + i * 0.1 for i in range(300)]
    t = technicals(pd.DataFrame({"date": dates, "close": closes}))
    assert t["week52_high"] == pytest.approx(closes[-1], rel=1e-6)   # rising -> last is high
    assert t["week52_pos"] == pytest.approx(1.0)
    assert t["volatility_20d"] >= 0


def test_technicals_empty():
    t = technicals(pd.DataFrame(columns=["date", "close"]))
    assert t["week52_pos"] is None and t["volatility_20d"] == 0.0


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    return EngineService(str(tmp_path))


def test_today_recs_are_enriched(svc):
    end = svc.meta()["universe_asof"]
    rep = svc.today(as_of=end, use_cache=False)
    r0 = rep["recommendations"][0]
    assert r0["market_cap"] > 0                       # from fundamentals (demo fabricates)
    assert 0 <= r0["week52_pos"] <= 1
    assert "volatility_20d" in r0 and "industry" in r0 and "dollar_volume" in r0
    assert "lines" in r0["rationale"] and "synthesis" in r0["rationale"]
