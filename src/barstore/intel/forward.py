"""The forward journal of opportunities. Three files that only grow, and what became of every row.
  opportunities.parquet  everybody who had a setup, shown or not and why, written before the next open
  plans.parquet          the trade each of them would be, frozen that evening: entry, days it is valid, the price at which it is wrong, holding time, costs, borrowing, and the facts behind the scores
  evenings.jsonl         one line an evening, also when nobody qualified: how many were looked at, fingerprints of the code, the weights, the records and the prices used, and of the line before, so a later change shows
  outcomes.parquet       the result of each trade on the day it was first known; a later price correction does not rewrite it, it is counted

Two different things are kept apart. The decision: shown or left out, with the reason. What the market did: see STATUS. Results are made by the engine of the study (lab/engine.py simulate) from the frozen plan."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.intel import setups as S
from barstore.lab import engine as E, evidence as V, execution as X
from barstore.lab.endings import RESOLVED as ENDED, symbol as ending_symbol
from barstore.opportunity import features as F
from barstore.opportunity.journal import opens_at

KEY = ["as_of", "ticker", "category", "kind", "side"]
COLUMNS = [*KEY, "sid", "industry", "market", "grade", *S.SCORES, "rank", "place", "of", "shown", "why", "close", "level_x", "stop_x", "agree", "differ", "recorded_at"]
PLAN = [*KEY, "trigger", "valid", "use_stop", "hold", "cost", "borrow", "borrow_hard", "available", "persona", "swing", "points", "facts", "answers"]
STATUS = {"pending": "Waiting for its entry", "running": "Entered, holding time not over", "completed": "Entered and over", "unfilled": "Never entered: the price did not come, or there was no open",
          "repeat": "Not a new trade: an earlier signal of the same setup was still held", "unresolved": "No result: the price record cannot be trusted or stops without proof"}
MOVED = 0.02                                           # the evening's close differs this much from the record of today: the past was rewritten
CODE = ("intel/lifecycle.py", "intel/setups.py", "intel/tonight.py", "intel/market.py", "intel/answers.py", "intel/matrix.py", "intel/forward.py", "lab/engine.py", "lab/execution.py", "opportunity/features.py")
RULES = ("intel/weights.json", "intel/results.json", "intel/answers.json", "intel/matrix.json")


def write(old: pd.DataFrame | None, new: pd.DataFrame, now: str, columns: list[str] = COLUMNS) -> pd.DataFrame:
    """Adds one evening. An evening that is there stays as it was; one whose next open has passed is refused."""
    if new.empty:
        return old if old is not None else pd.DataFrame(columns=columns)
    x = (new.assign(recorded_at=now) if "recorded_at" in columns else new)[columns].drop_duplicates(KEY)
    if old is not None and len(old):
        x = x[~x["as_of"].isin(set(old["as_of"]))]
    if any(now >= opens_at(d) for d in x["as_of"].unique()):
        raise ValueError("written after the open it would trade at")
    if old is None or old.empty:
        return x.reset_index(drop=True)
    return pd.concat([old, x], ignore_index=True) if len(x) else old


def sha(*parts) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else str(p).encode())
    return h.hexdigest()[:16]


def versions(D, daily: Path | None) -> dict:
    """Fingerprints of everything that decides what the evening says."""
    home = Path(__file__).resolve().parents[1]
    read = lambda names: {n: sha((home / n).read_bytes()) for n in names if (home / n).exists()}
    px = np.nan_to_num(np.stack([D.c.to_numpy()[-260:], D.raw.to_numpy()[-260:], D.v.to_numpy()[-260:]])).astype("float32")
    return {"code": read(CODE), "rules": read(RULES), "prices": sha("|".join(D.cols), D.I[-1], px.tobytes()), "facts": sha(Path(daily).read_bytes()) if daily and Path(daily).exists() else None,
            "execution": {**X.describe(), "wait": S.WAIT, "hold": S.HOLD}}


def evenings(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def note(path: Path, row: dict, now: str) -> bool:
    """One line for the evening, once, and only before the next open. `before` is the fingerprint of the line above."""
    lines = path.read_text().splitlines() if path.exists() else []
    if any(json.loads(x)["as_of"] == row["as_of"] for x in lines) or now >= opens_at(row["as_of"]):
        return False
    with open(path, "a") as f:
        f.write(json.dumps({**row, "recorded_at": now, "before": sha(lines[-1]) if lines else None}) + "\n")
    return True


def whole(path: Path) -> bool:
    """True when no line was changed or taken out since it was written."""
    lines = path.read_text().splitlines() if path.exists() else []
    return all(json.loads(b)["before"] == sha(a) for a, b in zip(lines, lines[1:]))


def results(book: pd.DataFrame, D, plans: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row for every row of the journal: key, status, reason, how, net, ex, full, entered, left, and the decision. D ends today; D.doubted and D.lost say which price records prove nothing.
    plans: the frozen plan; a row without one (the evenings before plans were kept) is followed by the rule of its setup, and `frozen` says so."""
    cols = [*KEY, "shown", "why", "status", "reason", "frozen", "entered", "left", "how", "net", "ex", "net_hard", "worst", "full", "rank", *S.SCORES]
    if book.empty:
        return pd.DataFrame(columns=cols)
    C, day, T = D.c.where(D.o.notna()).to_numpy(), {d: i for i, d in enumerate(D.I)}, len(D.I)
    w = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": C, "atr": np.full(C.shape, np.nan)}
    ok, usual = F.eligible(D).to_numpy(bool), E.costs(D.dv.to_numpy())
    lost, doubted = getattr(D, "lost", None), getattr(D, "doubted", None)
    b = book.reset_index(drop=True)
    b = b.assign(**{c: None for c in ("why",) if c not in b})
    if plans is not None and len(plans):
        b = b.merge(plans.drop(columns=["swing", "points", "facts", "persona", "answers", "available"], errors="ignore"), on=KEY, how="left", validate="one_to_one")
    else:
        b = b.assign(trigger=None, valid=np.nan, use_stop=None, hold=np.nan, cost=np.nan, borrow=np.nan)
    if "borrow_hard" not in b:
        b = b.assign(borrow_hard=np.nan)
    b["frozen"] = b["hold"].notna()
    b["hold"] = b["hold"].fillna(b["category"].map(S.HOLD)).astype(int)
    b["valid"] = b["valid"].fillna(pd.Series(np.where(b["kind"].eq("before"), b["category"].map(S.WAIT), 1), b.index)).astype(int)
    b["trigger"] = b["trigger"].where(b["frozen"], pd.Series(np.where(b["kind"].eq("before"), "break", "open"), b.index))
    b["use_stop"] = b["use_stop"].where(b["frozen"], b["kind"].map(lambda k: S.MAIN.get(k) != "time")).astype(bool)
    b["borrow"] = b["borrow"].fillna(E.BORROW)
    t, j = b["as_of"].map(day), b["ticker"].map(D.pos)
    b["t"], b["j"] = t.fillna(-1).astype(int), j.fillna(-1).astype(int)
    out = b.assign(status="", reason="", entered=None, left=None, how=None, net=np.nan, ex=np.nan, net_hard=np.nan, worst=np.nan, full=False)
    say = lambda i, status, reason="": _say(out, i, status, reason)
    say(b.index[t.isna()], "unresolved", "that evening is not in the price record")
    say(b.index[t.notna() & j.isna()], "unresolved", "no prices under this symbol any more")
    known = t.notna() & j.notna()
    raw = pd.Series(np.nan, b.index)
    raw[known] = D.raw.to_numpy()[b.loc[known, "t"], b.loc[known, "j"]]
    # the traded close of that evening never changes; where it does, the record was rewritten or belongs to another company
    moved = known & b.get("close", raw).notna() & ((raw / b.get("close", raw) - 1).abs() > MOVED) & b.get("close", raw).ne(raw)
    say(b.index[moved], "unresolved", "the price of that evening was changed since")
    known &= ~moved
    for (category, kind, side, trigger, valid, hold, use, borrow), g in b[known].groupby(["category", "kind", "side", "trigger", "valid", "hold", "use_stop", "borrow"]):
        s = 1 if side == "buy" else -1
        sig, stop, level, cost = np.zeros(C.shape, bool), np.full(C.shape, np.nan), np.full(C.shape, np.nan), usual.copy()
        tt, jj = g["t"].to_numpy(), g["j"].to_numpy()
        sig[tt, jj], stop[tt, jj], level[tt, jj] = True, C[tt, jj] * g["stop_x"], C[tt, jj] * g["level_x"]                  # kept as shares of the close, so later dividends and splits do not move them
        cost[tt, jj] = np.where(g["cost"].notna(), g["cost"], usual[tt, jj])
        z = E.simulate(w, sig, s, trigger, out=E.Exit(days=int(hold), stop_at=stop if use else None), cost=cost, borrow=float(borrow), wait=int(valid), level=level)
        at = {k: i for k, i in zip(zip(tt, jj), g.index)}
        ex = (z["net"] - E.against_average(z, w, ok, s, trigger)) if len(z) else []
        for r, e in zip(z.itertuples(), ex):
            i = at.pop((r.t, r.j))
            done, leave = r.how != "open", int(r.leave)
            status, reason = ("completed" if done else "running"), ""
            if doubted is not None and doubted[leave + 1, r.j] > doubted[int(r.enter) + 1, r.j]:
                status, reason = "unresolved", "a doubtful price day while it was held"
            elif r.how == "stopped trading" and lost is not None and lost[r.j]:
                status, reason = "unresolved", "its prices stop and nothing proves that the company left"
            fine = status != "unresolved"
            out.loc[i, ["status", "reason", "entered", "left", "how"]] = [status, reason, D.I[int(r.enter)], D.I[leave] if done else None, r.how]
            out.loc[i, ["net", "ex", "worst"]] = [r.net if fine else np.nan, e if fine else np.nan, r.worst if fine else np.nan]
            more = (b.at[i, "borrow_hard"] - borrow) * (leave - int(r.enter)) / X.YEAR if s < 0 and np.isfinite(b.at[i, "borrow_hard"]) else 0.0
            out.loc[i, "net_hard"] = r.net - more if fine else np.nan
        for (a, k), i in at.items():                                  # no trade of its own
            window = range(a + 1, a + 1 + (valid if trigger == "break" else 1))
            came = [n for n in window if n < T and np.isfinite(w["open"][n, k])]
            hit = [n for n in came if trigger == "open" or E.reached(w, n, k, s, level[a, k])]
            if hit and (not use or np.isfinite(stop[a, k])):
                say([i], "repeat", "")
            elif hit:
                say([i], "unresolved", "its plan has no stop price")
            elif window[-1] >= T:
                say([i], "pending", "")
            elif doubted is not None and doubted[min(window[-1] + 1, T), k] > doubted[a + 1, k]:
                say([i], "unresolved", "no trustworthy price on the days it could be entered")
            elif not came and lost is not None and lost[k]:
                say([i], "unresolved", "its prices stop and nothing proves that the company left")
            else:
                say([i], "unfilled", "the price did not reach the entry" if came else "no open on the day")
    # countable from the day the whole time it could have taken lies in the past: a matter of the calendar, never of how or when it ended
    out["full"] = t.notna() & (b["t"] + b["valid"] + b["hold"] < T)
    return out.reindex(columns=cols)


