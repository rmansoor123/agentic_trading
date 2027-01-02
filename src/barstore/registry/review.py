"""What became of the opportunities, and which moves nobody had. The same look every evening, over what every module wrote down before the open.
  named()    every lead of every log with the evening it was written: taken, passed over (with the reason) or waiting
  outcome()  what the stock did from the next open on, on the side of the lead. Stops and targets are not applied: the modules keep their own results, this is the same yardstick for all
  missed()   the largest moves that just ended, and where each was lost: outside the universe, seen by nobody, seen and rejected, ranked too low, never triggered, or not tradable
All of it is hindsight. It may give ideas for a test; it is no evidence that a move could have been known, and no decision of the past is changed by it."""
from __future__ import annotations

import collections
from pathlib import Path

import numpy as np
import pandas as pd

from barstore import plan as PL
from barstore.registry import shorts as S
from barstore.registry.sources import _frame

WINDOWS, BIG, SWINGS, SHOW = (5, 21), {5: .15, 21: .25}, 2.5, 40
TAKEN, WAITING, LOW, REJECTED_, SEEN = "taken", "waiting for its trigger", "ranked too low", "rejected", "named on a list"
WHERE = ("Outside what we cover", "Seen by no module", "Seen and rejected", "Seen, ranked too low", "Chosen, never triggered", "Found, but hardly tradable", "Found", "Nobody wrote anything then")
WHY = ("Bad data", "Costs", "Came too late", "Its market or industry turned", "False start", "News or a report went against it", "Went far against it on the way", "Wrong direction")
COST = .002
_way = {"long": "buy", "short": "short", "buy": "buy"}


def _what(why: str) -> str:
    w = (why or "").lower()
    if "waiting" in w:
        return WAITING
    if any(x in w for x in ("not among", "stronger", "ranked below", "below the middle")):
        return LOW
    return REJECTED_


def named(data, start: str) -> pd.DataFrame:
    """One row a lead and evening: as_of, ticker, side, module, source, h, how, why, rank. Only evenings from `start` on, and only logs written before the open."""
    data, opp, out = Path(data), Path(data, "opportunity"), []
    def put(x: pd.DataFrame, module, source, side, h, how, why="", rank=None):
        if len(x):
            out.append(pd.DataFrame({"as_of": x["as_of"].astype(str).to_numpy(), "ticker": x["ticker"].to_numpy(), "module": module, "source": x[source].to_numpy() if source in x else source, "side": x[side].map(_way).to_numpy() if side in x else side, "h": x[h].to_numpy() if isinstance(h, str) else h, "how": how if isinstance(how, str) else np.asarray(how), "why": x[why].fillna("").to_numpy() if why in x else why, "rank": x[rank].to_numpy() if rank else np.nan}))
    def log(p, *cols):
        x = _frame(p)
        return x[x["as_of"].astype(str) >= start] if len(x) else x
    put(log(data / "plan_log.parquet"), "plan", "source", "side", 10, TAKEN)
    x = log(data / "practice_log.parquet")
    put(x, "practice", "track", "short", 5, TAKEN, rank="rank") if len(x) else None
    x = log(data / "practice_plans_log.parquet")
    put(x[x["track"].eq("dips")].rename(columns={"buy": "ticker"}).drop(columns="short", errors="ignore"), "practice", "track", "buy", 10, TAKEN) if len(x) else None
    put(log(data / "news_trades_log.parquet"), "morning", "source", "side", 1, TAKEN)
    x = log(opp / "journal.parquet")
    put(x[x["kind"].eq("candidate")], "strategies", "source", "side", "hold", TAKEN) if len(x) else None
    put(log(data / "system_log.parquet"), "system", "source", "side", 21, TAKEN)
    x = log(opp / "considered.parquet")
    if len(x):
        x = x[~x["taken"].astype(bool) & x["why"].fillna("").ne("")]
        put(x, "strategies", "source", "side", "hold", [_what(w) for w in x["why"]], "why", "rank")
    x = log(opp / "opportunities.parquet")
    if len(x):
        from barstore.intel.setups import HOLD
        x = x.assign(h=x["category"].map(HOLD), source=x["kind"] + ", " + x["category"] + " wave")
        put(x, "intel", "source", "side", "h", np.where(x["shown"].astype(bool), np.where(x["kind"].eq("before"), WAITING, SEEN), [_what(w) for w in x["why"].fillna("")]), "why", "place")
    x = log(opp / "board/leads.parquet")
    if len(x):
        put(x, "board", "kind", "side", "h", np.where(x["class"].isin(["observation", "invalidated"]), REJECTED_, np.where(x["order"].le(20) if "order" in x else False, SEEN, LOW)), rank="order")
    x = log(opp / "board/picks.parquet")
    put(x, "predicted", "score", "side", "h", SEEN, rank="place") if len(x) else None
    x = log(data / "lead_journal.parquet")
    put(x.rename(columns={"hold_bars": "h"}), "ideas", "setup", "direction", "h", SEEN) if len(x) else None
    if not out:
        return pd.DataFrame(columns=["as_of", "ticker", "side", "module", "source", "h", "how", "why", "rank"])
    z = pd.concat(out, ignore_index=True)
    return z[z["side"].isin(["buy", "short"]) & z["ticker"].ne("")].reset_index(drop=True)


