"""Column contracts and on-disk layout for the store.

`bars` and `benchmark` hold RAW prices only; adjusted prices are reconstructed
per as-of date by the AdjustmentEngine (DATA-1.6/1.7). `delistings` ships empty
today but exists so the survivorship upgrade needs zero schema changes.
"""

BARS_COLUMNS = ["ticker", "date", "open", "high", "low", "close",
                "volume", "source", "ingested_at"]
CORPORATE_ACTIONS_COLUMNS = ["ticker", "ex_date", "type", "value"]
DELISTINGS_COLUMNS = ["ticker", "delist_date", "reason", "final_value"]
SECURITIES_COLUMNS = ["ticker", "name", "exchange", "type", "sector",
                      "industry", "first_date", "last_date", "is_active",
                      "market_cap", "shares_outstanding",
                      "pe", "peg", "pb", "ps", "ev_ebitda", "profit_margin",
                      "roe", "dividend_yield", "eps", "eps_est_next_year",
                      "analyst_target"]
BENCHMARK_COLUMNS = ["date", "open", "high", "low", "close", "volume"]

TABLE_FILES = {
    "bars": "bars.parquet",
    "corporate_actions": "corporate_actions.parquet",
    "delistings": "delistings.parquet",
    "securities": "securities.parquet",
    "benchmark": "benchmark.parquet",
}
META_FILE = "store_meta.json"
