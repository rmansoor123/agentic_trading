import pandas as pd
from barstore import trending as T

SINCE = {"now": "2026-12-24T18:00:00", "1D": "2026-12-23T21:00:00", "5D": "2026-12-17T21:00:00"}


def test_a_giant_needs_half_the_move_and_the_latest_move_sets_the_side():
    s = pd.DataFrame({"now": [None, 0.04, None, None], "1D": [0.03, -0.06, 0.03, 0.06], "5D": [0.0, -0.2, 0.0, 0.12], "market_cap": [1e12, 1e9, 1e9, None]}, index=["BIG", "TURN", "SMALL", "RUN"])
    p = T.in_play(s)
    assert sorted(p.index) == ["BIG", "RUN", "TURN"]
    assert p.loc["TURN", "side"] == 1 and p.loc["TURN", "over"] == ["now"] and p.loc["RUN", "over"] == ["1D", "5D"]
    assert len(T.in_play(s.loc[["SMALL"]])) == 0


def test_a_report_on_the_calendar_is_the_reason_and_old_news_is_not():
    arts = [{"date": "2026-12-18T12:00:00", "title": "Acme wins $1B contract", "link": "1"}]
    assert T.story(arts, "ACME", "Acme", 1, ["1D"], SINCE, {})["grade"] == "none"
    assert T.story(arts, "ACME", "Acme", 1, ["1D", "5D"], SINCE, {})["why"] == "deal"
    got = T.story([], "ACME", "Acme", -1, ["1D"], SINCE, {"1D": -1})
    assert got["grade"] == "solid" and got["eps"] == "missed" and got["headline"] is None


def test_unexplained_stocks_in_a_crowd_moved_with_the_industry():
    def r(t, g, side=-1, ok=True):
        return {"ticker": t, "industry": "Chips", "side": side, "grade": g, "label": "x", "news_ok": ok}
    rows = [r("A", "none"), r("B", "solid"), r("C", "other"), r("D", "none", ok=False), r("E", "none", 1)]
    g = T.with_industry(rows)
    assert [(x["side"], x["count"]) for x in g] == [(-1, 4)] and [x["grade"] for x in rows] == ["industry", "solid", "industry", "none", "none"]


def test_the_tested_short_reads_as_in_the_study():
    a = [{"date": "2026-12-24T15:00:00", "title": "Acme Corp announces new product", "link": "1"}]
    x = ("ACME", "Acme Corp", "2026-12-23T20:00", "2026-12-24T23:59:59")
    assert T.tested_short(0.12, False, [], *x)
    assert not T.tested_short(0.12, False, a, *x) and not T.tested_short(0.12, True, [], *x) and not T.tested_short(0.09, False, [], *x) and not T.tested_short(3.0, False, [], *x)
    assert T.tested_short(0.12, False, [{**a[0], "date": "2026-12-25T01:00:00"}], *x)


def test_surprise_needs_an_estimate_and_agreement():
    e = pd.DataFrame({"ticker": ["A", "B", "C"], "report_date": ["2026-12-22"] * 3, "timing": ["Before", "After", None], "actual": [2.0, 1.0, 1.0], "estimate": [1.0, 2.0, None]})
    assert T.surprise(e, ["2026-12-21", "2026-12-22", "2026-12-23"]) == {("A", "2026-12-22"): 1, ("B", "2026-12-23"): -1, ("C", "2026-12-22"): 0, ("C", "2026-12-23"): 0}
