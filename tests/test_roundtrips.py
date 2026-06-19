import pandas as pd
from barstore.eval import roundtrips


def _log(rows):
    return pd.DataFrame(rows, columns=["date", "ticker", "side", "shares", "price", "commission"])


def test_round_trip_pnl_single():
    log = _log([
        {"date": "2020-01-02", "ticker": "A", "side": "BUY", "shares": 100, "price": 10.0, "commission": 0.0},
        {"date": "2020-01-03", "ticker": "A", "side": "SELL", "shares": 100, "price": 12.0, "commission": 0.0},
    ])
    assert roundtrips.round_trips(log) == [200.0]      # 100 * (12 - 10)


def test_win_rate_profit_factor_avg():
    log = _log([
        {"date": "2020-01-02", "ticker": "A", "side": "BUY", "shares": 100, "price": 10.0, "commission": 0.0},
        {"date": "2020-01-03", "ticker": "A", "side": "SELL", "shares": 100, "price": 12.0, "commission": 0.0},
        {"date": "2020-01-02", "ticker": "B", "side": "BUY", "shares": 100, "price": 10.0, "commission": 0.0},
        {"date": "2020-01-03", "ticker": "B", "side": "SELL", "shares": 100, "price": 9.0, "commission": 0.0},
    ])
    trips = roundtrips.round_trips(log)
    assert sorted(trips) == [-100.0, 200.0]
    assert roundtrips.win_rate(trips) == 0.5
    assert roundtrips.profit_factor(trips) == 2.0
    assert roundtrips.avg_win(trips) == 200.0
    assert roundtrips.avg_loss(trips) == -100.0


def test_commission_reduces_pnl():
    log = _log([
        {"date": "2020-01-02", "ticker": "A", "side": "BUY", "shares": 100, "price": 10.0, "commission": 5.0},
        {"date": "2020-01-03", "ticker": "A", "side": "SELL", "shares": 100, "price": 12.0, "commission": 5.0},
    ])
    assert roundtrips.round_trips(log) == [190.0]      # 200 - 5 - 5
