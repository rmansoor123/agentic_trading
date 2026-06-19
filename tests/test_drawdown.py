from barstore.risk.drawdown import DrawdownBreaker


def test_current_drawdown_peak_to_trough():
    b = DrawdownBreaker(max_drawdown=0.5)
    assert abs(b.current_drawdown([100.0, 120.0, 90.0]) - 0.25) < 1e-9   # 120 -> 90


def test_should_halt_at_or_beyond_threshold():
    b = DrawdownBreaker(max_drawdown=0.2)
    assert b.should_halt([100.0, 80.0]) is True       # -20%
    assert b.should_halt([100.0, 90.0]) is False      # -10%


def test_empty_curve_no_halt():
    b = DrawdownBreaker(max_drawdown=0.2)
    assert b.current_drawdown([]) == 0.0
    assert b.should_halt([]) is False
