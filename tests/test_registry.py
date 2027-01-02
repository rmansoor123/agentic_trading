"""The register of opportunities: the contract, evidence by exact plan, short risk, identity over evenings, one stock in several places, traders."""
import copy
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from barstore.registry import contract as C, evidence as E, options as OP, personas as PE, plans as P, quality as Q, shorts as S, sources as SO, store as ST, together as TO, waves as WV

ROOT = Path(__file__).resolve().parents[1]


# the contract
def test_a_test_counts_only_for_exactly_its_plan():
    a = C.plan(version="1", exit="5 sessions", costs="costs")
    assert C.differs(a, dict(a)) == [] and C.differs(a, a | {"exit": "20% stop"}) == ["exit"]
    t = [P.T("x", a, C.PROMISING, "s")]
    own = E.strategy("k", "K", "m", "swing", 5, "buy", a, t, "", "")
    other = E.strategy("k", "K", "m", "swing", 5, "buy", a | {"exit": "20% stop"}, t, "", "")
    assert own["history"] == C.PROMISING and other["history"] == C.UNTESTED and other["context"][0]["differs"] == ["exit"]
    assert own["version"] != other["version"]


def test_every_part_of_a_plan_is_part_of_its_name():
    a = C.plan(version="1")
    assert len({C.fingerprint(a | {k: "other"}) for k in C.PARTS} | {C.fingerprint(a)}) == len(C.PARTS) + 1
    with pytest.raises(ValueError):
        C.plan(colour="red")


def test_classes_need_both_periods():
    assert C.classify(.01, .01, .001, .001, .02, .02, .01) == C.PROMISING
    assert C.classify(.01, .01, .001, .001, .02, .02, .30) == C.INCONCLUSIVE
    assert C.classify(.01, .01, -.001, .001) == C.INCONCLUSIVE
    assert C.classify(-.01, -.01, -.02, -.02, -.001, .001) == C.REJECTED
    assert C.classify(-.01, -.01, -.02, -.02, .001, .001) == C.INCONCLUSIVE
    assert C.classify(None, .01) == C.RESEARCHED


def test_who_may_be_paper_traded():
    whole = C.plan(**{k: "x" for k in C.PARTS})
    assert C.eligible(C.UNTESTED, whole) == C.PAPER_OK and C.eligible(C.REJECTED, whole) == C.RESEARCH_ONLY and C.eligible(C.DESCRIPTIVE, whole) == C.NOT_A_TRADE
    assert C.eligible(C.PROMISING, whole | {"stop": "x"} | {"exit": "not defined"}) == C.RESEARCH_ONLY


def test_nothing_is_validated_or_promoted(tmp_path):
    ev = E.build(tmp_path)
    assert ev["validated"] == 0 and not any(s["forward"]["class"] == C.VALIDATED or s["promotion"]["automatic"] for s in ev["strategies"].values())
    assert all(s["history"] in C.HISTORY for s in ev["strategies"].values())
    assert ev["strategies"]["plan.short.score"]["history"] == C.UNTESTED                                  # the plan of the page is another than the one tested
    assert ev["strategies"]["book.daily"]["history"] == C.REJECTED and ev["strategies"]["book.daily"]["eligibility"] == C.RESEARCH_ONLY


# shorts
LIQUID = {"si": .02, "dollars": 500e6, "vol_21": .02, "gap_up": .1, "up_5": .2, "jumps": 0, "no_price": 0, "days_to_cover": 1.0, "rose_5": 0.0}


def test_an_unknown_borrow_is_never_available():
    for f in ({}, LIQUID | {"si": None}, LIQUID | {"si": float("nan")}):
        b = S.look(f)
        assert b["status"] == S.UNKNOWN and not b["feasible"] and not b["confirmed"]
    ok = S.look(LIQUID)
    assert ok["status"] == S.LIKELY and ok["feasible"] and not ok["confirmed"]
    hard = S.look(LIQUID | {"si": .4})
    assert hard["status"] == S.HARD and not hard["feasible"] and hard["squeeze"]
    assert S.look({"si": .4})["status"] == S.HARD


def test_a_stop_is_no_limit_and_the_worst_cases_stay():
    b = S.look(LIQUID | {"up_5": .9}, 5, .20, -5.51)
    assert "not a limit" in b["stop"] and b["stressed"] == -5.51 and b["stressed_account"] == pytest.approx(-.1102)
    assert "551%" in b["no_limit"] and "nine times" in b["no_limit"]
    assert S.look(LIQUID | {"up_5": .9}, 5, .20)["stressed"] == -.9
    tests = [t for s in P.STRATEGIES.values() for t in s["tests"]]
    assert min(t["worst"] for t in tests if t.get("worst")) <= -5.51


