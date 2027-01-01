"""One evening: the market, the groups, every opportunity with its five scores and its plan, who is shown and who is not and why. Nothing here is fitted; weights and records are read from weights.json
and results.json, written by scripts/run_intel_study.py."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.intel import lifecycle as W, market as K, setups as S
from barstore.lab import engine as E

HERE = Path(__file__).parent
SHOWN, LOWEST, FORMING, SOON, NEAR = 5, 50.0, 8, 2, 10          # opportunities shown for each setup; the lowest rank worth showing; forming stocks shown for each category and side; sessions before a report: too close to enter, close enough to say
EMPTY = [*S.SCORES, "rank", "ticker", "category", "kind", "side", "wave", "close", "level", "swing", "points", "grade", "signs"]       # an evening without a single setup is a table without rows, not an error
WORDS = {"supported": "Ahead of the average stock in both periods", "open": "Not proven", "against": "Behind the average stock in both periods", "few": "Too few past cases"}


def shipped(name: str) -> dict:
    f = HERE / name
    return json.loads(f.read_text()) if f.exists() else {}


def market(D, ok: np.ndarray, results: dict) -> dict:
    """Tonight's state, since when, the figures behind it and what followed that state in the past."""
    c, known = D.c, pd.DataFrame(ok, D.c.index, D.c.columns) & D.c.notna()
    share = lambda n: (c > c.rolling(n, min_periods=int(n * .8)).mean()).where(known).mean(axis=1)
    x = pd.DataFrame({"m_spy_200": D.spy / D.spy.rolling(200).mean() - 1, "m_spy_63": D.spy.pct_change(63), "m_spy_21": D.spy.pct_change(21), "m_above200": share(200), "m_above50": share(50), "m_vol": D.spy.pct_change().rolling(21).std()})
    x = x.iloc[210:]
    s = pd.Series(K.regime(x), x.index)
    start = s.index[np.nonzero((s != s.shift()).to_numpy())[0][-1]]
    now, old = x.iloc[-1], x.iloc[-22]
    past = next((r for r in results.get("market", []) if r["state"] == s.iloc[-1]), None)
    return {"state": s.iloc[-1], "since": start, "sessions": int((s.index >= start).sum()), "figures": {k: float(v) for k, v in now.items()}, "month_ago": {k: float(v) for k, v in old.items()}, "past": past,
            "history": [{"d": d, "s": v} for d, v in s.iloc[-126:].items()]}


def groups(D, ok: np.ndarray, label: np.ndarray) -> list[dict]:
    g = K.groups(D.c.iloc[-130:], pd.DataFrame(ok[-130:], D.c.index[-130:], D.c.columns), label)
    z = pd.DataFrame({k: g[k].iloc[-1] for k in ("state", "ahead_21", "ahead_63", "above", "was", "n")})
    z = z[z["state"].notna()]
    return [{"name": n, **{k: (float(v) if k != "state" else v) for k, v in r.items()}} for n, r in z.sort_values("ahead_21", ascending=False).iterrows()]


def plan(side: int, kind: str, category: str, close: float, level: float, sd: float, cost: float, past: dict | None, borrow: float = E.BORROW) -> dict:
    """What the trade would be, and what past ones of its kind paid. Prices are for the evening's close."""
    F, hold = W.CATEGORIES[category][1], S.HOLD[category]
    entry = level if kind == "before" else close
    stop = float(S.stops(kind, 1 if side == S.TYPES[kind][2] else -1, close, level, sd, F))
    risk = side * (entry - stop) / entry
    fee = 2 * cost + (borrow * hold / 252 if side < 0 else 0)
    out = {"trigger": "break" if kind == "before" else "open", "entry": entry, "valid": S.WAIT[category] if kind == "before" else 1, "stop": stop, "risk": risk, "cost": fee, "hold": hold,
           "targets": [{"times": k, "price": entry * (1 + side * k * risk)} for k in (2, 3)], "usual_move": sd * hold ** .5, "main": S.MAIN.get(kind, "stop")}
    if past:
        p = past["all"]
        out["past"] = {"win": p["win"], "gain": p["gain"], "loss": p["loss"], "net": p["net"], "trades": p["trades"], "ratio": abs(p["gain"] / p["loss"]) if p["loss"] else None}
    out["needed"] = (risk + fee) / (3 * risk) if risk > 0 else None                      # the share of trades that must reach twice the risk to break even
    return out


