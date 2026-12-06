# tests/test_precompute_lab_leads.py
import os

import pandas as pd

import precompute_lab_leads as pl
from barstore.lab.lab_leads import LAB_LEAD_COLUMNS
from demo_data import generate_demo_store


def _results(rows):
    cols = ["signal", "family", "column", "orientation", "bucket", "side", "t", "passed"]
    return pd.DataFrame(rows, columns=cols)


def _store(tmp_path, results=None):
    d = str(tmp_path / "data")
    generate_demo_store(d, seed=4, years=2)
    if results is not None:
        os.makedirs(os.path.join(d, "lab", "runs"), exist_ok=True)
        results.to_parquet(os.path.join(d, "lab", "results.parquet"), index=False)
        with open(os.path.join(d, "lab", "runs", "2026-12-03.md"), "w") as f:
            f.write("x")
    return d


def test_no_results_writes_an_empty_file(tmp_path):
    d = _store(tmp_path)
    out = pl.run(d, progress=lambda *a: None)
    assert out.empty
    got = pd.read_parquet(os.path.join(d, "lab_leads.parquet"))
    assert list(got.columns) == LAB_LEAD_COLUMNS


def test_builds_short_leads_from_live_price_signals(tmp_path, monkeypatch):
    res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
                    ["low_beta", "price_volume", "beta", -1, 3, "long", 2.0, False]])
    d = _store(tmp_path, res)
    monkeypatch.setattr(pl, "MIN_PRICE", 1.0)
    monkeypatch.setattr(pl, "MIN_DOLLAR_VOLUME", 0.0)
    monkeypatch.setattr(pl, "MIN_NAMES", 3)
    out = pl.run(d, progress=lambda *a: None)
    assert not out.empty
    assert set(out["bucket"]) == {2} and set(out["side"]) == {"short"}
    assert out["as_of"].nunique() == 1
    assert (out["stop"] > out["entry"]).all()
    assert out["lab_version"].iloc[0].startswith("2026-12-03:")
    assert out["sector"].notna().all()
    saved = pd.read_parquet(os.path.join(d, "lab_leads.parquet"))
    assert len(saved) == len(out)


def test_nightly_runs_lab_leads_between_legacy_leads_and_the_ledger():
    with open(os.path.join(os.path.dirname(pl.__file__), "run_nightly.sh")) as f:
        sh = f.read()
    assert sh.index("precompute_leads.py") < sh.index("precompute_lab_leads.py") \
        < sh.index("update_ledger.py")
