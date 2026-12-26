import numpy as np
import pandas as pd
import pytest
from barstore.macro import board as K


def _s(vals, end="2026-12-24"):
    return pd.Series(np.asarray(vals, float), index=pd.bdate_range(end=end, periods=len(vals)).strftime("%Y-%m-%d"))


def test_moves_over_each_period():
    m = K.moves(_s(np.linspace(100, 200, 401)), "pct")
    assert m["moves"]["1D"] == pytest.approx(200 / 199.75 - 1) and m["moves"]["1Y"] == pytest.approx(200 / 137 - 1)
    assert m["range"] == 1.0 and m["moves"]["YTD"] is not None
    y = K.moves(_s([4.0] * 300 + [4.25]), "bp")
    assert y["moves"]["1D"] == pytest.approx(25) and y["moves"]["3M"] == pytest.approx(25)


def test_z_compares_with_the_days_before_the_move():
    rng = np.random.default_rng(0)
    r = rng.normal(0, 0.01, 400)
    r[-1] = 0.05
    m = K.moves(_s(100 * np.cumprod(1 + r)), "pct")
    assert 4 < m["z"]["1D"] < 6 and abs(m["z"]["3M"]) < 3


def test_short_history_gives_blanks_not_numbers():
    m = K.moves(_s(np.arange(1, 41)), "pct")
    assert m["moves"]["3M"] is None and m["z"]["1D"] is None and m["range"] is None


def test_board_gaps_weekends_stale_and_missing():
    raw = {"US10Y.GBOND": _s([5.0] * 300), "US2Y.GBOND": _s([4.0] * 299 + [4.5]), "VIX.INDX": _s([20.0] * 300, "2026-12-10"),
           "BTC-USD.CC": pd.concat([_s([100.0] * 300), pd.Series([1.0], index=["2026-12-20"])]), "SPY": _s([100.0] * 300)}
    b = K.build(raw, "2026-12-25", early=pd.Series({"SPY": 101.0}))
    row = {r["id"]: r for g in b["groups"] for r in g["rows"]}
    gap = row["US10Y.GBOND-US2Y.GBOND"]
    assert gap["level"] == pytest.approx(0.5) and gap["moves"]["1D"] == pytest.approx(-50)
    assert row["VIX.INDX"]["stale"] and not row["SPY"]["stale"] and row["BTC-USD.CC"]["moves"]["1M"] == 0
    assert row["SPY"]["now"] == pytest.approx(0.01) and row["BTC-USD.CC"]["now"] is None
    assert "Nasdaq 100" in b["missing"]


def test_unusual_lists_each_market_once():
    def r(name, **z):
        return {"id": name, "name": name, "unit": "pct", "worse_up": False, "stale": False, "z": {"1D": None, "5D": None, "1M": None, **z}, "moves": {"1D": .1, "5D": .1, "1M": .1}}
    u = K.unusual([{"name": "g", "rows": [r("a", **{"1D": 2.5, "5D": -3.0}), r("b", **{"1D": 1.9}), r("c"), r("QQQM", **{"1D": 5.0})]}])
    assert [(x["name"], x["period"]) for x in u] == [("a", "5D")]


def test_stored_values_survive_a_source_that_forgets_them(tmp_path):
    d = str(tmp_path)
    K.store(d, {"X": pd.Series([1.0, 2.0], index=["2026-12-22", "2026-12-23"])}, "t1")
    K.store(d, {"X": pd.Series([2.0, 3.0], index=["2026-12-23", "2026-12-24"])}, "t2")
    assert K.load(d)["X"].to_dict() == {"2026-12-22": 1.0, "2026-12-23": 2.0, "2026-12-24": 3.0}
    p = pd.read_parquet(tmp_path / "macro" / "markets.parquet")
    assert p["fetched_at"].tolist() == ["t1", "t1", "t2"]
