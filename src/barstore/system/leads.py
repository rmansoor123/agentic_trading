"""Leads that show their working: every check with its value, what it needs, and whether it passed; then what speaks against the trade."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.trend import WINDOWS

MIN_PRICE, MIN_DOLLARS = 5.0, 20e6
RUNNING = 0.15                               # a short up this much in 10 days carries a warning
DIP, HOLD, BOOK_PICKS = (0.05, 0.15), 21, 5
WORDS = {3: "strong up", 2: "medium up", 1: "weak up", 0: "no trend", -1: "weak down", -2: "medium down", -3: "strong down"}
BOOK_SIGNALS = {                             # signal -> (name, how to write its value)
    "reversal_1d": ("Move in 1 day", "pct"), "reversal_3d": ("Move in 3 days", "pct"), "reversal_5d": ("Move in 5 days", "pct"), "reversal_10d": ("Move in 10 days", "pct"),
    "max_daily_return": ("Biggest one-day gain this month", "pct"), "weak_close": ("Where it closed in the day's range", "place"), "mfi_reversal": ("Money flow, 0 to 100", "num"),
    "bands_tight_vs_history": ("Trading range", "tight"), "earnings_surprise": ("Last earnings surprise, scaled", "num"),
    "short_of_consolidated_5": ("Share of volume sold short, 5 days", "share"), "industry_momentum_6_1": ("Its industry's six-month move, leaving out the last month", "pct"),
}
GROUPS = {"reversal": "Recent jump or drop", "lottery": "Wild single days", "price_volume": "Close, money flow and range", "earnings": "Earnings", "flow": "Short selling", "industry": "Industry"}


def word(g) -> str:
    return "too new" if g is None or np.isnan(g) else WORDS[int(g)]


def pct(x, d: int = 0) -> str:
    return "not known" if x is None or not np.isfinite(x) else f"{x:+.{d}%}"


def check(group: str, label: str, value: str, need: str, ok: bool) -> dict:
    return {"group": group, "label": label, "value": value, "need": need, "ok": bool(ok)}


def _more(now, before) -> str:
    if now is None or before is None or not (np.isfinite(now) and np.isfinite(before)):
        return "not known"
    return f"{now / before - 1:+.0%} from a year ago" if before > 0 and now > 0 else ("up from a year ago" if now > before else "down from a year ago")


def dip_checks(grade: dict[str, float], company: dict | None, dip_before: float, dip_now: float, close: float, trigger: float, fired: bool) -> list[dict]:
    """The leader-dip rule, line by line. `trigger`: the highest of the last three closes that the buying close must beat."""
    c = company or {}
    get = lambda k: c.get(k) if c.get(k) is not None and pd.notna(c.get(k)) else None
    dip, up = dip_before if fired else dip_now, lambda a, b: get(a) is not None and get(b) is not None and get(a) > get(b)
    return [
        check("Trend", "Six-month trend", word(grade.get("6M")), "strong up", grade.get("6M") == 3),
        check("Trend", "Three-month trend", word(grade.get("3M")), "medium up or better", (grade.get("3M") or 0) >= 2),
        check("Company", "Profit, latest quarter", _more(get("net_income"), get("income_before")), "higher, and above zero", up("net_income", "income_before") and get("net_income") > 0),
        check("Company", "Sales, latest quarter", _more(get("revenue"), get("revenue_before")), "higher", up("revenue", "revenue_before")),
        check("Company", "Cash from the business, 12 months", _more(get("cash"), get("cash_before")), "higher", up("cash", "cash_before")),
        check("Company", "Quarters with higher profit", "not known" if get("better") is None else f"{int(get('better'))} of the last 4", "3 or more", (get("better") or 0) >= 3),
        check("Price action", "Below its 20-day high" + (" before turning" if fired else ""), f"{-dip:.1%}", "5% to 15%", DIP[0] <= -dip <= DIP[1]),
        check("Price action", "Turned up", f"closed at ${close:,.2f}", f"a close above ${trigger:,.2f}", fired),
    ]


def dip_state(grades: dict[str, pd.DataFrame], state: pd.Series, close: pd.DataFrame, usable: pd.Series) -> pd.DataFrame:
    """Per ticker on the last day: fired, waiting, the dip before and now, and the close to beat. `grades` hold the last two sessions or more. It fires on
    the first day only, as it was tested."""
    high = close.rolling(20).max()
    dip, top3 = close / high - 1, close.shift(1).rolling(3).max()
    deep = lambda x: (x <= -DIP[0]) & (x >= -DIP[1])
    growing = state.reindex(close.columns).eq("growing")
    base = (grades["6M"] == 3) & (grades["3M"] >= 2) & growing
    hit = base & deep(dip.shift(1).loc[base.index]) & (close > top3).loc[base.index]
    now, before = hit.iloc[-1], hit.iloc[-2]
    fired = now & ~before & usable
    waiting = base.iloc[-1] & deep(dip.iloc[-1]) & ~now & usable
    return pd.DataFrame({"fired": fired, "waiting": waiting, "dip_before": dip.iloc[-2], "dip": dip.iloc[-1], "beat": top3.iloc[-1].where(fired, close.tail(3).max())})


def sector_leaders(ret6: pd.Series, industry: pd.Series, least: int = 5) -> pd.DataFrame:
    """Per stock: its industry's average six-month return, how that ranks among all stocks (0-1), how the stock ranks for beating its own industry, and
    `leader`: top fifth on both. Industries with fewer than `least` stocks are left out."""
    ind = industry.where(industry.ne(""))
    g = ret6.groupby(ind)
    mean = ind.map(g.mean().where(g.count() >= least)).astype(float)
    out = pd.DataFrame({"industry_ret": mean, "industry_rank": mean.rank(pct=True), "ahead": ret6 - mean})
    out["stock_rank"] = out["ahead"].rank(pct=True)
    out["leader"] = (out["industry_rank"] >= 0.8) & (out["stock_rank"] >= 0.8)
    return out


def leader_checks(x: dict, month_end: bool, market_up: bool) -> list[dict]:
    return [check("Industry", "Its industry over six months", f"{x['industry_ret']:+.0%}, ahead of {x['industry_rank']:.0%}", "top fifth", x["industry_rank"] >= 0.8),
            check("Relative strength", "Against its own industry", f"{100 * x['ahead']:+.0f} points, ahead of {x['stock_rank']:.0%}", "top fifth", x["stock_rank"] >= 0.8),
            check("Market", "S&P 500 against its 200-day average", "above" if market_up else "below", "above", market_up),
            check("Timing", "Last trading day of the month", "yes" if month_end else "no", "yes", month_end)]


JUMP = 0.10


def jump_checks(m: dict, dollars: float) -> list[dict]:
    """The one short that passed our tests: a jump nobody has explained. `m`: a row of data/movers.json; a reason of None means the news could not be read."""
    why = m.get("reason")
    return [check("Price action", "Rise in the last session", f"{m['ret']:+.0%}", "10% or more", m["ret"] >= JUMP),
            check("Catalyst", "News behind it", "could not be read" if why is None else m["label"].lower(), "no story and no earnings report", why == "none"),
            check("Volume and flow", "Traded a day", f"${dollars / 1e6:,.0f}M", "$20M or more", dollars >= MIN_DOLLARS)]


def book_signals(parts: pd.DataFrame, side: str) -> list[dict]:
    """The Daily Book's signals for one stock, grouped, strongest reason first. `score` runs 0 (worst to own) to 100 (best); `ok`: it argues for this side."""
    out = []
    for r in parts.to_dict("records"):
        name, kind = BOOK_SIGNALS.get(r["signal"], (r["signal"], "num"))
        v, known = r["value"], pd.notna(r["value"]) and pd.notna(r["rank"])
        value = "not known" if not known else {"pct": f"{v:+.1%}", "share": f"{v:.0%}", "place": f"{(v + 1) / 2:.0%} of the way up", "tight": f"wider than {v:.0%} of its past", "num": f"{v:.1f}"}[kind]
        score = round(100 * r["rank"]) if known else None
        out.append({"group": GROUPS.get(r["group"], r["group"]), "label": name, "value": value, "score": score, "ok": None if score is None else bool(score > 50 if side == "buy" else score < 50)})
    lean = lambda x: 0 if x["score"] is None else (x["score"] - 50) * (1 if side == "buy" else -1)
    return sorted(out, key=lambda x: -lean(x))


