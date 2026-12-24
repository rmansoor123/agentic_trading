import numpy as np
import pandas as pd
import pytest

from barstore.lab import hold_signals as HS

SESSIONS = pd.bdate_range("2018-01-01", periods=1500).strftime("%Y-%m-%d").to_numpy()


def _earn(actuals, start="2018-02-05", freq="91D"):
    d = pd.date_range(start, periods=len(actuals), freq=freq).strftime("%Y-%m-%d")
    return pd.DataFrame({"ticker": "AAA", "report_date": d, "period_end": d, "timing": "after",
                         "actual": np.array(actuals, dtype=float), "estimate": 0.0})


def test_ttm_eps_sums_four_reports_and_needs_them_within_400_days():
    m = HS.earnings_metrics(_earn([1, 2, 3, 4, 5]), SESSIONS)
    assert m["ttm_eps"].isna().tolist() == [True] * 3 + [False] * 2
    assert m["ttm_eps"].tolist()[3:] == [10, 14]
    assert HS.earnings_metrics(_earn([1, 2, 3, 4], freq="150D"), SESSIONS)["ttm_eps"].isna().all()


def test_trend_and_acceleration_come_from_the_surprise_history():
    e = _earn([1, 1, 1, 1, 1.1, 1.2, 1.1, 1.3, 1.2, 1.4, 1.2, 1.5, 2.5])
    m = HS.earnings_metrics(e, SESSIONS)
    sue = HS.earnings_history(e, SESSIONS)["sue_yoy"]
    assert m["sue_accel"].iloc[-1] == pytest.approx(sue.iloc[-1] - sue.iloc[-2])
    assert m["sue_trend"].iloc[-1] == pytest.approx(sue.tail(4).mean())


def _ins(rows):
    return pd.DataFrame([{"ticker": "AAA", "txn_date": t, "filing_date": f, "owner_cik": o, "owner_name": o,
                          "relationship": r, "code": c, "shares": 1.0, "price": 1.0} for t, f, o, r, c in rows])


def test_routine_means_same_owner_same_month_a_year_earlier():
    b = HS.insider_buys(_ins([("2019-03-05", "2019-03-07", "1", "Director", "P"),
                              ("2020-03-20", "2020-03-23", "1", "Director", "P"),
                              ("2020-04-20", "2020-04-22", "1", "Director", "P"),
                              ("2020-03-20", "2020-03-23", "2", "Officer", "P"),
                              ("2020-03-20", "2020-03-23", "3", "Officer", "S")]), SESSIONS)
    assert b.sort_values(["owner", "date"])["routine"].tolist() == [False, True, False, False]


def test_signals_use_nothing_before_it_is_public():
    earn = _earn([1, 1, 1, 1])                               # 4th report after the close
    last = earn["report_date"].iloc[-1]
    nxt = SESSIONS[np.searchsorted(SESSIONS, last, side="right")]
    ins = _ins([(last, nxt, "2", "Officer", "P")])
    p = pd.DataFrame({"ticker": ["AAA", "AAA", "BBB"], "date": [last, nxt, nxt], "split_close": 40.0,
                      "mom_12_1": 0.1, "earnings_reaction": 0.0, "squeeze_percentile": 0.2,
                      "beat_streak": 1.0, "sue_yoy": 1.0})
    out = HS.add_hold_signals(p, earn, ins, {"AAA"}, SESSIONS)
    assert np.isnan(out["earnings_yield"].iloc[0]) and out["earnings_yield"].iloc[1] == pytest.approx(0.1)
    assert out["officer_buyers_90"].tolist()[:2] == [0, 1] and np.isnan(out["officer_buyers_90"].iloc[2])
    assert out["opp_insiders_90"].tolist()[:2] == [0, 1]
    assert set(HS.HOLD_COLUMNS) <= set(out.columns)
