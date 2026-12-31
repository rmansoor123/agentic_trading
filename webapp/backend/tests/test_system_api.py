import json

from fastapi.testclient import TestClient


def test_system_with_and_without_a_build(tmp_path):
    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    d = c.get("/api/system").json()
    assert d["available"] is False and len(d["rulebook"]["strategies"]) == 103
    (tmp_path / "system.json").write_text(json.dumps({"as_of": "2026-12-30", "book": [{"ticker": "A"}]}))
    d = c.get("/api/system").json()
    assert d["available"] and d["book"] == [{"ticker": "A"}] and d["rulebook"]["personas"][0]["key"] == "scalper"


def test_waves_with_and_without_a_build(tmp_path):
    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    assert c.get("/api/waves").json() == {"available": False}
    (tmp_path / "waves.json").write_text(json.dumps({"as_of": "2026-12-30", "stocks": []}))
    assert c.get("/api/waves").json() == {"available": True, "as_of": "2026-12-30", "stocks": []}


def test_strategy_signals_whole_and_for_one_stock(tmp_path):
    import pandas as pd

    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    assert c.get("/api/strategy-signals").json() == {"available": False}
    now = {"t": "A", "d": "2026-12-29", "entry": "2026-12-30", "new": False, "stop": None, "target": None, "out": "2027-01-30", "so_far": 0.01}
    d = {"as_of": "2026-12-30", "first": "2014-01-01", "stocks": {"A": {"p": 5}}, "market": [], "hypotheses": [],
         "rules": [{"n": 22, "side": "buy", "name": "x", "hold": 21, "record": {"grade": "inconclusive"}, "now": [now]}, {"n": 25, "side": "short", "name": "y", "hold": 20, "record": None, "now": []}]}
    (tmp_path / "strategy_signals.json").write_text(json.dumps(d))
    row = {"n": 22, "side": "buy", "ticker": "A", "d": "2020-01-31", "entry": "2020-02-03", "exit": "2020-03-04", "days": 21, "state": "closed", "r": 0.1, "ex": 0.02, "counted": True}
    pd.DataFrame([row, row | {"r": -0.05, "ex": -0.04}, row | {"ticker": "B"}]).to_parquet(tmp_path / "strategy_trades.parquet")
    assert c.get("/api/strategy-signals").json()["rules"][0]["now"] == [now]
    a = c.get("/api/strategy-signals", params={"ticker": " a "}).json()
    assert a["known"] and len(a["rows"]) == 1 and a["rows"][0]["now"] == now and a["rows"][0]["past"]["trades"] == 2 and a["rows"][0]["past"]["avg"] == 2.5 and a["rows"][0]["past"]["win"] == 50
    assert not c.get("/api/strategy-signals", params={"ticker": "ZZZ"}).json()["known"]
