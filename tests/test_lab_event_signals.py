import numpy as np
import pandas as pd
import pytest

from barstore.lab.event_signals import (add_earnings_signals, earnings_events,
                                        first_session_after, first_session_on_or_after,
                                        window_sum)

SESS = pd.bdate_range("2024-01-01", "2024-12-31").strftime("%Y-%m-%d").to_numpy()
EARN_COLS = ["ticker", "report_date", "period_end", "timing", "actual", "estimate"]


def _bench(n=len(SESS)):
    return pd.DataFrame({"date": SESS[:n], "open": 100.0, "close": np.full(n, 100.0)})


def test_session_mapping():
    d = pd.Series(["2024-01-06", "2024-01-08", "2024-12-31", "2025-01-02",
                   "2023-12-29"])  # Sat, Mon, ..., pre-calendar
    assert first_session_on_or_after(d, SESS).tolist() == \
        ["2024-01-08", "2024-01-08", "2024-12-31", None, None]
    assert first_session_after(d, SESS).tolist() == \
        ["2024-01-08", "2024-01-09", None, None, None]


def test_window_sum_counts_events_in_the_trailing_calendar_window():
    keys = pd.DataFrame({"ticker": ["A", "A", "A", "B"],
                         "date": ["2024-01-10", "2024-01-16", "2024-01-20", "2024-01-10"]})
    ev = pd.DataFrame({"ticker": ["A", "A", "B"],
                       "date": ["2024-01-10", "2024-01-12", "2024-01-01"],
                       "value": [1.0, 2.0, 5.0]})
    # A@01-10: (01-03, 01-10] -> 1;  A@01-16: (01-09, 01-16] -> 3
    # A@01-20: (01-13, 01-20] -> 0;  B@01-10: (01-03, 01-10] -> 0
    assert window_sum(keys, ev, days=7).tolist() == [1.0, 3.0, 0.0, 0.0]


def test_window_sum_with_no_events_is_zero():
    keys = pd.DataFrame({"ticker": ["A"], "date": ["2024-01-10"]})
    ev = pd.DataFrame(columns=["ticker", "date", "value"])
    assert window_sum(keys, ev, days=7).tolist() == [0.0]


def test_after_market_and_unknown_timing_are_read_the_next_session():
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "after", 1.0, 1.0],
                         ["B", "2024-01-15", "2023-12-31", None, 1.0, 1.0],
                         ["C", "2024-01-15", "2023-12-31", "before", 1.0, 1.0],
                         ["D", "2024-01-13", "2023-12-31", "before", 1.0, 1.0]],  # Saturday
                        columns=EARN_COLS)
    ev = earnings_events(earn, SESS).set_index("ticker")["avail"]
    assert ev.to_dict() == {"A": "2024-01-16", "B": "2024-01-16", "C": "2024-01-15",
                            "D": "2024-01-15"}


def _earnings_panel():
    # SESS[10] = 2024-01-15 (Mon), SESS[11] = 01-16, SESS[29] = 02-09, SESS[30] = 02-12
    close = np.full(len(SESS), 100.0)
    close[11:30] = 110.0
    close[30:] = 99.0
    p = pd.DataFrame({"ticker": "A", "date": SESS, "close": close, "raw_close": close})
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "after", 1.2, 1.0],
                         ["A", "2024-02-12", "2024-01-31", "before", 0.9, 1.0]],
                        columns=EARN_COLS)
    out = add_earnings_signals(p, earn, _bench()).set_index("date")
    return out


def test_earnings_signals_values_and_no_lookahead():
    out = _earnings_panel()
    # report day of an after-market report: not readable yet
    assert np.isnan(out.loc["2024-01-15", "eps_surprise"])
    r = out.loc["2024-01-16"]
    assert r["eps_surprise"] == pytest.approx(0.2)
    assert r["eps_surprise_price"] == pytest.approx(0.2 / 110.0)
    assert r["earnings_reaction"] == pytest.approx(0.10)
    assert r["days_since_report"] == 0
    assert out.loc["2024-02-09", "days_since_report"] == 24
    assert out.loc["2024-02-09", "eps_surprise"] == pytest.approx(0.2)
    r = out.loc["2024-02-12"]                        # before-market: readable same day
    assert r["eps_surprise"] == pytest.approx(-0.1)
    assert r["earnings_reaction"] == pytest.approx(99.0 / 110.0 - 1.0)


def test_earnings_signals_expire_after_the_carry_window():
    out = _earnings_panel()
    assert out.loc["2024-05-16", "eps_surprise"] == pytest.approx(-0.1)  # 94 days
    assert np.isnan(out.loc["2024-05-20", "eps_surprise"])               # 98 days


