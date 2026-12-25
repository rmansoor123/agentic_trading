import numpy as np
import pandas as pd
import pytest

from barstore.flow import pressure as P


def _bars(n=120, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2026-01-01", periods=n).strftime("%Y-%m-%d")
    close = 100 * np.cumprod(1 + rng.normal(0, 0.01, n))
    high = close * (1 + rng.uniform(0, 0.01, n))
    low = close * (1 - rng.uniform(0, 0.01, n))
    openp = (high + low) / 2
    vol = rng.integers(1_000, 2_000, n).astype(float)
    return pd.DataFrame({"ticker": "X", "date": dates, "open": openp, "high": high,
                         "low": low, "close": close, "volume": vol})


def test_close_location():
    v = P.close_location([10, 10, 10], [8, 8, 10], [10, 8, 10])
    assert v.tolist() == [1.0, -1.0, 0.0]


def test_accumulation_and_distribution_counts():
    df = _bars(80)
    df.loc[60:, "volume"] = 10_000.0                         # heavy volume from row 60
    df.loc[60:, "close"] = 200 + np.arange(20) * 1.0          # every heavy day is up
    df["high"] = df["close"] * 1.005
    df["low"] = df["close"] * 0.995
    m = P.price_metrics(df)
    # rows 60..79: up days on volume above their prior-50 average -> 20 accumulation days
    assert m.loc[79, "acc_dist_20"] == pytest.approx(20)
    assert m.loc[79, "updown_vol_20"] > 0
    assert m.loc[79, "obv_slope_20"] == pytest.approx(1.0)


def test_price_metrics_do_not_look_ahead():
    df = _bars()
    a = P.price_metrics(df)
    b = df.copy()
    b.loc[100:, ["close", "high", "low", "volume"]] *= 3      # change only the future
    bm = P.price_metrics(b)
    cols = P.PRICE_METRICS
    pd.testing.assert_frame_equal(a.loc[:99, cols], bm.loc[:99, cols])


def test_short_volume_is_used_from_the_next_session():
    df = P.price_metrics(_bars(40))
    sv = pd.DataFrame({"date": df["date"], "short_volume": 50.0, "finra_volume": 100.0})
    sv.loc[30, "short_volume"] = 100.0                        # day 30: 100% short
    out = P.short_volume_metrics(df, sv)
    # day 30's spike reaches the 5-day mean only from day 31
    assert out.loc[30, "short_ratio_5"] == pytest.approx(0.5)
    assert out.loc[31, "short_ratio_5"] == pytest.approx((0.5 * 4 + 1.0) / 5)


def test_short_interest_only_from_available_from():
    df = P.price_metrics(_bars(80))
    si = pd.DataFrame({"settlement_date": [df.loc[50, "date"]],
                       "available_from": [df.loc[58, "date"]],
                       "short_interest": [2_000.0], "prev_short_interest": [1_000.0]})
    out = P.short_interest_metrics(df, si, shares=100_000.0)
    assert np.isnan(out.loc[57, "si_pct_shares"])
    assert out.loc[58, "si_pct_shares"] == pytest.approx(0.02)
    assert out.loc[58, "si_change"] == pytest.approx(1.0)
    assert out.loc[70, "days_to_cover"] == pytest.approx(2_000.0 / out.loc[70, "avg_volume_20"])


def test_forward_returns_enter_next_open():
    df = _bars(10)
    out = P.forward_returns(df, [1, 3])
    assert out.loc[0, "fwd_1d"] == pytest.approx(df.loc[1, "close"] / df.loc[1, "open"] - 1)
    assert out.loc[0, "fwd_3d"] == pytest.approx(df.loc[3, "close"] / df.loc[1, "open"] - 1)
    assert np.isnan(out.loc[9, "fwd_1d"])


def test_orientation_covers_every_metric():
    assert set(P.ORIENTATION) == set(P.METRICS)


def test_a_new_listing_with_only_unpublished_short_interest_is_blank():
    df = pd.DataFrame({"date": ["2026-12-23", "2026-12-24"], "volume": [1e6, 1e6]})
    si = pd.DataFrame({"available_from": [None], "settlement_date": ["2026-12-15"], "short_interest": [5.0],
                       "prev_short_interest": [4.0]})
    assert P.short_interest_metrics(df, si, shares=1e6)["days_to_cover"].isna().all()
