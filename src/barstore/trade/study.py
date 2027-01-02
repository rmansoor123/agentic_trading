"""What the plans made of the same opportunities, and how sure that is."""
from __future__ import annotations

import functools
import json
from pathlib import Path

import numpy as np
import pandas as pd

from barstore.lab import evidence as V, execution as X
from barstore.quant import study as Y
from barstore.trade import follow as F, rules as R

PAIR = ("early", "late")
FIELDS = ("net", "ret", "avg", "spy", "how", "entry", "days", "mae", "mfe", "gap", "cost", "after", "at", "out")


def table(W, q: pd.DataFrame, h: int, side: int, p: R.Plan) -> pd.DataFrame:
    """One row an opportunity: net (after costs; 0 when nothing was opened; NaN without a result), entry and how (codes of trade/follow.py), and after: what the stock did from the exit to the end of the time, on the trade's side.
    q: t, j, dollars, vol_21, si."""
    t, j = q["t"].to_numpy(int), q["j"].to_numpy(int)
    x, y = F.trade(W, t, j, side, h, p)
    c = F.cost(q["dollars"].to_numpy(float), q["vol_21"].to_numpy(float), q["si"].to_numpy(float), side, y["days"])
    on, over = x["how"] == F.OPENED, np.isin(y["how"], F.OVER)
    never = ~on & (x["how"] != F.WAITING)
    b = F.average(W, x, y, side)
    end = np.asarray(W["last"][np.minimum(t + h, W.T - 1), j], float)
    with np.errstate(all="ignore"):
        after = np.where(over & (y["out"] < t + h) & (t + h < W.T), side * (end / y["px_out"] - 1), np.nan)
    f = lambda v: np.asarray(v, "float32")
    return pd.DataFrame({"net": f(np.where(over, y["ret"] - c, np.where(never, 0.0, np.nan))), "ret": f(np.where(over, y["ret"], np.nan)), "avg": f(b["avg"]), "spy": f(b["spy"]), "how": y["how"], "entry": x["how"], "days": y["days"].astype("int16"),
                         "mae": f(y["mae"]), "mfe": f(y["mfe"]), "gap": f(y["gap"]), "cost": f(np.where(on, c, 0.0)), "after": f(after), "at": x["at"], "out": y["out"], "px": f(x["px"]), "px_out": f(y["px_out"]), "at_open": y["at_open"], "half_at": y["half_at"], "half_px": f(y["half_px"]), "stop0": f(y["stop0"]), "stale": y["stale"]})


def cut(r: dict | None) -> list | None:
    return r and [r["mean"], r["low"], r["high"], r["p"]]


def sure(x: np.ndarray, day: np.ndarray, h: int) -> dict | None:
    ok = np.isfinite(x)
    return Y.sure(x[ok], day[ok], h) if ok.sum() >= 100 else None


def made(z: pd.DataFrame, day: np.ndarray, h: int, period: dict[str, np.ndarray], m: np.ndarray | None = None, ranges: bool = True) -> dict:
    """Everything about one plan on some opportunities, in both periods. by opportunity: nothing bought counts as zero; a trade: only what was opened and is over."""
    out = {}
    for k in PAIR:
        w = period[k] if m is None else period[k] & m
        a = z[w]
        if len(a) < 50:
            out[k] = {"n": len(a)}
            continue
        on, over = (a["entry"] == F.OPENED).to_numpy(), np.isin(a["how"], F.OVER)
        net, d = a["net"].to_numpy(float), day[w]
        g, l = net[over & (net > 0)], net[over & (net <= 0)]
        stopped = (a["how"] == F.STOP).to_numpy()
        aft = a["after"].to_numpy(float)
        f = lambda v, n=5: None if not np.isfinite(v) else round(float(v), n)
        t = net[over]
        r = {"n": len(a), "filled": f(on.mean(), 4), "trades": int(over.sum()), "expired": int(np.isin(a["entry"], (F.EXPIRED,)).sum()), "withdrawn": int((a["entry"] == F.CANCELLED).sum()), "not_filled": int(np.isin(a["entry"], (F.TOO_FAR, F.NO_TRADE)).sum()),
             "unresolved": int(np.isin(a["how"], (F.UNRESOLVED, F.DOUBT, F.HALTED)).sum()), "left": int((a["how"] == F.ENDED).sum()), "open": int(((a["how"] == F.RUNNING) | (a["entry"] == F.WAITING)).sum()), "by_opp": f(np.nanmean(net))}
        if len(t) >= 50:
            bad = np.sort(t)[: max(int(len(t) * .05), 1)]
            r |= {"net": f(t.mean()), "won": f((t > 0).mean(), 4), "gain": f(g.mean()) if len(g) else None, "loss": f(l.mean()) if len(l) else None, "factor": f(g.sum() / -l.sum(), 2) if len(l) and l.sum() < 0 else None, "cost": f(a["cost"].to_numpy(float)[over].mean()),
                  "days": f(a["days"].to_numpy(float)[over].mean(), 1), "stopped": f(stopped[over].mean(), 4), "target": f((a["how"].to_numpy()[over] == F.TARGET).mean(), 4), "mae": f(np.median(a["mae"].to_numpy(float)[over]), 4), "mfe": f(np.median(a["mfe"].to_numpy(float)[over]), 4),
                  "tail": f(bad.mean(), 4), "worst": f(t.min(), 4), "gap": f(a["gap"].to_numpy(float)[stopped].mean(), 4) if stopped.any() else None, "recovered": f((aft[stopped & np.isfinite(aft)] > 0).mean(), 4) if (stopped & np.isfinite(aft)).any() else None,
                  "after": f(np.nanmean(aft[np.isfinite(aft)])) if np.isfinite(aft).any() else None, "ex": f(np.nanmean(net[over] - a["avg"].to_numpy(float)[over])), "ex_spy": f(np.nanmean(net[over] - a["spy"].to_numpy(float)[over]))}
            if ranges:
                r |= {"net_sure": cut(sure(t, d[over], h)), "opp_sure": cut(sure(net, d, h)), "ex_sure": cut(sure(net[over] - a["avg"].to_numpy(float)[over], d[over], h))}
        out[k] = r
    return out