def trust(D, doubtful: pd.DataFrame, endings: pd.DataFrame | None = None) -> None:
    """Tells results() which price records prove nothing, for the living data: D.doubted from lab/doubts.py find, and D.lost: a record that stops proves an ending only when the weekly test data, which asks FINRA, says so
    for the same symbol and the same days."""
    n = np.zeros((D.T + 1, D.N), "int32")
    z = doubtful[doubtful["doubt"].astype(bool) & doubtful["ticker"].isin(D.pos)]
    t = z["date"].map({d: i for i, d in enumerate(D.I)})
    at = t[t.notna()].astype(int)
    np.add.at(n, (at.to_numpy() + 1, z["ticker"][at.index].map(D.pos).to_numpy(int)), 1)
    lost = np.ones(D.N, bool)
    if endings is not None and len(endings):
        e = endings[endings["kind"].isin(ENDED)]
        ended = dict(zip(ending_symbol(e["ticker"]), e["last"].astype(str).str[:10]))
        last = {c: str(D.I[i]) for c, i in zip(D.cols, D.T - 1 - np.argmax(D.o.notna().to_numpy()[::-1], 0))}
        lost = np.array([not (c in ended and abs((pd.Timestamp(ended[c]) - pd.Timestamp(last[c])).days) <= 7) for c in D.cols])
    D.__dict__["doubted"], D.__dict__["lost"] = np.cumsum(n, 0), lost


