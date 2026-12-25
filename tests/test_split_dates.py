import pandas as pd
import pytest

from barstore.adjust.split_dates import corrections, shown_on

DAYS = [f"2026-06-{d:02d}" for d in (8, 9, 10, 11, 12, 15, 16, 17, 18, 22, 23, 24)]


def _bars(jump_at, factor=20.0, base=2.7):
    p = [base * (factor if i >= jump_at else 1) for i in range(len(DAYS))]
    return pd.DataFrame({"ticker": "A", "date": DAYS, "open": p, "high": p, "low": p, "close": p, "volume": 1.0})


def test_a_split_recorded_a_day_late_is_found():
    assert shown_on(_bars(5), "2026-06-16", 0.05) == "2026-06-15"
    assert shown_on(_bars(6), "2026-06-16", 0.05) is None                    # the record is right
    assert shown_on(_bars(5, factor=1.0), "2026-06-16", 0.05) is None         # no jump anywhere: not settled
    assert shown_on(_bars(5, factor=3.0), "2026-06-16", 0.05) is None         # a jump, but not this split
    assert shown_on(_bars(5, factor=1.1), "2026-06-16", 0.909) is None        # too small to tell


def test_only_the_wrong_split_moves_and_never_onto_another():
    a = pd.DataFrame({"ticker": ["A", "A", "B"], "ex_date": ["2026-06-16", "2020-01-01", "2026-06-16"], "type": ["split"] * 3,
                      "value": [0.05, 2.0, 0.05]}, index=[7, 8, 9])
    x = corrections(a, _bars(5))
    assert x.index.tolist() == [7] and x.iloc[0]["shows_on"] == "2026-06-15"
    twice = pd.concat([a, pd.DataFrame({"ticker": ["A"], "ex_date": ["2026-06-15"], "type": ["split"], "value": [0.05]}, index=[10])])
    assert corrections(twice, _bars(5)).empty


def test_moving_the_date_removes_the_false_jump():
    from barstore.adjust.engine import adjust_bars
    b = _bars(5)
    act = pd.DataFrame({"ticker": ["A"], "ex_date": ["2026-06-16"], "type": ["split"], "value": [0.05]})
    assert adjust_bars(b, act, "2026-06-30")["close"].pct_change().max() > 10
    act["ex_date"] = corrections(act, b)["shows_on"]
    assert adjust_bars(b, act, "2026-06-30")["close"].pct_change().abs().max() == pytest.approx(0)
