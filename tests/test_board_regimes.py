"""What the evening board adds in phases 7.1 and 8: original orders stay, conditions are shown but never rank unless usable, the checklist before `validated`, and two runs must agree before a study is kept."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import precompute_board as G  # noqa: E402
from barstore.alpha import board as B  # noqa: E402
from barstore.regime import groups, market, suit as U  # noqa: E402
from barstore.trade import paper as PT, rules as R  # noqa: E402

CELL = lambda e, l, n=500: {"early": [n, e, 0.0], "late": [n, l, 0.0]}


def test_a_poor_state_needs_losses_in_both_periods_and_enough_cases():
    s = {"cells": {"momentum|buy|63": {"market|rolling over": CELL(-.01, -.002), "market|range": CELL(-.01, .002), "group|lagging": CELL(-.01, -.01, 199)}}}
    f = lambda m, g="": [x["poor"] for x in U.past(s, "momentum", "buy", 63, m, g)]
    assert f("rolling over") == [True] and f("range") == [False] and f("", "lagging") == [False] and f("stress") == [] and U.past({}, "momentum", "buy", 63, "range", "") == []


def test_conditions_belong_to_their_strategy_side_and_time():
    assert U.conditions("momentum", "buy", 63) == ["3"] and U.conditions("momentum", "short", 63) == ["10"] and U.conditions("leader", "buy", 42) == [] and U.conditions("emerging", "buy", 10) == []
    a = {"market": market.STRONG_BULL, "firm": market.STRESS, "group": groups.LAGGING}
    x = U.meets({}, "momentum", "buy", 63, a)[0]
    assert x["met"] and not x["usable"] and U.meets({}, "momentum", "short", 63, a)[0]["met"]
    got = U.meets({"verdicts": {"3": {"usable": True, "parts": [{"h": 63, "made": {"early": .1, "late": .2}, "made_rest": {"early": 0, "late": 0}}]}}}, "momentum", "buy", 63, a | {"market": market.RANGE})[0]
    assert got["usable"] and not got["met"] and got["with"] == {"early": .1, "late": .2}


def test_the_shipped_study_says_what_the_research_found():
    s = U.shipped()
    assert len(s["verdicts"]) == 16 and all(v["usable"] <= v["held"] for v in s["verdicts"].values())
    assert all(a and b for a, b in s["controls"]["planted"].values()) and all(x["held"] == 0 for x in s["controls"]["nothing"].values())
    assert all(k.split("|")[1] in ("buy", "short") for k in s["cells"])


def test_an_order_is_shown_as_it_was_first_written():
    o = lambda close, day: {"id": "x", "plan": "p", "what": "order", "session": day, "price": close, "shares": 40, "note": json.dumps(PT.order(R.USUAL, 1, 10, close, .02, 40, None)), "known_on": day}
    e = pd.DataFrame([o(100.0, "2027-01-04"), {**o(100.0, "2027-01-05"), "what": "opened"}, o(150.0, "2027-01-06")])
    got = G.instructions(e)[("x", "p")]
    assert got["signal"] == 100.0 and got["written"] == "2027-01-04" and got["limit"] == 103.0 and got["shares"] == 40
    assert G.instructions(None) == {} and G.instructions(e.iloc[1:2]) == {}


def test_nothing_is_validated_before_every_line_is_met():
    from test_paper_trades import world
    y = R.strategy("leader", "buy", 42, R.USUAL)
    t = {"evidence": {"leader|buy|42": {"strategy": y, "proven": True}}}
    c = G.promotion(t, None, None, world({"AAA": [100.0] * 30}, 30), [y])[y]
    assert c[0]["ok"] and not any(x["ok"] for x in c[1:])
    w = G.why_not({"class": B.PAPER}, None, 1.0, False, False, c)
    assert w == ["its paper trades meet 0 of the 10 lines needed"]
    assert G.why_not({"class": B.PAPER}, None, 1.0, False, False, [{**c[0], "ok": False}])[0] == "its past gain could be luck"


def test_readiness_is_judged_from_the_first_evening():
    from test_paper_trades import world
    w = world({"AAA": [*[100.0] * 20, *np.linspace(100, 60, 10)]}, 30)
    q = pd.DataFrame([{"ticker": "AAA", "side": "buy", "kind": "leader", "h": 42, "report_in": np.nan}])
    had = pd.DataFrame([{"id": "x", "ticker": "AAA", "side": "buy", "kind": "leader", "h": 42, "first": str(w.days[19]), "seen": str(w.days[28])}])
    assert G.standing_now(q, had, w, str(w.days[29])) == ["invalidated"] and G.standing_now(q, None, w, str(w.days[29])) != ["invalidated"]


def test_a_study_is_kept_only_when_two_runs_agree(tmp_path):
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
        for n in ("verdicts", "suit", "market", "turns", "momentum", "compression", "breakouts", "controls", "waves_5", "waves_10", "waves_21", "waves_42", "waves_63"):
            (tmp_path / d / f"{n}.json").write_text("{}")
    (tmp_path / "b/waves_5.json").write_text('{"x":1}')
    kept = ROOT / "src/barstore/regime/study.json"
    was = kept.read_bytes()
    r = subprocess.run([sys.executable, ROOT / "scripts/ship_phase8.py", tmp_path / "a", tmp_path / "b", "2027-01-01"], capture_output=True, text=True)
    assert r.returncode and "waves_5" in r.stderr and kept.read_bytes() == was
