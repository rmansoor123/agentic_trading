import numpy as np
import pandas as pd
import pytest

from barstore.rk import index as X
from barstore.rk import pool as P
from barstore.rk import scorecard as S

DAYS = pd.bdate_range("2020-01-01", periods=400).strftime("%Y-%m-%d")


def _prices(n=6, dv=1e8):
    c = pd.DataFrame(100.0, index=DAYS, columns=[f"T{i}" for i in range(n)])
    return P.Prices(c.copy(), c.copy(), pd.DataFrame(dv, index=DAYS, columns=c.columns))


def test_pool_needs_real_trading_not_just_a_big_share_count():
    p = _prices(3)
    p.dollar_volume["T1"] = 2e6                                    # a "giant" nobody trades
    shares = pd.Series({"T0": 1e8, "T1": 1e10, "T2": 1e7})         # T2 is only $1B
    ok = P.eligible(p, shares, pd.Series({t: t for t in shares.index}))
    assert ok.iloc[-1].to_dict() == {"T0": True, "T1": False, "T2": False}
    assert not ok.iloc[200].any()                                  # under a year of prices


def test_one_share_class_per_company_and_no_preferreds():
    s = pd.DataFrame({"ticker": ["GOOG", "GOOGL", "AGNCP", "V", "ASX"], "name": [
        "Alphabet Inc. - Class C Capital Stock", "Alphabet Inc. - Class A Common Stock",
        "AGNC - Depositary Shares Each Representing a 1/1,000th Interest in a Share of 6% Series F", "Visa Inc. Class A",
        "ASE American Depositary Shares"]})
    assert P.is_common(s["name"]).tolist() == [True, True, False, True, True]
    co = P.company_of(s)
    assert co["GOOG"] == co["GOOGL"] != co["V"]
    p = _prices(2)
    q = P.Prices(*[x.set_axis(["GOOG", "GOOGL"], axis=1) for x in (p.close, p.split_close, p.dollar_volume)])
    q.dollar_volume["GOOGL"] = 3e8
    ok = P.eligible(q, pd.Series({"GOOG": 1e8, "GOOGL": 1e8}), co)
    assert ok.iloc[-1].tolist() == [False, True]


def test_a_missed_split_is_blank_but_a_real_crash_counts():
    p = _prices(2)
    for f in (p.close, p.split_close):
        f.iloc[300:, 0] = 50.0
        f.iloc[300:, 1] = 50.0
    p.dollar_volume.iloc[300, 1] = 1e9
    r = P.clean_returns(p).iloc[300]
    assert np.isnan(r["T0"]) and r["T1"] == pytest.approx(-0.5)
    assert P.levels(p, P.clean_returns(p)).iloc[-1].tolist() == pytest.approx([1.0, 0.5])


def test_capped_weights_and_seats():
    w = P.capped(pd.Series([50.0, 30, 10, 5, 3, 1, 1, 1, 1, 1, 1, 1]), 0.10)
    assert w.sum() == pytest.approx(1) and w.max() <= 0.10 + 1e-9
    s = X.seats(pd.Series({"a": 70.0, "b": 20, "c": 10}), pd.Series({"a": 3, "b": 9, "c": 9}), 10)
    assert s.sum() == 10 and s["a"] == 3


def test_a_member_keeps_its_seat_inside_the_buffer():
    score = pd.Series(np.linspace(1, 0, 20), index=[f"S{i}" for i in range(20)])
    assert set(X.pick(score, 4, {"S5", "S6"})) == {"S5", "S0", "S1", "S2"}


def test_weights_act_one_close_later_and_scores_never_look_ahead():
    ret = pd.DataFrame(0.0, index=DAYS[:8], columns=["A", "B"])
    ret.iloc[3, 0], ret.iloc[4, 0], ret.iloc[5, 1] = 0.5, 0.1, 0.2
    r = X.index_returns(ret, {2: pd.Series({"A": 1.0}), 3: pd.Series({"B": 1.0})})
    assert r.index[0] == DAYS[4] and r.iloc[:2].tolist() == pytest.approx([0.1, 0.2])
    rng = np.random.default_rng(0)
    x = pd.DataFrame(rng.normal(0, 0.01, (400, 30)), index=DAYS)
    a = X.scores_at((1 + x).cumprod(), x, 300, x.columns)
    y = x.copy()
    y.iloc[301:] = 0.05
    pd.testing.assert_frame_equal(a, X.scores_at((1 + y).cumprod(), y, 300, y.columns))


def test_drifting_weights_match_buy_and_hold():
    rng = np.random.default_rng(1)
    ret = pd.DataFrame(rng.normal(0, 0.02, (30, 2)), index=DAYS[:30], columns=["A", "B"])
    r = X.index_returns(ret, {0: pd.Series({"A": 0.5, "B": 0.5})})
    assert (1 + r).prod() == pytest.approx((1 + ret.iloc[2:]).prod().mean())


def test_scorecard_counts_winning_periods():
    b = pd.Series(np.random.default_rng(2).normal(0, 0.01, 400), index=DAYS)
    c = S.scorecard(b + 0.001, b, b, b)
    assert c["spy"]["days_beat"] == c["spy"]["months_beat"] == c["spy"]["years_beat"] == 1.0
    assert c["passed"] and S.scorecard(b, b, b, b)["passed"] is False
