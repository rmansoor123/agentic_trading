import json
import os

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from book_service import BookService


def _write(d):
    b = os.path.join(d, "book")
    os.makedirs(b)
    rows = []
    for day in ("2026-12-16", "2026-12-17"):
        for var in ("sector_neutral", "unconstrained"):
            for t, side, w, sc in [("AAA", "long", 0.5, 0.4), ("BBB", "long", 0.5, 0.2),
                                   ("CCC", "short", -1.0, -0.3), ("SPY", "hedge", 0.1, np.nan)]:
                rows.append({"as_of": day, "universe": "all", "variant": var, "ticker": t,
                             "side": side, "weight": w, "sector": "A", "beta": 1.0, "score": sc})
    pd.DataFrame(rows).to_parquet(os.path.join(b, "journal.parquet"))
    pd.DataFrame({"as_of": ["2026-12-16"], "universe": "all", "variant": "sector_neutral",
                  "long": [0.01], "short": [0.002], "hedge": [0.0], "total": [0.012],
                  "spy": [0.005], "n_long": [2], "n_short": [1]}).to_parquet(os.path.join(b, "track.parquet"))
    pd.DataFrame({"as_of": ["2026-12-16"], "recorded_at": ["2026-12-16T22:00:00+00:00"], "basis": ["written"]}).to_parquet(os.path.join(b, "recorded.parquet"))
    with open(os.path.join(b, "live_meta.json"), "w") as f:
        json.dump({"as_of": "2026-12-17", "status": "Candidate — on probation", "replay": "2026-12-18",
                   "signals": {"all": ["reversal_1d"]},
                   "replay_test": {"all:sector_neutral": {"sharpe": 1.59}}}, f)


def test_book_serves_latest_day_and_live_record(tmp_path):
    d = str(tmp_path)
    _write(d)
    out = BookService(d).book("all", "sector_neutral")
    assert out["as_of"] == "2026-12-17" and out["status"].startswith("Candidate")
    assert [r["ticker"] for r in out["long"]] == ["AAA", "BBB"]
    assert [r["ticker"] for r in out["short"]] == ["CCC"]
    assert out["hedge"] == 0.1 and out["replay_test"]["sharpe"] == 1.59
    assert out["live"]["days"] == 1 and abs(out["live"]["cumulative"] - 0.012) < 1e-12
    assert abs(out["daily"][0]["spy_cum"] - 0.005) < 1e-12
    assert BookService(d).book("all", "unconstrained")["live"]["days"] == 0


def test_a_book_without_a_time_in_time_does_not_count(tmp_path):
    d = str(tmp_path)
    _write(d)
    os.remove(os.path.join(d, "book", "recorded.parquet"))
    live = BookService(d).book("all", "sector_neutral")["live"]
    assert live["days"] == 0 and live["not_counted"] == 1


def test_book_endpoint_handles_missing_files(tmp_path):
    from app import create_app
    c = TestClient(create_app(str(tmp_path)))
    r = c.get("/api/book?variant=sector_neutral")
    assert r.status_code == 200 and r.json()["long"] == [] and r.json()["live"]["days"] == 0
    assert c.get("/api/book?variant=bogus").status_code == 422
