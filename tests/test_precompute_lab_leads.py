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
    out = pl.run(d, progress=lambda *a: None)["all"]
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
    out = pl.run(d, progress=lambda *a: None)["all"]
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


def _loose(monkeypatch):
    monkeypatch.setattr(pl, "MIN_PRICE", 1.0)
    monkeypatch.setattr(pl, "MIN_DOLLAR_VOLUME", 0.0)
    monkeypatch.setattr(pl, "MIN_NAMES", 3)


def test_unknown_column_is_dropped_and_the_rest_still_run(tmp_path, monkeypatch):
    res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
                    ["renamed_away", "price_volume", "no_such_col", 1, 2, "long", 4.0, True]])
    d = _store(tmp_path, res)
    _loose(monkeypatch)
    logs = []
    out = pl.run(d, progress=logs.append)["all"]
    assert not out.empty and set(out["side"]) == {"short"}
    assert any("renamed_away" in m for m in logs)


def test_event_signal_without_event_tables_is_dropped(tmp_path, monkeypatch):
    res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
                    ["earnings_surprise", "earnings", "eps_surprise", 1, 2, "long", 4.0, True]])
    d = _store(tmp_path, res)
    _loose(monkeypatch)
    # pretend the backfill is complete but no event tables can be loaded
    monkeypatch.setattr(pl, "_complete_families", lambda data_dir: {"earnings"})
    monkeypatch.setattr(pl, "load_event_tables", lambda data_dir: None)
    logs = []
    out = pl.run(d, progress=logs.append)["all"]
    assert not out.empty and set(out["side"]) == {"short"}
    assert any("earnings_surprise" in m for m in logs)


def test_writes_the_meta_sidecar_with_the_live_set_used(tmp_path, monkeypatch):
    import json
    res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
                    ["renamed_away", "price_volume", "no_such_col", 1, 2, "long", 4.0, True]])
    d = _store(tmp_path, res)
    _loose(monkeypatch)
    out = pl.run(d, progress=lambda *a: None)["all"]
    with open(os.path.join(d, "lab_leads_meta.json")) as f:
        meta = json.load(f)
    assert meta["as_of"] == out["as_of"].iloc[0]
    assert meta["lab_version"] == out["lab_version"].iloc[0]
    assert meta["live"]["2:short"] == [{"name": "reversal_1d", "family": "price_volume",
                                        "t": 5.0}]
    assert meta["live"]["2:long"] == []          # dropped signal absent, empty list kept
    assert "3:long" in meta["live"]


def _large_results(d, res):
    os.makedirs(os.path.join(d, "lab_large", "runs"), exist_ok=True)
    res.to_parquet(os.path.join(d, "lab_large", "results.parquet"), index=False)
    with open(os.path.join(d, "lab_large", "runs", "2026-12-07.md"), "w") as f:
        f.write("x")


def test_large_universe_uses_its_own_lab_and_only_large_caps(tmp_path, monkeypatch):
    import dataclasses

    from barstore.lab import universes as U
    all_res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True]])
    large_res = _results([["reversal_5d", "price_volume", "ret_5d", -1, 3, "short", 4.0, True]])
    d = _store(tmp_path, all_res)
    _large_results(d, large_res)
    _loose(monkeypatch)
    caps = pd.read_parquet(os.path.join(d, "securities.parquet"))["market_cap"]
    cut = float(caps.median())
    monkeypatch.setitem(U.UNIVERSES, "large",
                        dataclasses.replace(U.UNIVERSES["large"], min_market_cap=cut))
    out = pl.run(d, progress=lambda *a: None)
    small, large = out["all"], out["large"]
    assert set(small["bucket"]) == {2} and set(small["source"]) == {"lab"}
    assert set(large["bucket"]) == {3} and set(large["source"]) == {"lab_large"}
    assert (large["market_cap"] >= cut).all()
    assert large["lab_version"].iloc[0].startswith("2026-12-07:")
    saved = pd.read_parquet(os.path.join(d, "lab_leads_large.parquet"))
    assert len(saved) == len(large)
    assert os.path.exists(os.path.join(d, "lab_leads_large_meta.json"))


def test_large_universe_without_a_lab_run_writes_an_empty_file(tmp_path, monkeypatch):
    res = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True]])
    d = _store(tmp_path, res)
    _loose(monkeypatch)
    out = pl.run(d, progress=lambda *a: None)
    assert not out["all"].empty and out["large"].empty
    got = pd.read_parquet(os.path.join(d, "lab_leads_large.parquet"))
    assert list(got.columns) == LAB_LEAD_COLUMNS
