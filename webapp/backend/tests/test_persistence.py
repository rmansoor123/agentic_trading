import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from service import BadRequest                             # noqa: E402
from test_live_indexes import MOVE, setup                  # noqa: E402,F401


def test_drivers_count_days_returns_and_points(setup, monkeypatch):      # noqa: F811
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "open")
    d = s.drivers(period="1M", now=now)
    days = s.dates()[-21:]
    assert (d["start"], d["end"], d["days"]) == (days[0], last, 21) and d["live"]["fund"] == pytest.approx(0.001)
    st = s._table("stocks"); st = st[st["date"].isin(days)]
    for r in d["rows"]:
        x = st[st["ticker"] == r["ticker"]]["ret"]
        assert (r["up"], r["down"], r["days"]) == ((x > 0).sum(), (x < 0).sum(), 21) and r["ret"] == pytest.approx((1 + x).prod() - 1) and r["today"] == pytest.approx(MOVE[r["ticker"]])
    assert [r["points"] for r in d["rows"]] == sorted((r["points"] for r in d["rows"]), reverse=True)
    w = s.window("1M")
    assert d["ret"] == pytest.approx(w["spy_ret"]) and d["residual"] == pytest.approx(w["residual"])      # agrees with the first tab


def test_drivers_take_two_dates_and_work_without_live_prices(setup):      # noqa: F811
    s, fake, now, last = setup
    fake.error = ValueError("x")
    days = s.dates()
    d = s.drivers(start=days[-9], end=days[-3], now=now)
    assert (d["period"], d["start"], d["end"], d["days"]) == (None, days[-9], days[-3], 7) and not d["live"]["on"] and all(r["today"] is None for r in d["rows"])
    for bad in ({"period": "9Y"}, {"start": "1999-01-01", "end": "1999-01-02"}):
        with pytest.raises(BadRequest):
            s.drivers(**bad)
