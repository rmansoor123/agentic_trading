import numpy as np
import pandas as pd
import pytest

from barstore.lab.price_signals import add_lab_signals


def _frame(closes: dict[str, np.ndarray], volume=1000.0):
    n = len(next(iter(closes.values())))
    dates = pd.bdate_range("2024-01-01", periods=n).strftime("%Y-%m-%d")
    rows = [pd.DataFrame({"ticker": t, "date": dates, "close": c, "volume": volume})
            for t, c in closes.items()]
    return pd.concat(rows, ignore_index=True), dates


def test_max_ret_21_is_the_largest_daily_return_in_the_window():
    rng = np.random.default_rng(1)
    r = rng.normal(0, 0.01, 80)
    r[70] = 0.30
    px = 100 * np.cumprod(1 + r)
    df, dates = _frame({"AAA": px})
    bench = pd.DataFrame({"date": dates, "close": px})
    out = add_lab_signals(df, bench).set_index("date")
    assert out.loc[dates[75], "max_ret_21"] == pytest.approx(0.30, rel=1e-9)
    assert out.loc[dates[10], "max_ret_21"] != out.loc[dates[10], "max_ret_21"]  # NaN: < 15 obs


def test_ivol_is_zero_for_a_pure_market_multiple_and_matches_noise_otherwise():
    rng = np.random.default_rng(2)
    m = rng.normal(0, 0.01, 400)
    noise = rng.normal(0, 0.02, 400)
    mkt = 100 * np.cumprod(1 + m)
    lev = 100 * np.cumprod(1 + 2 * m)
    idio = 100 * np.cumprod(1 + m + noise)
    df, dates = _frame({"LEV": lev, "IDIO": idio})
    bench = pd.DataFrame({"date": dates, "close": mkt})
    out = add_lab_signals(df, bench)
    last = out[out["date"] == dates[-1]].set_index("ticker")["ivol_63"]
    assert last["LEV"] == pytest.approx(0.0, abs=1e-6)
    assert last["IDIO"] == pytest.approx(0.02 * np.sqrt(252), rel=0.25)


def test_skew_is_positive_for_right_tailed_returns():
    r = np.full(100, -0.002)
    r[::10] = 0.05
    px = 100 * np.cumprod(1 + r)
    df, dates = _frame({"AAA": px})
    out = add_lab_signals(df, pd.DataFrame({"date": dates, "close": px}))
    assert out["skew_63"].iloc[-1] > 1.0


def test_log_dollar_volume_and_no_bleed_between_tickers():
    df, dates = _frame({"AAA": np.full(30, 10.0), "BBB": np.full(30, 20.0)}, volume=500.0)
    out = add_lab_signals(df, pd.DataFrame({"date": dates, "close": np.full(30, 1.0)}))
    a = out[out["ticker"] == "AAA"].reset_index(drop=True)
    b = out[out["ticker"] == "BBB"].reset_index(drop=True)
    assert a["log_dollar_volume"].iloc[-1] == pytest.approx(np.log(10.0 * 500.0))
    assert b["log_dollar_volume"].iloc[-1] == pytest.approx(np.log(20.0 * 500.0))
    assert np.isnan(b["max_ret_21"].iloc[0])          # BBB's first row sees no AAA data
    assert not any(c.startswith("_") for c in out.columns)
