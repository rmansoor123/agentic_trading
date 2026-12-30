import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from market_service import blocks, steady                  # noqa: E402
from service import BadRequest                             # noqa: E402
from test_live_indexes import MOVE, setup                  # noqa: E402,F401


def test_steady_needs_most_days_not_one_big_day():
    p = pd.DataFrame({"UP": 0.001, "DOWN": -0.001, "ONE": [0.1] + [-0.001] * 19, "TINY": 0.000001, "NEW": [np.nan] * 10 + [0.001] * 10})
    d, bar = steady(p, pd.Series(0.0, index=p.index), 20)
    assert d["side"].to_dict() == {"UP": 1, "DOWN": -1, "ONE": 0, "TINY": 0, "NEW": 0}
    assert d.loc["ONE", ["hits", "bars"]].tolist() == [1, 20] and d.at["UP", "points"] == pytest.approx(0.02) and len(bar) == 20


def test_long_periods_count_weeks_back_from_the_last_day_and_compound():
    assert [blocks(n) for n in (1, 63, 126, 252, 504)] == [1, 1, 5, 5, 21]
    p = pd.DataFrame({"A": np.full(126, 0.001)})
    d, bar = steady(p, pd.Series(0.01, index=p.index), 126)
    assert len(bar) == 26 and d.at["A", "points"] == pytest.approx(sum(0.001 * 1.01 ** k for k in range(126)))
    assert bar["A"].iloc[0] == pytest.approx(0.001) and bar["A"].iloc[-1] == pytest.approx(sum(0.001 * 1.01 ** k for k in range(121, 126)))


def test_the_view_answers_for_one_period_and_adds_todays_move(setup, monkeypatch):      # noqa: F811
    s, fake, now, last = setup
    monkeypatch.setattr("market_service.phase", lambda n: "open")
    monkeypatch.setattr("market_service.STEADY", 0.0)
    d = s.keeps(period="5D", now=now)
    assert d["as_of"] == last and d["days"] == 5 and d["unit"] == "day" and d["live"]["fund"] == pytest.approx(0.001)
    rows = d["stocks"]["up"] + d["stocks"]["down"]
    assert rows and all(r["today"] == pytest.approx(MOVE[r["key"]]) and len(r["strip"]) == 5 and "5D" not in r["also"] for r in rows)
    st = s._table("stocks"); five = st[st["date"].isin(s.dates()[-5:])]
    ret = np.expm1(np.log1p(five[five["ticker"] == rows[0]["key"]]["ret"]).sum())
    assert rows[0]["ret"] == pytest.approx(ret)
    s.quotes._at, s.quotes._names, fake.error = 0.0, frozenset(), ValueError("x")
    d = s.keeps(period="5D", now=now)
    assert not d["live"]["on"] and all(r["today"] is None for r in d["stocks"]["up"] + d["stocks"]["down"])
    with pytest.raises(BadRequest):
        s.keeps(period="9Y")
