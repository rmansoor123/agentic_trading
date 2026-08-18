"""Precompute + cache: today() must serve the cached report and rescale dollars."""
import pytest

from demo_data import generate_demo_store
from service import EngineService


@pytest.fixture
def svc(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    return EngineService(str(tmp_path))


def test_precompute_writes_cache_and_today_serves_it(svc):
    end = svc.meta()["universe_asof"]
    res = svc.precompute(as_of=end)
    assert res["as_of"] == end and res["recommendations"] > 0

    # served from cache (has the computed_at stamp the live path never sets)
    cached = svc.today(as_of=end)
    assert "computed_at" in cached
    assert len(cached["recommendations"]) == res["recommendations"]


def test_cached_dollars_rescale_to_account_value(svc):
    end = svc.meta()["universe_asof"]
    svc.precompute(as_of=end, account_value=100000.0)
    small = svc.today(as_of=end, account_value=100000.0)
    big = svc.today(as_of=end, account_value=1_000_000.0)
    for r_small, r_big in zip(small["recommendations"], big["recommendations"]):
        assert r_small["ticker"] == r_big["ticker"]
        # dollars scale 10x with account size; weights unchanged
        assert r_big["suggested_dollars"] == pytest.approx(r_small["suggested_dollars"] * 10, rel=1e-9)
        assert r_big["suggested_weight"] == pytest.approx(r_small["suggested_weight"])


def test_today_falls_back_to_live_without_cache(svc):
    end = svc.meta()["universe_asof"]
    # no precompute done -> no cache -> live compute still works
    live = svc.today(as_of=end)
    assert len(live["recommendations"]) > 0
    assert "computed_at" not in live   # live path doesn't stamp
