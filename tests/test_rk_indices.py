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


# ---- round two -------------------------------------------------------------------------------
def _known(rows, days, today):
    from barstore.rk.pool import shares_known
    return shares_known(pd.DataFrame(rows, columns=["ticker", "quarter_end", "shares"]), days, pd.Series(today))


def test_share_counts_count_only_once_filed_and_ignore_one_bad_quarter():
    rows = [("A", "2020-03-31", 100.0), ("A", "2020-06-30", 100.0), ("A", "2020-09-30", 100000.0),
            ("A", "2020-12-31", 90.0), ("A", "2021-03-31", 90.0)]
    w = _known(rows, ["2020-01-02", "2020-12-15", "2021-05-03", "2021-07-01"], {"A": 5.0, "B": 7.0})
    assert w["A"].tolist() == [100.0, 100.0, 100.0, 90.0]      # May 2021: Q1 2021 not filed yet
    assert w["B"].tolist() == [7.0] * 4                         # no history: today's count


def test_round_two_weights():
    from barstore.rk import tilt as T
    t = [f"T{i:02d}" for i in range(60)]
    cap = pd.Series([1000.0 - 10 * i for i in range(60)], index=t)
    leader = pd.Series(range(60), index=t, dtype=float)         # the smallest lead
    loser = pd.Series(range(60, 0, -1), index=t, dtype=float)   # the largest look worst
    sector = pd.Series(["a", "b"] * 30, index=t)
    control = T.choose(T.Recipe("none", False, False), leader, loser, cap, sector, 27, set())
    assert sorted(control.index) == t[:27] and control.is_monotonic_decreasing
    dropped = T.choose(T.Recipe("none", True, False), leader, loser, cap, sector, 27, set())
    assert not set(dropped.index) & set(t[:12]) and len(dropped) == 27
    lean = T.choose(T.Recipe("graded", False, True), leader, loser, cap, sector, 27, set())
    assert len(lean) == 27 and lean.sum() == pytest.approx(1) and lean.max() <= 0.10 + 1e-9
    assert abs(lean[sector[lean.index] == "a"].sum() - cap[sector == "a"].sum() / cap.sum()) < 0.02
    assert len([r for r in T.RECIPES if not r.is_control]) == 14


def test_loser_score_flags_weak_and_spiking_stocks():
    from barstore.rk import tilt as T
    days = 260
    r = pd.DataFrame({"UP": [0.002, 0.0] * 130, "DOWN": [-0.004, 0.002] * 130, "MID": [0.001, 0.0] * 130})
    r.iloc[-5, 1] = 0.30
    s = T.loser_score((1 + r).cumprod(), r, days - 1, pd.Index(r.columns), pd.Series({"UP": 0.9, "DOWN": 0.1}))
    assert s.idxmax() == "DOWN"
