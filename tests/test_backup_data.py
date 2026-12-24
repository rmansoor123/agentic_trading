import os
import shutil
import zipfile

import duckdb
import pandas as pd
import pytest

import backup_data as B


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    (d / "options" / "chains").mkdir(parents=True)
    (d / "schwab").mkdir()
    (d / "schwab" / "token.json").write_text("SECRET")
    with duckdb.connect(str(d / "ideas.duckdb")) as con:
        con.execute("create table ideas as select 'AAPL' ticker from range(3)")
    pd.DataFrame({"ticker": ["A", "B"]}).to_parquet(d / "lead_journal.parquet")
    pd.DataFrame({"x": [1]}).to_parquet(d / "options" / "chains" / "2026-12-22.parquet")
    return str(d)


@pytest.fixture
def dest(tmp_path):
    return str(tmp_path / "backup")


def _run(data, dest, day="2026-12-24"):
    return B.run(data, dest, day=day, progress=lambda m: None)


def test_a_backup_restores_to_the_same_data(data, dest, tmp_path):
    out = _run(data, dest)
    assert (out["ideas"], out["leads"]) == (3, 2)
    back = tmp_path / "restored"
    with zipfile.ZipFile(out["file"]) as z:
        z.extractall(back)
    shutil.copytree(os.path.join(dest, "archive"), back, dirs_exist_ok=True)
    with duckdb.connect(str(back / "ideas.duckdb")) as con:
        assert con.execute("select count(*) from ideas where ticker = 'AAPL'").fetchone()[0] == 3
    for rel in ("lead_journal.parquet", "options/chains/2026-12-22.parquet"):
        pd.testing.assert_frame_equal(pd.read_parquet(back / rel), pd.read_parquet(os.path.join(data, rel)))


def test_the_schwab_login_is_never_copied(data, dest):
    out = _run(data, dest)
    names = zipfile.ZipFile(out["file"]).namelist() + [f for _, _, fs in os.walk(dest) for f in fs]
    assert not [n for n in names if "token" in n or "schwab" in n]


def test_archive_keeps_files_deleted_from_data(data, dest):
    _run(data, dest)
    os.remove(os.path.join(data, "options/chains/2026-12-22.parquet"))
    _run(data, dest)
    assert os.path.exists(os.path.join(dest, "archive/options/chains/2026-12-22.parquet"))


def test_a_damaged_source_does_not_replace_the_last_good_backup(data, dest):
    good = _run(data, dest)["file"]
    size = os.path.getsize(good)
    with open(os.path.join(data, "lead_journal.parquet"), "wb") as f:
        f.write(b"not a parquet")
    with pytest.raises(Exception):
        _run(data, dest)
    assert os.path.getsize(good) == size and B.check_zip(good)["lead_journal.parquet"] == 2


def test_a_missing_trade_log_is_an_error(data, dest):
    os.remove(os.path.join(data, "ideas.duckdb"))
    with pytest.raises(RuntimeError, match="ideas.duckdb"):
        _run(data, dest)


def test_prune_keeps_two_weeks_and_the_first_of_each_month(tmp_path):
    folder = tmp_path / "daily"
    folder.mkdir()
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-10-01", "2026-12-24")]
    for d in days:
        (folder / f"{d}.zip").write_bytes(b"")
    (folder / "my notes.zip").write_bytes(b"")
    B.prune(str(tmp_path))
    left = sorted(os.listdir(folder))
    assert left == sorted([f"{d}.zip" for d in days[-14:] + ["2026-10-01", "2026-11-02", "2026-12-01"]]
                          + ["my notes.zip"])


def test_refuses_to_back_up_into_the_data_folder(data):
    with pytest.raises(RuntimeError, match="inside"):
        _run(data, os.path.join(data, "backup"))
