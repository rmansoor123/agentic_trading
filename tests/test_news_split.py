import pandas as pd

from barstore.lab import news_split as N


def test_weekend_news_counts_for_monday_and_old_news_is_ignored():
    n = pd.DataFrame({"ticker": ["A"] * 4, "date": ["2020-01-01", "2026-01-03", "2026-01-04", "2026-01-09"],
                      "count": [9, 2, 1, 5]})
    c = N.counts_by_session(n, ["2026-01-02", "2026-01-05", "2026-01-06"])
    assert c["A"].tolist() == [0, 3, 0]


def test_news_driven_needs_more_than_the_usual_amount():
    days = [f"d{i:03d}" for i in range(80)]
    c = pd.DataFrame({"busy": [3.0] * 80, "quiet": [0.0] * 80, "one": [0.0] * 80, "story": [0.0] * 80}, index=days)
    c.loc["d075", "one"], c.loc["d075", "story"] = 1, 4
    x = N.news_driven(c, 2)
    assert x.loc["d075"].to_dict() == {"busy": False, "quiet": False, "one": False, "story": True}
    assert x["story"].loc["d076"] and not x["story"].loc["d077"] and not x["story"].loc["d074"]
