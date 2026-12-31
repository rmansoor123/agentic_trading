"""What came before big moves, up and down, and what looked the same but went nowhere.

Rules fixed on 2026-12-31 before any result was seen
  Big move     the price touches +30% (rise) or -30% (fall), from the next open, within 63 sessions. Fast move: 20% within 21.
  Sample       every fifth session, every stock that could be traded, winners, losers and companies that no longer exist.
  Compared     with the stocks that swing as much on the same day (fifths of the 21-day daily swings). Jumpy stocks have more of both kinds of move, which is no lead.
  Condition    a feature in its highest or lowest fifth of the day.
  Learn        2014 to 2020. A condition counts for buys if it made rises likelier than falls against equally jumpy stocks and the average return over 63 sessions higher, both with a chance of luck under 5%;
               for shorts the reverse. The strongest are taken, no more than two of one group and eight in all.
  Check        2021 to 2026, once. A profile score is the average place of a stock on its conditions; the best 1% of a day are the candidates.
Features without history for dead companies are left out (features.LIVING_ONLY), as are prices in dollars and the market's own numbers, which are the same for all stocks of a day."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.lab import evidence as V
from barstore.opportunity import features as F, store

BIG, LONG, FAST, SHORT = 30, 63, 20, 21
STEP, SPLIT, LUCK = 5, "2021-01-01", 0.05
PER_GROUP, MOST, KNOWN, BEST = 2, 8, 0.6, 0.01
USED = [k for k, (g, _, _) in F.WHAT.items() if g != "Market" and k not in (*F.LIVING_ONLY, "price", "listed", "cost", "vol_21")]
OUT = [f"up_{BIG}", f"dn_{BIG}", f"up_{FAST}", f"dn_{FAST}", f"dn_{FAST}", f"state_{LONG}", f"state_{SHORT}", f"avg_{LONG}", f"avg_{SHORT}", f"ret_{LONG}", f"ret_{SHORT}"]


def sample(root, step: int = STEP) -> pd.DataFrame:
    z = store.read(root, features=[*USED, "vol_21", "m_spy_200", "m_vix"], outcomes=list(dict.fromkeys(OUT)))
    days = np.sort(z["date"].unique())
    z = z[z["date"].isin(set(days[::step]))].reset_index(drop=True)
    return label(z)


def label(z: pd.DataFrame) -> pd.DataFrame:
    """Adds rise, fall (big), fast_rise, fast_fall, first (+30% came before -20%), and each of these and the returns against equally jumpy stocks of the same day (a_...)."""
    long, short = store.usable(z[f"state_{LONG}"]), store.usable(z[f"state_{SHORT}"])
    hit = lambda k, h, ok: np.where(ok, (z[k] > 0) & (z[k] <= h), np.nan)
    z = z.assign(rise=hit(f"up_{BIG}", LONG, long), fall=hit(f"dn_{BIG}", LONG, long), fast_rise=hit(f"up_{FAST}", SHORT, short), fast_fall=hit(f"dn_{FAST}", SHORT, short),
                 r63=z[f"avg_{LONG}"].where(long).clip(-1, 3), r21=z[f"avg_{SHORT}"].where(short).clip(-1, 3))                    # one GameStop must not decide a feature; the profile test uses the full returns
    z["swing"] = np.ceil(z.groupby("date")["vol_21"].rank(pct=True) * 5).fillna(3).astype(int)
    keys = [z["date"], z["swing"]]
    for k in ("rise", "fall", "fast_rise", "fast_fall", "r63", "r21"):
        z[f"a_{k}"] = z[k] - z.groupby(keys)[k].transform("mean")
    z["a_lean"], z["a_fast"] = z["a_rise"] - z["a_fall"], z["a_fast_rise"] - z["a_fast_fall"]
    return z


def places(z: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """The place of each stock among those of its day, 0 to 1."""
    return z.groupby("date")[names].rank(pct=True)


def conditions(z: pd.DataFrame, names: list[str] = USED) -> pd.DataFrame:
    """One row a feature and end (high, low), for the rows given: odds of a big rise and fall, the same against equally jumpy stocks, the return against the average stock, and the chances of luck."""
    p, out = places(z, names), []
    for k in names:
        for end in ("high", "low"):
            m = (p[k] > .8) if end == "high" else (p[k] <= .2)
            x = z[m]
            if len(x) < 5000:
                continue
            lean, ret, fast = (V.bootstrap(x[c], x["date"], LONG, draws=4000) for c in ("a_lean", "a_r63", "a_fast"))
            if lean is None or ret is None:
                continue
            both = lambda b: 2 * min(b["p"], _other(b))
            out.append({"feature": k, "end": end, "rows": len(x), "rise": x["rise"].mean(), "fall": x["fall"].mean(), "lean": lean["mean"], "lean_low": lean["low"], "lean_high": lean["high"], "lean_p": both(lean),
                        "ret": ret["mean"], "ret_low": ret["low"], "ret_high": ret["high"], "ret_p": both(ret), "fast": fast["mean"]})
    return pd.DataFrame(out)


def _other(b: dict) -> float:
    """The chance of doing this badly with no edge at all, from the same draws (they are close to symmetric)."""
    from statistics import NormalDist
    return NormalDist().cdf(b["mean"] / b["se"]) if b["se"] > 0 else 1.0


def pick(c: pd.DataFrame, side: int) -> list[dict]:
    """The conditions of a side's profile."""
    ok = c[(side * c["lean"] > 0) & (side * c["ret"] > 0) & (c["lean_p"] < LUCK) & (c["ret_p"] < LUCK)]
    ok = ok.assign(power=(ok["lean"] / (ok["lean_high"] - ok["lean_low"])).abs()).sort_values("power", ascending=False)
    out, seen, used = [], {}, set()
    for r in ok.itertuples():
        g = F.WHAT[r.feature][0]
        if r.feature not in used and seen.get(g, 0) < PER_GROUP and len(out) < MOST:
            out.append({"feature": r.feature, "end": r.end})
            seen[g] = seen.get(g, 0) + 1
            used.add(r.feature)
    return out