def test_four_counts_are_kept_apart():
    rows = [{"ticker": "A", "borrow": S.look(LIQUID)}, {"ticker": "A", "borrow": S.look(LIQUID)}, {"ticker": "B", "borrow": S.look({})}, {"ticker": "C", "borrow": S.look(LIQUID | {"si": .4})}]
    n = S.counts(rows, 7, 2)
    assert (n["identified"], n["probably_easy"], n["unknown"], n["hard"], n["feasible"], n["modeled_fills"], n["paper_positions"], n["confirmed"], n["real_positions"]) == (3, 1, 1, 1, 1, 7, 2, 0, 0)


def prices(path, closes: dict, last: str = "2026-12-31"):
    days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end=last, periods=len(next(iter(closes.values()))))]
    b = pd.concat([pd.DataFrame({"ticker": t, "date": days, "open": c, "high": c, "low": c, "close": c, "volume": 1e6}) for t, c in closes.items()])
    b.dropna(subset=["close"]).to_parquet(path / "bars.parquet", index=False)
    pd.DataFrame({"ticker": list(closes), "name": list(closes), "industry": "I", "sector": "S", "market_cap": 1e9, "shares_outstanding": 1e8}).to_parquet(path / "securities.parquet", index=False)
    pd.DataFrame({"ticker": [], "ex_date": [], "type": []}, dtype=object).to_parquet(path / "corporate_actions.parquet", index=False)
    return days


def test_facts_know_gaps_halts_and_old_prices(tmp_path):
    n = 60
    jump = [10.0] * 30 + [15.0] * 30
    gone, hole = [5.0] * 50 + [np.nan] * 10, [5.0] * 20 + [np.nan] * 3 + [5.0] * 37
    days = prices(tmp_path, {"SPY": [100.0] * n, "JMP": jump, "GON": gone, "HOL": hole})
    f = S.facts(tmp_path, ["JMP", "GON", "HOL", "NIX"], days[-1])
    assert f["JMP"]["gap_up"] == pytest.approx(.5) and f["JMP"]["jumps"] == 1 and f["JMP"]["si"] is None
    assert f["GON"]["last_price"] == days[49] and f["HOL"]["no_price"] == 3 and "close" not in f["NIX"]


# the same opportunity from evening to evening
def rec(t="AAA", side="buy", strategy="system.dip", state="Waiting for trigger", day="2026-12-31", expiry=None, **k):
    r = C.blank()
    r["identity"] |= {"ticker": t, "strategy": strategy, "strategy_version": "v", "name": t}
    r["time"] |= {"as_of": day, "recorded_at": day + "T22:00:00+00:00", "expiry": expiry}
    r["origin"] |= {"module": k.get("module", "system")}
    r["classification"] |= {"side": side, "horizon": k.get("h", 21), "personas": k.get("who", ["swing"])}
    r["evidence"] |= {"history": k.get("history", C.INCONCLUSIVE), "eligibility": C.PAPER_OK, "families": {"sides": k.get("fam", {}), "says": []}}
    r["feasibility"] |= {"dollars_a_day": k.get("dollars", 1e8), "data": "prices of the evening", "borrow": S.look(k.get("facts", LIQUID)) if side == "short" else None}
    r["market"]["sector"], r["plan"]["entry"] = "S", {"how": "next open", "price": 10.0}
    r["lifecycle"] |= {"state": state, "reason": "why"}
    return r


def evening(past, rows, day, every=None, **k):
    out, ev, twice = ST.join(rows, every or [False] * len(rows), past, day, **k)
    return out, ev, twice


def test_one_opportunity_keeps_its_name_and_its_history():
    a, e1, _ = evening({}, [rec()], "2026-12-30")
    log = pd.DataFrame(e1)
    b, e2, _ = evening(ST.now(log), [rec(state="Ready")], "2026-12-31")
    assert a[0]["identity"]["id"] == b[0]["identity"]["id"] == "AAA-buy-system.dip-2026-12-30" and b[0]["time"]["discovered"] == "2026-12-30"
    assert [(x["was"], x["state"]) for x in e2] == [("Waiting for trigger", "Ready")]
    log = pd.concat([log, pd.DataFrame(e2)])
    _, e3, _ = evening(ST.now(log), [rec(state="Ready")], "2027-01-04")
    assert e3 == []
    _, e4, _ = evening(ST.now(log), [], "2027-01-05")
    assert e4[0]["state"] == "Expired"
    c, _, _ = evening(ST.now(pd.concat([log, pd.DataFrame(e4)])), [rec()], "2027-01-06")
    assert c[0]["identity"]["id"].endswith("2027-01-06")


