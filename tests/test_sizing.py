import pytest
from barstore.risk.sizing import PositionSizer, FixedFractional, VolatilityTarget


def test_sizer_is_abstract():
    with pytest.raises(TypeError):
        PositionSizer()


def test_fixed_fractional_equal_weight():
    w = FixedFractional().weights(["A", "B", "C"], vols={})
    assert w == {"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}


def test_fixed_fractional_explicit_fraction():
    w = FixedFractional(fraction=0.1).weights(["A", "B"], vols={})
    assert w == {"A": 0.1, "B": 0.1}


def test_volatility_target_inverse_to_vol_normalized():
    # vols 1,2,4 with target 4 -> raw 4,2,1 -> normalized 4/7,2/7,1/7
    w = VolatilityTarget(target_vol=4.0).weights(["A", "B", "C"], {"A": 1.0, "B": 2.0, "C": 4.0})
    assert abs(w["A"] - 4 / 7) < 1e-9
    assert abs(w["B"] - 2 / 7) < 1e-9
    assert abs(w["C"] - 1 / 7) < 1e-9


def test_volatility_target_skips_zero_vol():
    w = VolatilityTarget(target_vol=1.0).weights(["A", "B"], {"A": 0.0, "B": 1.0})
    assert "A" not in w
    assert abs(w["B"] - 1.0) < 1e-9