def score(z: pd.DataFrame, profile: list[dict]) -> pd.Series:
    """0 to 1: the average place on the profile's conditions, turned so that 1 fits best. Unknown when fewer than 60% of them are known."""
    p = places(z, [c["feature"] for c in profile])
    for c in profile:
        if c["end"] == "low":
            p[c["feature"]] = 1 - p[c["feature"]]
    return p.mean(axis=1).where(p.notna().mean(axis=1) >= KNOWN)


def best(z: pd.DataFrame, s: pd.Series, share: float = BEST) -> pd.Series:
    return s.groupby(z["date"]).rank(pct=True, ascending=False) <= share


def check(z: pd.DataFrame, chosen: pd.Series, side: int) -> dict:
    """What the candidates did, against all stocks and against equally jumpy ones."""
    from barstore.lab import engine as E
    x = z[chosen]
    f, out = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 4), {"rows": len(x), "stocks": int(x["ticker"].nunique()), "from": x["date"].min(), "to": x["date"].max()}
    good, bad = ("rise", "fall") if side > 0 else ("fall", "rise")
    out |= {"hit": f(x[good].mean()), "wrong": f(x[bad].mean()), "hit_all": f(z[good].mean()), "wrong_all": f(z[bad].mean())}
    calm = z.groupby(["date", "swing"])[[good, bad]].transform("mean")[chosen]
    out |= {"hit_same": f(calm[good].mean()), "wrong_same": f(calm[bad].mean())}
    for h, name in ((SHORT, "21"), (LONG, "63")):
        ok = store.usable(x[f"state_{h}"])
        cost = 2 * E.costs(x["dollars"].to_numpy()) + (E.BORROW * h / 252 if side < 0 else 0)
        ex, net = side * x[f"avg_{h}"].where(ok) - cost, side * x[f"ret_{h}"].where(ok) - cost
        b = V.bootstrap(ex, x["date"], h)
        out |= {f"net_{name}": f(net.mean()), f"ex_{name}": f(ex.mean()), f"win_{name}": f((net[ok] > 0).mean()), f"worst_{name}": f(net.min()), f"mid_{name}": f(net.median())}
        out |= {f"low_{name}": f(b["low"]), f"high_{name}": f(b["high"]), f"p_{name}": f(b["p"]), f"need_{name}": f(V.seen(b["se"]))} if b else {}
    return out


def episodes(root, top: int = 25) -> pd.DataFrame:
    """The biggest rises and falls of each year: per stock the one day after which the price went furthest within 63 sessions, with what was known that evening."""
    out = []
    for y in store.years(root):
        o = store.read(root, outcomes=[f"mfe_{LONG}", f"mae_{LONG}", f"ret_{LONG}", f"state_{LONG}"], first=y, last=y)
        o = o[store.usable(o[f"state_{LONG}"])]
        for side, col, up in (("rise", f"mfe_{LONG}", False), ("fall", f"mae_{LONG}", True)):
            out.append(o.sort_values(col, ascending=up, kind="stable").drop_duplicates("ticker").head(top).assign(side=side, year=y, move=lambda x: x[col]))
    e = pd.concat(out, ignore_index=True)[["ticker", "date", "sector", "industry", "side", "year", "move", f"ret_{LONG}"]]
    f = pd.concat([store.read(root, features=list(F.WHAT), first=y, last=y).merge(e.loc[e["year"] == y, ["ticker", "date"]].drop_duplicates(), on=["ticker", "date"]) for y in sorted(e["year"].unique())])
    return e.merge(f.drop(columns=["sector", "industry"]), on=["ticker", "date"], how="left")
