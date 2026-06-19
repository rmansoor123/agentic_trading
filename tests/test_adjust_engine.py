import pandas as pd
from barstore.adjust.engine import adjust_bars


def _bars():
    # close climbs 10 -> 11 -> 12 -> 13 over four days
    return pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 10, "low": 10, "close": 10, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-03", "open": 11, "high": 11, "low": 11, "close": 11, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-06", "open": 12, "high": 12, "low": 12, "close": 12, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-07", "open": 13, "high": 13, "low": 13, "close": 13, "volume": 100},
    ])


def test_two_for_one_split_halves_prior_prices():
    # 2:1 split with ex_date 2020-01-06 -> bars before that date are halved
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-06", "type": "split", "value": 2.0}])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    assert out.loc["2020-01-02", "close"] == 5.0   # 10 * 0.5
    assert out.loc["2020-01-03", "close"] == 5.5   # 11 * 0.5
    assert out.loc["2020-01-06", "close"] == 12.0  # on/after ex_date: unchanged
    assert out.loc["2020-01-07", "close"] == 13.0


def test_point_in_time_split_not_yet_known_is_ignored():
    # Same split, but as_of is BEFORE the ex_date -> must not be applied
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-06", "type": "split", "value": 2.0}])
    out = adjust_bars(_bars(), actions, as_of="2020-01-03").set_index("date")
    # only bars up to as_of are returned, and unadjusted
    assert list(out.index) == ["2020-01-02", "2020-01-03"]
    assert out.loc["2020-01-02", "close"] == 10.0
    assert out.loc["2020-01-03", "close"] == 11.0


def test_cash_dividend_adjusts_prior_prices_by_ratio():
    # $1 dividend ex 2020-01-06; prior close on 01-03 is 11 -> ratio (11-1)/11
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-06", "type": "dividend", "value": 1.0}])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    ratio = (11 - 1) / 11
    assert abs(out.loc["2020-01-03", "close"] - 11 * ratio) < 1e-9
    assert out.loc["2020-01-06", "close"] == 12.0  # unchanged on/after ex_date


def test_no_actions_returns_raw_prices():
    actions = pd.DataFrame(columns=["ticker", "ex_date", "type", "value"])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    assert out.loc["2020-01-02", "close"] == 10.0


def test_combined_split_then_dividend_compound():
    # split ex 01-03 (2:1 -> factor 0.5), dividend ex 01-06 ($1).
    # Dividend ratio uses the RAW prior close (01-03 raw close = 11) -> 10/11.
    actions = pd.DataFrame([
        {"ticker": "AAA", "ex_date": "2020-01-03", "type": "split", "value": 2.0},
        {"ticker": "AAA", "ex_date": "2020-01-06", "type": "dividend", "value": 1.0},
    ])
    out = adjust_bars(_bars(), actions, as_of="2020-01-07").set_index("date")
    div_ratio = (11 - 1) / 11
    # 01-02 is before both actions -> 10 * 0.5 * div_ratio
    assert abs(out.loc["2020-01-02", "close"] - 10 * 0.5 * div_ratio) < 1e-9
    # 01-03 is ON the split ex-date (not before) but before the dividend -> 11 * div_ratio
    assert abs(out.loc["2020-01-03", "close"] - 11 * div_ratio) < 1e-9
    # 01-06 is on the dividend ex-date -> unchanged
    assert out.loc["2020-01-06", "close"] == 12.0
