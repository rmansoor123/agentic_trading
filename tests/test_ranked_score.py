import pytest
from barstore.ranking.score import RankedScore
from barstore.ranking.combiner import ScoreCombiner


def test_ranked_score_fields():
    rs = RankedScore(ticker="AAA", composite_score=50.0, rank=1, direction="BUY",
                     contributions={"ma": 40.0}, as_of="2020-01-06")
    assert rs.ticker == "AAA"
    assert rs.composite_score == 50.0
    assert rs.rank == 1
    assert rs.direction == "BUY"
    assert rs.contributions["ma"] == 40.0
    assert rs.as_of == "2020-01-06"


def test_combiner_is_abstract():
    with pytest.raises(TypeError):
        ScoreCombiner()
