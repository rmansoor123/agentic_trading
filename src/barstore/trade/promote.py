"""When may a strategy be called validated? Only when every line below holds for the exact strategy, plan, size, engine and cost version, on records written before the next open. Rules: docs/research/2027-01-01-phase-7-1-and-8-rules.md, part A.
Nothing here starts real trading: `validated` is a word on a page, and a person decides what it is worth."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab import execution as X
from barstore.trade import follow as F, portfolio as PF, rules as R

EVENINGS, TRADES, CASES, PERIODS, FALL, KNOWN = 60, 100, 30, 6, -.25, .95
STUDENT = ((1, 2, 3, 4, 5, 7, 10, 15, 20, 30, 60, 1e9), (12.71, 4.30, 3.18, 2.78, 2.57, 2.36, 2.23, 2.13, 2.09, 2.04, 2.00, 1.96))    # degrees of freedom -> 97.5% point
PAST = "Its past gain is more than luck in both periods"
AUTOMATIC = False                                       # no strategy is called validated by the program; the checks are shown, a person decides (Phase 8.1)
VERSION = {"engine": R.ENGINE, "costs": hashlib.sha256(Path(X.__file__).read_bytes()).hexdigest()[:8], "checks": 1}


def independent(ticker, t, h: int) -> tuple[float, float]:
    """(cases, periods). Trades of one stock within one holding time are one case; cases of evenings that overlap are divided by how many evenings share a holding time. Periods: how many holding times fit one after another."""
    t, ticker = np.asarray(t, int), np.asarray(ticker)
    if not len(t):
        return 0.0, 0.0
    block = (t - t.min()) // h
    days = pd.Series(t).groupby(block).nunique().mean()
    return len(set(zip(ticker, block))) / float(days), (t.max() - t.min() + 1) / h


def sure(net: np.ndarray, t: np.ndarray, h: int, draws: int = 2000, seed: int = 1) -> tuple[float, float] | None:
    """The 95% range of the average an opportunity, for a record of less than the 24 months lab/evidence.py needs: whole stretches of one holding time are drawn again, and the range is widened as Student's t asks for with so few of them."""
    a = int(t.min())
    n = int(t.max()) - a + 1
    some = n / h
    if some < 2 or len(net) < 2:
        return None
    s, k = np.bincount(t - a, net, minlength=n), np.bincount(t - a, minlength=n)
    block = min(h + 1, n)
    at = (np.random.default_rng(seed).integers(0, n, (draws, int(np.ceil(n / block))))[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n] % n
    mean, got = s.sum() / k.sum(), s[at].sum(1) / np.maximum(k[at].sum(1), 1)
    wide = float(np.interp(some - 1, *STUDENT)) / 1.96
    lo, hi = np.quantile(got, (.025, .975))
    return float(mean + wide * (lo - mean)), float(mean + wide * (hi - mean))


def record(seen: pd.DataFrame, events: pd.DataFrame, sessions: list[str], strategy: str, versions: str | None = None) -> dict:
    """The forward record of one strategy by opportunity, from what was written down: {strategy, seen, filled, unfilled, unresolved, open, completed, evenings (finished), known (share of ended opportunities with a result), cases, periods, by_opp, low, high, rows}.
    versions: count only records made with these (trade/versions.py); one without a stamp is not counted then."""
    x = seen[seen["strategy"].eq(strategy)] if seen is not None and len(seen) else None
    out = {"strategy": strategy, "version": VERSION, "seen": 0, "filled": 0, "unfilled": 0, "unresolved": 0, "open": 0, "completed": 0, "evenings": 0, "known": None, "cases": 0.0, "periods": 0.0, "by_opp": None, "low": None, "high": None}
    if x is not None and versions is not None:
        x = x[x["versions"].eq(versions)] if "versions" in x else x.iloc[:0]
    if x is None or x.empty:
        return out
    at, last, h, p = {d: i for i, d in enumerate(sessions)}, len(sessions) - 1, int(x["h"].iloc[0]), x["main"].iloc[0]
    e = events[events["plan"].eq(p) & events["id"].isin(x["id"])]
    end = e[e["what"].isin(("closed", "expired", "withdrawn", "not filled", "no result"))].drop_duplicates("id").set_index("id")
    x = x[["id", "ticker", "first"]].assign(what=x["id"].map(end["what"]), net=pd.to_numeric(x["id"].map(end["net"]), errors="coerce"), filled=x["id"].isin(e.loc[e["what"].eq("opened"), "id"]), t=x["first"].map(at))
    un = x["what"].isin(("expired", "withdrawn", "not filled"))
    x["net"] = np.where(un, 0.0, np.where(x["what"].eq("closed"), x["net"], np.nan))
    over = x["t"] + h <= last
    done = x[over].groupby("first")["what"].agg(lambda w: w.notna().all())
    done = done.index[done] if len(done) else []
    d = x[x["first"].isin(done)]
    out |= {"seen": len(x), "filled": int(x["filled"].sum()), "unfilled": int(un.sum()), "unresolved": int((x["what"].eq("no result") | (over & x["what"].isna())).sum()), "open": int((x["filled"] & x["what"].isna() & ~over).sum()), "completed": int(x["what"].eq("closed").sum()), "evenings": len(done)}
    if over.any():
        out["known"] = round(float(x.loc[over, "net"].notna().mean()), 4)
    if len(d):
        c, n = independent(d["ticker"], d["t"], h)
        k = d["net"].notna().to_numpy()
        s = sure(d["net"].to_numpy(float)[k], d["t"].to_numpy(int)[k], h) if k.any() else None
        out |= {"cases": round(c, 1), "periods": round(n, 1), "by_opp": round(float(d["net"].mean()), 5), "low": s and round(s[0], 5), "high": s and round(s[1], 5)}
    return out


def money(W, x: pd.DataFrame, spy: pd.Series) -> dict:
    """What the strategy made after costs in an account of its own, and against the average stock. x: standing() of all its opportunities with order, sector, dollars, vol_21, si, sd."""
    a = x[x["entry"].eq(F.OPENED)]
    if a.empty:
        return {}
    f = a.assign(away=(a["stop0"] / a["px"] - 1).abs(), sector=pd.factorize(a["sector"].fillna("Unknown"))[0], fee=X.one_way(a["dollars"], a["vol_21"]), rate=np.where(a["side"] < 0, X.borrow_rate(a["si"], a["dollars"]), 0.0)).reset_index(drop=True)
    d = PF.run(W, f, first=max(int(x["t"].min()), 0))
    m, r = PF.measure(d, spy), d["equity"].pct_change().dropna()
    over = a[np.isin(a["how"], F.OVER)]
    same = spy.reindex(r.index).fillna(0.0) * (d["long"] + d["short"]).shift(1).reindex(r.index)
    return {"ahead": round(float((over["ret"] - over["cost"] - over["avg"]).mean()), 5) if len(over) else None} | ({} if m is None else {k: m[k] for k in ("a_year", "fall", "sharpe", "same_exposure")} | {"same_sharpe": round(float(same.mean() / same.std() * PF.SESSIONS ** .5), 4) if same.std() > 0 else None})


def checks(past: dict | None, r: dict, m: dict | None = None) -> list[dict]:
    """[{what, needed, have, ok}]. past: the evidence of the exact strategy; r: record(); m: money()."""
    past, m = past if past and past.get("strategy") == r["strategy"] else {}, m or {}
    n = lambda v: 0 if v is None else v
    at_least = lambda what, v, need, show=str: {"what": what, "needed": f"at least {show(need)}", "have": "nothing yet" if v is None else show(v), "ok": v is not None and v >= need}
    pct = lambda v: f"{100 * v:.1f}%"
    above = lambda what, v, need, words, show=pct: {"what": what, "needed": words, "have": "nothing yet" if v is None else show(v), "ok": v is not None and need is not None and v > need}
    return [{"what": PAST, "needed": "yes", "have": "yes" if past.get("proven") else "no", "ok": bool(past.get("proven"))},
            at_least("Finished evenings", r["evenings"], EVENINGS), at_least("Completed trades", r["completed"], TRADES), at_least("Independent cases", r["cases"], CASES, lambda v: f"{v:g}"), at_least("Holding times one after another", r["periods"], PERIODS, lambda v: f"{v:g}"),
            above("Lowest likely average for each opportunity, after costs", r["low"], 0.0, "above zero"), above("Ahead of the average stock, a trade", m.get("ahead"), 0.0, "above zero"), above("Its account, a year after costs", m.get("a_year"), 0.0, "above zero"),
            at_least("Largest fall of its account", m.get("fall"), FALL, lambda v: f"{100 * v:.0f}%"), above("Return for its risk", m.get("sharpe"), m.get("same_sharpe"), "better than the S&P 500 fund held at the same size", lambda v: f"{v:.2f}"), at_least("Ended opportunities with a result", r["known"], KNOWN, lambda v: f"{100 * n(v):.0f}%")]


def passed(c: list[dict]) -> bool:
    return bool(c) and all(x["ok"] for x in c)


def nearly(past: dict | None, r: dict) -> bool:
    """Do all lines hold that need no account? Only then is it worth working one out."""
    return all(x["ok"] for x in checks(past, r) if x["what"] in (PAST, "Finished evenings", "Completed trades", "Independent cases", "Holding times one after another"))
