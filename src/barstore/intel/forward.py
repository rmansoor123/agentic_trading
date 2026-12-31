"""The forward journal of opportunities: everybody who had a setup, shown or not and why, written before the next open and never changed; and how they did, by the same engine as the study."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.intel import setups as S
from barstore.lab import engine as E, evidence as V
from barstore.opportunity import features as F
from barstore.opportunity.journal import opens_at

KEY = ["as_of", "ticker", "category", "kind", "side"]
COLUMNS = [*KEY, "sid", "industry", "market", "grade", *S.SCORES, "rank", "place", "of", "shown", "why", "close", "level_x", "stop_x", "agree", "differ", "recorded_at"]


def write(old: pd.DataFrame | None, new: pd.DataFrame, now: str) -> pd.DataFrame:
    """Adds one evening. An evening that is there stays as it was; one whose next open has passed is refused."""
    if new.empty:
        return old if old is not None else pd.DataFrame(columns=COLUMNS)
    x = new.assign(recorded_at=now)[COLUMNS].drop_duplicates(KEY)
    if old is not None and len(old):
        x = x[~x["as_of"].isin(set(old["as_of"]))]
    if any(now >= opens_at(d) for d in x["as_of"].unique()):
        raise ValueError("written after the open it would trade at")
    if old is None or old.empty:
        return x.reset_index(drop=True)
    return pd.concat([old, x], ignore_index=True) if len(x) else old


def results(book: pd.DataFrame, D) -> pd.DataFrame:
    """The trades of the journal so far: one row each with key, how, net, ex and full. D ends today."""
    if book.empty:
        return pd.DataFrame(columns=[*KEY, "shown", "how", "net", "ex", "full"])
    C, day = D.c.where(D.o.notna()).to_numpy(), {d: i for i, d in enumerate(D.I)}
    w = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": C, "atr": np.full(C.shape, np.nan)}
    ok, cost, out = F.eligible(D).to_numpy(bool), E.costs(D.dv.to_numpy()), []
    b = book.assign(t=book["as_of"].map(day), j=book["ticker"].map(D.pos)).dropna(subset=["t", "j"]).astype({"t": int, "j": int})
    for (cat, kind, side), g in b.groupby(["category", "kind", "side"]):
        sig, stop, level = np.zeros(C.shape, bool), np.full(C.shape, np.nan), np.full(C.shape, np.nan)
        t, j, s = g["t"].to_numpy(), g["j"].to_numpy(), 1 if side == "buy" else -1
        sig[t, j], stop[t, j], level[t, j] = True, C[t, j] * g["stop_x"], C[t, j] * g["level_x"]                 # kept as shares of the close, so later dividends and splits do not move them
        entry = "break" if kind == "before" else "open"
        z = E.simulate(w, sig, s, entry, out=E.Exit(days=S.HOLD[cat], stop_at=None if S.MAIN.get(kind) == "time" else stop), cost=cost, borrow=E.BORROW, wait=S.WAIT[cat], level=level)
        if len(z):
            ex = z["net"] - E.against_average(z, w, ok, s, entry)
            out.append(pd.DataFrame({"t": z["t"], "j": z["j"], "category": cat, "kind": kind, "side": side, "how": z["how"], "net": z["net"], "ex": ex, "full": z["full"]}).merge(g[["t", "j", "shown", "rank", "as_of", "ticker", *S.SCORES]], on=["t", "j"]))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=[*KEY, "shown", "how", "net", "ex", "full"])


def judge(r: pd.DataFrame) -> dict:
    """What the journal can say about itself: shown against passed over, net result, deepest fall of the running total, and each score's order. Only trades whose holding time is over count."""
    over = r[r["full"].astype(bool)] if len(r) else r
    f = lambda q: None if q.empty else {"trades": len(q), "net": round(float(q["net"].mean()), 5), "ex": round(float(q["ex"].mean()), 5), "win": round(float((q["net"] > 0).mean()), 4), "fall": drawdown(q)}
    out = {"named": len(r), "running": int(len(r) - len(over)), "over": len(over), "needed": V.LEAST, "groups": []}
    for side in ("buy", "short"):
        q = over[over["side"].eq(side)] if len(over) else over
        sh = q["shown"].astype(bool) if len(q) else None
        out["groups"].append({"side": side, "shown": f(q[sh]) if len(q) else None, "left": f(q[~sh]) if len(q) else None})
    if len(over) >= V.LEAST:
        out["order"] = {k: round(float(np.corrcoef(over[k].rank(), over["ex"].rank())[0, 1]), 3) for k in ("rank", *S.SCORES)}
    return out


def drawdown(q: pd.DataFrame) -> float:
    """Deepest fall of the running total, in points a trade added up evening by evening (each evening counts once, whatever the number of trades)."""
    day = q.groupby("as_of" if "as_of" in q else "d")["net"].mean().cumsum()
    return round(float((day - day.cummax().clip(lower=0)).min()), 5)