def prices(data, day: str, back: int = 420) -> dict:
    """{open, high, low, close: sessions x stocks corrected for splits, dollars, days, facts of the stocks}. Every stock with a price in the last weeks, and those that left."""
    from barstore.adjust.engine import adjust_bars
    data = Path(data)
    start = (pd.Timestamp(day) - pd.Timedelta(days=back)).strftime("%Y-%m-%d")
    b = pd.read_parquet(data / "bars.parquet", columns=["ticker", "date", "open", "high", "low", "close", "volume"], filters=[("date", ">=", start), ("date", "<=", day)])
    b = b.assign(date=b["date"].astype(str), paid=b["close"] * b["volume"]).drop_duplicates(["ticker", "date"], keep="last")
    a = _frame(data / "corporate_actions.parquet")
    a = a[a["type"].eq("split") & a["ex_date"].astype(str).between(start, day)] if len(a) else a
    if len(a):
        own = b["ticker"].isin(a["ticker"])
        b = pd.concat([b[~own], *(adjust_bars(g, a[a["ticker"] == t], day) for t, g in b[own].groupby("ticker"))], ignore_index=True)
    days = sorted(b.loc[b["ticker"].eq("SPY"), "date"])
    wide = {k: b.pivot(index="date", columns="ticker", values=k).reindex(days) for k in ("open", "high", "low", "close", "paid")}
    sec = pd.read_parquet(data / "securities.parquet").drop_duplicates("ticker").set_index("ticker")
    return wide | {"days": days, "sec": sec}


def outcome(z: pd.DataFrame, W: dict, reports: dict[str, list[str]] | None = None, doubt: set[str] = frozenset()) -> pd.DataFrame:
    """z: as_of, ticker, side, h. Adds entered, until, over, ret (after costs, on the side of the lead), spy, industry, best, worst, usual, gap, cause. A lead whose open is still to come has no entry."""
    days, O, H, L, K = W["days"], W["open"], W["high"], W["low"], W["close"]
    at, col = {d: i for i, d in enumerate(days)}, {t: j for j, t in enumerate(K.columns)}
    full = K.ffill()
    r = full.pct_change(fill_method=None)
    sd = r.rolling(63, min_periods=20).std()
    ind = W["sec"]["industry"].reindex(K.columns).fillna("") if "industry" in W["sec"] else pd.Series("", K.columns)
    o, h, l, k, f, s = (x.to_numpy(float) for x in (O, H, L, K, full, sd))
    groups = {g: np.flatnonzero(ind.to_numpy() == g) for g in set(ind) - {""}}
    spy, last, out, seen = col.get("SPY"), len(days) - 1, [], {}
    for x in z.itertuples():
        key = (x.as_of, x.ticker, x.side, x.h)
        if key not in seen:
            i, j, g, n = at.get(x.as_of), col.get(x.ticker), 1 if x.side == "buy" else -1, int(x.h) if x.h == x.h and x.h else 21
            e = None if i is None else i + 1
            if j is None or e is None or e > last or not o[e, j] > 0:
                seen[key] = {"state": "no price" if j is None or (e is not None and e <= last) else "not entered yet"}
            else:
                u = min(e + n - 1, last)
                px, end = o[e, j], f[u, j]
                ret = g * (end / px - 1) - 2 * COST
                hi, lo = np.nanmax(h[e:u + 1, j]), np.nanmin(l[e:u + 1, j])
                best, worst = (hi / px - 1, lo / px - 1) if g > 0 else (1 - lo / px, 1 - hi / px)
                usual = s[i, j] * (u - e + 1) ** .5
                m = np.nan if spy is None else f[u, spy] / o[e, spy] - 1
                peers = groups.get(ind.iloc[j], [])
                with np.errstate(all="ignore"):
                    p = f[u, peers] / o[e, peers] - 1 if len(peers) else np.array([])
                p = p[np.isfinite(p)]
                grp = float(np.median(p)) if len(p) >= 5 else np.nan
                rep = [d for d in (reports or {}).get(x.ticker, []) if days[i] < d <= days[u]]
                hit = max((-g * (f[a, j] / f[a - 1, j] - 1) for d in rep if at.get(d) for a in {at[d], min(at[d] + 1, last)}), default=0.0)
                got = {"state": "over" if u - e + 1 >= n else "running", "entered": days[e], "until": days[u], "ret": ret, "spy": g * m, "industry": g * grp, "best": best, "worst": worst, "usual": usual, "gap": g * (px / f[i, j] - 1)}
                seen[key] = got | {"cause": "" if ret > 0 else cause(got, x.ticker in doubt or bool(np.isnan(k[u, j])), hit > s[i, j] * 1.5)}
        out.append(seen[key])
    cols = ["state", "entered", "until", "ret", "spy", "industry", "best", "worst", "usual", "gap", "cause"]
    return pd.concat([z.reset_index(drop=True), pd.DataFrame(out, columns=cols)], axis=1)