def opportunities(D, day: pd.DataFrame, weights: dict, results: dict, base: dict, waves: dict) -> pd.DataFrame:
    """Every setup that starts tonight, one row each. `day`: the evening's table of features by ticker. `waves`: {category: lifecycle.category(...)}."""
    past = {(r["category"], r["kind"], r["side"]): r for r in results["setups"]}
    p = S.places(day.reset_index().assign(date="x"), weights).set_index(day.index)
    j = np.array([D.pos[t] for t in day.index])
    close, sd, rows = D.c.to_numpy()[-1, j], base["sd"].to_numpy()[-1, j], []
    for name, x in waves.items():
        for kind, (_, code, _) in S.TYPES.items():
            for wave in (1, -1):
                a, side = x[wave], S.side_of(kind, wave)
                on = S.starts(a["stage"][-2:], code)[-1, j]
                if not on.any():
                    continue
                lv, pts = a["level"][-1, j], a["points"][-1, j]
                sc = S.scores(p, side, S.HOLD[name], S.readiness(kind, side, close, lv, sd, W.CATEGORIES[name][1], pts))[on]
                sc = sc.assign(ticker=sc.index, category=name, kind=kind, side="buy" if side > 0 else "short", wave=wave, close=close[on], level=lv[on], swing=sd[on], points=pts[on], grade=past.get((name, kind, side), {}).get("grade", "few"),
                               signs=[[g for g in ("compression", "relative", "pressure") if a[g][-1, k]] for k in j[on]])
                rows.append(sc)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=EMPTY)


def choose(z: pd.DataFrame, reports: dict[str, int], doubt: set[str]) -> pd.DataFrame:
    """Adds place (within its setup), shown and why not. The system may leave everything out: nothing is shown to fill a list."""
    z = z.copy()
    z["report_in"] = z["ticker"].map(reports)
    why = pd.Series("", z.index)
    say = lambda m, text: why.where(~(m & why.eq("")), text)
    why = say(z["grade"].eq("against"), "This setup was behind the average stock after costs in both periods")
    why = say(z["grade"].eq("few"), "Too few past cases to judge this setup")
    why = say(z["ticker"].isin(doubt), "A price day in the last three months is doubtful")
    why = say(z["report_in"].le(SOON), "Reports earnings within two sessions")
    gone = z[list(S.SCORES)].isna()
    for k in S.SCORES:
        why = say(gone[k], f"Its {k} score is missing")
    why = say(z["rank"].isna(), "A score is missing")
    why = say(z["rank"].lt(LOWEST), "Its scores together are below the middle")
    group = [z["category"], z["kind"], z["side"]]
    z["place"] = z["rank"].where(why.eq("")).groupby(group).rank(ascending=False, method="first")
    why = say(z["place"].gt(SHOWN), "Ranked below the first five of its setup")
    z["of"] = z.groupby(["category", "kind", "side"])["ticker"].transform("size")
    z["shown"], z["why"] = why.eq(""), why
    return z


def stage(x: dict, wave: int, j: int) -> dict:
    """The stage a stock is in tonight in its wave, and for how many sessions."""
    g = x[wave]["stage"][:, j]
    same = (g == g[-1])[::-1]
    return {"name": W.NAMES[int(g[-1])], "sessions": int(len(g) if same.all() else same.argmin()), "travelled": round(float(x[wave]["size"][-1, j]), 2)}


