import pytest

from barstore.news_reason import reason


def A(*t):
    return [{"title": x, "date": f"2026-12-2{i}", "link": ""} for i, x in enumerate(t)]


@pytest.mark.parametrize("titles,reported,want", [
    (["AppLovin to Acquire Acme in $1.5 Billion All-Cash Deal"], False, "takeover"),
    (["Acme Announces Pricing of $250M Public Offering"], False, "share_sale"),
    (["Acme Announces Third Quarter Results", "Acme prices public offering"], True, "share_sale"),
    (["Acme drug meets goal in Phase 3 trial"], False, "drug"),
    (["Acme Selected for $3.1 Billion Contract"], False, "deal"),
    (["Acme cut to neutral: analyst downgrade"], False, "analyst"),
    (["SHAREHOLDER ALERT: Pomerantz Law Firm Investigates Acme"], False, "none"),
    (["Oil slips again"], False, "none"),
    ([], True, "earnings"),
    (["Acme opens a new office"], False, "other")])
def test_reason(titles, reported, want):
    assert reason(A(*titles), "ACM", "Acme Inc", reported)[0] == want
