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
