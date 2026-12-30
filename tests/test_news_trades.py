import pandas as pd
import pytest

from barstore import news_trades as NT, plan as P

SINCE = "2026-12-29T21:00:00"
CYBER = ["PANW", "CRWD", "FTNT", "ZS"]


def art(title, at="2026-12-30T10:00:00+00:00"):
    return {"date": at, "title": title, "link": "https://x"}


def info(rows):
    return pd.DataFrame([{"ticker": t, "name": t.title(), "industry": i} for t, i in rows]).set_index("ticker")


def test_a_group_needs_a_shared_move_beyond_the_market():
    g = NT.groups(pd.Series({t: "Software" for t in CYBER} | {"KO": "Drinks"}))
    assert g["Cybersecurity"] == CYBER and "Drinks" not in g
    gap = pd.Series({"PANW": 0.03, "CRWD": 0.04, "FTNT": 0.02, "ZS": 0.001})
    hit = NT.in_play(gap, 0.0, {"Cybersecurity": CYBER})
    assert hit[0]["side"] == 1 and hit[0]["stocks"] == ["CRWD", "PANW", "FTNT"] and hit[0]["middle"] == pytest.approx(0.025)
    assert NT.in_play(gap, 0.025, {"Cybersecurity": CYBER}) == []                # the whole market is up as much
    assert NT.in_play(-gap, 0.0, {"Cybersecurity": CYBER})[0]["side"] == -1
    assert NT.in_play(gap + 0.5, 0.0, {"Cybersecurity": CYBER}) == []            # not prices to believe


def test_the_story_is_shared_or_names_the_group():
    told = {"PANW": [art("Cybersecurity stocks rise after Google AI code breach"), art("Is Palo Alto a buy?")], "CRWD": [art("4 cybersecurity stocks to buy now")]}
    assert NT.story("Cybersecurity", told, SINCE)["title"].startswith("Cybersecurity stocks rise")
    assert NT.story("Cybersecurity", told, "2026-12-30T11:00:00") is None and NT.story("Cybersecurity", told, SINCE, "2026-12-30T09:00:00") is None
    assert NT.story("Bitcoin", {"COIN": [art("Tony G expands crypto holdings")]}, SINCE) is None      # one company's news, not the group's
    one = art("Senate passes the bill")
    assert NT.story("Drinks", {"KO": [one]}, SINCE) is None and NT.story("Drinks", {"KO": [one], "PEP": [one]}, SINCE) == one


def test_groups_with_a_story_come_first_then_single_stocks_on_both_sides():
    i = info([(t, "Software") for t in CYBER] + [("DRG", "Biotech"), ("BAD", "Shoes"), ("THIN", "Shoes"), ("MEH", "Shoes")])
    gap = pd.Series({"PANW": 0.03, "CRWD": 0.04, "FTNT": 0.02, "ZS": 0.02, "DRG": 0.12, "BAD": -0.08, "THIN": -0.2, "MEH": -0.05})
    dollars = pd.Series({"PANW": 9e6, "CRWD": 5e6, "FTNT": 3e6, "ZS": 1e6, "DRG": 1e6, "BAD": 1e6, "THIN": 1e3, "MEH": 1e6})
    arts = {"PANW": [art("Security shares jump after cyberattack")], "DRG": [art("DRG wins FDA approval")], "BAD": [art("BAD cuts full-year guidance")], "THIN": [art("THIN cuts guidance")], "MEH": [art("MEH opens a store")]}
    buys, left = NT.choose(1, gap, 0.0, dollars, i, lambda t: arts.get(t, []), SINCE)
    assert [(c["kind"], c["title"]) for c in buys] == [("group", "Cybersecurity"), ("stock", "Drg")] and buys[0]["stocks"] == ["PANW", "CRWD", "FTNT"] and left == []
    shorts, _ = NT.choose(-1, gap, 0.0, dollars, i, lambda t: arts.get(t, []), SINCE)
    assert [c["stocks"] for c in shorts] == [["BAD"]]                             # too thin, or no solid news: not a trade
    buys, left = NT.choose(1, gap, 0.0, dollars, i, lambda t: [], SINCE)
    assert buys == [] and left[0]["why"] == "no story found"


def test_a_news_trade_is_over_at_the_same_days_close():
    def bars(rows):
        return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close"]).set_index("date")
    log = pd.DataFrame([{"as_of": "2026-12-29", "side": s, "ticker": t, "name": t, "source": "Cybersecurity", "stop": stop, "target": None} for s, t, stop in (("buy", "A", -0.05), ("short", "B", 0.05))])
    spy = bars([("2026-12-29", 100, 100, 100, 100), ("2026-12-30", 100, 101, 98, 99), ("2026-12-31", 99, 99, 99, 99)])
    a = bars([("2026-12-30", 10, 10.6, 9.9, 10.5), ("2026-12-31", 20, 20, 20, 20)])
    b = bars([("2026-12-30", 10, 11, 9.8, 9.9)])
    x, y = P.trades(log, {"A": a, "B": b}, spy, {"buy": 1, "short": 1})
    assert x["status"] == "closed" and x["ret"] == pytest.approx(0.05) and x["vs_spy"] == pytest.approx(0.06)
    assert y["how"] == "stop" and y["ret"] == pytest.approx(-0.05)
