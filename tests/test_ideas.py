"""Idea book — the user's own trade ideas, measured at fixed checkpoints."""
import math

import pandas as pd
import pytest

from barstore import ideas

SESSIONS = ["2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]


def _et(s):
    return pd.Timestamp(s, tz="America/New_York")


# ---- entry resolution ---------------------------------------------------------

def test_logged_before_open_enters_at_that_days_open():
    assert ideas.entry_point(_et("2026-12-01 08:15"), SESSIONS) == ("2026-12-01", "open")


def test_logged_during_or_after_session_enters_at_that_days_close():
    assert ideas.entry_point(_et("2026-12-01 11:00"), SESSIONS) == ("2026-12-01", "close")
    assert ideas.entry_point(_et("2026-12-01 21:30"), SESSIONS) == ("2026-12-01", "close")


def test_logged_on_a_non_session_day_enters_at_next_open():
    assert ideas.entry_point(_et("2026-11-29 10:00"), SESSIONS) == ("2026-11-30", "open")   # Sunday


def test_logged_after_the_last_known_session_waits_for_the_next_one():
    # the calendar runs out (tonight's bars not in yet): the entry is still today's close
    assert ideas.entry_point(_et("2026-12-07 10:00"), SESSIONS) == ("2026-12-07", "close")


def test_naive_timestamps_are_read_as_new_york_time():
    assert ideas.entry_point(pd.Timestamp("2026-12-01 08:15"), SESSIONS) == ("2026-12-01", "open")


# ---- checkpoint returns ------------------------------------------------------------

def _bars(closes, opens=None):
    opens = opens or closes
    return pd.DataFrame({"date": SESSIONS[:len(closes)], "open": opens, "close": closes})


def test_close_entry_checkpoints_count_sessions_after_entry():
    b = _bars([100, 101, 102, 103, 104, 105])
    out = ideas.checkpoint_returns(b, "2026-11-27", "close", checkpoints=(1, 2, 5))
    assert out["entry_px"] == 100
    assert out[1] == pytest.approx(0.01)
    assert out[2] == pytest.approx(0.02)
    assert out[5] == pytest.approx(0.05)


def test_open_entry_counts_the_entry_session_as_day_one():
    b = _bars([100, 110, 120], opens=[90, 105, 115])
    out = ideas.checkpoint_returns(b, "2026-11-27", "open", checkpoints=(1, 2))
    assert out["entry_px"] == 90
    assert out[1] == pytest.approx(100 / 90 - 1)       # same-day close
    assert out[2] == pytest.approx(110 / 90 - 1)


def test_checkpoints_not_yet_reached_are_missing():
    b = _bars([100, 101])
    out = ideas.checkpoint_returns(b, "2026-11-27", "close", checkpoints=(1, 3))
    assert out[1] == pytest.approx(0.01) and out[3] is None


def test_no_bar_after_entry_date_means_no_entry():
    b = _bars([100, 101])
    out = ideas.checkpoint_returns(b, "2026-12-04", "close", checkpoints=(1,))
    assert out["entry_px"] is None and out[1] is None


def test_no_bar_on_entry_date_enters_at_the_first_later_open():
    # an IPO logged before it lists: enter at its first open, that session is day one
    b = pd.DataFrame({"date": ["2026-12-02", "2026-12-03"], "open": [20.0, 23.0],
                      "close": [22.0, 24.0]})
    out = ideas.checkpoint_returns(b, "2026-11-27", "close", checkpoints=(1, 2))
    assert out["entry_px"] == 20.0 and out["entry_date"] == "2026-12-02"
    assert out[1] == pytest.approx(0.10) and out[2] == pytest.approx(0.20)


# ---- outcome row: signed by direction, compared with SPY ------------------------------

def test_short_idea_scores_the_inverse_move_and_beats_spy_when_stock_lags():
    stock = {"entry_px": 100.0, 1: -0.02, 3: None}
    spy = {"entry_px": 500.0, 1: 0.01, 3: None}
    row = ideas.outcome_row(stock, spy, "short", checkpoints=(1, 3))
    assert row["ret_1d"] == pytest.approx(0.02)
    assert row["spy_1d"] == pytest.approx(0.01)
    assert row["excess_1d"] == pytest.approx(0.03)      # stock -2% vs SPY +1%
    assert row["ret_3d"] is None and row["excess_3d"] is None


def test_long_idea_excess_is_return_minus_spy():
    row = ideas.outcome_row({"entry_px": 10.0, 1: 0.05}, {"entry_px": 1.0, 1: 0.01}, "long",
                            checkpoints=(1,))
    assert row["ret_1d"] == pytest.approx(0.05) and row["excess_1d"] == pytest.approx(0.04)


# ---- scorecard ------------------------------------------------------------------------

def _book():
    return pd.DataFrame({
        "id": [1, 2, 3, 4],
        "bucket": ["Trending", "Trending", "Trending", "IPOs"],
        "ticker": ["AAA", "AAA", "BBB", "CCC"],
        "direction": ["long"] * 4,
        "entry_date": ["2026-11-27", "2026-11-30", "2026-11-30", "2026-11-27"],
        "ret_1d": [0.02, -0.01, 0.03, None],
        "excess_1d": [0.01, -0.02, 0.01, None],
    })


def test_scorecard_counts_wins_and_averages_per_bucket_and_checkpoint():
    sc = ideas.scorecard(_book(), checkpoints=(1,))
    t = sc[(sc["bucket"] == "Trending") & (sc["checkpoint"] == 1)].iloc[0]
    assert t["n"] == 3
    assert t["win_rate"] == pytest.approx(2 / 3)
    assert t["avg_ret"] == pytest.approx(0.04 / 3)
    assert t["avg_excess"] == pytest.approx(0.0)
    ipo = sc[(sc["bucket"] == "IPOs") & (sc["checkpoint"] == 1)].iloc[0]
    assert ipo["n"] == 0 and math.isnan(ipo["win_rate"])


def test_scorecard_includes_an_all_buckets_row():
    sc = ideas.scorecard(_book(), checkpoints=(1,))
    assert sc[sc["bucket"] == ideas.ALL]["n"].iloc[0] == 3


def test_first_mentions_keeps_the_earliest_listing_per_bucket_ticker_direction():
    fm = ideas.first_mentions(_book())
    assert sorted(fm["id"]) == [1, 3, 4]


# ---- Excel cell parsing ------------------------------------------------------------------

@pytest.mark.parametrize("cell,tickers,note", [
    ("NVDA", ["NVDA"], ""),
    (" CPNG ", ["CPNG"], ""),
    ("Uber", ["UBER"], ""),
    ("MP/USAR", ["MP", "USAR"], ""),
    ("VOO/VTI/SCHD", ["VOO", "VTI", "SCHD"], ""),
    ("GOOG/L", ["GOOG", "GOOGL"], ""),
    ("NKE (exp 1-2%)", ["NKE"], "exp 1-2%"),
    ("BRK.B", ["BRK.B"], ""),
    ("CAVA - AH", ["CAVA"], "AH"),
    ("SUI - BUY", ["SUI"], "BUY"),
    ("XLU -(exp flat)", ["XLU"], "exp flat"),
    ("SAP??", [], ""),
    ("AMC - Z", ["AMC"], "Z"),
    ("My stocks", [], ""),
])
def test_parse_cell(cell, tickers, note):
    assert ideas.parse_cell(cell) == (tickers, note)
