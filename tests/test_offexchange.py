import pandas as pd
import pytest

from barstore.flow import offexchange as OX


def test_parse_aggregates_per_symbol_and_week():
    recs = [{"weekStartDate": "2025-11-03", "issueSymbolIdentifier": "BRK.B", "totalWeeklyShareQuantity": 100,
             "totalWeeklyTradeCount": 5, "initialPublishedDate": "2025-11-24"},
            {"weekStartDate": "2025-11-03", "issueSymbolIdentifier": "", "totalWeeklyShareQuantity": 9,
             "totalWeeklyTradeCount": 1, "initialPublishedDate": "2025-11-24"}]
    d = OX.parse(recs, "ats")
    assert len(d) == 1 and d.iloc[0]["shares"] == 100 and d.iloc[0]["kind"] == "ats"


def test_weekly_shares_and_availability_and_no_lookahead():
    days = pd.bdate_range("2025-09-01", periods=150)
    bars = pd.DataFrame({"ticker": "X", "date": days.strftime("%Y-%m-%d"), "volume": 1000.0})
    wk = sorted({(d - pd.Timedelta(days=d.weekday())).strftime("%Y-%m-%d") for d in days})
    ox = pd.DataFrame([{"week_start": w, "ticker": "X", "kind": k, "shares": s, "trades": 1,
                        "published": (pd.Timestamp(w) + pd.Timedelta(days=21)).strftime("%Y-%m-%d")}
                       for i, w in enumerate(wk) for k, s in (("ats", 500 if i == 14 else 1000), ("otc", 1500))])
    w = OX.weekly_shares(ox, bars)
    first = w.iloc[0]
    assert first.ats_share == pytest.approx(0.2) and first.otc_share == pytest.approx(0.3)
    m = OX.weekly_metrics(w)
    assert m.iloc[14]["ats_share_change"] == pytest.approx(-0.1)
    assert pd.isna(m.iloc[3]["ats_share_change"])                       # < 8 weeks of baseline
    panel = pd.DataFrame({"ticker": "X", "date": days.strftime("%Y-%m-%d")})
    p = OX.attach(panel, m).set_index("date")
    week14_avail = m.iloc[14]["available"]
    before = (pd.Timestamp(week14_avail) - pd.offsets.BDay(1)).strftime("%Y-%m-%d")
    assert p.loc[week14_avail, "ats_share_change"] == pytest.approx(-0.1)
    assert p.loc[before, "ats_share_change"] != pytest.approx(-0.1)    # not before publication
