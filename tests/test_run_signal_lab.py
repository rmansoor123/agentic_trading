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

    def fake_run(data_dir, years, limit):
        seen["years"] = years
        return {"summary": ""}

    monkeypatch.setattr(run_signal_lab, "run", fake_run)
    monkeypatch.setattr(run_signal_lab.sys, "argv", ["run_signal_lab.py"])
    monkeypatch.setenv("BARSTORE_DATA_DIR", str(tmp_path))
    assert run_signal_lab.main() == 0
    assert seen["years"] == 13.0
    with open(os.path.join(os.path.dirname(run_signal_lab.__file__), "run_weekly.sh")) as f:
        weekly = f.read()
    assert "run_signal_lab.py --years 13" in weekly


def test_weekly_refreshes_event_tables_before_the_lab():
    with open(os.path.join(os.path.dirname(run_signal_lab.__file__), "run_weekly.sh")) as f:
        weekly = f.read()
    assert "scripts/backfill_events.py --reserve 30000" in weekly
    assert weekly.index("backfill_events.py") < weekly.index("run_signal_lab.py")