def test_a_daily_trade_is_new_every_evening_and_runs_its_time():
    row = lambda d: rec(strategy="practice.strongest", side="short", state="Selected for paper trading", expiry="2027-01-06", day=d)
    _, e1, _ = evening({}, [row("2026-12-30")], "2026-12-30", [True])
    b, e2, _ = evening(ST.now(pd.DataFrame(e1)), [row("2026-12-31")], "2026-12-31", [True])
    assert {x["id"][-10:]: x["state"] for x in e2} == {"2026-12-31": "Selected for paper trading", "2026-12-30": "Open"}
    at = ST.now(pd.concat([pd.DataFrame(e1), pd.DataFrame(e2)]))
    _, e3, _ = evening(at, [], "2027-01-06")
    assert {x["state"] for x in e3} == {"Closed"}


def test_a_module_that_failed_ends_nothing_and_a_stock_without_prices_is_unresolved():
    _, e1, _ = evening({}, [rec()], "2026-12-01")
    past = ST.now(pd.DataFrame(e1))
    assert evening(past, [], "2026-12-31", seen=set())[1] == []
    assert evening(past, [], "2026-12-31", seen={"system.dip"}, last={"AAA": "2026-12-10"})[1][0]["state"] == "Unresolved"


def test_the_same_lead_twice_is_kept_once():
    out, ev, twice = evening({}, [rec(), rec()], "2026-12-31")
    assert len(out) == len(ev) == len(twice) == 1


def test_an_evening_is_written_once_and_a_changed_file_is_found(tmp_path):
    ev = {"strategies": {"system.dip": {"version": "a", "history": "inconclusive", "forward": {"class": None, "genuine_evenings": 0}, "eligibility": "x"}}}
    for day, v in (("2026-12-30", "a"), ("2027-01-04", "b")):
        ev["strategies"]["system.dip"]["version"] = v
        out, e, _ = evening(ST.now(ST.load(tmp_path)[1]), [rec(day=day)], day)
        ST.write(tmp_path, day, ST.tables(out, e, ev), {"recorded_at": "x"}, "now")
    assert ST.missed(tmp_path, "2027-01-04") == ["2026-12-31"] and ST.faults(tmp_path) == []
    assert [(x["what"], x["was"], x["now"]) for x in ST.changed(tmp_path)] == [("version", "a", "b")]
    with pytest.raises(Exception):
        ST.write(tmp_path, "2027-01-04", ST.tables(out, e, ev), {}, "now")
    f = ST.home(tmp_path) / "records/2026-12-30.parquet"
    pd.read_parquet(f).assign(state="Closed").to_parquet(f, index=False)
    from barstore.trade import commit
    with pytest.raises(commit.Broken):
        ST.load(tmp_path)


# one stock in several places
def view(r, i):
    r = copy.deepcopy(r)
    r["identity"]["id"] = i
    return r


def test_disagreement_is_explained():
    short_, long_ = view(rec(side="short", strategy="practice.strongest", h=5, module="practice"), "1"), view(rec(strategy="system.sector", h=63), "2")
    row = TO.by_stock([short_, long_], [], {}, {})[0]
    assert row["kind"] == "other horizons" and row["sides"] == ["buy", "short"] and "Both can be right" in row["words"]
    row = TO.by_stock([short_, view(rec(strategy="system.sector", h=5), "2")], [], {}, {})[0]
    assert row["kind"] == "conflict"


def test_the_same_reason_is_one_opinion():
    a, b = view(rec(strategy="system.dip"), "1"), view(rec(strategy="plan.buy.dip", module="plan"), "2")
    assert TO.by_stock([a, b], [], {}, {})[0]["kind"] == "same reason"
    assert TO.by_stock([a, view(rec(strategy="system.sector"), "3")], [], {}, {})[0]["kind"] == "agree"


