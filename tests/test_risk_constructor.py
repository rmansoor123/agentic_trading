import pandas as pd
from barstore.store.barstore import BarStore
from barstore.strategy.signal import Signal, Direction
from barstore.risk.sizing import FixedFractional
from barstore.risk.constructor import RiskManagedConstructor


def _store(tmp_path):
    store = BarStore(str(tmp_path))
    rows = []
    for tk in ["AAA", "BBB", "CCC"]:
        for i, c in enumerate([10, 11, 12, 13, 14]):
            rows.append({"ticker": tk, "date": f"2020-01-{i+1:02d}", "open": c, "high": c,
                         "low": c, "close": c, "volume": 100000, "source": "eodhd",
                         "ingested_at": "t"})
    store.write_bars(pd.DataFrame(rows))
    store.write_corporate_actions(pd.DataFrame(columns=["ticker", "ex_date", "type", "value"]))
    store.write_securities(pd.DataFrame([
        {"ticker": "AAA", "name": "A", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True,
         "market_cap": 0.0, "shares_outstanding": 0.0},
        {"ticker": "BBB", "name": "B", "exchange": "NASDAQ", "type": "common", "sector": "Tech",
         "industry": "SW", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True,
         "market_cap": 0.0, "shares_outstanding": 0.0},
        {"ticker": "CCC", "name": "C", "exchange": "NYSE", "type": "common", "sector": "Energy",
         "industry": "Oil", "first_date": "2020-01-01", "last_date": "2020-01-05", "is_active": True,
         "market_cap": 0.0, "shares_outstanding": 0.0},
    ]))
    store.set_meta(universe_asof="2020-01-05", history_range="2020", vendor="eodhd")
    store.mark_validated("t")
    return store


def _buy(ticker, conviction):
    return Signal(ticker, Direction.BUY, conviction, {}, "s", "2020-01-05")


def test_fixed_fractional_equal_weights_with_caps(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional(), max_position=1.0, max_total=1.0)
    w = rmc.target_weights([_buy("AAA", 90), _buy("CCC", 80)])
    assert abs(w["AAA"] - 0.5) < 1e-9 and abs(w["CCC"] - 0.5) < 1e-9


def test_position_cap_clamps(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional(), max_position=0.3, max_total=1.0)
    w = rmc.target_weights([_buy("AAA", 90), _buy("CCC", 80)])
    assert w["AAA"] == 0.3 and w["CCC"] == 0.3       # each 0.5 clamped to 0.3


def test_sector_limit_drops_lowest_ranked_in_full_sector(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional(), max_position=1.0,
                                 max_total=1.0, max_per_sector=1)
    # AAA(90) & BBB(70) are both Tech; max 1/sector -> BBB dropped; CCC(80) Energy kept
    w = rmc.target_weights([_buy("AAA", 90), _buy("BBB", 70), _buy("CCC", 80)])
    assert set(w) == {"AAA", "CCC"}


def test_no_buys_returns_empty(tmp_path):
    store = _store(tmp_path)
    rmc = RiskManagedConstructor(store, FixedFractional())
    assert rmc.target_weights([Signal("AAA", Direction.HOLD, 0, {}, "s", "2020-01-05")]) == {}
