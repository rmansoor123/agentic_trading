from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from barstore.system import detectors as X, measure as Y


def ruler(prices: dict, n=None, mend=()):
    c = pd.DataFrame(prices, dtype=float); days = pd.bdate_range("2015-01-01", periods=len(c)).strftime("%Y-%m-%d"); c.index = days
    m = np.zeros(len(c), bool); m[list(mend)] = True
    return Y.Ruler(c, pd.DataFrame(True, c.index, c.columns), pd.Series(100.0, c.index), m)


def rule(ru, at, side=1, hold=3, stop=None, target=None, goal=None):
    sig = np.zeros(ru.P.shape, bool)
    for t, j in at:
        sig[t, j] = True
    full = lambda v: None if v is None else np.full(ru.P.shape, float(v))
    return SimpleNamespace(n=1, name="x", side=side, sig=sig, hold=hold, stop=full(stop), target=target, goal=full(goal))


def test_enters_at_the_next_close_and_compares_with_the_average_stock_held_as_long():
    ru = ruler({"A": [100, 100, 110, 121, 121, 121, 121, 121], "B": [100] * 8})
    z = Y.trades(ru, rule(ru, [(0, 0)], hold=2)).iloc[0]
    assert z.entry == ru.I[1] and z.exit == ru.I[3] and z.r == pytest.approx(.21) and z.ex == pytest.approx(.21 - .105) and z.state == "closed" and z.counted
    s = Y.trades(ru, rule(ru, [(0, 0)], side=-1, hold=2)).iloc[0]
    assert s.r == pytest.approx(-.21) and s.ex == pytest.approx(-.105)


def test_stop_target_and_goal_end_a_trade_on_the_close_that_passes_them():
    ru = ruler({"A": [100, 100, 95, 89, 120, 120, 120, 120], "B": [50] * 8})
    assert Y.trades(ru, rule(ru, [(0, 0)], stop=90)).iloc[0][["days", "r"]].tolist() == [2, pytest.approx(-.11)]
    assert Y.trades(ru, rule(ru, [(2, 0)], stop=80, target=2)).iloc[0].days == 1               # risk 9, so the target is 107
    assert Y.trades(ru, rule(ru, [(2, 0)], goal=110)).iloc[0].days == 1
    assert Y.trades(ru, rule(ru, [(2, 0)], goal=80)).empty                                    # the goal is already behind the price


def test_a_month_end_rule_renews_and_any_other_rule_waits():
    p = {"A": np.linspace(100, 160, 60), "B": [50.0] * 60}
    for mend, n in (((5, 25), 2), ((), 1)):
        ru = ruler(p, mend=mend); assert len(Y.trades(ru, rule(ru, [(5, 0), (25, 0)], hold=21))) == n


def test_open_and_new_trades_never_enter_the_record_and_a_dead_stock_ends_at_its_last_price():
    ru = ruler({"A": [100.0] * 8, "B": [100, 100, 80, None, None, None, None, None]})
    z = Y.trades(ru, rule(ru, [(5, 0), (0, 1)])).set_index("ticker")
    assert z.loc["A", "state"] == "open" and not z.loc["A", "counted"] and z.loc["B", "r"] == pytest.approx(-.2)
    z = Y.trades(ru, rule(ru, [(7, 0)])).iloc[0]
    assert z.state == "new" and z.days == 0 and pd.isna(z.entry)


def test_verdict_separates_ruled_out_from_not_known():
    assert Y.verdict(.012, .003, .01, .01) == "promising" and Y.verdict(.012, .003, -.01, .03) == "inconclusive"
    assert Y.verdict(.001, .001, .01, .01) == "rejected" and Y.verdict(.001, .01, .01, .01) == "inconclusive" and Y.verdict(np.nan, np.nan, 0, 0) == "inconclusive"
    assert Y.verdict(-.05, .03, -.01, -.01) == "inconclusive"                                 # behind, yet 1 point ahead is still possible


def test_volume_profile_and_average_price_paid():
    c = np.r_[np.linspace(90, 110, 60), np.full(60, 100.0), 100, 125][:, None]; v = np.r_[np.ones(60), np.full(60, 50.0), 1, 1][:, None]
    p = X.profile(c, v)
    assert np.isnan(p.low[119, 0]) and p.low[120, 0] == p.high[120, 0] == 100 and abs(p.poc[120, 0] - 100) < 1 and not p.thin[121, 0]
    assert X.paid(np.array([[10.0], [20], [np.nan], [20]]), np.array([[.1], [.5], [.5], [.5]]))[:, 0].tolist() == [10, 15, 15, 17.5]


def test_every_rule_is_written_for_at_least_one_side():
    assert all(len(x) == 2 and any(x) for x in X.HOW.values()) and set(X.NEW) <= set(X.HOW)
