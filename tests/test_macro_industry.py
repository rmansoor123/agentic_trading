import datetime as dt

import numpy as np
import pandas as pd
import pytest
from barstore.macro import industry as I

DAYS = pd.bdate_range(end="2026-12-24", periods=400).strftime("%Y-%m-%d")


def _ind(drifts, level="industry", n=6):
    noise = np.random.default_rng(1).normal(0, 0.002, len(DAYS))
    return pd.concat([pd.DataFrame({"level": level, "group": g, "date": DAYS, "n": n, "breadth_50": 0.5, "index_ew": np.cumprod(1 + d + noise), "index_cw": np.cumprod(1 + d + noise)})
                      for g, d in drifts.items()], ignore_index=True)


def _stocks():
    r = [dict(ticker=f"{g}{i}", name=f"{g} {i} - Common Stock", sector="S", industry=g, market_cap=3e9 if i else 1e9, close=100.0, ma200=90.0, ret_1d=.01, ret_5d=.02, mom_21=.03, mom_63=i / 100)
         for g in "ABCDE" for i in range(6)]
    return pd.DataFrame(r).set_index("ticker")


def _run(sign=1, early=None):
    ind = pd.concat([_ind({g: sign * 0.001 + k * 0.0003 for k, g in enumerate("ABCDE")}), _ind({"Energy": 0.001}, "sector", 30), _ind({"Tiny": 0.01}, n=3)])
    return I.assess(ind, _stocks(), pd.DataFrame({"XLE": np.linspace(50, 100, len(DAYS))}, index=DAYS), early if early is not None else pd.Series(dtype=float), "2026-12-24")


def test_strongest_and_weakest_fifth_and_the_tide():
    out = _run()
    assert [r["id"] for r in out["industries"]] == list("EDCBA")                       # Tiny has too few stocks
    assert {r["id"]: r["side"] for r in out["industries"]} == {"E": "strong", "D": None, "C": None, "B": None, "A": "weak"}
    assert out["tilt"] and out["rising"] == 5 and [(s["name"], s["fund"]) for s in out["sectors"]] == [("Energy", "XLE")]
    assert not _run(sign=-3)["tilt"]


def test_stocks_inside_an_industry():
    a = _run()["industries"][-1]
    assert [s["ticker"] for s in a["best"]] == ["A5", "A4"] and [s["ticker"] for s in a["worst"]] == ["A1", "A2"]     # A0 is under $2B
    assert a["best"][0]["name"] == "A 5" and a["best"][0]["above_200"] and a["best"][0]["now"] is None


def test_early_move_needs_three_stocks():
    out = _run(early=pd.Series({"A1": 110.0, "A2": 100.0, "A3": 100.0, "B1": 150.0, "XLE": 101.0}))
    got = {r["id"]: r["now"] for r in out["industries"]}
    assert got["A"] == pytest.approx(0.1 / 3) and got["B"] is None and out["sectors"][0]["now"] == pytest.approx(0.01)


def test_old_indexes_are_refused():
    with pytest.raises(RuntimeError):
        I.assess(_ind({"A": 0.001}), _stocks(), pd.DataFrame(), pd.Series(dtype=float), "2026-12-28")


def test_news_filters():
    def a(title, source="CNBC", at="2026-12-24T12:00:00+00:00"):
        return {"title": title, "source": source, "at": at, "link": "https://x/" + title}
    n = I.news({"Energy": [a("Crude oil jumps as OPEC holds output"), a("UAE sheikh gives up stake in crypto bank"), a("Rig crews strike in Norway", "OilPrice"),
                           a("OPEC holds output, crude oil jumps"), a("Oil slides", at="2026-12-01T00:00:00+00:00"), a("Jim Cramer likes these oil stocks")]},
               dt.datetime(2026, 12, 25, 12, tzinfo=dt.timezone.utc))
    assert sorted(x["title"] for x in n["Energy"]) == ["Crude oil jumps as OPEC holds output", "Rig crews strike in Norway"]
