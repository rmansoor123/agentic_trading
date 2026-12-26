import datetime as dt

import pandas as pd
import pytest

from barstore import focus, practice as P

UTC = dt.timezone.utc
FOCUS = {"as_of": "2026-12-24", "leads": [{"ticker": t, "name": t, "rank": i, "strength": 0.9, "close": 10.0} for i, t in enumerate(("A", "B", "C"), 1)]}
EMPTY = pd.DataFrame(columns=P.COLUMNS)
DAYS = ["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05"]


def _bars(open_, close, high=None, days=DAYS):
    n = len(days)
    return pd.DataFrame({"open": [open_] * n, "close": close[:n], "high": (high or close)[:n], "low": close[:n]}, index=days, dtype=float)


def test_a_list_is_logged_once_and_only_before_it_trades():
    before = dt.datetime(2026, 12, 28, 14, 29, tzinfo=UTC)                    # 9:29 in New York
    log = P.record(EMPTY, "strongest", FOCUS, before, "2026-12-28")
    assert log["ticker"].tolist() == ["A", "B", "C"]
    both = P.record(log, "bigger", FOCUS, before, "2026-12-28")
    assert both.groupby("track").size().to_dict() == {"strongest": 3, "bigger": 3}
    assert P.load(log.drop(columns="track")).equals(log)
    changed = {**FOCUS, "leads": FOCUS["leads"][:1]}
    assert P.record(log, "strongest", changed, before, "2026-12-28") is log
    assert P.record(EMPTY, "strongest", FOCUS, before + dt.timedelta(minutes=1), "2026-12-28").empty
    assert P.record(EMPTY, "strongest", {**FOCUS, "as_of": "2026-12-23"}, before - dt.timedelta(days=5), "2026-12-24").empty


def test_results_follow_the_frozen_rule():
    log = P.record(EMPTY, "strongest", FOCUS, dt.datetime(2026, 12, 26, tzinfo=UTC), "2026-12-28")
    spy = _bars(100.0, [100, 100, 101, 101, 101, 102, 150])
    bars = {"A": _bars(10.0, [10, 9, 9, 9, 9, 8, 50], [10, 10, 14, 9, 9, 9, 60]), "B": _bars(10.0, [10] * 7, days=DAYS[:1])}
    a, b, c = P.trades(log, bars, spy)
    assert (a["status"], a["days"], a["entry_date"], a["exit_date"]) == ("closed", 5, "2026-12-28", "2027-01-04")
    assert a["ret"] == pytest.approx(0.2) and a["vs_spy"] == pytest.approx(0.22) and a["worst"] == pytest.approx(-0.4)
    assert b["status"] == c["status"] == "no_fill"
    o, k = (pd.DataFrame({"SPY": spy[x], "A": bars["A"][x]}) for x in ("open", "close"))
    f = focus.results(pd.DataFrame({"as_of": ["2026-12-24"], "ticker": ["A"]}), o, k).iloc[0]
    assert (f["ret"], f["vs_spy"]) == (pytest.approx(a["ret"]), pytest.approx(a["vs_spy"]))      # same rule as the home page
    assert P.trades(log, bars, spy.iloc[:3])[0]["status"] == "open"
    assert P.trades(log, bars, spy.iloc[:1])[0]["status"] == "waiting"


def test_totals_keep_open_trades_apart_and_follow_the_shortable_marks():
    base = {"track": "strongest", "as_of": "2026-12-24", "rank": 1, "vs_spy": 0.0}
    rows = [{**base, "ticker": "A", "status": "closed", "ret": 0.2}, {**base, "ticker": "B", "status": "closed", "ret": -0.5},
            {**base, "ticker": "C", "status": "open", "ret": 0.1}]
    v = P.view(rows, {"2026-12-24|A": True, "2026-12-24|B": False})
    other, v, _ = v["tracks"]
    assert other["totals"]["closed"] == 0 and other["trades"] == []
    t = v["totals"]
    assert (t["closed"], t["dollars"], t["worst"], t["win"], t["open_dollars"]) == (2, pytest.approx(-300), -0.5, 0.5, pytest.approx(100))
    assert v["shortable"]["checked"] == 2 and v["shortable"]["totals"]["dollars"] == pytest.approx(200)


def test_a_stop_fills_at_its_price_or_at_a_worse_open():
    o, h, c = [10, 10, 14], [10.5, 11, 15], [10, 10.5, 9]
    assert P.stopped_return(o, h, c, None) == pytest.approx(0.1)
    assert P.stopped_return(o, h, c, 0.10) == pytest.approx(-0.1)
    assert P.stopped_return(o, h, c, 0.30) == pytest.approx(-0.4)                # gapped past 13, filled at 14
    assert P.stopped_return(o, h, c, 0.60) == pytest.approx(0.1)


def test_bigger_names_are_scored_among_all_and_picked_among_the_liquid():
    n = 60
    p = pd.DataFrame({"date": "2026-12-24", "ticker": [f"T{i:02d}" for i in range(n)], "sector": [f"S{i % 30}" for i in range(n)],
                      "ret_5d": [i / n for i in range(n)], "dollar_volume": [5e6 if i % 2 else 5e7 for i in range(n)]})
    from barstore.lab.catalog import full_registry
    x = P.bigger(p, [full_registry().get("reversal_5d")])
    assert x["ticker"].tolist() == [f"T{i:02d}" for i in range(58, 38, -2)]
    b = P.bigger(p, [full_registry().get("reversal_5d")], "long")
    assert b["ticker"].tolist() == [f"T{i:02d}" for i in range(0, 20, 2)]           # the biggest fallers


def test_a_buy_gains_when_the_stock_rises():
    log = P.record(EMPTY, "buys", FOCUS, dt.datetime(2026, 12, 26, tzinfo=UTC), "2026-12-28")
    spy = _bars(100.0, [100, 100, 101, 101, 101, 102, 150])
    a = P.trades(log, {"A": _bars(10.0, [10, 9, 9, 9, 9, 12, 50])}, spy)[0]
    assert a["ret"] == pytest.approx(0.2) and a["vs_spy"] == pytest.approx(0.18) and a["worst"] == pytest.approx(-0.1)
