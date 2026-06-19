import pandas as pd
from barstore.validate.validator import QualityValidator


def _good():
    return pd.DataFrame([
        {"ticker": "AAA", "date": "2020-01-02", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100},
        {"ticker": "AAA", "date": "2020-01-03", "open": 10, "high": 11, "low": 9, "close": 10, "volume": 100},
    ])


def test_clean_data_passes():
    report = QualityValidator(max_daily_return=0.5).validate(_good())
    assert report.passed
    assert report.quarantined == {}


def test_negative_price_quarantines_ticker():
    bad = _good().copy()
    bad.loc[0, "close"] = -1.0
    report = QualityValidator(max_daily_return=0.5).validate(bad)
    assert "AAA" in report.quarantined
    assert "non-positive price" in report.quarantined["AAA"]


def test_ohlc_inconsistency_quarantines():
    bad = _good().copy()
    bad.loc[0, "high"] = 1.0  # high < low
    report = QualityValidator(max_daily_return=0.5).validate(bad)
    assert "AAA" in report.quarantined


def test_extreme_return_quarantines_when_no_corp_action():
    bad = _good().copy()
    # OHLC-consistent elevated bar: 10 -> 100 = +900% with no action
    bad.loc[1, ["open", "high", "low", "close"]] = [100.0, 101.0, 99.0, 100.0]
    report = QualityValidator(max_daily_return=0.5).validate(bad, actions=pd.DataFrame(
        columns=["ticker", "ex_date", "type", "value"]))
    assert "AAA" in report.quarantined
    assert "bad tick" in report.quarantined["AAA"]


def test_extreme_return_allowed_when_explained_by_action():
    bad = _good().copy()
    # Same OHLC-consistent elevated bar, but now explained by a corp action that day
    bad.loc[1, ["open", "high", "low", "close"]] = [100.0, 101.0, 99.0, 100.0]
    actions = pd.DataFrame([{"ticker": "AAA", "ex_date": "2020-01-03", "type": "split", "value": 0.1}])
    report = QualityValidator(max_daily_return=0.5).validate(bad, actions=actions)
    assert "AAA" not in report.quarantined
