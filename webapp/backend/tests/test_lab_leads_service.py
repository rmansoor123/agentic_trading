# webapp/backend/tests/test_lab_leads_service.py
import json
import os

import pandas as pd
from fastapi.testclient import TestClient

from barstore.lab.lab_leads import LAB_LEAD_COLUMNS
from lab_leads_service import LabLeadsService


def _seed(d):
    os.makedirs(os.path.join(d, "lab"), exist_ok=True)
    pd.DataFrame([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True]],
                 columns=["signal", "family", "column", "orientation", "bucket", "side", "t",
                          "passed"]).to_parquet(os.path.join(d, "lab", "results.parquet"))
    row = {c: None for c in LAB_LEAD_COLUMNS}
    row.update(as_of="2026-12-04", bucket=2, ticker="AAA", side="short", direction="short",
               strength=0.97, entry=100.0, stop=102.0, target=94.0, rr=3.0,
               signals=json.dumps([{"signal": "reversal_1d", "family": "price_volume",
                                    "percentile": 0.01}]),
               disagree=json.dumps([]), lab_version="2026-12-03:abcd1234", source="lab")
    pd.DataFrame([row], columns=LAB_LEAD_COLUMNS).to_parquet(
        os.path.join(d, "lab_leads.parquet"))


def test_buckets_report_live_signals_and_the_empty_state(tmp_path):
    _seed(str(tmp_path))
    b = {x["id"]: x for x in LabLeadsService(str(tmp_path)).buckets("short")}
    assert b[2]["lead_count"] == 1 and b[2]["live_signals"][0]["name"] == "reversal_1d"
    assert b[3]["lead_count"] == 0 and b[3]["note"] == "No validated signal yet"
    long_b = {x["id"]: x for x in LabLeadsService(str(tmp_path)).buckets("long")}
    assert long_b[2]["note"] == "No validated signal yet"


def test_leads_filter_by_bucket_and_side_and_parse_json(tmp_path):
    _seed(str(tmp_path))
    out = LabLeadsService(str(tmp_path)).leads(bucket=2, side="short")
    assert out["total"] == 1 and out["side"] == "short"
    lead = out["leads"][0]
    assert lead["signals"][0]["signal"] == "reversal_1d" and lead["disagree"] == []
    assert out["lab_version"] == "2026-12-03:abcd1234"
    assert LabLeadsService(str(tmp_path)).leads(bucket=2, side="long")["total"] == 0


def test_missing_files_are_empty_not_errors(tmp_path):
    s = LabLeadsService(str(tmp_path))
    assert s.leads(bucket=2, side="short")["total"] == 0
    assert all(b["lead_count"] == 0 for b in s.buckets("long"))


def test_routes(tmp_path):
    from app import create_app
    _seed(str(tmp_path))
    client = TestClient(create_app(str(tmp_path)))
    r = client.get("/api/leads/lab", params={"bucket": 2, "side": "short"})
    assert r.status_code == 200 and r.json()["total"] == 1
    assert client.get("/api/lab/buckets", params={"side": "long"}).status_code == 200
    assert client.get("/api/leads/lab", params={"side": "sideways"}).status_code == 422


def _sidecar(d, version, live):
    with open(os.path.join(d, "lab_leads_meta.json"), "w") as f:
        json.dump({"as_of": "2026-12-04", "lab_version": version, "live": live}, f)


def test_buckets_use_the_sidecar_live_set_not_newer_results(tmp_path):
    d = str(tmp_path)
    _seed(d)
    _sidecar(d, "2026-11-26:00000000",
             {"2:short": [{"name": "older_signal", "family": "price_volume", "t": 3.1}],
              "2:long": []})
    s = LabLeadsService(d)
    b = {x["id"]: x for x in s.buckets("short")}
    assert [x["name"] for x in b[2]["live_signals"]] == ["older_signal"]
    out = s.leads(bucket=2, side="short")
    assert out["results_changed"] is True


def test_results_unchanged_when_sidecar_matches_results(tmp_path):
    from barstore.lab.live import lab_version, latest_run_date
    d = str(tmp_path)
    _seed(d)
    res = pd.read_parquet(os.path.join(d, "lab", "results.parquet"))
    _sidecar(d, lab_version(res, latest_run_date(os.path.join(d, "lab"))),
             {"2:short": [{"name": "reversal_1d", "family": "price_volume", "t": 5.0}]})
    out = LabLeadsService(d).leads(bucket=2, side="short")
    assert out["results_changed"] is False


def test_top_n_zero_is_rejected(tmp_path):
    from app import create_app
    _seed(str(tmp_path))
    client = TestClient(create_app(str(tmp_path)))
    assert client.get("/api/leads/lab", params={"side": "short", "top_n": 0}).status_code == 422
    assert client.get("/api/leads/lab",
                      params={"side": "short", "top_n": 501}).status_code == 422


def test_large_universe_reads_its_own_files(tmp_path):
    from app import create_app
    d = str(tmp_path)
    _seed(d)
    os.makedirs(os.path.join(d, "lab_large"), exist_ok=True)
    pd.DataFrame([["reversal_5d", "price_volume", "ret_5d", -1, 3, "short", 4.0, True]],
                 columns=["signal", "family", "column", "orientation", "bucket", "side", "t",
                          "passed"]).to_parquet(os.path.join(d, "lab_large", "results.parquet"))
    lead = pd.read_parquet(os.path.join(d, "lab_leads.parquet")).assign(
        bucket=3, ticker="BIG", source="lab_large")
    lead.to_parquet(os.path.join(d, "lab_leads_large.parquet"))
    large = LabLeadsService(d, "large")
    out = large.leads(bucket=None, side="short")
    assert out["universe"] == "large" and [x["ticker"] for x in out["leads"]] == ["BIG"]
    b = {x["id"]: x for x in large.buckets("short")}
    assert b[3]["live_signals"][0]["name"] == "reversal_5d" and b[2]["live_signals"] == []
    client = TestClient(create_app(d))
    r = client.get("/api/leads/lab", params={"side": "short", "universe": "large"})
    assert r.json()["leads"][0]["ticker"] == "BIG"
    assert client.get("/api/leads/lab", params={"side": "short"}).json()["leads"][0]["ticker"] == "AAA"
    assert client.get("/api/lab/buckets",
                      params={"side": "short", "universe": "mid"}).status_code == 422