def cause(x: dict, bad: bool, news: bool) -> str:
    """Why a losing lead lost: the first that fits. It is a label made afterwards."""
    u = x["usual"] if x["usual"] == x["usual"] else .05
    if bad:
        return WHY[0]
    if x["ret"] + 2 * COST > 0:
        return WHY[1]
    if x["gap"] > .5 * u and x["gap"] + x["ret"] > 0:
        return WHY[2]
    if news:
        return WHY[5]
    around = [v for v in (x["spy"], x["industry"]) if v == v]
    if around and min(around) < 0 and x["ret"] - min(around) >= 0:
        return WHY[3]
    if x["best"] >= u:
        return WHY[4]
    if x["worst"] <= -2 * u:
        return WHY[6]
    return WHY[7]


def table(x: pd.DataFrame) -> list[dict]:
    """A line a module and side: how many, how they stand against the S&P 500 fund. A stock named by one module on one evening for one holding time counts once."""
    x = x[x["how"].isin([TAKEN, SEEN]) & x["ret"].notna()].drop_duplicates(["as_of", "ticker", "side", "module", "h"])
    out = []
    for (m, s), g in x.groupby(["module", "side"]):
        lost = g[g["ret"] <= 0]
        out.append({"module": m, "side": s, "leads": len(g), "evenings": int(g["as_of"].nunique()), "over": int(g["state"].eq("over").sum()), "won": float((g["ret"] > 0).mean()), "ret": float(g["ret"].mean()), "ahead": float((g["ret"] - g["spy"]).mean()), "worst": float(g["ret"].min()), "best": float(g["ret"].max()), "why": dict(collections.Counter(lost["cause"]).most_common())})
    return out


def successes(x: pd.DataFrame, W: dict, n: int = 12) -> list[dict]:
    """The best leads, with how much of the move came after they were named: the move from the turning point of the 21 sessions before to the best price since."""
    at, full = {d: i for i, d in enumerate(W["days"])}, W["close"].ffill()
    y = x[x["how"].isin([TAKEN, SEEN]) & (x["ret"] > 0)].sort_values("ret", ascending=False)
    out = []
    for (t, s), g in y.groupby(["ticker", "side"], sort=False):
        r = g.iloc[0]
        i, a = at[r["as_of"]], full[t].to_numpy(float)
        past = a[max(i - 21, 0):i + 1]
        start = np.nanmin(past) if s == "buy" else np.nanmax(past)
        px = W["open"][t].iloc[at[r["entered"]]]
        end = px * (1 + r["best"]) if s == "buy" else px * (1 - r["best"])
        whole = abs(end / start - 1)
        out.append({"ticker": t, "side": s, "as_of": r["as_of"], "ret": float(r["ret"]), "best": float(r["best"]), "modules": sorted(set(g["module"])), "sources": sorted({str(v) for v in g["source"]})[:6], "rank": None if g["rank"].isna().all() else float(g["rank"].min()), "left_after": None if not whole else float(min(1.0, abs(end / px - 1) * px / abs(end - start))) if end != start else None})
        if len(out) >= n:
            break
    return out


