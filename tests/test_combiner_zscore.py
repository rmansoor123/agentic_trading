from barstore.ranking.combiner import ZScoreCombiner


def test_zscore_normalizes_within_strategy():
    # one strategy "s": AAA=80, BBB=20 -> mean 50, population std 30 -> z = +1, -1
    matrix = {"AAA": {"s": 80.0}, "BBB": {"s": 20.0}}
    out = ZScoreCombiner().combine(matrix, {"s": 1.0})
    assert abs(out["AAA"][0] - 1.0) < 1e-9
    assert abs(out["BBB"][0] - (-1.0)) < 1e-9
    assert abs(out["AAA"][1]["s"] - 1.0) < 1e-9


def test_zero_std_gives_zero_z():
    matrix = {"AAA": {"s": 50.0}, "BBB": {"s": 50.0}}
    out = ZScoreCombiner().combine(matrix, {"s": 1.0})
    assert out["AAA"][0] == 0.0
    assert out["BBB"][0] == 0.0
