from barstore.report.summary import build_summary


def test_plural_summary():
    assert build_summary(3, 1, False) == "3 new buys, 1 exit; portfolio risk within limits."


def test_singular_summary():
    assert build_summary(1, 0, False) == "1 new buy, 0 exits; portfolio risk within limits."


def test_breached_summary():
    assert build_summary(0, 0, True, -0.22) == "⚠️ RISK LIMIT BREACHED (drawdown -22%) — no new buys."
