import numpy as np
import pandas as pd
import pytest

from barstore.company_values import reprice

DAYS = ["2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"]
NONE = pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])


def facts(**kw):
    row = {"ticker": "A", "fetched": "2026-12-26", "shares": 10.0, "ev": 1100.0, "ev_ebitda": 11.0, "profit_margin": 0.1, "roe": 0.2, "eps": 5.0, "eps_next_year": 6.0,
           "target": 120.0, "v_cap": 1000.0, "v_pe": 20.0, "v_peg": 2.0, "v_pb": 4.0, "v_ps": 3.0, "v_yield": 0.02}
    return pd.DataFrame([row | kw])


def secs():
    return pd.DataFrame({"ticker": ["A", "B"], "market_cap": [500.0, 7.0], "shares_outstanding": [9.0, 1.0], "pe": [10.0, 3.0], "peg": 0.0, "pb": 0.0, "ps": 0.0, "ev_ebitda": 0.0,
                         "profit_margin": 0.0, "roe": 0.0, "dividend_yield": 0.0, "eps": 0.0, "eps_est_next_year": 0.0, "analyst_target": 0.0})


def closes(a):
    return pd.DataFrame({"A": a, "B": 1.0}, index=DAYS)


def test_value_and_ratios_follow_the_price():
    x = reprice(secs(), facts(), closes([90.0, 100.0, 120.0, 150.0]), NONE).set_index("ticker")
    a = x.loc["A"]
    assert (a["market_cap"], a["pe"], a["ps"], a["shares_outstanding"], a["analyst_target"]) == pytest.approx((1500.0, 30.0, 4.5, 10.0, 120.0))
    assert a["dividend_yield"] == pytest.approx(0.02 / 1.5)
    assert a["ev_ebitda"] == pytest.approx(11 * 1600 / 1100)
    assert x.loc["B", "market_cap"] == 7.0                        # no download for it: unchanged


def test_running_twice_changes_nothing_more():
    c = closes([90.0, 100.0, 120.0, 150.0])
    once = reprice(secs(), facts(), c, NONE)
    pd.testing.assert_frame_equal(once, reprice(once, facts(), c, NONE))


def test_the_vendor_figure_may_be_a_session_old():
    x = reprice(secs(), facts(v_cap=900.0), closes([90.0, 100.0, 120.0, 150.0]), NONE)
    assert x["market_cap"][0] == pytest.approx(1500.0)


def test_other_share_classes_stay_in_the_value():
    x = reprice(secs(), facts(shares=5.0), closes([90.0, 100.0, 120.0, 150.0]), NONE)
    assert x["market_cap"][0] == pytest.approx(1500.0)            # not 5 x 150


def test_a_split_after_the_download_does_not_change_the_value():
    split = pd.DataFrame([{"ticker": "A", "ex_date": "2026-12-28", "type": "split", "value": 2.0}])
    a = reprice(secs(), facts(), closes([90.0, 100.0, 50.0, 55.0]), split).iloc[0]
    assert (a["market_cap"], a["shares_outstanding"], a["analyst_target"], a["eps"]) == pytest.approx((1100.0, 20.0, 60.0, 2.5))


@pytest.mark.parametrize("f", [facts().drop(columns=["v_cap"]), facts(v_cap=np.nan), facts(fetched="2026-12-01")])
def test_without_a_figure_or_a_starting_price_the_row_is_kept(f):
    assert reprice(secs(), f, closes([90.0, 100.0, 120.0, 150.0]), NONE)["market_cap"][0] == 500.0