def test_who_said_no_is_shown():
    row = TO.by_stock([view(rec(), "1")], [{"ticker": "AAA", "module": "plan", "side": "buy", "source": "Morning plan", "why": "three stronger picks"}], {"AAA": {"movers": "moved +9%"}}, {})[0]
    assert row["passed_over"][0]["why"] == "three stronger picks" and row["elsewhere"]["movers"]


# qualities and traders
def whole(r, **s):
    st = {"tests": [], "forward": {"genuine_evenings": 0}} | s
    r["ranking"]["qualities"] = Q.look(r, st)
    return r


def test_seven_qualities_are_never_added_up():
    q = whole(rec())["ranking"]["qualities"]
    assert set(Q.NAMES) <= set(q) and not {"score", "confidence", "total"} & set(q)
    assert q["value"] is None                                                                      # no test, no expected value


def test_expected_value_only_from_the_exact_plan():
    t = {"mean_gain": .10, "mean_loss": -.08, "won": .5, "cost": .004, "n": 100, "low": -.01, "high": .02, "net": None}
    v = Q.value({"tests": [t], "context": []})
    assert v["net"] == pytest.approx(.006) and v["ahead"] == [-.01, .02]
    assert Q.value({"tests": [], "context": [t]}) is None


def test_traders_abstain_and_shorts_nobody_confirmed_are_asked_about():
    rows = [view(rec(), "1"), view(rec("BBB", "short", facts=LIQUID | {"dollars": 30e6, "si": .05}, dollars=30e6), "2"), view(rec("CCC", history=C.REJECTED), "3"), view(rec("DDD", dollars=1e6), "4")]
    x = {t["key"]: t for t in PE.lists([whole(r) for r in rows])}
    assert x["scalper"]["abstains"] and not x["scalper"]["able"] and x["day"]["abstains"] and x["day"]["abstains_why"]
    sw = x["swing"]["sides"]
    assert sw["buy"]["ids"] == ["1"] and sw["short"]["ids"] == [] and sw["ask"]["ids"] == ["2"]
    assert sum(w["count"] for w in x["swing"]["left_out"]) == 3


def test_no_evening_lead_is_a_day_trade():
    st = E.strategy("rule.1.buy", "R", "strategies", "swing", 1, "buy", C.plan(), [], "", "")
    assert "day" not in PE.who(st, "trend", 1) and "scalper" not in PE.who(st, "trend", 1)
    assert "position" in PE.who(st, "trend", 42) and "swing" not in PE.who(st, "trend", 42)


# what is named exists
def test_every_source_named_is_there():
    for w in [*(d["source"] for d in WV.DEFINITIONS), *(f["source"] for f in WV.FORECASTS if f["source"])]:
        assert (ROOT / w).exists(), w
    assert {f["state"] for f in WV.FORECASTS} == {WV.SUPPORTED, WV.EXPERIMENTAL, WV.NONE} and len(WV.FORECASTS) == 10


def test_options_measures_by_hand():
    c = pd.DataFrame([("AAA", "2026-12-31", "2027-01-15", 100.0, t, b, a, iv, v, o) for t, b, a, iv, v, o in (("C", 2.0, 2.2, .30, 100, 400), ("P", 1.8, 2.0, .34, 50, 100))], columns=["underlying", "date", "expiry", "strike", "type", "bid", "ask", "iv", "volume", "oi"])
    m = OP.measures(c, pd.Series({"AAA": 100.0})).loc["AAA"]
    assert (m["pc_volume"], m["pc_oi"], m["iv"], m["move"]) == (pytest.approx(.5), pytest.approx(.25), pytest.approx(.32), pytest.approx(.04))
    bad = OP.measures(c.assign(bid=0.0), pd.Series({"AAA": 100.0}))
    assert "move" not in bad or pd.isna(bad.loc["AAA"]["move"])


def test_a_short_without_a_borrow_status_is_no_record():
    r = view(rec(side="short"), "1")
    assert C.faults(r) == []
    r["feasibility"]["borrow"] = None
    assert C.faults(r) == ["a short without a borrow status"]


