"""What may not leave, and what is shortened. Everything passes through clean() before it is written; scan() looks at the finished files again."""
from __future__ import annotations

import math
import re

SECRET = re.compile(r"(api[_-]?key|apikey|token|secret|password|authorization|credential|refresh|client_id|account_?(number|hash|id)\b)", re.I)
PERSONAL = {"schwab_login_days", "saved_watchlist", "watchlist", "note", "source_key"}
LICENSED = {"summary_text", "description", "content", "body", "article", "link", "url", "links", "captured_at", "symbol_osi"}
TEXT = [(re.compile(r"/Users/[^/\s\"']+"), "~"), (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[address removed]"), (re.compile(r"(?i)(api_?token|apikey|api_key|token|key)=[^&\s\"']+"), r"\1=[removed]"), (re.compile(r"\b(sk-|ghp_|hf_|xox[bp]-)[A-Za-z0-9_-]{10,}"), "[removed]")]
SERIES, TITLE = 30, 300
REDACTIONS = [
    "My Ideas: the names, groups, dates and notes of the user's own list are left out. Counts and average results by holding time stay.",
    "The user's watchlist, in Live and in the pre-market briefing: only its size is given. Live alerts are on watchlist names and are given as counts.",
    "Keys, tokens, login times, account numbers, e-mail addresses and paths of the computer are removed.",
    "No order, balance or position of a real account exists in the platform, so none is exported. All accounts here are simulated.",
    f"Price charts: a series of {SERIES} or more points is replaced by its first, last, lowest and highest value.",
    "News: titles and dates stay, links and texts are left out. Option chains, daily prices and statements of companies are licensed and are not exported as such; figures worked out from them are.",
    "Screens: the first 25 stocks of each screen with the columns the page shows. The full table of company figures is licensed data.",
]


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def clean(x, key: str = ""):
    """A copy without secrets, personal things and licensed texts; long series of numbers become four of them."""
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if SECRET.search(str(k)) and not isinstance(v, (dict, list, bool)):
                continue
            if k in PERSONAL:
                if isinstance(v, (list, dict)):
                    out[f"{k}_size"] = len(v)
                continue
            if k in LICENSED:
                continue
            out[clean(str(k))] = clean(v, str(k))
        return out
    if isinstance(x, (list, tuple)):
        n = [v for v in x if _number(v)]
        if len(x) >= SERIES and len(n) >= .8 * len(x):
            return {"series_points": len(x), "first": n[0], "last": n[-1], "low": min(n), "high": max(n)}
        if len(x) >= SERIES and all(isinstance(v, (list, tuple)) and len(v) == 2 and _number(v[1]) for v in x):
            n = [v[1] for v in x]
            return {"series_points": len(x), "from": str(x[0][0]), "to": str(x[-1][0]), "first": n[0], "last": n[-1], "low": min(n), "high": max(n)}
        return [clean(v, key) for v in x]
    if isinstance(x, str):
        for p, r in TEXT:
            x = p.sub(r, x)
        return x if len(x) <= TITLE * 10 else x[:TITLE * 10] + " [shortened]"
    return None if isinstance(x, float) and not math.isfinite(x) else x


def special(address: str, x):
    """Addresses that need more than the general rule."""
    a = address.split("?")[0]
    if a == "/api/ideas":
        return {"ideas": len(x) if isinstance(x, list) else None, "left_out": "the user's own list"}
    if a == "/api/ideas/scorecard":
        rows = x.get("rows", [])
        return {"checkpoints": x.get("checkpoints"), "ideas": x.get("ideas"), "groups": len(x.get("buckets", [])), "rows": [r for r in rows if str(r.get("bucket", "")).lower() in ("all", "total", "all buckets")]}
    if a == "/api/intraday/leads":
        by: dict[str, int] = {}
        for r in x if isinstance(x, list) else []:
            k = str(r.get("signal") or r.get("setup") or r.get("kind") or "alert")
            by[k] = by.get(k, 0) + 1
        return {"alerts": sum(by.values()), "by_kind": by}
    if a == "/api/intraday/netbuy":
        return {"names": len(x)}
    if a == "/api/intraday/status":
        return {k: v for k, v in x.items() if k not in ("prices",)}
    if a == "/api/live/movers":
        return {k: v for k, v in x.items() if k != "watchlist"}
    if a == "/api/briefing":
        return {k: v for k, v in x.items() if k not in ("watchlist", "schwab_login_days")} | {"watchlist_size": len(x.get("watchlist") or [])}
    if a == "/api/screens" and isinstance(x.get("rows"), dict):
        out = []
        for s in x["screens"]:
            cols = ["name", "industry", "close", *s.get("columns", [])]
            out.append({**{k: v for k, v in s.items() if k != "tickers"}, "first": [{"ticker": t, **{c: x["rows"].get(t, {}).get(c) for c in cols}} for t in s["tickers"][:25]]})
        return {k: v for k, v in x.items() if k not in ("rows", "screens")} | {"screens": out}
    return x


def scan(text: str, more: tuple[str, ...] = ()) -> list[str]:
    """What should not be in a finished file."""
    out = [what for p, what in ((re.compile(r"/Users/"), "a path of the computer"), (TEXT[1][0], "an e-mail address"), (TEXT[3][0], "a key"), (re.compile(r"(?i)bearer\s+[a-z0-9._-]{12,}"), "a token"), (re.compile(r"(?i)\"(api_key|api_token|access_token|refresh_token|account_number)\"\s*:"), "a secret field")) if p.search(text)]
    return out + ["a value of the settings file"] * any(s in text for s in more if len(s) >= 8)
