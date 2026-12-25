import pandas as pd

from barstore import movers as M


def test_big_moves_use_the_day_before_for_eligibility_and_a_lower_bar_for_giants():
    idx = [f"d{i:02d}" for i in range(30)]
    c = pd.DataFrame({t: [10.0] * 30 for t in ("UP", "BIG", "MID", "THIN", "CHEAP")}, index=idx)
    c["CHEAP"] = 4.0
    c.iloc[-1] = [12.0, 9.4, 10.6, 13.0, 6.0]
    dv = c * 0 + 1e7
    dv.loc[idx[:-1], "THIN"] = 1e5
    m = M.big_moves(c, c, dv, pd.Series({"BIG": 5e10, "UP": 1e9}))
    assert m["ticker"].tolist() == ["UP", "BIG"]
    assert m["market_cap"].tolist() == [1e9, 5e10]


def test_earnings_land_on_the_session_that_trades_on_them():
    e = pd.DataFrame({"ticker": ["A", "B", "C"], "report_date": ["d1"] * 3, "timing": ["after", "before", None]})
    assert M.earnings_sessions(e, ["d0", "d1", "d2"]) == {("A", "d2"), ("B", "d1"), ("C", "d1"), ("C", "d2")}


def test_evidence_prefers_the_reason_and_falls_back_to_size():
    def cell(v, n=500):
        return {h: {"n": n, "fade": 0.01, "win": 0.5, "t": 3.1, "trade": "fade", "verdict": v} for h in ("1", "5", "21")}
    s = {"reason": {"up/drug": cell("pass"), "up/deal": {**cell("too few", 9)}}, "size": {"up/10-20/other": cell("no evidence"), "up/5-10/other": cell("suggestive")}}
    assert M.evidence(s, 0.15, "drug", False)["5"]["lean"] == "fade"
    x = M.evidence(s, 0.15, "deal", False)
    assert x["basis"] == "size" and x["5"]["lean"] is None
    assert M.evidence(s, 0.06, "drug", False)["5"]["strength"] == "suggestive"
    assert M.evidence({}, 0.15, "drug", False) is None
    assert [r["reason"] for r in M.summary(s)] == ["drug"]


def test_an_extreme_move_without_a_story_is_flagged_not_explained():
    assert M.unconfirmed(-0.94, "none") and M.unconfirmed(3.0, "none")
    assert not M.unconfirmed(-0.94, "drug") and not M.unconfirmed(-0.4, "none")


def test_no_lean_when_the_average_move_and_the_average_day_disagree():
    c = {"n": 500, "fade": -0.001, "win": 0.5, "t": 3.5, "trade": "fade", "verdict": "pass"}
    assert M._lean(c)["lean"] is None and M._lean({**c, "fade": 0.01})["lean"] == "fade"