def forming(D, day: pd.DataFrame, weights: dict, waves: dict) -> list[dict]:
    """Stocks in formation tonight with the chance, from past cases, that they break out soon and then travel two usual swings."""
    j, out = np.array([D.pos[t] for t in day.index]), []
    for name, x in waves.items():
        for u, wave in (("up", 1), ("dn", -1)):
            a, m = x[wave], weights["ignition"][name][u]
            near = (a["room"][-1, j] >= 0) & (a["room"][-1, j] <= 1) & (a["size"][-1, j] < W.QUIET)
            q = day[near].copy()
            if len(q) < 50:
                continue
            for k in ("compression", "relative", "pressure", "room"):
                q[k] = np.asarray(a[k][-1, j][near], "float32")
            X = (q[m["used"]].rank(pct=True) - .5).fillna(0.0).to_numpy("float32")
            tenth = np.ceil(pd.Series(X @ np.array(m["weights"], "float32"), q.index).rank(pct=True) * 10).astype(int)
            score = pd.Series(X @ np.array(m["weights"], "float32"), q.index)
            on = a["stage"][-1, j][near] == W.FORMATION
            stage = a["stage"][:, j][:, near] == W.FORMATION
            for t in score[on].sort_values(ascending=False).index[:FORMING]:
                i = q.index.get_loc(t)
                run = stage[::-1, i]
                days = int(len(run) if run.all() else run.argmin())
                out.append({"ticker": t, "category": name, "side": "buy" if wave > 0 else "short", "tenth": int(tenth[t]), "chance": m["tenths"][int(tenth[t]) - 1], "usual": float(np.mean(m["tenths"])), "days": days,
                            "level": float(a["level"][-1, j][near][i]), "close": float(D.c.to_numpy()[-1, D.pos[t]]), "signs": [g for g in ("compression", "relative", "pressure") if q[g].iloc[i]]})
    return out


SIGN = {"compression": "its swings have shrunk", "relative": "it is pulling ahead of the market faster", "pressure": "less volume goes against it than before"}


def most(x: float) -> int:
    return min(99, int(round(x)))


def reasons(r: dict, f: dict, industry: str | None, agree: list[dict], differ: list[dict], gone: dict) -> tuple[list[str], list[str]]:
    """What speaks for one opportunity and what against it, in words, from its own numbers."""
    side, buy = 1 if r["side"] == "buy" else -1, r["side"] == "buy"
    yes, no = [], []
    put = lambda ok, a, b: (yes if ok else no).append(a if ok else b)
    if r["signs"] and r["kind"] == "before":
        yes.append("Signs of formation: " + ", ".join(SIGN[k] for k in r["signs"]))
    d = r["direction"]
    if d >= 70 or d <= 30:
        put(d >= 70, f"Its profile leans {'up' if buy else 'down'} more than {most(d)}% of stocks", f"Its profile leans the other way: {d:.0f} of 100 for {'a rise' if buy else 'a fall'}")
    if r["potential"] >= 70:
        yes.append(f"More likely to make a big move than {most(r['potential'])}% of stocks")
    elif r["potential"] <= 30:
        no.append(f"Less likely to make a big move than {most(100 - r['potential'])}% of stocks")
    if r["alignment"] >= 60 or r["alignment"] <= 40:
        put(r["alignment"] >= 60, f"Market, sector and industry lean {'up' if buy else 'down'} ({r['alignment']:.0f} of 100 on this side)", f"Market, sector and industry lean against it ({r['alignment']:.0f} of 100 on this side)")
    if industry and industry in gone:
        g = gone[industry]
        good = g in (("strengthening", "emerging") if buy else ("weakening", "fading"))
        if g != "steady":
            (yes if good else no).append(f"Its industry is {g}")
    if r["risk"] >= 70:
        no.append(f"Riskier than usual: {r['risk']:.0f} of 100, from swings, cost, its worst recent day and the next report")
    elif r["risk"] <= 30:
        yes.append(f"Low risk score: {r['risk']:.0f} of 100")
    beat = f.get("e_beat")
    if beat is not None and np.isfinite(beat) and beat != 0 and (f.get("e_age") or 99) <= 63:
        put((beat > 0) == buy, "Last report " + ("beat" if beat > 0 else "missed") + " the estimate", "Last report " + ("beat" if beat > 0 else "missed") + " the estimate")
    if agree:
        yes.append("Named on the same side by " + ", ".join(x["name"] for x in agree[:4]))
    if differ:
        no.append("Named on the other side by " + ", ".join(x["name"] for x in differ[:4]))
    if r.get("report_in") is not None and np.isfinite(r["report_in"]) and r["report_in"] <= min(NEAR, S.HOLD[r["category"]]):
        no.append(f"Reports earnings in {int(r['report_in'])} sessions, soon after the entry")
    if not buy and (f.get("si") or 0) >= .15:
        no.append(f"{f['si']:.0%} of its shares are already sold short: a rise can turn violent")
    return yes, no
