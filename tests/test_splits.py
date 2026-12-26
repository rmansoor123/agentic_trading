import pandas as pd
import pytest

from barstore import splits as S

DAYS = [f"2026-06-{d:02d}" for d in range(1, 11)]


def _bars(px):
    return pd.DataFrame({"date": DAYS, "open": px, "high": px, "low": px, "close": px, "volume": 100.0})


def _split(ex, v):
    return pd.DataFrame({"ex_date": [ex], "value": [v]})


def test_a_split_that_shows_is_put_in_todays_shares():
    g, unseen = S.adjust(_bars([80.0] * 5 + [10.0] * 5), _split("2026-06-06", 8))
    assert g["close"].tolist() == [10.0] * 10 and g["volume"].iloc[0] == 800 and g["volume"].iloc[-1] == 100 and not unseen


def test_a_reverse_split_and_one_recorded_a_day_late():
    g, unseen = S.adjust(_bars([1.0] * 5 + [4.0] * 5), _split("2026-06-07", 0.25))
    assert g["close"].tolist() == pytest.approx([4.0] * 10) and not unseen


def test_a_split_the_prices_do_not_show_is_reported_and_not_applied():
    b = _bars([10.0] * 10)
    g, unseen = S.adjust(b, _split("2026-06-06", 1.472))
    assert g.equals(b) and unseen == ["2026-06-06"]


def test_future_and_old_splits_are_ignored():
    b = _bars([10.0] * 10)
    assert S.adjust(b, _split("2026-07-01", 2))[0].equals(b) and S.adjust(b, _split("2020-01-01", 2)) [1] == []


def test_dividends_go_back_into_the_shares_of_their_day():
    a = pd.DataFrame({"ticker": ["A"] * 4 + ["B"], "ex_date": ["2019-08-09", "2020-08-31", "2020-11-06", "2022-01-03", "2019-08-09"], "type": ["dividend", "split", "dividend", "split", "dividend"], "value": [0.1925, 4.0, 0.205, 0.5, 1.0]})
    assert S.dividends_as_traded(a)["value"].tolist() == pytest.approx([0.385, 4.0, 0.1025, 0.5, 1.0])
