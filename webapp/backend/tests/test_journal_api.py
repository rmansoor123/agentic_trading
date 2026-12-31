import json

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from barstore.opportunity import features as F, outcomes as O


def test_nothing_built_yet(tmp_path):
    import app as web
    c = TestClient(web.create_app(str(tmp_path)))
    for u in ("journal", "big-moves", "stock-day?ticker=A&day=2024-01-02"):
        assert c.get(f"/api/{u}").json() == {"available": False}
    assert c.get("/api/stock-day?ticker=A&day=soon").status_code == 400


def test_built(tmp_path):
    import app as web
    root = tmp_path / "opportunity"
    for d in ("features", "outcomes"):
        (root / d).mkdir(parents=True)
    (root / "journal.json").write_text(json.dumps({"as_of": "2026-12-30", "rows": []}))
    (root / "meta.json").write_text(json.dumps({"rows": 1}))
    pd.DataFrame([{"sid": "A.2020-01-02", "ticker": "A", "date": "2024-01-02", "sector": None, "industry": "x", **{k: np.inf if k == "sales_g" else 1.5 for k in F.WHAT}}]).to_parquet(root / "features/2024.parquet")
    pd.DataFrame([{"sid": "A.2020-01-02", "ticker": "A", "date": "2024-01-02", "seen": 3, "entry_gap": np.nan, **{f"{k}_{h}": 0.1 for h in O.HORIZONS for k in ("ret", "mfe", "mae", "vol", "path", "above", "mkt", "avg", "sec", "ind")},
                   **{f"state_{h}": O.OK if h < 5 else O.PENDING for h in O.HORIZONS}, **{f"up_{k}": 2 if k == 5 else 0 for k in O.UP}, **{f"dn_{k}": 0 for k in O.DOWN}}]).to_parquet(root / "outcomes/2024.parquet")
    pd.DataFrame([{"ticker": "A", "date": "2024-01-02", "year": 2024, "side": "rise", "industry": None, "ret_63": 1.0, "sales_g": np.inf}]).to_parquet(root / "episodes.parquet")
    c = TestClient(web.create_app(str(tmp_path)))
    j = c.get("/api/journal").json()
    assert j["available"] and j["odds"]["all"]["rows"] > 1e6
    b = c.get("/api/big-moves?year=1999").json()
    assert b["year"] == 2024 and b["rows"][0]["sales_g"] is None and b["study"]["sides"]["short"]["profile"] == []
    s = c.get("/api/stock-day?ticker=a&day=2024-01-02").json()
    assert s["horizons"][0] == {"h": 1, "ret": 0.1, "mkt": 0.1, "sec": 0.1, "ind": 0.1, "mfe": 0.1, "mae": 0.1, "vol": 0.1, "path": 0.1, "state": "clean", "ok": True} and not s["horizons"][-1]["ok"]
    assert s["reached"]["up"]["5"] == 2 and s["reached"]["up"]["10"] is None and s["known"]["sales_g"] is None and s["known"]["price"] == 1.5
