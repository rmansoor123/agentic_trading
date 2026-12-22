import numpy as np
import pandas as pd
import pytest

from barstore import briefing as B


def test_price_prefers_a_fresh_extended_hours_trade():
    q = pd.DataFrame({"ticker": ["A", "B"], "last": [10.0, 20.0], "eth_price": [11.0, 21.0],
                      "eth_time": [200.0, 50.0]})
    p = B.price_now(q, since_ts=100.0)
    assert p["A"] == 11.0 and p["B"] == 20.0


def test_gaps_flag_ideas_beyond_stop_or_target_and_big_gaps():
    names = pd.DataFrame({"ticker": ["L1", "L2", "S1", "X"], "side": ["long", "long", "short", "long"],
                          "stop": [9.0, 9.0, 11.0, 5.0], "target": [12.0, 12.0, 8.0, 20.0]})
    price = pd.Series({"L1": 8.5, "L2": 12.5, "S1": 11.5, "X": 10.5})
    close = pd.Series({"L1": 10.0, "L2": 10.0, "S1": 10.0, "X": 10.0})
    g = B.gaps(names, price, close).set_index("ticker")
    assert g.loc["L1", "flag"] == "below stop"
    assert g.loc["L2", "flag"] == "past target"
    assert g.loc["S1", "flag"] == "above stop"
    assert g.loc["X", "flag"] == "big gap" and g.loc["X", "gap"] == pytest.approx(0.05)


def test_earnings_window_today_and_week_for_names_of_interest():
    reported = pd.DataFrame({"ticker": ["A", "Z"], "report_date": ["2026-12-22"] * 2,
                             "timing": ["before"] * 2, "actual": [1.2, 1.0], "estimate": [1.0, 1.0]})
    upcoming = pd.DataFrame({"ticker": ["A", "B", "C", "D"],
                             "report_date": ["2026-12-22", "2026-12-22", "2026-12-26", "2027-01-30"],
                             "timing": ["before", "after", "after", "after"],
                             "actual": np.nan, "estimate": [1.0, 2.0, 3.0, 4.0]})
    e = B.earnings_window("2026-12-22", reported, upcoming, {"A", "B", "C", "D"})
    assert [r["ticker"] for r in e["today"]] == ["A", "B"]
    assert e["today"][0]["surprise"] == pytest.approx(0.2)
    assert [r["ticker"] for r in e["week"]] == ["C"]


def test_economy_converts_to_eastern_time_and_drops_low_importance():
    ev = pd.DataFrame({"date": ["2026-12-23 13:30:00", "2026-12-23 15:00:00", "2026-12-22 15:00:00",
                                "2026-12-22 16:30:00"],
                       "event": ["GDP", "Mortgage", "Confidence", "6-Month Bill Auction"],
                       "importance": ["high", "low", "medium", "medium"],
                       "actual": np.nan, "estimate": 1.0, "previous": 1.0, "unit": "%"})
    e = B.economy(ev, "2026-12-22")
    assert [(r["event"], r["et_time"]) for r in e["today"]] == [("Confidence", "10:00")]
    assert [(r["event"], r["et_date"], r["et_time"]) for r in e["week"]] == [("GDP", "2026-12-23", "08:30")]


def test_build_summarises_the_book_and_counts_flags():
    wl = pd.DataFrame({"ticker": ["SPY"], "group": ["indices"]})
    ideas = pd.DataFrame({"ticker": ["L1"], "side": ["long"], "bucket_name": ["swing"],
                          "conviction": [60], "tier": ["High"], "entry": [10.0],
                          "stop": [9.0], "target": [12.0]})
    book = pd.DataFrame({"ticker": ["L1", "S1"], "side": ["long", "short"]})
    quotes = pd.DataFrame({"ticker": ["SPY", "L1", "S1"], "last": [500.0, 8.0, 9.0],
                           "eth_price": np.nan, "eth_time": np.nan})
    close = pd.Series({"SPY": 495.0, "L1": 10.0, "S1": 10.0})
    empty_e = pd.DataFrame(columns=["ticker", "report_date", "timing", "actual", "estimate"])
    out = B.build("2026-12-22", "2026-12-22T06:15", "2026-12-21", {"label": "neutral"}, wl, ideas,
                  book, quotes, close, 0.0, empty_e, empty_e,
                  pd.DataFrame(columns=["date", "event", "importance"]))
    assert out["idea_flags"] == 1 and out["ideas"][0]["flag"] == "below stop"
    assert out["book"]["long_gap"] == pytest.approx(-0.2)
    assert out["book"]["short_gap"] == pytest.approx(-0.1)
    assert out["watchlist"][0]["gap"] == pytest.approx(500 / 495 - 1)


def test_ideas_are_one_row_per_name_with_every_style():
    ideas = pd.DataFrame({"ticker": ["A", "A", "B"], "side": ["short"] * 3,
                          "bucket_name": ["overnight", "swing", "overnight"],
                          "conviction": [40, 70, 50], "stop": 11.0, "target": 9.0})
    one = B._one_per_name(ideas).set_index("ticker")
    assert one.loc["A", "conviction"] == 70 and one.loc["A", "styles"] == "overnight, swing"
    assert len(one) == 2
