from barstore.store import schema


def test_table_columns_present():
    assert schema.BARS_COLUMNS == ["ticker", "date", "open", "high", "low",
                                   "close", "volume", "source", "ingested_at"]
    assert schema.CORPORATE_ACTIONS_COLUMNS == ["ticker", "ex_date", "type", "value"]
    assert schema.DELISTINGS_COLUMNS == ["ticker", "delist_date", "reason", "final_value"]
    assert schema.SECURITIES_COLUMNS == ["ticker", "name", "exchange", "type",
                                         "sector", "industry", "first_date",
                                         "last_date", "is_active",
                                         "market_cap", "shares_outstanding",
                                         "pe", "peg", "pb", "ps", "ev_ebitda",
                                         "profit_margin", "roe", "dividend_yield",
                                         "eps", "eps_est_next_year", "analyst_target"]
    assert schema.BENCHMARK_COLUMNS == ["date", "open", "high", "low", "close", "volume"]


def test_securities_schema_has_fundamentals():
    assert "market_cap" in schema.SECURITIES_COLUMNS
    assert "shares_outstanding" in schema.SECURITIES_COLUMNS


def test_table_filenames():
    assert schema.TABLE_FILES["bars"] == "bars.parquet"
    assert schema.TABLE_FILES["corporate_actions"] == "corporate_actions.parquet"
    assert schema.META_FILE == "store_meta.json"
