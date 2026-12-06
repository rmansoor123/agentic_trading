import pandas as pd

from barstore.events.tables import TABLES, EventStore


def _earn(rows):
    return pd.DataFrame(rows, columns=TABLES["earnings"][0])


def test_read_missing_table_is_empty_with_columns(tmp_path):
    es = EventStore(str(tmp_path))
    df = es.read("insider")
    assert df.empty and list(df.columns) == TABLES["insider"][0]
    assert not es.exists("insider")


def test_upsert_counts_new_rows_and_replaces_on_key(tmp_path):
    es = EventStore(str(tmp_path))
    first = _earn([["AAPL", "2026-11-02", "2026-09-30", "after", 2.05, 1.98],
                   ["MSFT", "2026-10-28", "2026-09-30", "after", 3.1, 3.0]])
    assert es.upsert("earnings", first) == 2
    revised = _earn([["AAPL", "2026-11-02", "2026-09-30", "after", 2.05, 1.99],
                     ["NVDA", "2026-11-19", "2026-10-31", "after", 1.0, 0.9]])
    assert es.upsert("earnings", revised) == 1
    out = es.read("earnings").sort_values("ticker").reset_index(drop=True)
    assert out["ticker"].tolist() == ["AAPL", "MSFT", "NVDA"]
    assert out.loc[0, "estimate"] == 1.99
    assert es.exists("earnings")
    assert (tmp_path / "earnings.parquet").exists()


def test_upsert_dedupes_within_the_batch(tmp_path):
    es = EventStore(str(tmp_path))
    df = pd.DataFrame([["A", "2024-01-02", 3, 0.1], ["A", "2024-01-02", 4, 0.2]],
                      columns=TABLES["sentiment"][0])
    assert es.upsert("sentiment", df) == 1
    assert es.read("sentiment")["count"].tolist() == [4]


def test_coverage_persists_and_accumulates(tmp_path):
    es = EventStore(str(tmp_path))
    assert es.covered("insider") == set()
    es.mark_covered("insider", ["AAPL", "MSFT"])
    es.mark_covered("insider", ["MSFT", "NVDA"])
    es.mark_covered("sentiment", ["AAPL"])
    again = EventStore(str(tmp_path))
    assert again.covered("insider") == {"AAPL", "MSFT", "NVDA"}
    assert again.covered("sentiment") == {"AAPL"}
