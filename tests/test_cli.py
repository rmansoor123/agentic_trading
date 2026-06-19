import pandas as pd
from barstore.store.barstore import BarStore
from barstore.cli import cmd_validate, cmd_inspect


def _seed(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100, "source": "eodhd", "ingested_at": "t"},
        {"ticker": "AAA", "date": "2020-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100, "source": "eodhd", "ingested_at": "t"},
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-03", history_range="2020..2020", vendor="eodhd")
    return store


def test_cmd_validate_marks_validated_on_clean_data(tmp_path):
    _seed(tmp_path)
    rc = cmd_validate(str(tmp_path), max_daily_return=0.5, now="2026-06-18T00:00:00")
    assert rc == 0
    assert BarStore(str(tmp_path)).store_meta()["last_validated_at"] == "2026-06-18T00:00:00"


def test_cmd_inspect_reports_survivorship_flag(tmp_path, capsys):
    _seed(tmp_path)
    cmd_inspect(str(tmp_path))
    out = capsys.readouterr().out
    assert "SURVIVORSHIP-BIASED" in out