def against(side: str, market_up: bool | None, report: str | None, exit_date: str | None, stage: tuple[str, str], group: dict | None, ten: float | None = None, weak: bool = False) -> list[str]:
    """What speaks against the trade, in plain words."""
    out, buy = [], side == "buy"
    if buy and market_up is False:
        out.append("The S&P 500 is below its 200-day average, so the market is not helping buys.")
    if not buy and market_up is False and weak:
        out.append("It is a beaten-down stock while the S&P 500 is below its 200-day average. Since 2003 the lowest-scoring tenth of stocks on nine classic signals rose about 3% a month in such markets.")
    if report and exit_date and report <= exit_date:
        out.append(f"It reports earnings on {pd.Timestamp(report):%b} {pd.Timestamp(report).day}, before the exit. A report can move it sharply either way.")
    if not buy and ten is not None and ten >= RUNNING:
        out.append(f"It is up {ten:.0%} in 10 days. Fast risers can keep running, and a short can lose more than was put in.")
    if stage[0] == ("down" if buy else "up") and stage[1] in ("emerging", "established", "stretched"):
        out.append(f"Its own trend is {stage[1]} {stage[0]}, the opposite of this trade.")
    if stage == ("up", "stretched") and buy:
        out.append("It has already gained at least twice its normal month.")
    if group and group.get("wave") == ("down" if buy else "up"):
        out.append(f"{group['name']} is in a wave {group['wave']}, the opposite of this trade.")
    return out


def wave(up: float, down: float, n_up: int, n_down: int) -> str | None:
    """A group moves as a wave when a third of it, and three stocks, are in a strong trend one way and at least twice as many as the other way."""
    if n_up >= 3 and up >= 1 / 3 and up >= 2 * down:
        return "up"
    return "down" if n_down >= 3 and down >= 1 / 3 and down >= 2 * up else None


def group_row(name: str, kind: str, members: list[str], grade: pd.DataFrame, rets: pd.DataFrame) -> dict:
    """One industry or theme: for each window the share in a strong trend each way and the middle stock's return. `grade`, `rets`: ticker x window."""
    g, out = grade.loc[members], {}
    for w in WINDOWS:
        x = g[w].dropna()
        nu, nd = int((x == 3).sum()), int((x == -3).sum())
        u, d = (nu / len(x), nd / len(x)) if len(x) else (0.0, 0.0)
        m = rets.loc[members, w].median()
        out[w] = {"up": u, "down": d, "ret": None if pd.isna(m) else float(m), "wave": wave(u, d, nu, nd)}
    ways = [out[w]["wave"] for w in WINDOWS]
    score = sum(out[w]["up"] - out[w]["down"] for w in WINDOWS) / len(WINDOWS)
    now = next((w for w in (out["3M"]["wave"], out["2M"]["wave"], out["1M"]["wave"], out["6M"]["wave"]) if w), None)
    return {"name": name, "kind": kind, "n": len(members), "windows": out, "score": score, "wave": now, "both": "up" in ways and "down" in ways}
