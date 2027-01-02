"""Paper trades of the forward test. Every opportunity is written down before the next open with the one plan it is judged by and the shadow plans next to it. Afterwards only events are added, one file an evening, never changed:
  seen       the opportunity with everything known then, its strategy and its versions
  order      what would be given to a broker: kind of order, limit, last session, stop and target rule, shares
  opened · expired · withdrawn · not filled · part sold · stop moved · closed · no result
  corrected  a later price file gives another answer; the first line stays and both can be read
A fill is simulated from the daily bar of its day by trade/follow.py, the follower of the studies, and is known only the evening after. Nothing here can reach a broker."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.trade import commit as C, follow as F, qualify as Q, rules as R, study as Z

EQUITY, EACH = 200_000.0, .02
SHADOWS = (R.STOP_TRIALS["wide"], R.STOP_TRIALS["trail"], R.STOP_TRIALS["thesis"], R.HELD, R.EXIT_TRIALS["lock"], R.ENTRY_TRIALS["price"], R.ENTRY_TRIALS["pullback"], R.ENTRY_TRIALS["confirm"], R.ENTRY_TRIALS["breakout"])
KEY = ["ticker", "side", "kind", "h"]
EVENT = ["id", "plan", "what", "session", "price", "shares", "cost", "ret", "net", "pnl", "note", "known_on"]
LAST = ("closed", "expired", "withdrawn", "not filled", "no result")


def identify(now: pd.DataFrame, had: pd.DataFrame | None, day: dict[str, int], as_of: str) -> pd.DataFrame:
    """The opportunities of this evening with `id` and `first` (the evening each was first seen). now: KEY, one row each. had: KEY, id, first, seen (the last evening it was seen), of everything seen before."""
    t = day[as_of]
    old = {} if had is None or had.empty else {tuple(r[k] for k in KEY): r for r in had.sort_values(["first", "seen"]).to_dict("records")}
    ids, firsts = [], []
    for r in now[KEY].to_dict("records"):
        x = old.get(tuple(r[k] for k in KEY))
        if x is not None and x["first"] in day and x["seen"] in day and Q.same_thesis(day[x["first"]], day[x["seen"]], t, int(r["h"])):
            ids.append(x["id"])
            firsts.append(x["first"])
        else:
            ids.append(f"{r['ticker']}-{r['side']}-{r['kind']}-{r['h']}-{as_of}")
            firsts.append(as_of)
    return now.assign(id=ids, first=firsts)


def order(p: R.Plan, side: int, h: int, close: float, swing: float, shares: int, until: str | None) -> dict:
    """The instruction of a plan in prices of the evening."""
    u = swing * h ** .5
    lim = close * (1 - side * R.ZONE * swing) if p.entry == "price" else close * (1 + side * R.CHASE * swing)
    return {"order": "limit during the day" if p.entry == "price" else "at the open" if p.entry == "now" else "at the open after its trigger", "limit": round(lim, 4), "trigger": None if p.entry in ("now", "price") else {**R.ENTRIES, **R.BREAKS}[p.entry][1], "until": until, "shares": shares, "stop": R.STOPS[p.stop][1], "exit": R.EXITS[p.exit][1],
            "stop_at": None if R.STOPS[p.stop][2] is None else round(close * (1 - side * min(R.STOPS[p.stop][2] * u, R.STOPS[p.stop][3])), 4), "target_at": round(close * (1 + side * min(R.TARGET * u, .95 if side < 0 else 99)), 4) if p.exit == "target" else None}


def standing(W, q: pd.DataFrame, p: R.Plan) -> pd.DataFrame:
    """Where a plan stands today for each opportunity. q: id, ticker, side (1, -1), h, t (session first seen), dollars, vol_21, si."""
    out = []
    for (h, s), g in q.groupby(["h", "side"]):
        t, j = g["t"].to_numpy(int), np.array([W.pos[x] for x in g["ticker"]])
        x, y = F.trade(W, t, j, int(s), int(h), p)
        c = F.cost(g["dollars"].to_numpy(float), g["vol_21"].to_numpy(float), g["si"].to_numpy(float), int(s), y["days"])
        b = F.average(W, x, y, int(s))
        out.append(pd.DataFrame({"id": g["id"].to_numpy(), "ticker": g["ticker"].to_numpy(), "side": s, "h": h, "j": j, "t": t, "entry": x["how"], "at": x["at"], "px": x["px"], "decided": x["decided"], "how": y["how"], "out": y["out"], "px_out": y["px_out"], "ret": y["ret"], "days": y["days"], "cost": c, "stop0": y["stop0"], "lvl": y["lvl"], "goal": y["goal"],
                                 "half_at": y["half_at"], "half_px": y["half_px"], "at_open": y["at_open"], "stale": y["stale"], "pend": y["pend"], "mae": y["mae"], "mfe": y["mfe"], "avg": b["avg"]}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def say(W, x: pd.DataFrame, p: R.Plan, shares: dict[str, int], raw: np.ndarray, today: str) -> pd.DataFrame:
    """The events of a plan as they are known today, in order. raw: what a price of each session must be multiplied with to be the price on the ticket that day."""
    rows, days = [], W.days
    f = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 6)

    def put(r, what, s, px=None, cost=None, ret=None, note=""):
        n, k = shares.get(r.id, 0), None if s is None else float(raw[s, r.j])
        net = None if ret is None or cost is None else ret - cost
        rows.append((r.id, p.id, what, None if s is None else str(days[s]), None if px is None else f(px * k), n, f(cost) if cost is not None else None, f(ret) if ret is not None else None, f(net) if net is not None else None, None if net is None else round(net * n * float(r.px * raw[r.at, r.j]), 2), note, today))
    for r in x.itertuples():
        if r.entry != F.OPENED:
            if r.entry != F.WAITING:
                put(r, {F.EXPIRED: "expired", F.CANCELLED: "withdrawn"}.get(r.entry, "not filled"), None, note=F.ENTRY[r.entry])
            continue
        put(r, "opened", r.at, r.px)
        if r.half_at >= 0:
            put(r, "part sold", r.half_at, r.half_px, note="half")
        if p.stop == "trail" or p.exit == "lock":
            if np.isfinite(r.lvl) and not (np.isfinite(r.stop0) and abs(r.lvl / r.stop0 - 1) < 1e-4):
                put(r, "stop moved", W.T - 1, r.lvl)
        if r.how in F.OVER:
            put(r, "closed", r.out, r.px_out, r.cost, r.ret, F.EXIT[r.how])
        elif r.how in (F.UNRESOLVED, F.DOUBT):
            put(r, "no result", None, note=F.EXIT[r.how])
    return pd.DataFrame(rows, columns=EVENT)


def news(say_: pd.DataFrame, had: pd.DataFrame | None) -> pd.DataFrame:
    """What is new against the events written before. An answer that differs from a written one becomes a `corrected` line, once for each new answer."""
    if had is None or had.empty or say_.empty:
        return say_
    key = ["id", "plan", "what"]
    moved = say_[say_["what"].eq("stop moved")]
    last = had[had["what"].eq("stop moved")].drop_duplicates(key, keep="last").set_index(key)["price"]
    was = pd.to_numeric(last.reindex(pd.MultiIndex.from_frame(moved[key])), errors="coerce").to_numpy(float)
    ended = set(map(tuple, had.loc[had["what"].isin(LAST), ["id", "plan"]].to_numpy()))
    alive = np.array([tuple(x) not in ended for x in moved[["id", "plan"]].to_numpy()], bool)
    moved = moved[alive & ~(np.abs(moved["price"].to_numpy(float) / was - 1) < 1e-3)] if len(moved) else moved
    x = say_[say_["what"].ne("stop moved")]
    first = had.drop_duplicates(key).set_index(key)
    k = pd.MultiIndex.from_frame(x[key])
    new = x[~k.isin(first.index)]
    new = new[[not (w in LAST and (i, p) in ended) for i, p, w in new[key].to_numpy()]] if len(new) else new
    # another answer than the one written down: the day, or a return that differs by more than a hundredth of a point
    old = x[k.isin(first.index)]
    o = first.reindex(pd.MultiIndex.from_frame(old[key]))
    num = lambda v: pd.to_numeric(v, errors="coerce").to_numpy(float)
    differs = (old["session"].fillna("").to_numpy() != o["session"].fillna("").to_numpy()) | (np.abs(num(old["ret"]) - num(o["ret"])) > 1e-4)
    again = old[differs]
    other = [i for i, (a, b, w) in enumerate(x[key].to_numpy()) if w in LAST and (a, b) in ended and not k[i] in first.index]
    now_over = set(map(tuple, x.loc[x["what"].isin(LAST), ["id", "plan"]].to_numpy()))
    reopened = [i for i, (a, b, w) in enumerate(x[key].to_numpy()) if w == "opened" and (a, b) in ended and (a, b) not in now_over]        # written as over, and by these prices it is not
    again = pd.concat([again, x.iloc[other], x.iloc[reopened].assign(what="still open", session=None, ret=np.nan)])
    if len(again):
        again = again.assign(note=[f"now: {w}, {s or 'no day'}, {'' if pd.isna(r) else f'{r:.4f}'}" for w, s, r in again[["what", "session", "ret"]].to_numpy()], what="corrected")
        told = set(map(tuple, had.loc[had["what"].eq("corrected"), ["id", "plan", "note"]].to_numpy()))
        again = again[[tuple(v) not in told for v in again[["id", "plan", "note"]].to_numpy()]]
    return pd.concat([v for v in (new, moved, again) if len(v)] or [say_.iloc[:0]], ignore_index=True)


fingerprint, TABLES = C.fingerprint, ("seen", "evenings", "events")


def read(folder: Path) -> pd.DataFrame | None:
    """Every written evening of one table of a journal (folder: HOME/TABLE). What a broken run left behind is not read."""
    return C.read(Path(folder).parent, Path(folder).name)


def judge(seen: pd.DataFrame, events: pd.DataFrame, sessions: list[str], needed: int = 20) -> list[dict]:
    """One line for every strategy: what the managed trades made, after costs, as written down, next to how many are open, expired or without a result. An evening is finished when its time is over and every opportunity of it has an ending.
    Nothing is said before `needed` finished evenings. seen: id, strategy parts (kind, side, h), first, main (id of the plan)."""
    at, last, out = {d: i for i, d in enumerate(sessions)}, len(sessions) - 1, []
    if seen is None or seen.empty:
        return out
    e = events[events["what"].isin([*LAST, "opened"])]
    end = e[e["what"].isin(LAST)].drop_duplicates(["id", "plan"]).set_index(["id", "plan"])
    opened = set(map(tuple, e.loc[e["what"].eq("opened"), ["id", "plan"]].to_numpy()))
    plans = sorted(events.loc[events["what"].eq("order"), "plan"].unique())
    for p in plans:
        x = seen.assign(plan=p)
        x = x.join(end[["what", "net", "pnl", "note"]], on=["id", "plan"])
        x["time"] = x["first"].map(at) + x["h"] <= last
        x["opened"] = [(i, p) in opened for i in x["id"]]
        for (k, side, h), g in x.groupby(["kind", "side", "h"]):
            g = g.assign(ok=g["what"].notna())
            fin = g.groupby("first").agg(time=("time", "all"), ok=("ok", "all"))
            fin = fin.index[fin["time"] & fin["ok"]]
            d = g[g["first"].isin(fin)]
            c = d[d["what"].eq("closed")]
            net = pd.to_numeric(c["net"], errors="coerce")
            r = {"strategy": R.strategy(k, side, int(h), R.plan(p)), "kind": k, "side": side, "h": int(h), "plan": p, "measure": "managed trades", "seen": len(g), "evenings": int(g["first"].nunique()), "over": len(fin), "opened": int(g["opened"].sum()), "open": int((g["opened"] & g["what"].isna()).sum()), "closed": int(g["what"].eq("closed").sum()),
                 "expired": int(g["what"].isin(["expired", "withdrawn", "not filled"]).sum()), "no_result": int(g["what"].eq("no result").sum())}
            if len(fin) >= needed and len(c) >= 20:
                s = Z.Y.sure(net.to_numpy(float), c["first"].to_numpy(str), int(h)) or {}
                up, dn = net[net > 0].sum(), -net[net <= 0].sum()
                r |= {"net": round(float(net.mean()), 5), "by_opp": round(float(net.sum() / len(d)), 5), "won": round(float((net > 0).mean()), 4), "factor": round(float(up / dn), 2) if dn > 0 else None, "pnl": round(float(pd.to_numeric(c["pnl"], errors="coerce").sum()), 2), "low": s.get("low"), "high": s.get("high")}
            out.append(r)
    return out


def account(W, q: pd.DataFrame, x: pd.DataFrame, size: str = "equal"):
    """The equity of an account that takes the opened trades of one plan, strongest first, within its limits. q: id, order, sector, dollars, vol_21, si, sd; x: standing()."""
    from barstore.lab import execution as X
    from barstore.trade import portfolio as P
    a = x[(x["entry"] == F.OPENED)].merge(q[["id", "order", "sector", "dollars", "vol_21", "si", "sd"]], on="id")
    if a.empty:
        return None
    f = pd.DataFrame({"j": a["j"], "side": a["side"], "at": a["at"], "px": a["px"], "out": a["out"], "px_out": a["px_out"], "at_open": a["at_open"], "half_at": a["half_at"], "half_px": a["half_px"], "how": a["how"], "stale": a["stale"], "away": (a["stop0"] / a["px"] - 1).abs(), "sd": a["sd"], "vol_21": a["vol_21"], "dollars": a["dollars"],
                      "sector": pd.factorize(a["sector"].fillna("Unknown"))[0], "order": a["order"], "fee": X.one_way(a["dollars"], a["vol_21"]), "rate": np.where(a["side"] < 0, X.borrow_rate(a["si"], a["dollars"]), 0.0)}).reset_index(drop=True)
    return P.run(W, f, size, equity=EQUITY, first=int(q["t"].min()))


FACTS = ["strategy", "main", "class", "order", "state", "yes", "no", "sector", "industry", "dollars", "vol_21", "si", "sd", "close", "report_in", "market", "ready", "regime", "group_regime", "form", "rank", "of", "usable", "versions", "recorded_at"]
AFTER = 40                                              # sessions after its time in which a changed price file may still correct an opportunity


def _once(x: pd.DataFrame, f: Path) -> bool:
    """Written once. True when it was written now."""
    if f.exists():
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    x.to_parquet(str(f) + ".tmp", index=False)
    Path(str(f) + ".tmp").replace(f)
    return True


def log(path: Path) -> list[dict]:
    return C.log(Path(path).parent)


def faults(home: Path) -> list[str]:
    """What is wrong with the journal, in words: files and log, an opportunity written twice, an event of something never seen, two endings or two openings of one plan."""
    out = C.faults(home, TABLES)
    if any(not x.startswith("left behind") for x in out):
        return out
    s, e = C.read(home, "seen"), C.read(home, "events")
    if s is not None and s["id"].duplicated().any():
        out.append(f"written twice as new: {s.loc[s['id'].duplicated(), 'id'].iloc[0]}")
    if e is not None and len(e):
        if strange := set(e["id"]) - set([] if s is None else s["id"]):
            out.append(f"an event of something never written down as seen: {sorted(strange)[0]}")
        for what in (("opened",), ("order",), LAST):
            if (k := e[e["what"].isin(what)].duplicated(["id", "plan"])).any():
                out.append(f"two lines '{' or '.join(what)}' for {e[e['what'].isin(what)][k]['id'].iloc[0]}")
    return out


def unbroken(home: Path) -> bool:
    return not faults(home)


def past(home: Path, tonight: pd.DataFrame | None = None) -> pd.DataFrame | None:
    """Every opportunity seen so far with the last evening on which it qualified. Those of the time before the paper trades are marked reconstructed: they were worked out later, and get no orders. tonight: new ones of this evening, not written yet."""
    f, rows, days = Path(home) / "seed.parquet", read(Path(home) / "seen"), read(Path(home) / "evenings")
    if tonight is not None and len(tonight):
        rows = tonight if rows is None else pd.concat([rows, tonight], ignore_index=True)
    seed = pd.read_parquet(f).assign(reconstructed=True) if f.exists() else None
    x = [v for v in (seed, None if rows is None else rows.assign(reconstructed=False, seen=rows["first"])) if v is not None]
    if not x:
        return None
    x = pd.concat(x, ignore_index=True)
    if days is not None:
        last = days[days["open"]].groupby("id")["as_of"].max()
        later = x["id"].map(last)
        x["seen"] = np.where(later.notna() & (later.fillna("") > x["seen"]), later, x["seen"])
    return x


def night(home: Path, W, q: pd.DataFrame, as_of: str, stamp: str, late: bool, raw: np.ndarray, code: str) -> dict:
    """One evening of the paper trades. q: tonight's rows (KEY with side as a word, open, shown, FACTS without recorded_at). W ends on as_of. Writes, each once: seen/DAY (new opportunities), evenings/DAY (how each one alive stands), events/DAY, and a line with
    their fingerprints. late: the next open has passed, so nothing new may be written down as if it had been known; what became of earlier ones still is. Returns seen, now (every one alive), events, stand (main plan), fresh (events of this evening)."""
    with C.only_one(home):
        left = C.set_aside(Path(home), TABLES, stamp)
        if bad := faults(home):
            raise C.Broken("the journal of the paper trades does not add up, so nothing was added: " + "; ".join(bad[:3]))
        return _night(Path(home), W, q, as_of, stamp, late, raw, code, left)


def _night(home: Path, W, q: pd.DataFrame, as_of: str, stamp: str, late: bool, raw: np.ndarray, code: str, left: list[str]) -> dict:
    from barstore.trade import readiness as G
    t, side = W.day[as_of], {"buy": 1, "short": -1}
    done, fresh_seen = any(x["as_of"] >= as_of for x in C.log(home)), None
    had = past(home)
    tonight_ = identify(q[q["open"].astype(bool)], had, W.day, as_of) if q["open"].any() else q.iloc[:0].assign(id="", first="")
    known = set() if had is None else set(had["id"])
    new = tonight_[~tonight_["id"].isin(known)]
    if not done and not late and len(new):
        fresh_seen = new[["id", *KEY, "first", *[c for c in FACTS if c in new], ]].assign(recorded_at=stamp).reset_index(drop=True)
        had = past(home, fresh_seen)
    if had is None:
        return {"seen": pd.DataFrame(), "now": pd.DataFrame(), "events": pd.DataFrame(columns=EVENT), "stand": pd.DataFrame(), "fresh": pd.DataFrame(columns=EVENT), "tonight": tonight_}
    had = had[had["ticker"].isin(W.pos) & had["first"].isin(W.day)]
    a = had.assign(t=had["first"].map(W.day).astype(int), s=had["side"].map(side))
    # every opportunity whose time is not over, whether it still qualifies or not
    live, rows = a[(t - a["t"] <= a["h"]) & (a["t"] <= t)], []
    soon = q.drop_duplicates("ticker").set_index("ticker")["report_in"] if len(q) else pd.Series(dtype=float)
    for (h, s), g in live.groupby(["h", "s"]):
        j = np.array([W.pos[x] for x in g["ticker"]])
        r = pd.DataFrame(G.look(W, g["t"].to_numpy(), np.full(len(g), t), j, int(s), int(h), g["ticker"].map(soon).to_numpy(float)), index=g.index)
        r["why"] = [G.why(W, int(k.t), t, int(x), int(s), int(h), v) for k, x, v in zip(g.itertuples(), j, r.to_dict("records"))]
        r["price"] = np.asarray(W["last"][t, j], float) * raw[t, j]
        rows.append(pd.concat([g[["id", *KEY, "first", "reconstructed"]], r], axis=1))
    now = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["id", *KEY, "first", "reconstructed", "state", "change", "gain", "far", "lean", "tired", "why", "price"])
    on, page = set(tonight_["id"]), set(tonight_.loc[tonight_["shown"].astype(bool), "id"]) if len(tonight_) else set()
    now["state"], now["change"] = [G.STATES[int(x)] for x in now["state"]], [G.CHANGES[int(x)] for x in now["change"]]
    now["open"], now["shown"], now["as_of"] = now["id"].isin(on), now["id"].isin(page), as_of
    # what the market made of the orders
    book = a[~a["reconstructed"] & (t - a["t"] <= a["h"] + AFTER)]
    old, fresh, stand = read(home / "events"), [], pd.DataFrame()
    if len(book):
        x = book[["id", "ticker", "h", "t", "dollars", "vol_21", "si", "main", "close"]].assign(side=book["s"])
        shares = {i: max(int(EQUITY * EACH // c), 1) for i, c in zip(x["id"], x["close"])}
        mains = {m: R.plan(m) for m in x["main"].unique()}
        for m, p in mains.items():
            if p.id != m:
                raise ValueError(f"the plan {m} no longer has the numbers it was written with")
        plans = {**mains, **{p.id: p for p in SHADOWS}}
        for m, p in plans.items():
            g = x if m not in mains else x if p in SHADOWS else x[x["main"] == m]
            st = standing(W, g, p)
            if m in mains:
                stand = pd.concat([stand, st[st["id"].isin(x.loc[x["main"] == m, "id"])]], ignore_index=True)
            first = g[g["t"] == t]
            if len(first) and not late:
                fresh.append(pd.DataFrame([(r.id, m, "order", as_of, float(r.close), shares[r.id], None, None, None, None, json.dumps(order(p, int(r.side), int(r.h), float(r.close), float(sd), shares[r.id], None)), as_of) for r, sd in zip(first.itertuples(), book.set_index("id").loc[first["id"], "sd"])], columns=EVENT))
            fresh.append(say(W, st, p, shares, raw, as_of))
        fresh = [v for v in fresh if len(v)]
    mine = old[old["known_on"] < as_of] if old is not None else None
    fresh = news(pd.concat(fresh, ignore_index=True), mine) if fresh else pd.DataFrame(columns=EVENT)
    if not done:
        for c in ("price", "cost", "ret", "net", "pnl"):
            fresh[c] = pd.to_numeric(fresh[c], errors="coerce").astype(float)
        fresh["session"] = fresh["session"].astype("object")
        tables = {**({} if fresh_seen is None else {"seen": fresh_seen}), "evenings": now[["as_of", "id", "open", "shown", "state", "change", "gain", "far", "price", "why"]], "events": fresh}
        C.write(home, as_of, tables, {"recorded_at": stamp, "late": late, "new": 0 if fresh_seen is None else len(fresh_seen), "alive": len(now), "code": code} | ({"set_aside": left} if left else {}))
    events = read(home / "events")
    return {"seen": had, "now": now, "events": events, "stand": stand, "fresh": events[events["known_on"] == as_of], "tonight": tonight_}
