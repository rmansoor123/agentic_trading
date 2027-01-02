"""One stock, all modules: who names it, on which side, for how long, with which entry and exit, whether their reasons are independent, and who looked at it and said no. Disagreement is explained and never removed."""
from __future__ import annotations

NEAR, MIDDLE = 10, 63
TERM = lambda h: None if h is None else "days" if h <= NEAR else "weeks" if h <= MIDDLE else "months"
# which family of evidence a strategy itself runs on. Strategies of one family are one opinion, however many modules show it
FAMILY = {"plan.buy.dip": "trend", "system.dip": "trend", "practice.dips": "trend", "system.sector": "group", "rule": None, "plan.short.score": "reversal", "practice.strongest": "reversal", "practice.bigger": "reversal", "system.jump": "reversal", "plan.buy.book": "several (Daily Book)", "system.book": "several (Daily Book)", "book.daily": "several (Daily Book)", "news.trades": "catalyst", "practice.pairs": "relative"}
LIST = {"momentum": "trend", "residual": "relative", "drift": "catalyst", "reversal": "reversal", "rotation": "group", "wave": "wave"}
RULE = {"trend": ("trend", "momentum", "strength", "pullback", "breakout", "leader"), "reversal": ("fade", "reversion", "euphoria", "crowded", "overreaction"), "value or quality": ("value", "growth", "quality", "buyback", "laggard"), "catalyst": ("earnings", "news", "insider"), "positioning": ("shorted",)}


def family(strategy: str, name: str) -> str:
    if (f := FAMILY.get(strategy)):
        return f
    head, _, rest = strategy.partition(".")
    if head == "list":
        return LIST.get(rest.split(".")[0], "several (score)")
    if head in ("setup", "forming"):
        return "wave"
    if head == "board":
        return "several (board engines)"
    low = name.lower()
    return next((f for f, w in RULE.items() if any(x in low for x in w)), "chart pattern" if head == "ideas" else "other")


def _h(v):
    return float(v) if isinstance(v, (int, float)) else None


def words(views: list[dict]) -> tuple[str, str]:
    """(kind, sentence) for the views of one stock."""
    sides = {v["side"] for v in views if v["side"] in ("buy", "short")}
    fam = {s: sorted({v["family"] for v in views if v["side"] == s}) for s in sides}
    if len(sides) < 2:
        s = next(iter(sides), "pair")
        n, m = len(fam.get(s, [])), len({v["module"] for v in views})
        if len(views) == 1:
            return "one view", "One strategy names it."
        return ("agree", f"{len(views)} strategies in {m} {'place' if m == 1 else 'places'} say {s}, from {n} different kinds of evidence: {', '.join(fam.get(s, []))}.") if n > 1 else ("same reason", f"{len(views)} strategies say {s}, all from the same kind of evidence ({', '.join(fam.get(s, []))}). That counts as one opinion.")
    b, t = ({x for v in views if v["side"] == s and (x := TERM(_h(v["h"])))} for s in ("buy", "short"))
    if not (b & t):
        return "other horizons", f"Buy over {' and '.join(sorted(b)) or 'an open time'}, short over {' and '.join(sorted(t)) or 'an open time'}. Both can be right: they are about different stretches of time."
    if set(fam["buy"]) & set(fam["short"]):
        return "conflict", f"Buy and short over the same stretch of time ({', '.join(sorted(b & t))}), partly from the same kind of evidence ({', '.join(sorted(set(fam['buy']) & set(fam['short'])))}) read in two ways. At most one is right."
    return "conflict", f"Buy and short over the same stretch of time ({', '.join(sorted(b & t))}): {', '.join(fam['buy'])} against {', '.join(fam['short'])}. The evidence disagrees; neither side has been shown to win."


def by_stock(records: list[dict], passed: list[dict], mentions: dict[str, dict[str, str]], names: dict[str, str]) -> list[dict]:
    """A line for every stock with an opportunity. names: {strategy key: its name}."""
    rows: dict[str, list[dict]] = {}
    for r in records:
        i, c, p = r["identity"], r["classification"], r["plan"]
        for t in i["ticker"].split("/"):
            rows.setdefault(t, []).append({"id": i["id"], "module": r["origin"]["module"], "strategy": i["strategy"], "name": names.get(i["strategy"], i["strategy"]), "side": c["side"], "h": c["horizon"], "state": r["lifecycle"]["state"], "history": r["evidence"]["history"], "family": family(i["strategy"], names.get(i["strategy"], "")), "entry": p["entry"]["price"], "trigger": p["trigger"], "stop": p["stop"], "target": p["target"], "exit": p["exit"], "rank": r["ranking"]["source_rank"], "of": r["ranking"]["of"]})
    first = {r["identity"]["ticker"]: r for r in records}                     # a pair has no name or industry of its own
    no: dict[str, list[dict]] = {}
    for x in passed:
        no.setdefault(x["ticker"], []).append({k: x[k] for k in ("module", "side", "source", "why")})
    out = []
    for t, v in rows.items():
        kind, text = words(v)
        r = first.get(t)
        taken = {(x["strategy"], x["side"]) for x in v}
        left = [x for x in no.get(t, []) if x["source"] not in {y["name"] for y in v}]
        how = {(x["exit"], x["stop"] is not None) for x in v}
        out.append({"ticker": t, "name": r["identity"]["name"] if r else None, "industry": r["market"]["industry"] if r else None, "sector": r["market"]["sector"] if r else None, "kind": kind, "words": text, "sides": sorted({x["side"] for x in v}), "modules": sorted({x["module"] for x in v}), "families": sorted({x["family"] for x in v}), "horizons": sorted({f"{x['h']:g}" if isinstance(x["h"], (int, float)) else str(x["h"]) for x in v if x["h"]}, key=lambda s: (len(s), s)), "plans_differ": len(how) > 1,
                    "says": r["evidence"]["families"]["says"] if r else [], "views": sorted(v, key=lambda x: (x["side"], x["module"])), "passed_over": left[:12], "passed_count": len(left), "elsewhere": mentions.get(t, {}), "strategies": len(taken), "borrow": next((x["feasibility"]["borrow"] for x in records if x["identity"]["ticker"] == t and x["classification"]["side"] == "short"), None)})
    order = {"conflict": 0, "other horizons": 1, "agree": 2, "same reason": 3, "one view": 4}
    return sorted(out, key=lambda x: (order[x["kind"]], -len(x["modules"]), -x["strategies"], x["ticker"]))


def summary(rows: list[dict]) -> dict:
    n = lambda k: sum(r["kind"] == k for r in rows)
    return {"stocks": len(rows), "several": sum(len(r["modules"]) > 1 for r in rows), "both_sides": n("conflict") + n("other horizons"), **{k.replace(" ", "_"): n(k) for k in ("conflict", "other horizons", "agree", "same reason", "one view")}, "named_and_passed_over": sum(r["passed_count"] > 0 for r in rows)}
