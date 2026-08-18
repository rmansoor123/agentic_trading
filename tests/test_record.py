import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.ranking.combiner import WeightedEnsemble
from barstore.ranking.ranker import Ranker
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor
from barstore.report.builder import ReportBuilder
from barstore.paper.journal import PaperJournal
from barstore.paper.record import record_recommendations


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "A", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True,
         "market_cap": 0.0, "shares_outstanding": 0.0},
    ]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_record_recommendations_uses_report_builder_and_journals(tmp_path):
    store = _store(tmp_path)
    runner = StrategyRunner(store, lookback=10)
    ranker = Ranker(runner, [MACrossover(fast=2, slow=4, k=10.0)], WeightedEnsemble(),
                    {"ma_crossover": 1.0})
    risk = RiskManagedConstructor(store, FixedFractional(), max_position=1.0, max_total=1.0)
    rb = ReportBuilder(store, ranker, risk, account_value=100000.0, stop_pct=0.08)
    journal = PaperJournal(str(tmp_path / "journal.parquet"))

    report = record_recommendations(rb, journal, as_of="2020-01-05", current_holdings=[])

    assert report.recommendations[0].ticker == "AAA"      # report is the real DailyReport
    df = journal.load()
    assert set(df["ticker"]) == {"AAA"}                    # journaled the BUY
    assert df.iloc[0]["direction"] == "BUY"
