import pandas as pd

from barstore.lab.live import LiveSignal, lab_version, latest_run_date, live_signals


def _results(rows):
    cols = ["signal", "family", "column", "orientation", "bucket", "side", "t", "passed"]
    return pd.DataFrame(rows, columns=cols)


R = _results([
    ["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
    ["earnings_surprise", "earnings", "eps_surprise", 1, 2, "short", 4.3, True],
    ["reversal_5d", "price_volume", "ret_5d", -1, 2, "short", 4.6, True],
    ["low_beta", "price_volume", "beta", -1, 2, "long", 2.0, False],
    ["reversal_1d", "price_volume", "ret_1d", -1, 3, "short", 5.4, True],
])


def test_live_signals_keeps_passing_rows_per_bucket_and_side_sorted_by_t():
    live = live_signals(R)
    assert [s.name for s in live[(2, "short")]] == ["reversal_1d", "reversal_5d",
                                                   "earnings_surprise"]
    assert live[(2, "long")] == []
    assert live[(7, "short")] == [] and len(live) == 12
    assert live[(3, "short")][0] == LiveSignal("reversal_1d", "price_volume", "ret_1d", -1, 5.4)


def test_lab_version_changes_only_with_the_live_set():
    a = lab_version(R, "2026-12-03")
    assert a.startswith("2026-12-03:") and len(a) == len("2026-12-03:") + 8
    shuffled = R.sample(frac=1.0, random_state=1)
    assert lab_version(shuffled, "2026-12-03") == a
    fewer = R[R["signal"] != "reversal_5d"]
    assert lab_version(fewer, "2026-12-03") != a


def test_latest_run_date(tmp_path):
    assert latest_run_date(str(tmp_path)) == "unknown"
    runs = tmp_path / "runs"
    runs.mkdir()
    for d in ("2026-11-26", "2026-12-03"):
        (runs / f"{d}.md").write_text("x")
    (runs / "2026-12-03.parquet").write_text("x")
    assert latest_run_date(str(tmp_path)) == "2026-12-03"


def test_nan_passed_is_not_live():
    r = _results([["reversal_1d", "price_volume", "ret_1d", -1, 2, "short", 5.0, True],
                  ["reversal_5d", "price_volume", "ret_5d", -1, 2, "short", 4.6, None]])
    r["passed"] = r["passed"].astype(object)
    r.loc[1, "passed"] = float("nan")
    live = live_signals(r)
    assert [s.name for s in live[(2, "short")]] == ["reversal_1d"]
    assert lab_version(r, "d") == lab_version(r.iloc[:1], "d")


def test_latest_run_date_ignores_tagged_side_studies(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "2026-12-21.md").write_text("x")
    (runs / "2026-12-21_long.md").write_text("x")
    assert latest_run_date(str(tmp_path)) == "2026-12-21"
