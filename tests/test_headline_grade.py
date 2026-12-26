import pytest
from barstore import headline_grade as H


def _g(title, ticker, name, side, health=False):
    return H.grade([{"date": "2026-12-24T12:00:00", "title": title, "link": "https://x"}], ticker, name, side, health)["grade"]


@pytest.mark.parametrize("title,ticker,name,side,want", [
    ("Ondas lands $60M European NATO defense contract, shares rise", "ONDS", "Ondas Holdings", 1, "solid"),
    ("Nucor Projects Strong Q4 Earnings on Steel Mills Unit Strength", "NUE", "Nucor Corp", 1, "solid"),
    ("Sandisk (SNDK) Stock Falls As Weak NAND Outlook Hits Chip Sector", "SNDK", "Sandisk Corp", -1, "solid"),
    ("Cohu loses 8% amid a broad pullback in chip-related shares", "COHU", "Cohu Inc", -1, "explained"),
    ("Mobile Security Software Market Forecast to Grow to $44.37 Billion, Profiling CrowdStrike", "CRWD", "CrowdStrike Holdings", 1, "none"),
    ("Shopify (SHOP) Stock Sinks As Market Gains: What You Should Know", "SHOP", "Shopify Inc", 1, "none"),
    ("Comcast to Host Fourth Quarter and Full Year 2026 Earnings Conference Call", "CMCSA", "Comcast Corp", 1, "none"),
    ("Keysight Technologies secures $40.25M Air Force contract", "KEYS", "Keysight Technologies", -1, "other"),       # good news is not why it fell
    ("Roblox faces FTC lawsuit over child safety", "RBLX", "Roblox Corp", 1, "other"),
    ("Boeing says GE engine fix is critical for 777X approval", "GE", "General Electric", 1, "none"),               # two-letter ticker, everyday first word
    ("ReviR Reports Positive Phase 1 Results for RTX-117", "RTX", "RTX Corp", 1, "none"),
])
def test_only_real_reasons_count(title, ticker, name, side, want):
    assert _g(title, ticker, name, side) == want


def test_drug_news_counts_for_healthcare_only():
    x = ("Acme wins FDA approval", "ACME", "Acme Bio", 1)
    assert _g(*x, True) == "solid" and _g(*x, False) == "other"


def test_the_story_that_reports_the_move_comes_first():
    a = [{"date": "2026-12-21", "title": "Acme signs supply agreement", "link": "1"}, {"date": "2026-12-22", "title": "Acme jumps after it wins $1B contract", "link": "2"}]
    assert H.grade(a, "ACME", "Acme Corp", 1)["headline"]["link"] == "2"
