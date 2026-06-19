from barstore.report.recommendation import Recommendation, DailyReport
from barstore.report.render import render_text


def _report():
    rec = Recommendation(ticker="AAA", direction="BUY", rank=1, score=80.0,
                         contributions={"ma_crossover": 80.0}, current_price=14.0,
                         suggested_weight=1.0, suggested_dollars=100000.0,
                         stop=12.88, recent_return=0.0)
    return DailyReport(as_of="2020-01-05",
                       summary="1 new buy, 0 exits; portfolio risk within limits.",
                       risk_status="within limits", survivorship_biased=True,
                       recommendations=[rec])


def test_render_contains_summary_and_row():
    out = render_text(_report())
    assert "2020-01-05" in out
    assert "1 new buy, 0 exits; portfolio risk within limits." in out
    assert "SURVIVORSHIP-BIASED" in out          # stamp shown
    assert "AAA" in out and "BUY" in out
    assert "12.88" in out                        # stop rendered


def test_render_handles_no_stop():
    rep = _report()
    rep.recommendations[0].stop = None
    rep.recommendations[0].direction = "HOLD"
    out = render_text(rep)
    assert "AAA" in out                          # row still rendered, no crash
