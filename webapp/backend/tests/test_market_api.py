import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient    # noqa: E402
from demo_data import generate_demo_store    # noqa: E402
from app import create_app                    # noqa: E402
from market_service import MarketService      # noqa: E402


def test_market_endpoints(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    MarketService(str(tmp_path)).precompute()
    c = TestClient(create_app(str(tmp_path)))
    day = c.get("/api/market/day")
    assert day.status_code == 200 and day.json()["date"]
    assert c.get("/api/market/day", params={"date": day.json()["date"]}).status_code == 200
    assert c.get("/api/market/trend", params={"months": 3}).status_code == 200
    r = c.get("/api/market/etfs", params={"period": "5D"})      # the demo store has no ETF prices
    assert r.status_code == 422 and r.json()["detail"] == "no ETF returns stored yet"


def test_market_bad_input_is_422(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    MarketService(str(tmp_path)).precompute()
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/market/day", params={"date": "1990-01-01"}).status_code == 422
    assert c.get("/api/market/trend", params={"months": 99}).status_code == 422


def test_market_before_precompute_is_422(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/market/day").status_code == 422
