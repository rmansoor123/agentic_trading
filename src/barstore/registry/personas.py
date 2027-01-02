"""Twelve kinds of trader: how long they hold, what they need to know, what they are measured against, and which of our opportunities fit. A contract, not a promise: where the data is missing the list is empty and says why, and nobody gets a minimum number of leads.
The horizons are numbers in this table and can be changed here; the order inside a list is the order of the seven qualities in quality.py and is not a forecast."""
from __future__ import annotations

from barstore.registry import contract as C

DAYS = "sessions"
P = lambda name, span, lo, hi, needs, missing, bench, fits, rule, able=True: {"name": name, "span": span, "least": lo, "most": hi, "needs": needs, "missing": missing, "benchmark": bench, "fits": fits, "rule": rule, "able": able}
AVG, SPY = "the average US stock over the same days", "the S&P 500 fund over the same days"
PERSONAS = {
    "scalper": P("Scalper", "seconds to minutes", 0, 0, ["spreads and quotes of the moment", "order flow"], ["No order flow or quote history is kept. The prices here are of the evening before."], "cash", (), "Nothing is offered.", able=False),
    "day": P("Day trader", "within the day", 0, 1, ["prices by the minute", "VWAP and opening range", "news before the open", "volume against its usual"], ["Minute prices are kept for the watched stocks of a session only and no intraday plan was ever tested.", "Everything except the news trades is from the close before."], SPY, ("news.",), "Only trades on news of this very morning, in at the open and out at the close. Evening lists are never offered as day trades."),
    "momentum": P("Momentum trader", "days to several weeks", 3, 42, ["strength against others", "acceleration", "volume", "news and reports"], ["Nothing within the day."], AVG, ("trend", "relative", "catalyst", "several (score)"), "Trend, relative strength or catalyst is the strategy's own reason."),
    "swing": P("Swing trader", "several days to weeks", 2, 21, ["trends, pullbacks, reversals", "stop and target"], ["Stops and targets of most plans here were tested for cost, not chosen for gain."], AVG, None, "Any reason, held 2 to 21 sessions, with an entry price."),
    "wave": P("Wave trader", "days to several months", 2, 126, ["stage of the wave", "how far and how long it usually runs"], ["How much is left of a wave cannot be told yet: see the forecasts."], AVG, ("wave",), "A wave is named with its stage and the reason is the wave."),
    "position": P("Position trader", "weeks to months", 21, 126, ["lasting trends", "leading industries", "statements"], [], AVG, None, "Held 21 to 126 sessions."),
    "growth": P("Growth investor", "months to years", 63, 756, ["sales and profit speeding up", "what analysts expect"], ["Changes of analysts' expectations are not kept over time.", "No holding time over 126 sessions was tested."], SPY, ("growth",), "The strategy's reason is growth in the statements."),
    "value": P("Value investor", "months to years", 63, 756, ["price against earnings and cash", "quality of the business"], ["No holding time over 126 sessions was tested."], SPY, ("value",), "The strategy's reason is price against value, or quality."),
    "contrarian": P("Contrarian trader", "days to months", 1, 126, ["exhaustion", "moves too far", "what the crowd holds"], ["Holdings of funds and the crowd are not available day by day."], AVG, ("reversal", "positioning"), "The strategy bets against the last move."),
    "event": P("Event-driven trader", "as long as the event", 1, 63, ["dates of reports", "what was expected", "the first move on it"], ["Terms of mergers, trials and court cases are not collected."], AVG, ("catalyst",), "The reason is a report, news or insiders, or the trade runs on one."),
    "quant": P("Quantitative trader", "as the model says", 1, 126, ["a rule without judgment", "a long record", "costs"], [], AVG, ("several (score)", "several (Daily Book)"), "The stock was named by a score that orders all stocks."),
    "longshort": P("Long/short trader", "days to months", 1, 126, ["both sides of a group", "hedging", "total exposure"], ["Nobody has confirmed a single borrowing."], "cash, because the two sides should cancel the market", None, "Buys and shorts of one sector side by side; shown only where both exist."),
}


