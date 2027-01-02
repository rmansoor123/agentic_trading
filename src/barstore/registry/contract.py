"""The words every module uses, and the form of a strategy and an opportunity."""
from __future__ import annotations

import hashlib
import json

VERSION = 1

# the twelve parts that make a plan this plan and no other (request of 2027-01-02, part 1.2)
PARTS = ("version", "universe", "direction", "signal", "entry", "exit", "hold", "sizing", "portfolio", "execution", "costs", "benchmark")

# what the past says about exactly this plan
DESCRIPTIVE, UNTESTED, RESEARCHED, PROMISING, INCONCLUSIVE, REJECTED = "descriptive", "untested", "researched", "promising", "inconclusive", "rejected"
# what a record written before the open says
SHADOW, PAPER, VALIDATED, RETIRED = "shadow", "paper", "validated", "retired"
CLASSES = {
    DESCRIPTIVE: ("Descriptive", "Tells how things stand. It names no trade and claims no gain."),
    UNTESTED: ("Untested", "This exact plan was never tested. Tests of something similar are shown as background only."),
    RESEARCHED: ("Researched, weak test", "Tested, but in a way that cannot settle it: before costs, or only on companies that still trade."),
    PROMISING: ("Promising in the past", "Made money after costs in both past periods, by more than luck explains. Not proof: those years had been looked at before."),
    INCONCLUSIVE: ("Inconclusive", "Tested with costs. The result could be luck in either direction."),
    REJECTED: ("Rejected", "Tested with costs and lost money, or did worse than the average stock, in both past periods."),
    SHADOW: ("Followed without orders", "Written down before every open and followed, without simulated orders."),
    PAPER: ("Followed on paper", "Simulated orders written down before every open."),
    VALIDATED: ("Validated going forward", "A person judged the forward record sufficient. No strategy has this today."),
    RETIRED: ("Suspended or retired", "No longer followed. Its record stays."),
}
HISTORY = (DESCRIPTIVE, UNTESTED, RESEARCHED, PROMISING, INCONCLUSIVE, REJECTED)
FORWARD = (SHADOW, PAPER, VALIDATED, RETIRED)

NOT_A_TRADE, RESEARCH_ONLY, PAPER_OK = "not a trade", "research only", "may be paper traded"

STATES = ("Discovered", "Watchlist", "Forming", "Qualified", "Waiting for trigger", "Ready", "Triggered", "Paper eligible", "Selected for paper trading", "Open", "Closed", "Expired", "Rejected", "Invalidated", "Unresolved")
OVER = frozenset(("Closed", "Expired", "Rejected", "Invalidated", "Unresolved"))

# the groups of an opportunity and their fields; each is always there, None when nobody knows
FIELDS = {
    "identity": ("id", "security", "ticker", "name", "strategy", "strategy_version"),
    "time": ("discovered", "recorded_at", "as_of", "session", "expiry"),
    "origin": ("module", "also_in", "engine", "model", "signals"),
    "classification": ("personas", "side", "horizon", "kind"),
    "market": ("regime", "industry", "industry_state", "sector", "sector_strength", "macro"),
    "evidence": ("for", "against", "history", "forward", "eligibility", "context", "families"),
    "forecast": ("direction", "magnitude", "expected_return", "uncertainty", "note"),
    "wave": ("definition", "horizon", "stage", "signs"),
    "plan": ("entry", "trigger", "target", "stop", "invalidation", "exit"),
    "feasibility": ("dollars_a_day", "cost_one_way", "borrow", "execution", "data"),
    "ranking": ("source_rank", "of", "version", "why", "qualities"),
    "risk": ("usual_move", "adverse", "gap", "stressed", "report", "concentration"),
    "lifecycle": ("state", "reason", "since", "outcome"),
    "provenance": ("features", "models", "data", "evidence"),
}


def plan(**parts) -> dict:
    """A whole plan. A part nobody defined says so; it is never left out."""
    if extra := set(parts) - set(PARTS):
        raise ValueError(f"no such part of a plan: {sorted(extra)}")
    return {k: parts.get(k, "not defined") for k in PARTS}


def fingerprint(p: dict) -> str:
    return hashlib.sha256(json.dumps({k: p[k] for k in PARTS}, sort_keys=True, default=str).encode()).hexdigest()[:12]


def differs(mine: dict, tested: dict) -> list[str]:
    """The parts in which the tested plan is another one. Nothing: the test was of exactly this plan."""
    return [k for k in PARTS if str(mine[k]) != str(tested[k])]


def complete(p: dict) -> bool:
    return not any(p[k] == "not defined" for k in PARTS)


def eligible(history: str, p: dict) -> str:
    """What may be done with a strategy. A rejected, descriptive or unfinished one gets no paper orders; nobody gets real ones."""
    return NOT_A_TRADE if history == DESCRIPTIVE else RESEARCH_ONLY if history == REJECTED or not complete(p) else PAPER_OK


def classify(early: float | None, late: float | None, low_early: float | None = None, low_late: float | None = None, high_early: float | None = None, high_late: float | None = None, chance: float | None = None) -> str:
    """The class of an exact test with costs in two periods, by one rule for everybody. early, late: the gain that matters; low, high: its 95% range; chance: of luck, after counting all tries.
    Promising needs both ranges above zero and a chance under 5%; rejected needs a loss in both periods with at least one range wholly below zero."""
    if early is None or late is None:
        return RESEARCHED
    if early > 0 and late > 0 and None not in (low_early, low_late) and min(low_early, low_late) > 0 and (chance is None or chance < .05):
        return PROMISING
    if early < 0 and late < 0 and ((high_early is not None and high_early < 0) or (high_late is not None and high_late < 0)):
        return REJECTED
    return INCONCLUSIVE


def blank() -> dict:
    return {g: dict.fromkeys(f) for g, f in FIELDS.items()}


def faults(r: dict) -> list[str]:
    """What is wrong with the form of an opportunity."""
    out = [f"{g} is missing" for g in FIELDS if g not in r] + [f"{g}.{k} is missing" for g, f in FIELDS.items() if g in r for k in f if k not in r[g]] + [f"{g}.{k} is not a field" for g in FIELDS if g in r for k in r[g] if k not in FIELDS[g]]
    if out:
        return out
    need = [(g, k) for g, k in (("identity", "id"), ("identity", "ticker"), ("identity", "strategy"), ("identity", "strategy_version"), ("time", "as_of"), ("time", "recorded_at"), ("origin", "module"), ("classification", "side"), ("lifecycle", "state"), ("evidence", "history"), ("evidence", "eligibility")) if not r[g][k]]
    out += [f"{g}.{k} must be known" for g, k in need]
    if r["lifecycle"]["state"] not in STATES:
        out.append(f"no such state: {r['lifecycle']['state']}")
    if r["evidence"]["history"] not in HISTORY:
        out.append(f"no such class: {r['evidence']['history']}")
    if r["classification"]["side"] not in ("buy", "short", "pair", "none"):
        out.append(f"no such side: {r['classification']['side']}")
    if r["classification"]["side"] == "short" and not r["feasibility"]["borrow"]:
        out.append("a short without a borrow status")
    return out