def better(a: np.ndarray, b: np.ndarray, day: np.ndarray, h: int, period: dict, m: np.ndarray | None = None) -> dict:
    """Plan a minus plan b on the same opportunities. Left out where either has no result."""
    x = np.asarray(a, float) - np.asarray(b, float)
    return {k: sure(x[period[k] & (True if m is None else m)], day[period[k] & (True if m is None else m)], h) for k in PAIR}


def holds(r: dict, chance: float) -> bool:
    return all(r.get(k) and r[k]["low"] > 0 for k in PAIR) and chance < .05


def worst(r: dict) -> float:
    return max((r[k]["p"] if r.get(k) else 1.0) for k in PAIR)


def corrected(rows: list[dict]) -> list[float]:
    return [round(c, 4) for c in V.holm([worst(r) for r in rows])]


def waiting(now: pd.DataFrame, later: pd.DataFrame, period: np.ndarray) -> dict:
    """What an entry rule changed for the opportunities it did not take: it missed some that would have made money and avoided some that would have lost it. now: the same opportunities bought at once."""
    a, out = now["net"].to_numpy(float), period & (later["entry"] != F.OPENED).to_numpy() & (later["entry"] != F.WAITING).to_numpy() & np.isfinite(now["net"].to_numpy(float)) & (now["entry"] == F.OPENED).to_numpy()
    both = period & (later["entry"] == F.OPENED).to_numpy() & (now["entry"] == F.OPENED).to_numpy()
    better_price = (later["px"].to_numpy(float) / now["px"].to_numpy(float) - 1)[both]
    f = lambda v: None if not len(v) else round(float(np.nanmean(v)), 5)
    return {"missed_gains": int((a[out] > 0).sum()), "missed_gain": f(a[out & (a > 0)]), "avoided_losses": int((a[out] <= 0).sum()), "avoided_loss": f(a[out & (a <= 0)]), "left_out": f(a[out]), "price": f(better_price)}


def ways_out(z: pd.DataFrame, period: np.ndarray) -> dict:
    """How the exits before the end of the time look afterwards: what the stock did from the exit to the end."""
    a = z[period & np.isfinite(z["after"].to_numpy(float)) & np.isin(z["how"], (F.STOP, F.TARGET, F.SIGNAL))]
    if len(a) < 50:
        return {}
    up, more = a["net"] > 0, a["after"] > 0
    return {"early": int(len(a)), "gain_kept": round(float((up & ~more).mean()), 4), "gain_cut_short": round(float((up & more).mean()), 4), "loss_avoided": round(float((~up & ~more).mean()), 4), "left_too_soon": round(float((~up & more).mean()), 4), "after": round(float(a["after"].mean()), 5)}


def year_by_year(nets: dict[str, np.ndarray], t: np.ndarray, out: np.ndarray, year: np.ndarray, h: int) -> dict:
    """Each year the plan that had done best by opportunity over everything finished before it. nets: plan -> net by opportunity. out: the session its time is over."""
    first = {y: t[year == y].min() for y in np.unique(year)}
    took, names = np.full(len(t), np.nan), {}
    for y in sorted(first)[1:]:
        old = out < first[y]
        if old.sum() < 300:
            continue
        name = max(nets, key=lambda k: np.nanmean(nets[k][old]))
        names[int(y)], took[year == y] = name, nets[name][year == y]
    return {"chosen": names, "net": took}


@functools.lru_cache(maxsize=1)
def shipped() -> dict:
    f = Path(__file__).with_name("study.json")
    return json.loads(f.read_text()) if f.exists() else {}


def lab() -> dict:
    """What the Trade Management Lab shows."""
    from barstore.alpha import board as B
    s = shipped()
    return {"available": True, **s, "kinds": {k: v[0] for k, v in B.KINDS.items() if k != "watch"}} if s else {"available": False}


@functools.lru_cache(maxsize=10)
def cube(h: int, side: str) -> dict | None:
    """Every plan in every group, for one holding time and side."""
    f = Path(__file__).with_name("cube") / f"{int(h)}_{side}.json"
    return json.loads(f.read_text()) if side in ("buy", "short") and f.exists() else None
