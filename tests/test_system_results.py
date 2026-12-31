from barstore.system import rulebook


def test_every_result_belongs_to_a_strategy_and_both_sides_are_covered():
    p = rulebook.payload(); known = {s["n"] for s in p["strategies"]}; rows = p["results"]["rows"]
    assert {r["n"] for r in rows} <= known and {r["side"] for r in rows} == {"buy", "short"}
    assert not any(r["grade"] == "PASS" for r in rows)          # the page says so in words
    assert set(p["rules"]) == {"dip", "book", "sector", "jump"}