def missed(z: pd.DataFrame, W: dict, day: str, liquid: float = 5e6) -> list[dict]:
    """The largest moves of the last 5 and 21 sessions and where each got lost. Named means: on the evening before the move began or the two after it, on its side."""
    days, full = W["days"], W["close"].ffill()
    dollars = W["paid"].rolling(20, min_periods=10).median()
    sd = full.pct_change(fill_method=None).rolling(63, min_periods=20).std()
    out = []
    for h in WINDOWS:
        if len(days) <= h + 1:
            continue
        i = len(days) - 1 - h
        begin, near = days[i], days[i:i + 3]
        move = full.iloc[-1] / full.iloc[i] - 1
        big = move[(move.abs() >= BIG[h]) & (move.abs() >= SWINGS * sd.iloc[i] * h ** .5) & (full.iloc[i] >= 1) & W["close"].iloc[-1].notna()]
        big = big[dollars.iloc[i].reindex(big.index).fillna(0) >= 1e6]
        logs = z[z["as_of"].isin(near)]
        had = sorted(logs["module"].unique())
        sec = W["sec"]
        for t, m in big[big.abs().sort_values(ascending=False).index].items():
            side = "buy" if m > 0 else "short"
            g = logs[(logs["ticker"] == t) & (logs["side"] == side)]
            how = set(g["how"])
            d = float(dollars[t].iloc[i])
            why = ""
            if not had:
                w = WHERE[7]
            elif g.empty:
                w = WHERE[0] if t not in sec.index or d < liquid else WHERE[1]
                why = f"${d / 1e6:.1f}M a day, below the ${liquid / 1e6:.0f}M the modules ask for" if w == WHERE[0] else ""
            elif how & {TAKEN, SEEN}:
                hard = side == "short" and S.look({"dollars": d, "si": None})["status"] != S.LIKELY and d < S.LIM.dollars
                w = WHERE[5] if hard else WHERE[6]
                why = "thinly traded, and nobody knows whether the shares could be borrowed" if hard else ""
            elif WAITING in how:
                w, why = WHERE[4], next(iter(g.loc[g["how"].eq(WAITING), "why"]), "")
            elif LOW in how:
                w, why = WHERE[3], next(iter(g.loc[g["how"].eq(LOW), "why"]), "")
            else:
                w, why = WHERE[2], next(iter(g.loc[g["how"].eq(REJECTED_), "why"]), "")
            out.append({"ticker": t, "name": sec["name"].get(t) if t in sec.index else None, "industry": sec["industry"].get(t) if t in sec.index and "industry" in sec else None, "side": side, "h": h, "since": begin, "move": float(m), "dollars": d, "where": w, "why": why, "modules": sorted(set(g["module"])), "other_side": bool(len(logs[(logs["ticker"] == t) & (logs["side"] != side)])), "logs": had})
    return out


def page(data, day: str, back: int = 21) -> dict:
    data = Path(data)
    days = [d for d in pd.read_parquet(data / "bars.parquet", columns=["date"], filters=[("ticker", "==", "SPY")])["date"].astype(str).sort_values() if d <= day]
    start = days[-min(back + 1, len(days))]
    z = named(data, start)
    z = z[z["as_of"] < day]
    W = prices(data, day)
    e = _frame(data / "earnings.parquet")
    rep: dict[str, list[str]] = {}
    c = next((c for c in ("report_date", "date", "reported_date") if c in e), None)
    if c:
        e = e[e[c].astype(str).str[:10].between(start, day)]
        for t, d in zip(e["ticker"], e[c].astype(str).str[:10]):
            rep.setdefault(t, []).append(d)
    x = outcome(z, W, rep)
    gone = missed(z, W, day)
    lost = x[x["how"].isin([TAKEN, SEEN]) & (x["ret"] <= 0)].drop_duplicates(["ticker", "side", "as_of"]).sort_values("ret")
    keep = ["ticker", "side", "module", "source", "as_of", "ret", "spy", "industry", "best", "worst", "cause"]
    rank = collections.Counter((m["h"], m["side"], m["where"]) for m in gone)
    return {"as_of": day, "since": start, "evenings": int(x["as_of"].nunique()), "table": table(x), "best": successes(x, W), "lost": lost.head(12)[keep].to_dict("records"), "why": {k: n for k, n in collections.Counter(lost["cause"]).most_common()}, "missed": [m for h in WINDOWS for s in ("buy", "short") for m in [q for q in gone if q["h"] == h and q["side"] == s][:SHOW]], "missed_counts": [{"h": h, "side": s, "where": w, "count": n} for (h, s, w), n in sorted(rank.items(), key=lambda v: (v[0][0], v[0][1], -v[1]))], "big": {str(h): {"least": BIG[h], "swings": SWINGS} for h in WINDOWS}, "where": list(WHERE), "causes": list(WHY),
            "logs": {m: sorted(g["as_of"].unique())[0] for m, g in z.groupby("module")}, "note": "All of this is hindsight. It can give an idea for a test, never evidence. Results are of a few evenings and say nothing yet about any module. Stops and targets are not applied here, so that all modules are measured alike."}
