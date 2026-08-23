import pandas as pd

from barstore.indicators.relative import rel_strength, window_return


def test_rel_strength_diff():
    assert abs(rel_strength(0.12, 0.05) - 0.07) < 1e-9


def test_window_return():
    assert abs(window_return(pd.Series([10.0] * 63 + [12.0]), 63) - 0.2) < 1e-9


def test_window_return_none_on_short():
    assert window_return(pd.Series([10.0, 11.0]), 63) is None
