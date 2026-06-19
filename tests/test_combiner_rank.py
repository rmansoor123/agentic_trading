from barstore.ranking.combiner import RankAggregation


def test_rank_aggregation_awards_points_high_is_better():
    # one strategy "s": AAA=80, BBB=50, CCC=20 -> points 3, 2, 1 (n - index)
    matrix = {"AAA": {"s": 80.0}, "BBB": {"s": 50.0}, "CCC": {"s": 20.0}}
    out = RankAggregation().combine(matrix, {"s": 1.0})
    assert out["AAA"][0] == 3.0
    assert out["BBB"][0] == 2.0
    assert out["CCC"][0] == 1.0
    assert out["AAA"][1]["s"] == 3.0


def test_rank_aggregation_ties_broken_by_ticker_deterministically():
    matrix = {"BBB": {"s": 50.0}, "AAA": {"s": 50.0}}   # tie on value
    out = RankAggregation().combine(matrix, {"s": 1.0})
    # tie broken by ticker ascending -> AAA ordered first -> higher points
    assert out["AAA"][0] == 2.0
    assert out["BBB"][0] == 1.0
