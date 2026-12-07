import os

import run_signal_lab
from barstore.lab.catalog import default_registry
from demo_data import generate_demo_store


def test_run_end_to_end_on_the_demo_store(tmp_path):
    data = str(tmp_path / "data")
    generate_demo_store(data, seed=3, years=3)
    out = run_signal_lab.run(data, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None)
    res = out["results"]
    assert len(res) == len(default_registry()) * 12
    assert os.path.exists(os.path.join(data, "lab", "results.parquet"))
    assert os.path.exists(out["summary_path"])
    assert out["summary"].startswith("# Signal lab run")
    assert "mean_vs_spy" in res.columns


def test_default_history_is_13_years_so_bucket_7_can_pass(monkeypatch, tmp_path):
    seen = {}

    def fake_run(data_dir, years, limit, universe_name):
        seen["years"] = years
        seen["universe"] = universe_name
        return {"summary": ""}

    monkeypatch.setattr(run_signal_lab, "run", fake_run)
    monkeypatch.setattr(run_signal_lab.sys, "argv", ["run_signal_lab.py"])
    monkeypatch.setenv("BARSTORE_DATA_DIR", str(tmp_path))
    assert run_signal_lab.main() == 0
    assert seen["years"] == 13.0
    assert seen["universe"] == "all"
    with open(os.path.join(os.path.dirname(run_signal_lab.__file__), "run_weekly.sh")) as f:
        weekly = f.read()
    assert "run_signal_lab.py --years 13" in weekly


def test_weekly_refreshes_event_tables_before_the_lab():
    with open(os.path.join(os.path.dirname(run_signal_lab.__file__), "run_weekly.sh")) as f:
        weekly = f.read()
    assert "scripts/backfill_events.py --reserve 30000" in weekly
    assert weekly.index("backfill_events.py") < weekly.index("run_signal_lab.py")


def test_large_universe_writes_its_own_lab_dir(tmp_path):
    data = str(tmp_path / "data")
    generate_demo_store(data, seed=3, years=3)
    out = run_signal_lab.run(data, years=2, min_price=1.0, min_dollar_volume=0.0,
                             progress=lambda *a: None, universe_name="large")
    assert os.path.exists(os.path.join(data, "lab_large", "results.parquet"))
    assert not os.path.exists(os.path.join(data, "lab", "results.parquet"))
    assert "Large caps ($2B+)" in out["summary"]


def test_schedules_run_the_large_cap_lab():
    here = os.path.dirname(run_signal_lab.__file__)
    for name in ("run_weekly.sh", "run_nightly.sh"):
        with open(os.path.join(here, name)) as f:
            assert "run_signal_lab.py --years 13 --universe large" in f.read(), name
