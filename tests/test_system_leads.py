import numpy as np
import pandas as pd

from barstore.system import leads as L, rulebook
from barstore.trend import WINDOWS

GOOD = {"net_income": 12.0, "income_before": 10.0, "revenue": 110.0, "revenue_before": 100.0, "cash": 50.0, "cash_before": 40.0, "better": 4.0}


def test_rulebook_is_complete():
    p = rulebook.payload()
    assert [s["n"] for s in p["strategies"]] == list(range(1, 41)) and len({s["name"] for s in p["strategies"]}) == 40
    keys = {x["key"] for x in p["personas"]}
    assert all(s["persona"] in keys and s["status"] in rulebook.STATUS for s in p["strategies"]) and all(x["count"] for x in p["personas"])
    assert [s["name"] for s in p["strategies"] if s["status"] == "on_trial"] == ["Trend pullback", "Multi-factor investing"]
    assert {s["state"] for s in p["signals"]} == {"lead", "shown", "next", "missing"}


def test_dip_fires_once_and_waits():
    n = 40; days = [f"d{i:02d}" for i in range(n)]
    up = np.linspace(80, 100, n - 4)
    c = pd.DataFrame({"FIRE": [*up, 93, 92, 91, 94.0], "WAIT": [*up, 95, 93, 92, 91.0], "SHRINK": [*up, 93, 92, 91, 94.0], "DEEP": [*up, 80, 79, 78, 77.0], "AGAIN": [*up[:-1], 92, 91, 90, 93, 94.5]}, index=days)
    g = {w: pd.DataFrame(3.0, index=days[-2:], columns=c.columns) for w in WINDOWS}
    state = pd.Series({"FIRE": "growing", "WAIT": "growing", "SHRINK": "shrinking", "DEEP": "growing", "AGAIN": "growing"})
    s = L.dip_state(g, state, c, pd.Series(True, index=c.columns))
    assert list(s.index[s["fired"]]) == ["FIRE"] and list(s.index[s["waiting"]]) == ["WAIT"]       # AGAIN turned up the day before
    assert s.loc["FIRE", "beat"] == 93 and s.loc["WAIT", "beat"] == 93
    assert not L.dip_state(g, state, c, pd.Series(False, index=c.columns))[["fired", "waiting"]].any().any()


def test_checks_never_pass_on_missing_figures():
    ok = L.dip_checks({"6M": 3, "3M": 2}, GOOD, -0.09, -0.06, 94, 93, True)
    assert all(x["ok"] for x in ok) and ok[2]["value"] == "+20% from a year ago" and ok[6]["value"] == "9.0%"
    bad = L.dip_checks({"6M": np.nan}, None, -0.01, -0.02, 91, 93, False)
    assert not any(x["ok"] for x in bad) and bad[0]["value"] == "too new" and bad[2]["value"] == "not known"
    lost = L.dip_checks({"6M": 3, "3M": 2}, {**GOOD, "net_income": -1.0, "income_before": -5.0}, -0.09, -0.06, 94, 93, True)
    assert not lost[2]["ok"] and lost[2]["value"] == "up from a year ago"


def test_book_signals_and_warnings():
    p = pd.DataFrame({"signal": ["reversal_1d", "earnings_surprise", "weak_close"], "group": ["reversal", "earnings", "price_volume"], "value": [0.2, np.nan, 0.9], "rank": [0.02, np.nan, 0.6]})
    s = L.book_signals(p, "short")
    assert s[0]["label"] == "Move in 1 day" and s[0]["value"] == "+20.0%" and s[0]["score"] == 2 and s[0]["ok"] and s[1]["ok"] is None and s[2]["ok"] is False and s[2]["value"] == "95% of the way up"
    w = L.against("buy", False, "2027-01-10", "2027-02-01", ("up", "stretched"), {"name": "Banks", "wave": "down"})
    assert len(w) == 4 and "Jan 10" in w[1]
    assert L.against("short", False, "2027-03-10", "2027-02-01", ("down", "established"), {"name": "Banks", "wave": "down"}) == []
    assert "up 41% in 10 days" in L.against("short", False, None, None, ("none", "none"), None, 0.41)[0] and L.against("short", False, None, None, ("none", "none"), None, 0.1) == []
    assert "opposite" in L.against("short", False, None, None, ("up", "emerging"), None)[0]


def test_groups():
    t = list("ABCDEF")
    g = pd.DataFrame({w: [3, 3, 3, 0, 0, np.nan] for w in WINDOWS}, index=t, dtype=float)
    r = pd.DataFrame({w: [0.3, 0.2, 0.1, 0, 0, np.nan] for w in WINDOWS}, index=t)
    x = L.group_row("G", "theme", t, g, r)
    assert x["wave"] == "up" and x["windows"]["1M"]["up"] == 0.6 and x["windows"]["1M"]["ret"] == 0.1
    assert L.wave(0.5, 0.3, 5, 3) is None and L.wave(0.0, 0.4, 0, 4) == "down" and L.wave(1.0, 0.0, 2, 0) is None
