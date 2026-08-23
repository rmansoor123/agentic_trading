import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient    # noqa: E402
from demo_data import generate_demo_store    # noqa: E402
from app import create_app                    # noqa: E402


def test_indicators_endpoints(tmp_path):
    generate_demo_store(str(tmp_path), seed=7)
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/indicators/catalog").status_code == 200
    r = c.get("/api/indicators/AAPL")
    assert r.status_code == 200 and "tally" in r.json()
    s = c.get("/api/indicators/screen", params={"flags": "ma_cross:bullish"})
    assert s.status_code == 200 and isinstance(s.json(), list)


def test_screen_autobuilds_table(tmp_path):
    # screen works even before any explicit precompute (route builds on demand)
    generate_demo_store(str(tmp_path), seed=2)
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/indicators/screen").status_code == 200


def test_unknown_ticker_is_422(tmp_path):
    generate_demo_store(str(tmp_path), seed=1)
    c = TestClient(create_app(str(tmp_path)))
    assert c.get("/api/indicators/NOPE").status_code == 422
