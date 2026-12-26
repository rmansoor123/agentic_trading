import json

import numpy as np
import pandas as pd
import pytest
from barstore.macro import correlation as X


def _data(n=1300, seed=3):
    rng = np.random.default_rng(seed)
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2020-01-01", periods=n)]
    m = pd.DataFrame(rng.normal(0, 0.01, (n, 3)), index=days, columns=list(X.INDEXES))
    twin, alone = 2 * m["SPY"], pd.Series(rng.normal(0, 0.01, n), index=days)
    broke = m["SPY"].where(np.arange(n) < n - 63, alone)
    r = pd.DataFrame({"Twin": twin, "Alone": alone, "Broke": broke})
    lv = 100 * (1 + r).cumprod()
    ind = pd.concat([lv.stack().rename("index_ew").rename_axis(["date", "group"]).reset_index().assign(level=k, n=10) for k in ("industry", "sector")])
    return ind, 100 * (1 + m).cumprod(), r, m


def test_matches_a_plain_calculation():
    _, _, r, m = _data(200)
    c, b = X.against(r, m["SPY"], 63)
    for g in r:
        a, s = r[g].tail(63), m["SPY"].tail(63)
        assert c[g].iloc[-1] == pytest.approx(np.corrcoef(a, s)[0, 1]) and b[g].iloc[-1] == pytest.approx(np.cov(a, s)[0, 1] / s.var())
    r.iloc[-10, 0] = np.nan
    assert np.isnan(X.against(r, m["SPY"], 63)[0]["Twin"].iloc[-1])


def test_the_page_sees_who_follows_and_who_broke_away():
    ind, px, *_ = _data()
    out = X.snapshot(ind, px, {"Twin": "Technology"})
    json.dumps(out, allow_nan=False)
    twin = out["industries"][0]
    assert twin["name"] == "Twin" and twin["sector"] == "Technology" and twin["corr"]["SPY"] == pytest.approx(1) and twin["beta"]["SPY"] == pytest.approx(2)
    assert abs(twin["own"]) < 0.05 and "Broke" in out["broke_away"] and "Twin" not in out["broke_away"]
    assert out["together"]["history"][-1]["date"] == out["date"] == px.index[-1]


def test_index_prices_must_reach_the_same_day():
    ind, px, *_ = _data(400)
    with pytest.raises(RuntimeError):
        X.snapshot(ind, px.iloc[:-1], {})
