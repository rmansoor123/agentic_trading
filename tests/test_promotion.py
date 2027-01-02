"""Validated only when every line holds, for the exact strategy, on forward records counted by opportunity."""
import numpy as np
import pandas as pd
import pytest

from barstore.trade import follow as F, promote as M, rules as R

S = R.strategy("leader", "buy", 5, R.USUAL)
DAYS = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2027-01-04", periods=140)]
PAST = {"strategy": S, "proven": True}
GOOD = {"a_year": .2, "fall": -.1, "sharpe": 1.5, "same_sharpe": .8, "ahead": .004}


def written(evenings=100, each=6, net=.01, names=300, seed=0, drop=0):
    """Opportunities and their events. drop: every n-th never gets an ending; every seventh was not filled."""
    r, seen, ev = np.random.default_rng(seed), [], []
    for t in range(evenings):
        for k in range(each):
            i, n = f"{t}-{k}", len(seen)
            seen.append((i, f"T{(t * each + k) % names}", DAYS[t], S, R.USUAL.id, 5))
            if n % 7 == 0:
                ev.append((i, R.USUAL.id, "not filled", None))
                continue
            ev.append((i, R.USUAL.id, "opened", None))
            if not drop or n % drop:
                ev.append((i, R.USUAL.id, "closed", net + r.normal(0, .02)))
    return pd.DataFrame(seen, columns=["id", "ticker", "first", "strategy", "main", "h"]), pd.DataFrame(ev, columns=["id", "plan", "what", "net"])


def test_every_line_is_needed():
    r = M.record(*written(), DAYS, S)
    assert r["seen"] == 600 and r["unfilled"] == 86 and r["completed"] == 514 and r["evenings"] == 100 and r["known"] == 1 and r["low"] > 0
    assert M.passed(M.checks(PAST, r, GOOD)) and M.nearly(PAST, r)
    for k, v in (("a_year", -.01), ("fall", -.3), ("sharpe", .7), ("ahead", -.001)):
        assert not M.passed(M.checks(PAST, r, GOOD | {k: v})), k
    for k, v in (("evenings", 59), ("completed", 99), ("cases", 29.9), ("periods", 5.9), ("low", -.001), ("known", .94)):
        assert not M.passed(M.checks(PAST, r | {k: v}, GOOD)), k
    assert not M.passed(M.checks(PAST | {"proven": False}, r, GOOD)) and not M.passed(M.checks(PAST | {"strategy": "another"}, r, GOOD)) and not M.passed(M.checks(PAST, r, None)) and not M.passed([])


def test_nothing_bought_counts_as_zero_and_missing_results_count_against_it():
    a = M.record(*written(net=.01), DAYS, S)
    seen, ev = written(net=.01)
    assert a["by_opp"] == pytest.approx(ev["net"].sum() / 600, abs=1e-4)
    b = M.record(*written(net=.01, drop=10), DAYS, S)
    assert b["known"] < .95 and b["unresolved"] > 0 and b["evenings"] < a["evenings"]
    assert M.record(None, None, DAYS, S)["seen"] == 0


def test_many_trades_at_once_are_few_cases():
    assert M.independent(["A"] * 10, range(10), 5) == (2 / 5, 2)                      # one stock every evening: two holding times, each told five times
    c, p = M.independent([f"T{i}" for i in range(40)], [0] * 40, 21)
    assert c == 40 and p < .1                                                          # one evening of forty stocks: many names, but only one moment
    c, _ = M.independent([f"T{i}" for i in range(210)], np.arange(210), 21)
    assert c == 10


def test_a_record_of_luck_is_rarely_validated():
    got = 0
    for s in range(40):
        r = M.record(*written(net=0.0, seed=s), DAYS, S)
        got += r["low"] is not None and r["low"] > 0
    assert got <= 4


def test_the_program_never_promotes():
    """Phase 8.1: every line met, and still a paper candidate: a person decides."""
    from barstore.alpha import board as B
    from barstore.trade import promote as P
    assert P.AUTOMATIC is False
    past = {"strategy": "s", "proven": True, "early": {"n": 500, "net": .02}, "late": {"n": 500, "net": .02}}
    say = lambda f: B.classify(True, True, False, "s", past, f)
    assert say({"strategy": "s", "passed": True, "allowed": P.AUTOMATIC}) == B.PAPER and say({"strategy": "s", "passed": True}) == B.PAPER
