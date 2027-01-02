"""The opportunity board and the engine study: absent files are said to be absent, present ones come with their evidence."""
import json

from fastapi.testclient import TestClient

from app import create_app


def test_board_without_a_file_says_so(tmp_path):
    assert TestClient(create_app(data_dir=str(tmp_path))).get("/api/board").json() == {"available": False}


def test_board_comes_with_the_evidence_of_its_categories(tmp_path):
    (tmp_path / "opportunity").mkdir()
    (tmp_path / "opportunity/board.json").write_text(json.dumps({"as_of": "2026-12-31", "rows": []}))
    d = TestClient(create_app(data_dir=str(tmp_path))).get("/api/board").json()
    assert d["available"] and d["as_of"] == "2026-12-31" and len(d["evidence"]) == 24
    assert not any(v["proven"] for v in d["evidence"].values())              # nothing is validated by the study


def test_trade_lab(tmp_path):
    c = TestClient(create_app(data_dir=str(tmp_path)))
    d = c.get("/api/lab/trades").json()
    assert d["available"] and len(d["hypotheses"]) == 16 and len(d["evidence"]) == 24 and set(d["use"]) == {f"{s}|{h}" for s in ("buy", "short") for h in (5, 10, 21, 42, 63)}
    for k, e in d["evidence"].items():                                       # the evidence names the strategy it is about
        kind, side, h = k.split("|")
        assert e["strategy"].startswith(f"{kind}.{side}.{h}.")
    g = c.get("/api/lab/trades/groups?h=63&side=buy").json()
    assert "momentum" in {k.split("|")[0] for k in g["cells"]} and all(len(v) == len(g["fields"]) for v in g["cells"].values())
    assert c.get("/api/lab/trades/groups?h=7&side=buy").status_code == 404 and c.get("/api/lab/trades/groups?h=63&side=../x").status_code == 404


def test_regime_lab(tmp_path):
    d = TestClient(create_app(data_dir=str(tmp_path))).get("/api/lab/regimes").json()
    assert d["available"] and len(d["verdicts"]) == 16 and len(d["cells"]) == 24 and set(d["waves"]) == {"5", "10", "21", "42", "63"}


def test_portfolio_lab(tmp_path):
    d = TestClient(create_app(data_dir=str(tmp_path))).get("/api/lab/portfolio").json()
    assert d["available"] and len(d["verdicts"]) == 13 and {"baseline", "volatility-adjusted", "risk-constrained"} <= set(d["accounts"]) and set(d["fixed"]) == {"5", "10", "21", "42", "63"}
    for x in d["explain"].values():                                          # the parts of every result add up to it
        for p in ("early", "late"):
            assert abs(sum(x[p]["parts"].values()) - x[p]["all"]) < 6e-4


def test_the_shipped_evidence_belongs_to_the_plans_in_use():
    """If a number of a plan changes, its past results are no longer about it, and every class would fall to research: the study must be run again."""
    from barstore.trade import rules as R, study
    s = study.shipped()
    for k, e in s["evidence"].items():
        kind, side, h = k.split("|")
        n = s["use"][f"{side}|{h}"]
        assert e["strategy"] == R.strategy(kind, side, int(h), R.USUAL if n == "usual plan" else R.plan(n))


def test_engine_study(tmp_path):
    r = TestClient(create_app(data_dir=str(tmp_path))).get("/api/lab/engines")
    assert r.status_code == 200 and len(r.json()["claims"]) == 12
