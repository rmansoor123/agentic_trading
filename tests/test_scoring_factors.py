import pandas as pd
from barstore.scoring import factors as f


def test_trend_template_full_stack_is_one():
    closes = pd.Series(range(1, 261), dtype=float)   # strictly rising -> all conditions
    assert f.trend_template(closes) == 1.0


def test_trend_template_downtrend_is_zero():
    closes = pd.Series(range(260, 0, -1), dtype=float)  # strictly falling
    assert f.trend_template(closes) == 0.0


def test_trend_template_none_on_short():
    assert f.trend_template(pd.Series([1.0, 2.0, 3.0])) is None


def test_mom_12_1_skips_recent_month():
    # Strengthened test: build a crafted rising series where 252 bars ago
    # and 21 bars ago clearly differ, then assert the exact expected return
    # value 252 bars ago is 100, value 21 bars ago is 110
    # Expecting: (110 / 100) - 1 = 0.1
    closes = pd.Series([100.0] * 238 + [110.0] * 22)   # 260 pts total
    r = f.mom_12_1(closes, window=252, skip=21)
    assert r is not None
    # After _clean and reset_index, the series is reindexed
    # len=260, window=252, skip=21
    # old = closes.iloc[-(252+1)] = closes.iloc[-253]
    # recent = closes.iloc[-(21+1)] = closes.iloc[-22]
    # Series has 238 100's then 22 110's = 260 total
    # closes.iloc[-253] would be index 7, which is 100.0
    # closes.iloc[-22] would be index 238, which is 110.0
    # So expected: 110 / 100 - 1 = 0.1
    expected = (110.0 / 100.0) - 1.0
    assert abs(r - expected) < 1e-9


def test_mom_12_1_none_on_short():
    assert f.mom_12_1(pd.Series([1.0] * 50)) is None


def test_vol_vs_avg_ratio():
    vols = pd.Series([100.0] * 30 + [200.0] * 20)   # recent 20 higher than 50-avg
    assert f.vol_vs_avg(vols, short=20, long=50) > 1.0


def test_vol_vs_avg_none_on_short():
    assert f.vol_vs_avg(pd.Series([1.0] * 10), short=20, long=50) is None
