"""The trade rules, each with a name and every number in one place. Written down before any result (docs/research/2027-01-01-phase-6-1-and-7-rules.md, part B).
Everything is counted in units: the stock's usual daily swing beyond the market (half a year, known at the signal), times the root of the holding time for stops and targets."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

ENGINE = 1                                              # the version of trade/follow.py; any change of what a trade makes gets a new number
CHASE = 1.5                                             # daily swings beyond the last close at which an open is too far away to take
ZONE = 0.5                                              # the limit of a price-sensitive entry: daily swings better than the close
THROUGH = 0.001                                         # a limit counts as filled only when the price went this far through it
CANCEL = 0.75                                           # units against the signal at a close: a waiting order is withdrawn
VALID = {5: 3, 10: 3, 21: 7, 42: 10, 63: 10}            # sessions an entry may wait
GONE = 10                                               # sessions without a trade after which a proven ending is settled, as in lab/engine.py

ENTRIES = {
    "now": ("Immediate", "Next open, unless it opens more than 1.5 daily swings beyond the close"),
    "breakout": ("Breakout confirmed", "After a close beyond the 20-session extreme of the signal day"),
    "retest": ("Breakout and retest", "After a break of the 20-session extreme, a return to within half a daily swing of it and a close beyond it again"),
    "pullback": ("Pullback", "After a fall of 1.5 daily swings from the best close, on the first day it turns back, still beyond its 50-session average"),
    "base": ("Consolidation", "After five sessions in a range three quarters as wide as usual, on a close out of it"),
    "confirm": ("Delayed confirmation", "On the first of three sessions that closes half a daily swing further on its side"),
    "price": ("Price-sensitive", "Only at half a daily swing better than the close"),
}
BREAKS = {                                              # only for breakouts (hypothesis C); the level is the extreme of the 20 sessions before the breakout
    "wait1": ("One session later", "If it still closes beyond the level after one session"), "wait2": ("Two sessions later", "The same after two"), "wait3": ("Three sessions later", "The same after three"),
    "strength": ("Strength lasts", "After three sessions, beyond the level and ahead of the market since"),
    "calm": ("Volume calms", "On the first of sessions 2 to 7 that closes beyond the level on at most 60% of the breakout day's volume"),
    "recover": ("Failed, then recovered", "After a close back behind the level, on the first close beyond it again"),
}
STOPS = {                                               # name -> (words, rule, units, most)
    "usual": ("Usual stop", "0.75 units, at most 20%", .75, .20), "wide": ("Wide stop", "1.5 units, at most 35%", 1.5, .35),
    "level": ("Technical level", "A quarter of a daily swing beyond the 20-session extreme on the other side", None, .35), "trail": ("Trailing stop", "1 unit from the best price so far, at most 35%", 1.0, .35),
    "thesis": ("Thesis", "More engines against than for at a close: out at the next open", None, None), "none": ("No stop", "Only for measuring what stops do", None, None),
}
EXITS = {
    "time": ("End of the time", "Last close of the holding time"), "target": ("Target", "1.5 units"), "lock": ("Profit protection", "Once 1 unit ahead, a stop 0.75 units from the best price"),
    "fade": ("Momentum fades", "Gave back half a unit over a few sessions"), "lag": ("Lags the market", "Half a unit behind the market over a few sessions"), "trend": ("Trend breaks", "Closes on the wrong side of its average"),
    "tired": ("Wave exhausted", "Its wave is exhausted or has failed"), "stale": ("Catalyst fades", "The catalyst engine no longer points its way"), "half": ("Half at a target", "Half at 0.75 units, the rest at the end"),
    "thesis": ("Thesis", "More engines against than for at a close"),
}
TARGET, LOCK_FROM, LOCK_BY, HALF_AT = 1.5, 1.0, .75, .75
FAST = {5: 3, 10: 3, 21: 5, 42: 10, 63: 10}             # sessions over which momentum may fade
SLOW = {5: 3, 10: 5, 21: 10, 42: 21, 63: 21}            # sessions over which it may lag the market
MEAN = {5: 10, 10: 10, 21: 20, 42: 50, 63: 50}          # the average of a broken trend
SIZES = {"equal": ("Equal dollars", "2% of equity each"), "risk": ("Equal risk", "Half a percent of equity between entry and stop, at most 4%"), "swing": ("By swings", "The same expected daily swing for each, 2% at a daily swing of 2%, at most 4%"),
         "fitted": ("By portfolio risk", "Equal risk, cut so that the whole is expected to swing at most 15% a year")}
SIGNALS = ("fade", "lag", "trend", "tired", "stale", "thesis")


@dataclass(frozen=True)
class Plan:
    """One way to manage a trade. Its id changes with any number or any version, so that a past result and a forward result are about the same thing or are not compared."""
    entry: str = "now"
    stop: str = "usual"
    exit: str = "target"

    @property
    def id(self) -> str:
        return f"{self.entry}.{self.stop}.{self.exit}.{_print(self)}"

    def words(self) -> dict:
        e = {**ENTRIES, **BREAKS}[self.entry]
        return {"entry": e[0], "entry_rule": e[1], "stop": STOPS[self.stop][0], "stop_rule": STOPS[self.stop][1], "exit": EXITS[self.exit][0], "exit_rule": EXITS[self.exit][1]}


def _print(p: Plan) -> str:
    numbers = {"engine": ENGINE, "chase": CHASE, "zone": ZONE, "through": THROUGH, "cancel": CANCEL, "valid": VALID, "gone": GONE, "stop": STOPS[p.stop][2:], "target": TARGET, "lock": (LOCK_FROM, LOCK_BY), "half": HALF_AT, "fast": FAST, "slow": SLOW, "mean": MEAN, **asdict(p)}
    return hashlib.sha256(json.dumps(numbers, sort_keys=True).encode()).hexdigest()[:8]


USUAL = Plan()                                          # the plan of Phase 6: the baseline
HELD = Plan("now", "none", "time")                      # no management at all: what a stop or an exit is measured against, never a way to trade
STOP_TRIALS = {k: Plan("now", k, "time") for k in STOPS}
EXIT_TRIALS = {k: Plan("now", "wide", k) for k in EXITS}
ENTRY_TRIALS = {k: Plan(k, "wide", "time") for k in ENTRIES}
BREAK_TRIALS = {k: Plan(k, "wide", "time") for k in BREAKS}


def plan(name: str) -> Plan:
    return Plan(*name.split(".")[:3])


def strategy(kind: str, side: str, h: int, p: Plan, size: str = "equal") -> str:
    """The full name of what is tested: what is bought, on which side, for how long, how it is managed and how large it is."""
    return f"{kind}.{side}.{h}.{p.id}.{size}"


def trials() -> dict[str, Plan]:
    """Every plan that is compared, once."""
    out = {"usual plan": USUAL}
    for x in (STOP_TRIALS, EXIT_TRIALS, ENTRY_TRIALS):
        for p in x.values():
            if p not in out.values():
                out[f"{p.entry}.{p.stop}.{p.exit}"] = p
    return out
