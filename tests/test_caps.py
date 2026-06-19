from barstore.risk.caps import apply_caps


def test_clamps_each_weight_to_max_position():
    out = apply_caps({"A": 0.6, "B": 0.4}, max_position=0.4, max_total=1.0)
    assert out == {"A": 0.4, "B": 0.4}


def test_scales_book_down_when_over_total_exposure():
    out = apply_caps({"A": 0.5, "B": 0.5, "C": 0.5}, max_position=1.0, max_total=1.0)
    assert abs(sum(out.values()) - 1.0) < 1e-9
    assert abs(out["A"] - 1 / 3) < 1e-9


def test_no_change_when_within_limits():
    out = apply_caps({"A": 0.3, "B": 0.3}, max_position=0.5, max_total=1.0)
    assert out == {"A": 0.3, "B": 0.3}
