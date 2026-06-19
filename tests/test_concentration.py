from barstore.risk.concentration import limit_by_sector


def test_caps_per_sector_dropping_lowest_ranked():
    # ranked best-first; all Tech, max 2 -> keep the first two
    kept = limit_by_sector(["A", "B", "C"], {"A": "Tech", "B": "Tech", "C": "Tech"}, 2)
    assert kept == ["A", "B"]


def test_respects_distinct_sectors():
    kept = limit_by_sector(
        ["A", "B", "C"], {"A": "Tech", "B": "Energy", "C": "Tech"}, max_per_sector=1)
    assert kept == ["A", "B"]            # C dropped: Tech already full


def test_unknown_sector_grouped_together():
    kept = limit_by_sector(["A", "B"], {}, max_per_sector=1)
    assert kept == ["A"]                 # both UNKNOWN -> only one kept
