import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from demo_data import generate_demo_store          # noqa: E402
from indicators_service import IndicatorsService    # noqa: E402
from service import BadRequest                       # noqa: E402


def test_analyze_and_screen(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = IndicatorsService(str(tmp_path))
    rep = svc.analyze("AAPL")
    assert "tally" in rep and any(i["name"] == "rsi" for i in rep["indicators"])
    assert rep["ticker"] == "AAPL" and rep["as_of"]
    n = svc.precompute()
    assert n > 0
    res = svc.screen({"ma_cross": "bullish"})
    assert isinstance(res, list)
    for r in res:
        assert set(r["tally"]) == {"bullish", "bearish", "neutral"}


def test_screen_min_bullish_and_pairs(tmp_path):
    generate_demo_store(str(tmp_path), seed=3)
    svc = IndicatorsService(str(tmp_path))
    svc.precompute()
    # a very high min_bullish should shrink the set relative to none
    loose = svc.screen({})
    strict = svc.screen({}, min_bullish=99)
    assert len(strict) <= len(loose)
    assert strict == []


def test_analyze_unknown_ticker_raises(tmp_path):
    generate_demo_store(str(tmp_path), seed=1)
    svc = IndicatorsService(str(tmp_path))
    with pytest.raises(BadRequest):
        svc.analyze("NOPE")


def test_catalog_lists_indicators(tmp_path):
    generate_demo_store(str(tmp_path), seed=1)
    svc = IndicatorsService(str(tmp_path))
    cat = svc.catalog()
    names = {c["name"] for c in cat}
    assert {"rsi", "pe", "ma_cross", "analyst"} <= names
    assert all("category" in c and "description" in c for c in cat)
