from barstore.report.recommendation import Recommendation, DailyReport


def _rec():
    return Recommendation(ticker="AAA", direction="BUY", rank=1, score=80.0,
                          contributions={"ma_crossover": 80.0}, current_price=14.0,
                          suggested_weight=1.0, suggested_dollars=100000.0,
                          stop=12.88, recent_return=0.0)


def test_recommendation_fields():
    r = _rec()
    assert r.ticker == "AAA" and r.direction == "BUY"
    assert r.suggested_dollars == 100000.0
    assert r.stop == 12.88


def test_daily_report_to_dict_round_trips():
    rep = DailyReport(as_of="2020-01-05", summary="1 new buy, 0 exits; portfolio risk within limits.",
                      risk_status="within limits", survivorship_biased=True,
                      recommendations=[_rec()])
    d = rep.to_dict()
    assert d["as_of"] == "2020-01-05"
    assert d["survivorship_biased"] is True
    assert d["recommendations"][0]["ticker"] == "AAA"
    assert d["recommendations"][0]["contributions"]["ma_crossover"] == 80.0
