import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.runner import StrategyRunner
from barstore.strategy.baselines.ma_crossover import MACrossover


def _seed_validated(tmp_path):
    store = BarStore(str(tmp_path))
    store.write_bars(pd.DataFrame([
        {"ticker": "AAA", "date": f"2020-01-{i+1:02d}", "open": c, "high": c, "low": c,
         "close": c, "volume": 100000, "source": "eodhd", "ingested_at": "t"}
        for i, c in enumerate([10, 11, 12, 13, 14])
    ]))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020-2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def test_runner_produces_signals_from_store(tmp_path):
    store = _seed_validated(tmp_path)
    runner = StrategyRunner(store, lookback=10)
    sigs = runner.run(MACrossover(fast=2, slow=4, k=10.0), as_of="2020-01-05")
    assert len(sigs) == 1
    assert sigs[0].ticker == "AAA"
    assert sigs[0].direction == "BUY"
    assert sigs[0].conviction == 80