def _h(r: dict):
    v = r["classification"]["horizon"]
    return float(v) if isinstance(v, (int, float)) else None


def who(strategy: dict, family: str, h: float | None) -> list[str]:
    """All traders one strategy suits. Long/short is decided for the whole evening in lists()."""
    if strategy["history"] == C.DESCRIPTIVE and not strategy["key"].startswith("forming."):
        return []
    out, text = [], strategy["name"].lower()
    fam = {family, *(("growth",) if "growth" in text else ()), *(("value",) if "value" in text or "quality" in text else ()), *(("catalyst",) if any(w in text for w in ("earnings", "report", "news", "insider")) else ())}
    for k, p in PERSONAS.items():
        if not p["able"] or k == "longshort":
            continue
        if k == "day":
            if strategy["key"].startswith("news."):
                out.append(k)
            continue
        if strategy["key"].startswith("news."):
            continue
        if h is None:
            if k == "wave" and family == "wave":
                out.append(k)
            continue
        if p["least"] <= h <= p["most"] and (p["fits"] is None or fam & set(p["fits"])):
            out.append(k)
    return out


def lists(records: list[dict], most: int = 12) -> list[dict]:
    """Every trader's opportunities of the evening in the order of quality.py (each record already has its qualities). Rejected strategies, blocked shorts and doubtful data are counted and not offered; an empty list says why."""
    out = []
    pairs: dict[str, dict[str, list[dict]]] = {}
    for r in records:
        if r["classification"]["side"] in ("buy", "short") and r["market"]["sector"]:
            pairs.setdefault(r["market"]["sector"], {"buy": [], "short": []})[r["classification"]["side"]].append(r)
    both = {s for s, x in pairs.items() if x["buy"] and x["short"]}
    for k, p in PERSONAS.items():
        mine = [r for r in records if k in r["classification"]["personas"]] if k != "longshort" else [r for r in records if r["market"]["sector"] in both and _h(r) and p["least"] <= _h(r) <= p["most"] and r["classification"]["side"] in ("buy", "short")]
        ok = [r for r in mine if r["ranking"]["qualities"]["offered"]]
        why: dict[str, int] = {}
        for r in mine:
            if not r["ranking"]["qualities"]["offered"]:
                w = r["ranking"]["qualities"]["why_not"][0]
                why[w] = why.get(w, 0) + 1
        sides = {}
        for s in ("buy", "short"):
            seen, top = set(), []
            for r in sorted((r for r in ok if r["classification"]["side"] == s), key=lambda r: r["ranking"]["qualities"]["order"]):
                if r["identity"]["ticker"] not in seen:
                    seen.add(r["identity"]["ticker"])
                    top.append(r["identity"]["id"])
            sides[s] = {"count": len(top), "ids": top[:most]}
        # shorts nobody could confirm yet: never offered as tradable, never hidden either
        ask, seen = [], set()
        for r in sorted((r for r in mine if r["ranking"]["qualities"]["ask_broker"]), key=lambda r: r["ranking"]["qualities"]["order"]):
            if r["identity"]["ticker"] not in seen:
                seen.add(r["identity"]["ticker"])
                ask.append(r["identity"]["id"])
        sides["ask"] = {"count": len(ask), "ids": ask[:most]}
        none = not ok and not ask
        out.append({"key": k, **{x: p[x] for x in ("name", "span", "needs", "missing", "benchmark", "rule", "able")}, "sessions": [p["least"], p["most"]], "sides": sides, "found": len(mine), "left_out": [{"why": w, "count": n} for w, n in sorted(why.items(), key=lambda x: -x[1])], "abstains": none, "abstains_why": None if not none else p["missing"][0] if not p["able"] else "No opportunity of this evening passed its conditions." if mine else "No module named anything that fits this evening.", "validated": False})
    return out
