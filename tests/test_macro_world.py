import datetime as dt

import numpy as np
import pandas as pd
import pytest
from barstore.macro import world as G

T = "2026-12-28T06:00:00+00:00"


def _h(vals, end="2026-12-24"):
    return pd.DataFrame({"date": pd.bdate_range(end=end, periods=len(vals)).strftime("%Y-%m-%d"), "value": vals})


def _a(title, source="CNBC", at=T):
    return {"title": title, "source": source, "at": at, "link": f"https://x/{title}"}


def test_moves_count_weekdays_and_use_todays_quote():
    h = pd.concat([_h(np.full(300, 100.0)), pd.DataFrame({"date": ["2026-12-20"], "value": [50.0]})])      # a Sunday
    q = {"price": 102.0, "change": 0.02, "time": int(dt.datetime(2026, 12, 28, 13, tzinfo=dt.timezone.utc).timestamp())}
    r = G.pair_row("USDJPY", h, q, "2026-12-28")
    assert r["day"] == pytest.approx(0.02) and r["month"] == pytest.approx(0.02) and r["date"] == "2026-12-28"
    assert r["reading"] == "US dollar stronger" and r["pair"] == "USD/JPY"
    assert G.pair_row("USDJPY", h, None, "2026-12-28")["reading"] == "little changed"


def test_the_dollar_side_is_read_the_right_way_round():
    rows = [G.pair_row("EURUSD", _h([1.0] * 299 + [0.9]), None, "2026-12-24"), G.pair_row("USDJPY", _h([100.0] * 299 + [125.0]), None, "2026-12-24"),
            G.pair_row("USDCAD", _h([1.5] * 299 + [1.2]), None, "2026-12-24"), G.pair_row("EURJPY", _h([100.0] * 300), None, "2026-12-24")]
    s = G.fx_summary(rows)["month"]
    assert (s["dollar_up"], s["dollar_down"], s["of"]) == (2, 1, 3)
    assert s["best"] == "Canadian dollar" and s["best_move"] == pytest.approx(0.25)
    assert s["worst"] == "Japanese yen" and s["worst_move"] == pytest.approx(-0.2)


def test_headlines_reach_their_countries_and_noise_does_not():
    n = G.country_news([_a("Japan’s Record Budget Could Deepen Fiscal Concerns"), _a("Imperial Shares Jump as Japan Tobacco Takeover Nears", "WSJ"), _a("U.S., China Extend Trade Truce to July"),
                        _a("Growth beats forecasts as exports surge", "Economic Times"), _a("Russia launches missile attack on Kyiv"),
                        _a("South Korea's 'divorce of the century' closes"), _a("Top 5 stocks as Nifty dips", "Economic Times"),
                        _a("US stocks rise on trade optimism", "Economic Times"), _a("Opinion | The Yen and a Year to Remember", "WSJ"),
                        _a("China exports fall", at="2026-12-01T00:00:00+00:00")], since="2026-12-24")
    got = {c: [x["title"] for x in v] for c, v in n.items() if v}
    assert set(got) == {"JP", "CN", "IN", "RU"} and got["CN"] == ["U.S., China Extend Trade Truce to July"]


def test_one_story_is_listed_once_a_country():
    n = G.country_news([_a("China warns of chaos over US chip export law"), _a("China warns of supply chain chaos over chip export control law", "BBC")], since="2026-12-24")
    assert len(n["CN"]) == 1


def test_calendar_splits_released_from_due():
    e = pd.DataFrame([["2026-12-28 01:00:00", "PMI", "high", 49.5, 49.4, 49.0, ""], ["2026-12-31 01:00:00", "GDP", "medium", np.nan, 1.0, 2.0, "%"],
                      ["2026-12-28 02:00:00", "Tiny", "low", 1, 1, 1, ""]], columns=["date", "event", "importance", "actual", "estimate", "previous", "unit"])
    c = G.country_events(e, pd.Timestamp(T))
    assert [x["event"] for x in c["released"]] == ["PMI"] and [x["event"] for x in c["next"]] == ["GDP"]
    assert c["next"][0]["actual"] is None
    assert G.country_events(e.iloc[:0], pd.Timestamp(T)) == {"released": [], "next": []}
