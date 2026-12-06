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


def test_complete_tables_persist(tmp_path):
    es = EventStore(str(tmp_path))
    assert es.complete() == set()
    es.mark_complete("earnings")
    es.mark_covered("insider", ["AAPL"])
    es.mark_complete("insider")
    es.mark_complete("earnings")
    again = EventStore(str(tmp_path))
    assert again.complete() == {"earnings", "insider"}
    assert again.covered("insider") == {"AAPL"}


def test_fetched_through_persists_per_table(tmp_path):
    es = EventStore(str(tmp_path))
    assert es.fetched_through("insider") is None
    es.set_fetched_through("insider", "2026-12-01")
    es.set_fetched_through("earnings", "2026-11-30")
    es.mark_covered("insider", ["AAPL"])
    again = EventStore(str(tmp_path))
    assert again.fetched_through("insider") == "2026-12-01"
    assert again.fetched_through("earnings") == "2026-11-30"
    assert again.covered("insider") == {"AAPL"}


def test_sentiment_fetched_dates_persist_and_update(tmp_path):
    es = EventStore(str(tmp_path))
    assert es.sentiment_fetched() == {}
    es.set_sentiment_fetched(["A", "B"], "2026-12-01")
    es.set_sentiment_fetched(["B", "C"], "2026-12-04")
    assert EventStore(str(tmp_path)).sentiment_fetched() == {
        "A": "2026-12-01", "B": "2026-12-04", "C": "2026-12-04"}
    assert (tmp_path / "sentiment_fetched.parquet").exists()


def test_concurrent_upserts_from_two_stores_keep_every_row(tmp_path):
    import threading

    errors = []

    def writer(prefix):
        es = EventStore(str(tmp_path))
        try:
            for i in range(40):
                es.upsert("sentiment", pd.DataFrame([[f"{prefix}{i}", "2024-01-02", 1, 0.1]],
                                                    columns=TABLES["sentiment"][0]))
                es.mark_covered("sentiment", [f"{prefix}{i}"])
        except Exception as e:                    # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(p,)) for p in ("A", "B")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    es = EventStore(str(tmp_path))
    assert len(es.read("sentiment")) == 80
    assert len(es.covered("sentiment")) == 80
