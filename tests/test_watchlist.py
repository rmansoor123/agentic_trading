import pandas as pd
import pytest

from barstore import watchlist as W
from barstore.adapters.eodhd import EODHDAdapter


def _table(cols):
    idx = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2025-10-01", periods=280)]
    return pd.DataFrame(cols, index=idx, dtype=float)


def test_running_needs_the_gain_the_high_and_real_trading():
    up = [10.0] * 262 + [10 + 0.25 * i for i in range(18)]
    c = _table({"UP": up, "THIN": up, "CHEAP": [x / 4 for x in up], "FADED": up[:-1] + [13.2], "FLAT": [10.0] * 280})
    dv = c * 0 + 1e7
    dv["THIN"] = 1e5
    r = W.running(c, dv)
    assert r["ticker"].tolist() == ["UP"]
    x = r.iloc[0]
    assert x["gain"] == pytest.approx(0.425) and x["from_high"] == 0 and x["days"] == 6


def test_a_split_does_not_look_like_a_run():
    c = _table({"A": [10.0] * 270 + [100.0] * 10, "B": [100.0] * 270 + [25.0] * 10})
    s = pd.DataFrame({"ticker": ["A", "B"], "ex_date": [c.index[270]] * 2, "value": [0.1, 4.0]})
    a = W.split_adjusted(c, s)
    assert a["A"].tolist() == [100.0] * 280 and a["B"].tolist() == [25.0] * 280


def test_themes_group_shared_industries_and_pool_the_rest():
    rows = [{"ticker": t, "industry": i, "market_cap": m} for t, i, m in
            (("A", "Security", 1), ("B", "Security", 5), ("C", "Metals", 9), ("D", None, 2))]
    assert [(g["theme"], [s["ticker"] for s in g["stocks"]]) for g in W.themes(rows)] == \
        [("Security", ["B", "A"]), ("Others", ["C", "D"])]


def test_the_headline_is_about_the_company_not_a_round_up():
    a = [{"date": "2026-12-23", "title": "Biggest stock movers Wednesday: MDXG, WYY, SMX", "link": ""},
         {"date": "2026-12-22", "title": "WidePoint Selected for $3.1 Billion DHS Contract", "link": ""},
         {"date": "2026-12-24", "title": "Oil slips again", "link": ""}]
    assert W.best_headline(a, "WYY", "Widepoint")["date"] == "2026-12-22"
    assert W.best_headline(a[:1], "WYY", "Widepoint") is None
    a.append({"date": "2026-12-25", "title": "Why Is WidePoint Stock Surging?", "link": ""})
    assert W.best_headline(a, "WYY", "Widepoint")["date"] == "2026-12-22"           # news before opinion


@pytest.mark.parametrize("title,ticker,name,target", [
    ("AppLovin to Acquire Criteo in $1.5 Billion All-Cash Deal", "CRTO", "Criteo S.A.", True),
    ("SIFCO stock surges on $230M acquisition offer from Arcline", "SIF", "SIFCO Industries", True),
    ("Fortinet (FTNT) Adds Capabilities With A UK Security Acquisition", "FTNT", "Fortinet", False),
    ("Should You Buy BlackBerry as Earnings Rise?", "BB", "BlackBerry", False),
    ("Fortinet to acquire Smallco for $90M", "FTNT", "Fortinet", False)])
def test_takeover_flag_is_for_the_company_being_bought(title, ticker, name, target):
    assert W.is_takeover_target(title, ticker, name) is target


def test_fetch_news_reads_titles_and_links():
    class R:
        def raise_for_status(self): pass
        def json(self): return [{"date": "2026-12-24T17:09:00+00:00", "title": "M&amp;A news", "link": "https://x"}, {"title": None}]
    got = EODHDAdapter("k", http_get=lambda *a, **k: R()).fetch_news("A", "2026-12-20")
    assert got == [{"date": "2026-12-24T17:09:00+00:00", "title": "M&A news", "link": "https://x"}]