def _say(out: pd.DataFrame, i, status: str, reason: str) -> None:
    out.loc[i, "status"], out.loc[i, "reason"] = status, reason


def settle(old: pd.DataFrame | None, r: pd.DataFrame, today: str) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """(the file of first results, r with those results, how many would be different today). A completed trade keeps the result of the day it was completed. `full` is not a result: whether the trade may be counted changes
    when its time is over, so it is always today's answer (in the file it says what was true on the day the result became known)."""
    r = r if "net_hard" in r else r.assign(net_hard=np.nan)
    done = r[r["status"].eq("completed")][[*KEY, "entered", "left", "how", "net", "ex", "net_hard", "worst", "full"]].assign(known_on=today)
    if old is None or old.empty:
        return done.reset_index(drop=True), r, 0
    have = pd.MultiIndex.from_frame(old[KEY])
    book = pd.concat([old, done[~pd.MultiIndex.from_frame(done[KEY]).isin(have)]], ignore_index=True)
    k, first = pd.MultiIndex.from_frame(r[KEY]), old.set_index(KEY)
    at = k.isin(have)
    q, r = first.reindex(k[at]), r.copy()
    changed = int(((q["net"].to_numpy(float) - r.loc[at, "net"].to_numpy(float)).__abs__() > 1e-4).sum() + (r.loc[at, "status"] != "completed").sum())
    for c in [c for c in ("entered", "left", "how", "net", "ex", "net_hard", "worst") if c in q]:
        r.loc[at, c] = q[c].to_numpy()
    r.loc[at, ["status", "reason"]] = ["completed", ""]
    return book, r, changed