def test_the_evening_job_from_end_to_end(tmp_path):
    import precompute_registry as job
    prices(tmp_path, {"SPY": [100.0] * 60, "AAA": [20.0 + i / 10 for i in range(60)], "BBB": [30.0] * 60})
    (tmp_path / "opportunity").mkdir()
    pick = {"ticker": "AAA", "source": "Dip buy", "close": 25.9, "stop_pct": -.05, "target_pct": .1, "hold": 10, "exit_date": "2027-01-15", "why": ["rising"], "report_date": None}
    (tmp_path / "plan.json").write_text(json.dumps({"as_of": "2026-12-31", "buys": [pick], "shorts": [pick | {"ticker": "BBB", "source": "Tested short score", "stop_pct": .2, "target_pct": None}], "left_out": []}))
    page = job.main(str(tmp_path), dt.datetime(2026, 12, 31, 23, tzinfo=dt.timezone.utc))
    assert page["recorded"] and len(page["records"]) == 2 and page["faults"] == [] and page["modules"]["intel"]["problem"]
    short = next(r for r in page["records"] if r["classification"]["side"] == "short")
    assert short["feasibility"]["borrow"]["status"] == S.UNKNOWN and short["evidence"]["history"] == C.UNTESTED and short["forecast"]["expected_return"] is None
    again = job.main(str(tmp_path), dt.datetime(2026, 12, 31, 23, 30, tzinfo=dt.timezone.utc))
    assert again["evenings"] == 1 and again["records"] == page["records"]


def test_after_the_open_nothing_is_written(tmp_path):
    import precompute_registry as job
    prices(tmp_path, {"SPY": [100.0] * 60, "AAA": [20.0] * 60})
    (tmp_path / "opportunity").mkdir()
    (tmp_path / "plan.json").write_text(json.dumps({"as_of": "2026-12-31", "buys": [{"ticker": "AAA", "source": "Dip buy", "close": 20.0, "stop_pct": -.05, "target_pct": .1, "hold": 10, "exit_date": "2027-01-15", "why": [], "report_date": None}], "shorts": [], "left_out": []}))
    page = job.main(str(tmp_path), dt.datetime(2027, 1, 4, 14, 31, tzinfo=dt.timezone.utc))
    assert not page["recorded"] and ST.written(tmp_path) == []


def test_a_stock_short_of_the_tested_conditions_does_not_borrow_the_test():
    from barstore.registry import contract as C, evidence as E, plans as P
    s = E.strategy("board.pullback.buy.5", "x", "board", "swing", 5, "buy", P.LEADER, [P.T("Every opportunity", P.LEADER, C.PROMISING, "study", worst=-.4)], "h", "r")
    u = E.unripe(s)
    assert s["history"] == C.PROMISING and len(s["tests"]) == 1                                     # the strategy itself is untouched
    assert u["history"] == C.UNTESTED and not u["tests"] and u["context"][0]["differs"] == ["signal"] and u["eligibility"] == C.RESEARCH_ONLY


def test_a_pair_has_no_company_name_but_a_row():
    from barstore.registry import together as T
    r = {"identity": {"id": "1", "ticker": "AAA/BBB", "strategy": "s", "name": None}, "classification": {"side": "pair", "horizon": 10}, "origin": {"module": "practice"}, "plan": {"entry": {"price": 1}, "exit": "x", "stop": None, "target": None, "trigger": None},
         "lifecycle": {"state": "Ready"}, "evidence": {"history": "inconclusive", "families": {"sides": {}, "says": []}}, "market": {"industry": None, "sector": None}, "feasibility": {"borrow": None}, "ranking": {"qualities": None, "source_rank": None, "of": None}}
    assert {x["ticker"] for x in T.by_stock([r], [], {}, {"s": "Pairs"})} == {"AAA", "BBB"}


def test_ahead_before_counting_the_tries_is_not_promising():
    """A rule of Phase 1 called ahead in both halves is inconclusive here until the number of tries is counted in."""
    from barstore.registry import contract as C, evidence as E
    r = {"n": 14, "side": "short", "name": "x", "grade": "promising", "since": "2014", "trades": 10, "net": 1.1, "ex": 1.3, "low": .02, "high": 2.5, "worst": -176.0, "cost": .5, "p": .02, "p_all": 1.0, "early": 1.2, "late": 1.4}
    s = E._rules({"traded": [r], "tried": 86}, {}, {})[0]
    assert s["history"] == C.INCONCLUSIVE and any("86 rule versions" in x for x in s["limits"])


def test_old_numbers_say_that_they_are_old():
    from barstore.registry import contract as C, evidence as E, plans as P
    t = lambda src: E.strategy("k", "x", "m", "swing", 5, "buy", P.LEADER, [P.T("t", P.LEADER, C.INCONCLUSIVE, src)], "h", "r")["limits"]
    assert t("src/barstore/intel/results.json") == [E.BEFORE] and t("src/barstore/trade/study.json") == []