def test_tiny_estimates_are_floored():
    p = pd.DataFrame({"ticker": "A", "date": SESS[:5], "close": 10.0,
                      "raw_close": 10.0})
    earn = pd.DataFrame([["A", "2024-01-02", "2023-12-31", "before", 0.05, 0.0]],
                        columns=EARN_COLS)
    out = add_earnings_signals(p, earn, _bench(5))
    assert out["eps_surprise"].iloc[1] == pytest.approx(5.0)


def test_no_earnings_rows_gives_nan_columns():
    p = pd.DataFrame({"ticker": "A", "date": SESS[:5], "close": 10.0,
                      "raw_close": 10.0})
    out = add_earnings_signals(p, pd.DataFrame(columns=EARN_COLS), _bench(5))
    assert out["eps_surprise"].isna().all() and "days_since_report" in out


def test_pre_calendar_report_is_not_placed_on_the_first_session():
    p = pd.DataFrame({"ticker": "A", "date": SESS[:5], "close": 10.0,
                      "raw_close": 10.0})
    earn = pd.DataFrame([["A", "2023-06-01", "2023-03-31", "before", 1.2, 1.0]],
                        columns=EARN_COLS)
    out = add_earnings_signals(p, earn, _bench(5))
    assert out["eps_surprise"].isna().all()
    assert out["days_since_report"].isna().all()


def test_window_sum_is_exactly_zero_for_an_empty_window():
    keys = pd.DataFrame({"ticker": ["A", "A"], "date": ["2024-03-01", "2024-01-20"]})
    ev = pd.DataFrame({"ticker": "A", "date": ["2024-01-10", "2024-01-11", "2024-01-12"],
                       "value": [0.1, 0.2, 0.3]})
    out = window_sum(keys, ev, days=30)
    assert out[0] == 0.0
    assert out[1] == pytest.approx(0.6)


SPLIT_COLS = ["ticker", "ex_date", "value"]


def _split_case(splits):
    # adjusted close (splits AND dividends, as of the run's end) differs from the traded one
    p = pd.DataFrame({"ticker": "A", "date": SESS[:40], "close": 47.0, "raw_close": 100.0})
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "before", 1.5, 1.0]],
                        columns=EARN_COLS)
    out = add_earnings_signals(p, earn, _bench(40), splits=splits).set_index("date")
    return out.loc["2024-01-16", "eps_surprise_price"]


def test_eps_surprise_price_puts_the_traded_close_on_the_eps_split_basis():
    later = pd.DataFrame([["A", "2024-06-03", 2.0],      # 2:1 split after the report
                          ["B", "2024-03-01", 10.0]],    # another ticker's split
                         columns=SPLIT_COLS)
    assert _split_case(later) == pytest.approx(0.5 / (100.0 / 2.0))
    assert _split_case(None) == pytest.approx(0.5 / 100.0)


def test_splits_on_or_before_the_report_do_not_rescale():
    earlier = pd.DataFrame([["A", "2024-01-10", 3.0],
                            ["A", "2024-01-15", 5.0]],   # ex-date == avail: already traded
                           columns=SPLIT_COLS)
    assert _split_case(earlier) == pytest.approx(0.5 / 100.0)


def test_scheduled_reports_without_an_actual_are_not_events():
    p = pd.DataFrame({"ticker": "A", "date": SESS, "close": 100.0, "raw_close": 100.0})
    earn = pd.DataFrame([["A", "2024-01-15", "2023-12-31", "before", 1.2, 1.0],
                         ["A", "2024-04-15", "2024-03-31", "before", np.nan, 1.1]],
                        columns=EARN_COLS)
    assert earnings_events(earn, SESS)["avail"].tolist() == ["2024-01-15"]
    out = add_earnings_signals(p, earn, _bench()).set_index("date")
    assert out.loc["2024-04-15", "days_since_report"] == 91
    assert out.loc["2024-04-15", "eps_surprise"] == pytest.approx(0.2)


def test_sentiment_starts_once_the_attention_baseline_is_covered():
    from barstore.lab.event_signals import SENTIMENT_START, add_sentiment_signals
    assert SENTIMENT_START == "2021-03-15"
    sess = pd.bdate_range("2021-03-10", "2021-03-17").strftime("%Y-%m-%d").to_numpy()
    p = pd.DataFrame({"ticker": "A", "date": sess, "close": 10.0})
    sent = pd.DataFrame([["A", "2021-03-10", 1, 0.5]],
                        columns=["ticker", "date", "count", "tone"])
    out = add_sentiment_signals(p, sent, pd.DataFrame({"date": sess, "close": 1.0}),
                                covered={"A"}).set_index("date")
    assert np.isnan(out.loc["2021-03-12", "news_attention"])
    assert not np.isnan(out.loc["2021-03-15", "news_attention"])
