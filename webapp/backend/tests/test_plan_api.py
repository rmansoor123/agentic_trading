import json

from fastapi.testclient import TestClient


def test_plan_joins_the_picks_with_the_market(tmp_path, monkeypatch):
    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    assert c.get("/api/plan").json() == {"available": False}
    ind = [{"name": n, "rank": r, "moves": {"6M": r}} for n, r in (("Low", 0.1), ("Top", 1.0), ("Mid", 0.5), ("None", None))]
    (tmp_path / "plan.json").write_text(json.dumps({"as_of": "2026-12-29", "trade_date": "2026-12-30", "buys": [], "shorts": []}))
    (tmp_path / "morning.json").write_text(json.dumps({"macro": {"score": 0.1, "label": "neutral", "stance": "s"}, "industries": {"industries": ind}}))
    (tmp_path / "themes.json").write_text(json.dumps({"now": [{"theme": "A", "above200": True, "m3": 0.2}, {"theme": "B", "above200": False, "m3": 0.9}]}))
    day = {"et_time": "09:45", "importance": "medium"}
    (tmp_path / "briefing.json").write_text(json.dumps({"economy": {"today": [], "week": [{**day, "et_date": "2026-12-30", "event": "PMI"}, {**day, "et_date": "2026-12-31", "event": "no"}]}}))
    d = c.get("/api/plan").json()
    assert [x["name"] for x in d["industries"]["strong"]] == ["Top", "Mid", "Low"] and d["industries"]["weak"][0] == {"name": "Low", "move": 0.1}
    assert d["themes"] == [{"name": "A", "move": 0.2}] and [e["event"] for e in d["economy"]] == ["PMI"] and d["macro"]["label"] == "neutral"
