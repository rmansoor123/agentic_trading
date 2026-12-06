import os

import pandas as pd

from barstore.lab.evaluate import RESULT_COLUMNS
from barstore.lab.report import append_status_log, render_summary, save_run, status_changes


def _res(passed_a=True, passed_b=False):
    base = {c: None for c in RESULT_COLUMNS}
    rows = [
        {**base, "signal": "A", "family": "lottery", "bucket": 2, "side": "short",
         "horizon": 2, "mean": 0.003, "t": 4.1, "positive_periods": 5, "periods": [0.1] * 5,
         "up_mean": 0.002, "down_mean": 0.004, "passed": passed_a, "reasons": "",
         "mean_vs_spy": 0.0125},
        {**base, "signal": "B", "family": "price_volume", "bucket": 4, "side": "long",
         "horizon": 21, "mean": 0.001, "t": 2.4, "positive_periods": 3, "periods": [0.1] * 5,
         "up_mean": 0.001, "down_mean": -0.001, "passed": passed_b,
         "reasons": "t 2.40 < 3.0; down-market mean -0.1000%"},
    ]
    return pd.DataFrame(rows, columns=RESULT_COLUMNS)


def test_save_run_writes_latest_and_history(tmp_path):
    p = save_run(_res(), str(tmp_path), "2026-12-06")
    assert os.path.exists(p)
    assert os.path.exists(tmp_path / "runs" / "2026-12-06.parquet")
    assert len(pd.read_parquet(p)) == 2


def test_status_changes_first_run_and_later_runs():
    first = status_changes(None, _res(), "2026-12-06")
    assert first[["signal", "old", "new"]].values.tolist() == [["A", "none", "validated"]]
    later = status_changes(_res(), _res(passed_a=False, passed_b=True), "2026-12-13")
    got = {(r.signal, r.old, r.new) for r in later.itertuples()}
    assert got == {("A", "validated", "candidate"), ("B", "candidate", "validated")}
    assert status_changes(_res(), _res(), "2026-12-13").empty


def test_append_status_log_accumulates(tmp_path):
    assert append_status_log(status_changes(None, _res(), "d1"), str(tmp_path)) == 1
    assert append_status_log(status_changes(_res(), _res(False, True), "d2"), str(tmp_path)) == 2
    assert len(pd.read_parquet(tmp_path / "status_log.parquet")) == 3


def test_render_summary_lists_passers_and_near_misses():
    md = render_summary(_res(), "2026-12-06", {"tests": 2, "dates": 2500, "years": 10,
                                               "tickers": 3000})
    assert "# Signal lab run 2026-12-06" in md
    assert "Bucket 2" in md and "A" in md and "short" in md
    assert "Near misses" in md and "B" in md


def test_summary_shows_the_spy_relative_mean_and_it_is_the_last_column():
    assert RESULT_COLUMNS[-1] == "mean_vs_spy"
    md = render_summary(_res(), "2026-12-06", {})
    line = next(x for x in md.splitlines() if "`A`" in x)
    assert "+0.30% per trade vs average stock" in line and "+1.25% vs SPY" in line
