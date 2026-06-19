import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover
from barstore.ranking.combiner import WeightedEnsemble
from barstore.ranking.ranker import Ranker


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_ranker_ranks_with_attribution(tmp_path):
    runner = StrategyRunner(_store(tmp_path), lookback=10)
    strat = MACrossover(fast=2, slow=4, k=10.0)            # AAA uptrend -> BUY conviction 80
    ranker = Ranker(runner, [strat], WeightedEnsemble(), {"ma_crossover": 1.0})
    ranked = ranker.rank(as_of="2020-01-05")
    assert len(ranked) == 1
    rs = ranked[0]
    assert rs.ticker == "AAA"
    assert rs.rank == 1
    assert rs.direction == "BUY"
    assert abs(rs.composite_score - 80.0) < 1e-9          # 1.0 * signed conviction 80
    assert abs(rs.contributions["ma_crossover"] - 80.0) < 1e-9


def test_ranker_is_deterministic(tmp_path):
    runner = StrategyRunner(_store(tmp_path), lookback=10)
    ranker = Ranker(runner, [MACrossover(fast=2, slow=4, k=10.0)],
                    WeightedEnsemble(), {"ma_crossover": 1.0})
    a = ranker.rank(as_of="2020-01-05")
    b = ranker.rank(as_of="2020-01-05")
    assert [(r.ticker, r.composite_score, r.rank) for r in a] == \
           [(r.ticker, r.composite_score, r.rank) for r in b]
