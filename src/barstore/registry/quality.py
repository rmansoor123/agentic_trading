"""Seven qualities of an opportunity, side by side. They are never added up: a good setup with no evidence is not half good. `order` sorts a list by rules that can be read, and says nothing about the chance to gain.
Nobody has shown that a higher place earns more (docs/PHASE_10_REPORT.md, ranking comparison)."""
from __future__ import annotations

import math

from barstore.registry import contract as C, shorts as SH

VERSION = 1
NAMES = {"setup": "Setup", "history": "Past evidence", "ready": "Ready to enter", "value": "Expected value", "feasible": "Can be traded", "fits": "Fits an account", "forward": "Forward record"}
CLASS_ORDER = {C.PROMISING: 0, C.INCONCLUSIVE: 1, C.RESEARCHED: 2, C.UNTESTED: 3, C.DESCRIPTIVE: 4, C.REJECTED: 5}
STATE_ORDER = {"Selected for paper trading": 0, "Triggered": 0, "Paper eligible": 1, "Ready": 1, "Waiting for trigger": 2, "Qualified": 3, "Forming": 4, "Discovered": 5, "Watchlist": 6}
DOLLARS, CAP = 20e6, .04


def value(strategy: dict) -> dict | None:
    """Gain times its share, less loss times its share, less costs, of the past cases of the exact plan. Only where the test kept those parts; always with its range, and called the past."""
    for t in strategy["tests"]:
        if None not in (t.get("mean_gain"), t.get("mean_loss"), t.get("won"), t.get("cost")):
            gains, losses = t["won"] * t["mean_gain"], (1 - t["won"]) * abs(t["mean_loss"])
            net = t.get("net")
            return {"gains": round(gains, 5), "losses": round(losses, 5), "costs": t["cost"], "net": net if net is not None else round(gains - losses - t["cost"], 5), "ahead": [t.get("low"), t.get("high")], "cases": t["n"], "what": "average of past cases of this exact plan, 2021 to 2026", "limits": "Not a forecast for this stock. The years had been looked at before; the range is of the lead over the average stock."}
        if t.get("net") is not None:
            return {"gains": None, "losses": None, "costs": t.get("cost"), "net": t["net"], "ahead": [t.get("low"), t.get("high")], "cases": t.get("n"), "what": "average of past trades of this exact plan after costs", "limits": "Not a forecast for this stock. Gains and losses were not kept apart."}
    return None


def look(r: dict, strategy: dict, doubt: bool = False) -> dict:
    """r: the whole record."""
    e, f, k = r["evidence"], r["feasibility"], r["risk"]
    fam = e["families"]["sides"] or {}
    fr, ag = sum(v == "for" for v in fam.values()), sum(v == "against" for v in fam.values())
    d, v, b = f["dollars_a_day"], value(strategy), f["borrow"]
    asks = bool(b) and not b["feasible"] and b["status"] == SH.UNKNOWN
    no = [w for w in (e["history"] == C.REJECTED and "its strategy lost money or fell behind in both past periods", f["data"] != "prices of the evening" and f"{f['data']}", doubt and "its recent prices cannot be trusted", d is not None and d < DOLLARS and "it trades less than $20M a day", bool(b) and not b["feasible"] and b["why_not"][0]) if w]
    only_borrow = asks and no == [b["why_not"][0]] and len(b["why_not"]) == 1
    swing = k["usual_move"]
    out = {"setup": {"for": fr, "against": ag, "words": f"{fr} kinds of evidence for it, {ag} against", "place": r["ranking"]["source_rank"] and f"{r['ranking']['source_rank']} of {r['ranking']['of']} in its own list"},
           "history": {"class": e["history"], "words": C.CLASSES[e["history"]][0]},
           "ready": {"state": r["lifecycle"]["state"], "words": r["lifecycle"]["reason"]},
           "value": v,
           "feasible": {"ok": not no or no == ["its strategy lost money or fell behind in both past periods"], "cost": f["cost_one_way"], "borrow": b and b["status"], "words": "; ".join(n for n in no if "strategy" not in n) or "liquid enough"},
           "fits": {"usual_move": swing, "share": None if not swing else round(min(CAP if r["classification"]["side"] == "buy" else CAP / 2, .005 / swing), 4), "words": "share of an account at which a usual move over the holding time costs half a percent, at most 4% bought or 2% short"},
           "forward": {"class": e["forward"], "evenings": strategy["forward"]["genuine_evenings"], "words": "no forward record" if not e["forward"] else f"{C.CLASSES[e['forward']][0].lower()} for {strategy['forward']['genuine_evenings']} evenings; too short to judge"},
           "offered": not no, "why_not": no, "ask_broker": only_borrow}
    place = r["ranking"]["source_rank"] / r["ranking"]["of"] if r["ranking"]["source_rank"] and r["ranking"]["of"] else 1.0
    out["order"] = [CLASS_ORDER[e["history"]], STATE_ORDER.get(r["lifecycle"]["state"], 7), ag - fr, round(place, 4), -math.log10(d) if d else 0.0, r["identity"]["ticker"]]
    return out


ORDER_WORDS = "First the class of the past evidence, then how ready the entry is, then kinds of evidence for it less those against, then its place in its own list, then how much it trades."
