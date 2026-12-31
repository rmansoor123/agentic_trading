from barstore.lab import experiments
from barstore.system import coverage as C, detectors as X, rulebook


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
    for r in p["results"]["traded"]:
        sides.setdefault(r["n"], []).append(r)
    for s in p["strategies"]:
        if s["n"] in sides:
            assert (s["status"] == "rejected") == ({r["grade"] for r in sides[s["n"]]} == {"rejected"})
            assert s["note"].count("Baseline test") == 1 and s["note"].count("a trade after costs") == len(sides[s["n"]])          # the page's own figures, once
    assert not set(sides) & set(X.NEW) and set(X.HOW) == set(sides) | set(X.NEW)


def test_every_verdict_follows_from_its_own_numbers():
    r = rulebook.payload()["results"]; key = lambda rows: {(x["n"], x["side"]) for x in rows}
    assert key(r["traded"]) == key(r["rows"]) and {x["grade"] for x in r["traded"]} <= set(r["labels"]) and r["tried"] >= 86
    for x in r["traded"]:
        assert x["cost"] > 0 and abs(x["gross"] - x["cost"] - x["net"]) < .02 and x["low"] <= x["ex"] <= x["high"] and x["net_low"] <= x["net"] <= x["net_high"]
        assert (x["grade"] == "restricted") == (x["since"] is None) == (C.since(r["coverage"], x["n"]) is None)
        if x["grade"] == "promising": assert x["p"] < .05 and min(x["early"], x["late"], x["double_cost"]) > 0
        if x["grade"] == "rejected": assert x["high"] < .5
        if x["grade"] == "inconclusive": assert x["high"] >= .5
        if x["grade"] == "under validation": assert x["p_all"] < .05


def test_every_test_is_written_down():
    rows = experiments.read(); seen = {k for x in rows if x["family"] == "strategies" for k in x["rules"]}
    assert {f"{x['n']} {x['side']}" for x in rulebook.payload()["results"]["traded"]} <= seen and {f"{n} buy" for n in X.NEW if X.HOW[n][0]} <= seen
    assert experiments.looked(rows, "22 buy") and not experiments.looked(rows, "36 buy") and all(x["outcome"] for x in rows)
