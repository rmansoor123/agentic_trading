from barstore.system import detectors as X, rulebook


def test_every_result_belongs_to_a_strategy_and_both_sides_are_covered():
    p = rulebook.payload(); known = {s["n"]: s for s in p["strategies"]}; rows = p["results"]["rows"]
    assert {r["n"] for r in rows} <= set(known) and {r["side"] for r in rows} == {"buy", "short"}
    assert {r["grade"] for r in rows} <= {"promising", "inconclusive", "rejected"} and all(s["status"] in p["status"] for s in known.values())
    assert set(p["rules"]) == {"dip", "book", "sector", "jump"}


def test_the_first_run_is_kept_beside_the_corrected_one():
    r = rulebook.payload()["results"]; first = {(x["n"], x["side"]): x for x in r["first_run"]}
    assert r["label"] == "Baseline test" and len(first) == len(r["rows"]) == 40 and first[(22, "buy")]["trades"] == 5764


def test_a_strategy_is_rejected_only_when_every_side_is_and_hypotheses_have_no_result():
    p = rulebook.payload(); sides = {}
    for r in p["results"]["rows"]:
        sides.setdefault(r["n"], []).append(r["grade"])
    for s in p["strategies"]:
        if s["status"] == "rejected":
            assert set(sides[s["n"]]) == {"rejected"}
    assert not set(sides) & set(X.NEW) and set(X.HOW) == set(sides) | set(X.NEW)


def test_the_corrected_trading_results_cover_the_same_rules():
    r = rulebook.payload()["results"]; key = lambda rows: {(x["n"], x["side"]) for x in rows}
    assert key(r["traded"]) == key(r["rows"]) and all(x["cost"] > 0 and x["grade"] in ("promising", "inconclusive", "rejected", "under validation") for x in r["traded"])
