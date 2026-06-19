from pathlib import Path
from barstore.ingest.universe import build_universe

FIX = Path(__file__).parent / "fixtures"


def test_build_universe_parses_both_files_and_drops_test_and_footer():
    nasdaq = (FIX / "nasdaqlisted_sample.txt").read_text()
    other = (FIX / "otherlisted_sample.txt").read_text()
    uni = build_universe(nasdaq, other).set_index("ticker")

    assert set(uni.index) == {"AAPL", "QQQ", "SPY", "GE"}     # TEST + footer dropped
    assert uni.loc["AAPL", "type"] == "common"
    assert uni.loc["QQQ", "type"] == "ETF"
    assert uni.loc["SPY", "exchange"] == "NYSE Arca"
    assert uni.loc["AAPL", "exchange"] == "NASDAQ"
