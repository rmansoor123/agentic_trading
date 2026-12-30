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


def test_store_history_puts_dividends_in_the_shares_of_their_day(tmp_path):
    from barstore.store.barstore import BarStore
    s = BarStore(str(tmp_path))
    days = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]
    s.write_bars(pd.DataFrame({"ticker": "A", "date": days, "open": [100.0, 98.0, 49.0, 49.0], "high": 100.0, "low": 40.0, "close": [100.0, 98.0, 49.0, 49.0], "volume": 1.0, "source": "x", "ingested_at": "x"}))
    acts = [("A", "2026-01-06", "dividend", 1.0), ("A", "2026-01-07", "split", 2.0), ("A", "2026-01-08", "dividend", 4000.0)]
    s.write_corporate_actions(pd.DataFrame(acts, columns=["ticker", "ex_date", "type", "value"]))
    s.set_meta("2026-01-08", "", "t")
    s.mark_validated("x")
    # $1 in today's shares was $2 on the day: 100 -> 98 with $2 paid is no move; the $4,000 record is impossible
    assert s.history("A", days[0], days[-1], days[-1])["close"].tolist() == pytest.approx([49.0] * 4)
    assert s.history("A", days[0], days[1], days[1])["close"].tolist() == pytest.approx([98.0, 98.0])
    s.write_corporate_actions(pd.DataFrame(acts[1:2], columns=["ticker", "ex_date", "type", "value"]))
    assert s.history("A", days[0], days[-1], days[-1])["close"].tolist() == pytest.approx([50.0, 49.0, 49.0, 49.0])
