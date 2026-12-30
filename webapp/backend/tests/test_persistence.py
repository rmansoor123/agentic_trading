import datetime as dt
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from market_service import lasting                         # noqa: E402
from service import BadRequest                             # noqa: E402
from test_live_indexes import MOVE, setup                  # noqa: E402,F401

SPANS = {"1D": 1, "3D": 3, "5D": 5, "10D": 10, "1M": 21, "2M": 42, "3M": 63}


def tables():
    days = [d.date().isoformat() for d in pd.bdate_range("2026-01-01", periods=63)]
    r = pd.DataFrame(0.0, index=days, columns=["UP", "DOWN", "TURN", "LATE", "FLAT", "FLAT2"])
    r["UP"], r["DOWN"] = 0.01, -0.01
    r["TURN"] = np.where(np.arange(63) < 53, 0.01, -0.005)
    r["LATE"] = np.where(np.arange(63) < 53, -0.0001, 0.002)
    return r / 6, r, pd.Series(0.0, index=days)


@pytest.mark.parametrize("by", ["impact", "return"])
def test_kinds_follow_the_long_and_the_short_windows(by):
    part, rets, index = tables()
    out = lasting(part, rets, index, SPANS, by, top=1 if by == "x" else 2)
    kind = {side: {r["ticker"]: r["kind"] for r in rows} for side, rows in out.items()}
    assert kind["up"] == {"UP": "steady", "TURN": "turned", "LATE": "new"}
    assert kind["down"]["DOWN"] == "steady" and kind["down"]["TURN"] == "new"
    top = out["up"][0]
    assert top["ticker"] == "UP" and top["count"] == 7 and all(c["days"] == 1 for c in top["cells"])


def test_points_compound_and_a_part_period_return_is_left_out():
    part, rets, index = tables()
    index[:] = 0.01
    rets.iloc[0, 0] = np.nan
    v = lasting(part, rets, index, SPANS, "impact")["up"][0]["cells"][-1]["v"]
    assert v == pytest.approx(sum(0.01 / 6 * 1.01 ** k for k in range(63)))
    cells = next(r for r in lasting(part, rets, index, SPANS, "return")["up"] if r["ticker"] == "UP")["cells"]
    assert cells[-1]["v"] is None and cells[-2]["v"] == pytest.approx(1.01 ** 42 - 1)


def test_the_view_adds_todays_live_move_and_works_without_it(setup, monkeypatch):      # noqa: F811
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "open")
    d = s.persistence(now=now, by="return")
    assert d["as_of"] == last and d["live"]["on"] and d["live"]["fund"] == pytest.approx(0.001) and d["windows"][0]["key"] == "1D"
    for r in d["up"] + d["down"]:
        assert r["today"] == pytest.approx(MOVE[r["ticker"]]) and len(r["cells"]) == len(d["windows"])
    s.quotes._at, s.quotes._names, fake.error = 0.0, frozenset(), ValueError("x")
    d = s.persistence(now=now)
    assert not d["live"]["on"] and all(r["today"] is None for r in d["up"] + d["down"])
    with pytest.raises(BadRequest):
        s.persistence(by="size")
