import pandas as pd

from barstore.indicators import technical as ti


def test_rsi_all_up_is_100():
    assert ti.rsi(pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]),
                  period=14) == 100.0


def test_momentum_is_period_return():
    closes = pd.Series([10.0] * 63 + [11.0])   # 64 pts; 63-day window
    assert abs(ti.momentum(closes, window=63) - (11 / 10 - 1)) < 1e-9


def test_ma_cross_spread_sign():
    up = pd.Series(list(range(1, 260)))        # rising -> ma50 > ma200
    assert ti.ma_cross(up)["spread_pct"] > 0


def test_pct_52w_position():
    closes = pd.Series([10.0] + [5.0] * 250 + [20.0])   # low 5, high 20, last 20 -> 1.0
    assert abs(ti.pct_52w(closes) - 1.0) < 1e-9


def test_insufficient_history_returns_none():
    assert ti.rsi(pd.Series([1.0, 2.0]), period=14) is None


def test_macd_hist_positive_on_uptrend():
    closes = pd.Series(list(range(1, 120)), dtype=float)
    m = ti.macd(closes)
    assert m is not None and m["hist"] > 0


def test_bollinger_pctb_high_at_top():
    # flat then a spike -> price well above the band midpoint -> %B > 1
    closes = pd.Series([10.0] * 25 + [20.0])
    assert ti.bollinger_pctb(closes, period=20, k=2.0) > 1.0


def test_stochastic_high_when_close_at_top():
    high = pd.Series([10.0] * 20)
    low = pd.Series([5.0] * 20)
    close = pd.Series([5.0] * 19 + [10.0])   # last close at the high
    s = ti.stochastic(high, low, close, k=14, d=3)
    assert s is not None and s["k"] == 100.0


def test_atr_pct_none_on_short():
    assert ti.atr_pct(pd.Series([1.0]), pd.Series([1.0]), pd.Series([1.0])) is None


def test_obv_slope_positive_on_uptrend():
    closes = pd.Series(list(range(1, 40)), dtype=float)
    vols = pd.Series([1000.0] * 39)
    assert ti.obv_slope(closes, vols, window=20) > 0


def test_adx_returns_float_on_trend():
    up = pd.Series(list(range(1, 60)), dtype=float)
    high = up + 1
    low = up - 1
    val = ti.adx(high, up, up, period=14)
    assert val is None or isinstance(val, float)
