"""The audit export: every page is in it, failures are said, nothing personal or secret leaves, and no snapshot is ever changed."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

import export_audit as X
from barstore.audit import clean as CL, pages as PG, write as WR
from barstore.market_calendar import ET

ROOT = Path(__file__).resolve().parents[1]
WEB, APP = ROOT / "webapp/frontend/src", (ROOT / "webapp/backend/app.py").read_text()
NOW = dt.datetime(2027, 1, 2, 9, 30, tzinfo=ET)


def test_every_page_of_the_app_is_in_the_inventory():
    routes = {"" if a else b for a, b in re.findall(r"<Route (index)?(?:path=\"([a-z]+)\")? element=\{<(?!Layout)", (WEB / "App.tsx").read_text())}
    assert len(routes) >= 29 and routes == {p.route for p in PG.PAGES}


@pytest.mark.parametrize("file, start, route", [("pages/System.tsx", "const TABS", "system"), ("pages/Journal.tsx", "const TABS", "journal"), ("pages/Spy.tsx", "const TABS", "spy"), ("components/Opportunities.tsx", "const TABS", "horizons"), ("pages/Strategies.tsx", "[['lab'", "strategies"), ("pages/Horizons.tsx", "[['ranked'", "horizons"), ("pages/Library.tsx", "const TABS", "library")])
def test_every_tab_is_in_the_inventory(file, start, route):
    text = (WEB / file).read_text()
    line = text[text.index(start):].split("\n")[0]
    pairs = re.findall(r"\['[a-z]+', '([^']+)'\]", line)
    labels = pairs or re.findall(r"'([^']+)'", line)
    have = {p.tab for p in PG.PAGES if p.route == route}
    inside = {"Ranked opportunities", "Every strategy by page"}                       # a tab that only holds further tabs
    assert labels and set(labels) - inside <= have, set(labels) - have


def test_every_address_is_read_or_has_a_reason():
    there = set(re.findall(r'@app\.get\("([^"]+)"\)', APP))
    read = {a.split("?")[0] for p in PG.PAGES for a, _ in p.reads}
    assert read <= there, read - there
    assert there == {a for a in read} | set(PG.NOT_READ) and not read & set(PG.NOT_READ), there ^ (read | set(PG.NOT_READ))


def answers(**bad):
    def get(a):
        k = a.split("?")[0]
        if k in bad:
            raise bad[k]
        if k == "/api/ideas":
            return [{"ticker": "MINE", "bucket": "Core positions", "note": "private"}]
        if k == "/api/ideas/scorecard":
            return {"ideas": 1, "buckets": ["All buckets", "Core positions"], "rows": [{"bucket": "All buckets", "n": 1}, {"bucket": "Core positions", "n": 1}]}
        if k == "/api/briefing":
            return {"available": True, "watchlist": [{"ticker": "MINE"}], "schwab_login_days": 4.6, "ideas": []}
        if k == "/api/intraday/status":
            return {"running": False, "watchlist": ["MINE"], "saved_watchlist": ["MINE"], "prices": {"MINE": 1}}
        if k == "/api/plan":
            return {"available": True, "buys": [{"ticker": "AAA", "close": 1.0, "source": "Dip buy", "hold": 10}], "shorts": []}
        if k == "/api/jobs":
            return {"jobs": [{"job": "x", "detail": "saved to /Users/somebody/x by me@example.com"}], "api_key": "abc", "refresh_token": "def"}
        if k == "/api/themes":
            return {"available": False}
        return {"available": True, "rows": [{"a": 1}, {"a": 2}], "line": list(range(100))}
    return get


def run(tmp_path, now=NOW, **bad):
    (tmp_path / "data").mkdir(exist_ok=True)
    return X.main(str(tmp_path / "data"), tmp_path / "out", now=now, get=answers(**bad))


def test_the_whole_folder(tmp_path):
    d = run(tmp_path)
    assert d == tmp_path.resolve() / "out/2027-01-02/093000-market-closed"
    assert all((d / f).exists() for f in WR.FILES) and len(list((d / "module_outputs").iterdir())) == len(PG.PAGES)
    m = json.loads((d / "manifest.json").read_text())
    assert m["expected"] == m["captured"] + m["empty"] + m["failed"] == len(PG.PAGES)
    assert set(m["files"]) == {str(f.relative_to(d)) for f in d.rglob("*") if f.is_file()} - {"manifest.json"}
    assert m["problems"]                                                                            # no register here: it is said
    assert next(i for i in m["inventory"] if i["page"] == "Themes")["state"] == WR.EMPTY


def test_a_failed_page_is_named_everywhere(tmp_path):
    d = run(tmp_path, **{"/api/movers": RuntimeError("HTTP 500"), "/api/scorecard": X.Refused("disabled on the full dataset")})
    m = {(i["page"], i["tab"]): i for i in json.loads((d / "manifest.json").read_text())["inventory"]}
    assert m[("News movers", None)]["state"] == WR.FAILED and "HTTP 500" in m[("News movers", None)]["why"]
    assert all("HTTP 500" in (d / f).read_text() for f in ("README.md", "platform_summary.md", "platform_output_complete.md", "module_outputs/news-movers.json"))
    assert m[("Scorecard", None)]["state"] == WR.CAPTURED and "disabled" in m[("Scorecard", None)]["why"]


def test_nothing_personal_or_secret_leaves(tmp_path):
    d = run(tmp_path)
    text = "\n".join(f.read_text() for f in d.rglob("*") if f.is_file())
    for x in ("MINE", "Core positions", "private", "somebody", "me@example.com", '"abc"', '"def"', "4.6"):
        assert x not in text, x
    assert CL.scan(text) == []


def test_a_finished_file_with_a_secret_stops_the_export(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "settings_values", lambda: ("supersecretvalue",))
    monkeypatch.setattr(CL, "special", lambda a, x: {"x": "supersecretvalue"})
    with pytest.raises(SystemExit):
        run(tmp_path)
    assert not [f for f in (tmp_path / "out").rglob("*") if f.is_file()]


def test_a_snapshot_is_never_changed(tmp_path):
    d = run(tmp_path)
    was = {f: f.read_bytes() for f in d.rglob("*") if f.is_file()}
    with pytest.raises(FileExistsError):
        run(tmp_path)
    assert was == {f: f.read_bytes() for f in d.rglob("*") if f.is_file()}
    assert run(tmp_path, now=NOW + dt.timedelta(seconds=1)) != d


def test_never_into_the_public_project(tmp_path):
    for t in (ROOT, ROOT / "audit_exports"):
        with pytest.raises(SystemExit):
            X.main(str(tmp_path), t, now=NOW, get=answers())


def test_long_series_become_four_numbers():
    assert CL.clean({"c": [float(i) for i in range(50)]}) == {"c": {"series_points": 50, "first": 0.0, "last": 49.0, "low": 0.0, "high": 49.0}}
    assert CL.clean([["2026-01-01", 1.0]] * 40)["series_points"] == 40 and CL.clean([1, 2, 3]) == [1, 2, 3]
    assert CL.clean(float("nan")) is None


def test_the_export_only_reads():
    text = (ROOT / "scripts/export_audit.py").read_text()
    assert 'method="GET"' in text and not re.search(r"c\.(post|put|delete|patch)\(|POST|requests\.", text)
