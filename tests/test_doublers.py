import numpy as np
import pandas as pd
import pytest

from barstore import doublers as D

DAYS = [str(d.date()) for d in pd.bdate_range("2015-01-01", "2018-12-31")]


def _quarters(t, sales, lag=40):
    ends = pd.date_range("2015-03-31", periods=len(sales), freq="QE")
    return pd.DataFrame({"ticker": t, "quarter": ends.strftime("%Y-%m-%d"), "filed": (ends + pd.Timedelta(days=lag)).strftime("%Y-%m-%d"), "revenue": sales, "gross_profit": [0.5 * s for s in sales], "net_income": [-1.0] * 7 + [9.0] * (len(sales) - 7), "shares": 1e8})


def test_growth_speed_and_the_turn_to_profit():
    g = D.growth(_quarters("A", [100, 100, 100, 100, 110, 130, 160, 200])).set_index("quarter")
    assert g["sales"].iloc[4:].tolist() == pytest.approx([0.1, 0.3, 0.6, 1.0]) and g["sales_last"].iloc[7] == pytest.approx(0.6)
    assert g["profit"].iloc[7] == 6 and g["profit_last"].iloc[7] == -4 and g["sales"].iloc[:4].isna().all()
    gap = _quarters("A", [100] * 8).drop(index=5)
    assert D.growth(gap)["sales_last"].iloc[5] != D.growth(gap)["sales_last"].iloc[5]           # the quarter before is missing


def _world():
    rng = np.random.default_rng(0)
    c = pd.DataFrame(20 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, (len(DAYS), 12)), axis=0)), index=DAYS, columns=[f"S{i}" for i in range(12)])
    return {"close": c, "raw_close": c, "volume": c * 0 + 1e6}, c, D.growth(pd.concat([_quarters(t, [100, 100, 100, 100, 110, 130, 160, 200, 220, 280]) for t in c])), pd.Series("X", index=c.columns)


def test_signs_know_nothing_of_the_future():
    w, c, known, ind = _world()
    day = DAYS[600]
    a = D.signs(day, w, c, known, ind)
    cut = {k: v.loc[:day] for k, v in w.items()}
    b = D.signs(day, cut, c.loc[:day], known[known["known"] <= day], ind)
    pd.testing.assert_frame_equal(a, b)
    assert set(D.SIGNS) == set(a.columns) and (a["sales30"] == 1).all()
    before = D.signs("2016-08-05", w, c, known, ind)                                         # the 0.3 quarter ends June 30 and is filed Aug 9
    assert (before["sales30"] == 0).all()


def test_snapshots_have_a_year_ahead():
    d = D.snapshot_days(DAYS)
    assert d[0].startswith("2015-06") and d[-1].startswith("2017-12") and len(d) == 6


def test_a_sign_that_works_is_called_useful():
    rng = np.random.default_rng(2)
    rows = []
    for d in D.snapshot_days([str(x.date()) for x in pd.bdate_range("2010-01-01", "2024-12-31")]):
        s = rng.random(400) < 0.3
        rows.append(pd.DataFrame({"day": d, "ahead": np.where(rng.random(400) < np.where(s, 0.3, 0.05), 1.5, rng.normal(0, 0.1, 400)), **{k: (s if k == "strong" else rng.random(400) < 0.3).astype(float) for k in D.SIGNS}}))
    got = {r["sign"]: r for r in D.measure(pd.concat(rows, ignore_index=True))}
    assert got["strong"]["useful"] and not any(got[k]["useful"] for k in D.SIGNS if k != "strong")
