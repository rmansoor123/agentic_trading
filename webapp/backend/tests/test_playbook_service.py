import json
import os

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from playbook_service import PlaybookService


def _book(d):
    rows = []
    for t, side, src, kind, b, conv, large in [
            ("AAA", "long", "legacy", "setup", 2, 60, True),
            ("BBB", "long", "legacy", "setup", 2, 80, False),
            ("CCC", "short", "lab", "tested", 2, 75, False),
            ("DDD", "short", "lab_large", "tested", 3, 55, True)]:
        rows.append({"as_of": "2026-12-16", "ticker": t, "side": side, "source": src,
                     "kind": kind, "bucket": b, "conviction": conv, "strength": 0.5,
                     "tier": "High" if conv >= 70 else "Medium", "large_cap": large,
                     "signals": "", "disagree": "[]",
                     "conviction_parts": json.dumps({"evidence": 20}), "record_mean": np.nan})
    pd.DataFrame(rows).to_parquet(os.path.join(d, "playbook.parquet"))


def test_leads_are_sorted_by_conviction_and_filtered_by_universe(tmp_path):
    d = str(tmp_path)
    _book(d)
    s = PlaybookService(d)
    out = s.leads("long")
    assert [x["ticker"] for x in out["leads"]] == ["BBB", "AAA"]
    assert out["leads"][0]["conviction_parts"] == {"evidence": 20}
    assert out["leads"][0]["kind_label"] == "Setup"
    assert [x["ticker"] for x in s.leads("long", universe="large")["leads"]] == ["AAA"]
    assert [x["ticker"] for x in s.leads("short")["leads"]] == ["CCC"]
    assert [x["ticker"] for x in s.leads("short", universe="large")["leads"]] == ["DDD"]
    b = {x["id"]: x for x in s.buckets("long")}
    assert b[2]["lead_count"] == 2 and b[2]["kinds"] == {"setup": 2} and b[2]["high"] == 1


def test_track_reports_scored_leads_by_tier(tmp_path):
    d = str(tmp_path)
    pd.DataFrame({"as_of": ["2026-12-16"] * 3, "tier": ["High", "Low", "Unscored"],
                  "direction": "long", "excess_1d": [0.01, -0.01, 0.5],
                  "excess_3d": np.nan, "excess_5d": np.nan, "excess_10d": np.nan,
                  "excess_hold": np.nan, "r_multiple": np.nan}
                 ).to_parquet(os.path.join(d, "lead_outcomes.parquet"))
    t = PlaybookService(d).track()
    assert t["scored"] == 2 and [r["tier"] for r in t["rows"]] == ["High", "Low"]


def test_missing_files_are_empty(tmp_path):
    s = PlaybookService(str(tmp_path))
    assert s.leads("long")["total"] == 0 and s.track()["rows"] == []


def test_routes(tmp_path):
    from app import create_app
    d = str(tmp_path)
    _book(d)
    c = TestClient(create_app(d))
    assert c.get("/api/playbook", params={"side": "long"}).json()["total"] == 2
    assert c.get("/api/playbook/buckets", params={"side": "short", "universe": "large"}).status_code == 200
    assert c.get("/api/playbook/track").status_code == 200
    assert c.get("/api/playbook", params={"side": "up"}).status_code == 422
