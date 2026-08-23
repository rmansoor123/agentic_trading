import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from demo_data import generate_demo_store
from scoring_service import ScoringService
from service import BadRequest

def test_score_and_screen(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = ScoringService(str(tmp_path))
    n = svc.precompute()
    assert n > 0
    res = svc.screen({"top_n": 2})
    leads = res["leads"]
    assert len(leads) <= 4                      # <=2 buys + <=2 sells
    for L in leads:
        assert "composite_score" in L and 0.0 <= L["confidence"] <= 100.0
        assert L["direction"] in ("BUY", "SELL")
        assert "top_contributors" in L and "category_scores" in L
    buys = [L for L in leads if L["direction"] == "BUY"]
    if len(buys) >= 2:
        assert buys[0]["composite_score"] >= buys[1]["composite_score"]

def test_screen_before_precompute_raises(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = ScoringService(str(tmp_path))
    with pytest.raises(BadRequest):
        svc.screen({})

def test_screen_min_confidence_filters(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    svc = ScoringService(str(tmp_path))
    svc.precompute()
    loose = svc.screen({"top_n": 100})
    strict = svc.screen({"top_n": 100, "min_confidence": 101})   # impossible threshold
    assert len(strict["leads"]) == 0 and len(loose["leads"]) >= len(strict["leads"])