def order(over: pd.DataFrame, plans: pd.DataFrame | None) -> list[dict]:
    """Which order would have been best? Every ranker on the finished trades of the journal, all candidates, shown or not: the system's rank, its scores, the wave answers, and four plain rules. Within evening and side, so a good
    week does not pass for good ranking. `like`: how alike the order and the result are (-1 to 1); `gap`: the best fifth against the rest; `net`: what the best fifth made; `won`: how many of it made money."""
    x = over.copy()
    s = np.where(x["side"].eq("buy"), 1, -1)
    col = {"rank": x["rank"], **{k: (-x[k] if k == "risk" else x[k]) for k in S.SCORES}}
    col |= {f"rank without {k}": S.rank(x, k) for k in S.SCORES}
    if plans is not None and len(plans):
        p = x[KEY].merge(plans[[*KEY, "facts", "answers"]], on=KEY, how="left")
        get = lambda c, k: pd.Series([json.loads(v).get(k, np.nan) if isinstance(v, str) and v else np.nan for v in p[c]], x.index, dtype=float)
        col |= {"six-month return": s * get("facts", "r_126"), "calm swings": -get("facts", "vol_21"), "five-day reversal": -s * get("facts", "r_5"), "dollars traded": get("facts", "dollars")}
        col |= {"wave potential": get("answers", "potential"), "wave direction": s * get("answers", "direction"), "wave size": get("answers", "magnitude"), "small move against it": -get("answers", "fall").where(s > 0, get("answers", "rise"))}
    out, group = [], [x["as_of"], x["side"]]
    place, seen = x["ex"].groupby(group).rank(pct=True), lambda v: v.notna() & x["ex"].notna()
    for name, v in col.items():
        k = seen(v)
        if k.sum() < V.LEAST:
            continue
        r = v[k].groupby([g[k] for g in group]).rank(pct=True)
        top = r > .8
        rest = x["ex"][k].where(~top).groupby([g[k] for g in group]).transform("mean")
        out.append({"by": name, "trades": int(k.sum()), "like": round(float(np.corrcoef(r, place[k])[0, 1]), 3) if r.std() > 0 else None, "gap": round(float((x["ex"][k] - rest)[top].mean()), 5), "net": round(float(x["net"][k][top].mean()), 5), "won": round(float((x["net"][k][top] > 0).mean()), 4)})
    return out


def judge(r: pd.DataFrame, plans: pd.DataFrame | None = None) -> dict:
    """What the journal can say about itself. Averages use completed trades whose whole holding time has passed; near the end only stops have ended, so counting those alone would be a biased choice."""
    r = r if "status" in r else r.assign(status=np.where(r["full"].astype(bool), "completed", "running")) if len(r) else r.assign(status=[])
    over = r[r["status"].eq("completed") & r["full"].astype(bool)]
    hard = lambda q: round(float(q["net_hard"].mean()), 5) if "net_hard" in q and q["net_hard"].notna().all() else None
    f = lambda q: None if q.empty else {"trades": len(q), "net_hard": hard(q), "net": round(float(q["net"].mean()), 5), "ex": round(float(q["ex"].mean()), 5), "win": round(float((q["net"] > 0).mean()), 4), "fall": drawdown(q)}
    out = {"named": len(r), "running": int(r["status"].eq("running").sum()), "over": len(over), "needed": V.LEAST, "groups": [],
           "status": [{"status": s, "shown": int((r["status"].eq(s) & r["shown"].astype(bool)).sum()), "left": int((r["status"].eq(s) & ~r["shown"].astype(bool)).sum())} for s in STATUS] if "shown" in r else []}
    if "as_of" in r and len(r):                                       # what became of everybody whose time is over, and how many of those have no result
        ripe = r[r["full"].astype(bool)]
        out["ripe"] = {"rows": len(ripe), **{k: int(ripe["status"].eq(k).sum()) for k in STATUS}}
    for side in ("buy", "short"):
        q = over[over["side"].eq(side)]
        sh = q["shown"].astype(bool)
        out["groups"].append({"side": side, "shown": f(q[sh]), "left": f(q[~sh])})
    if len(over) >= V.LEAST:
        out["order"] = [{k: (v if not isinstance(v, float) or np.isfinite(v) else None) for k, v in x.items()} for x in order(over.reset_index(drop=True), plans)]
    return out


def drawdown(q: pd.DataFrame) -> float:
    """Deepest fall of the running total, in points a trade added up evening by evening (each evening counts once, whatever the number of trades)."""
    day = q.groupby("as_of" if "as_of" in q else "d")["net"].mean().cumsum()
    return round(float((day - day.cummax().clip(lower=0)).min()), 5)
