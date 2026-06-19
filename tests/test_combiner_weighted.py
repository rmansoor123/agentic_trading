from barstore.ranking.combiner import WeightedEnsemble


def test_weighted_ensemble_score_and_contributions():
    matrix = {"AAPL": {"ma": 80.0, "mom": 60.0, "mr": -40.0}}
    weights = {"ma": 0.5, "mom": 0.3, "mr": 0.2}
    out = WeightedEnsemble().combine(matrix, weights)
    score, contribs = out["AAPL"]
    assert abs(score - 50.0) < 1e-9                 # 40 + 18 - 8
    assert abs(contribs["ma"] - 40.0) < 1e-9
    assert abs(contribs["mom"] - 18.0) < 1e-9
    assert abs(contribs["mr"] - (-8.0)) < 1e-9


def test_missing_strategy_contributes_zero():
    out = WeightedEnsemble().combine({"AAA": {"ma": 50.0}}, {"ma": 1.0, "mom": 1.0})
    score, contribs = out["AAA"]
    assert contribs["mom"] == 0.0
    assert score == 50.0
