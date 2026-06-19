import pandas as pd
from barstore.store.barstore import BarStore


def _bars():
    return pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10.0, "high": 11.0,
         "low": 9.0, "close": 10.5, "volume": 1000, "source": "eodhd",
         "ingested_at": "2026-06-18T00:00:00"},
    ])


def test_write_and_read_back_bars(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(_bars())
    raw = store._read_table("bars")
    assert len(raw) == 1
    assert raw.iloc[0]["ticker"] == "AAA"


def test_meta_defaults_to_survivorship_biased(tmp_path):
    store = BarStore(str(tmp_path))
    store.set_meta(universe_asof="2026-06-18", history_range="2006-2026", vendor="eodhd")
    meta = store.store_meta()
    assert meta["survivorship_biased"] is True
    assert meta["last_validated_at"] is None
    assert store.is_survivorship_biased() is True


def test_mark_validated_sets_timestamp(tmp_path):
    store = BarStore(str(tmp_path))
    store.set_meta(universe_asof="2026-06-18", history_range="2006-2026", vendor="eodhd")
    store.mark_validated("2026-06-18T01:00:00")
    assert store.store_meta()["last_validated_at"] == "2026-06-18T01:00:00"
