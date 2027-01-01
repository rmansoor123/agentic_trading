"""When does a strategy work? The 40 rule sides and the 48 setups, each under 24 conditions; ten hypotheses; what ranks the evening's setups; who repeats whom.
Rules: docs/research/2027-01-01-phase-4-rules.md, part B. Two numbers are never mixed: net (after costs, does it make money) and ex (after costs, against the average stock over the same days)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from barstore.intel import answers as A, market as K, setups as S
from barstore.lab import evidence as V, execution as X
from barstore.opportunity import store

SPLIT, LEAST = "2021-01-01", 100
AXES = {"market": ("Market", ("bullish", "bearish", "sideways", "transitional")), "sector": ("Sector", K.GROUPS), "dollars": ("Dollars traded a day", ("over $200M", "$50M to $200M", "under $50M")),
        "swings": ("Daily swings", ("calm third", "middle third", "jumpy third")), "report": ("Earnings report", ("within 5 sessions after", "next one is near", "neither")),
        "size": ("Company size", ("over $10B", "$2B to $10B", "under $2B")), "past": ("Six-month return", ("lowest third", "middle third", "highest third"))}
FACTS = ["m_spy_200", "m_spy_63", "m_above200", "m_vol", "dollars", "vol_21", "e_age", "e_beat", "e_move", "cap", "r_126", "r_5", "si", "hi_252", "margin"]
LABEL = {"positive": "Makes money, supported", "negative": "Loses money", "inconclusive": "Inconclusive", "few": "Too few trades"}


def groups(src: str) -> pd.DataFrame:
    """State of every sector and industry by day: date, kind, name, state."""
    from barstore.opportunity import features as F
    from barstore.system.detectors import Data
    D, out = Data(src, start="2013-06-01"), []
    ok = pd.DataFrame(F.eligible(D).to_numpy(bool) & D.o.notna().to_numpy(), D.c.index, D.c.columns)
    for kind, label in (("sector", D.ind_sector), ("industry", D.ind)):
        x = K.groups(D.c, ok, label)["state"].stack().rename_axis(["date", "name"]).rename("state").reset_index()
        out.append(x[x["state"].notna()].assign(kind=kind))
    return pd.concat(out, ignore_index=True)


def conditions(f: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    """One row a stock-day with its place on each axis (-1 unknown). f: the facts of whole days, so that thirds are thirds of the day."""
    day = f.drop_duplicates("date").set_index("date")
    state = pd.Series(K.regime(day), day.index)
    out = f[["ticker", "date"]].copy()
    code = lambda x, names: pd.Categorical(x, categories=names).codes.astype("int8")
    out["market"] = code(f["date"].map(state), AXES["market"][1])
    for kind in ("sector", "industry"):
        s = g[g["kind"] == kind].set_index(["date", "name"])["state"]
        out[kind] = code(s.reindex(pd.MultiIndex.from_arrays([f["date"], f[kind]])).to_numpy(), K.GROUPS)
    cut = lambda x, a, b: np.select([x.isna(), x >= a, x >= b], [-1, 0, 1], 2).astype("int8")
    out["dollars"], out["size"] = cut(f["dollars"], 200e6, 50e6), cut(f["cap"], 10e9, 2e9)
    third = lambda c: np.nan_to_num(np.ceil(f.groupby("date")[c].rank(pct=True) * 3) - 1, nan=-1).astype("int8")
    out["swings"], out["past"] = third("vol_21"), third("r_126")
    out["report"] = np.select([f["e_age"].isna(), f["e_age"] <= 5, f["e_age"] >= 55], [-1, 0, 1], 2).astype("int8")
    out["age"] = f["e_age"].astype("float32")
    for c in ("e_beat", "e_move", "si", "hi_252", "margin", "r_126", "r_5", "vol_21"):
        out["f_" + c] = f[c].astype("float32")
    out["f_dollars"] = f["dollars"].astype("float32")
    return out


def sure(x, day, hold: int) -> dict | None:
    b = V.bootstrap(pd.Series(np.asarray(x, float)), pd.Series(np.asarray(day, object)), hold, draws=4000) if len(x) >= V.LEAST else None
    return None if b is None else {k: round(float(b[k]), 5) for k in ("mean", "low", "high", "p")}


def reward(net, day, hold: int) -> dict | None:
    """The result against its own spread: mean over spread of the monthly averages, a year, with long holds (which overlap) counted for less; and the worst month."""
    m = pd.Series(np.asarray(net, float)).groupby(pd.Series(np.asarray(day, object)).str[:7]).mean()
    if len(m) < 24 or not m.std() > 0:
        return None
    return {"sharpe": round(float(m.mean() / m.std() * (12 / max(1, hold / 21)) ** .5), 3), "worst_month": round(float(m.min()), 4)}


def cell(z: pd.DataFrame, hold: int) -> dict:
    """net, ex, risk for the learning years, the check years and all. A trade that began in the learning years and ended after them belongs to neither: its result was not known then."""
    out, over = {"n": len(z)}, z["end"] < SPLIT if "end" in z else True
    for name, m in (("learn", (z["d"] < SPLIT) & over), ("check", z["d"] >= SPLIT), ("all", z["d"] > "")):
        q = z[m]
        out[name] = {"n": len(q), "net": sure(q["net"], q["d"], hold), "ex": sure(q["ex"], q["d"], hold), "risk": reward(q["net"], q["d"], hold)} if len(q) >= LEAST / 2 else {"n": len(q), "net": None, "ex": None, "risk": None}
    return out


def found(c: dict) -> bool:
    """Good in the learning years alone: it made money and led the average stock with a chance of luck under 5%."""
    a = c["learn"]
    return bool(a["net"] and a["net"]["mean"] > 0 and a["ex"]["p"] < .05)


GOOD = 0.5                                                             # a result against its own spread worth speaking of


def grade(cells: list[dict]) -> None:
    """Four separate answers for every member of one family of tries (all conditional cells, or all whole strategies), never mixed:
      money       positive  the learning years say so (chance under 5%), the check years say so again after Holm for the number found, and both ranges lie above zero; negative  the whole range of all years lies under zero
      lead        the same for the result against the average stock: ahead, behind
      risk        good  at least GOOD of its own spread in both periods; poor  under zero in both
      confidence  held, found only, or none, with the corrected chance; the better of money and lead"""
    for k, good, bad in (("net", "positive", "negative"), ("ex", "ahead", "behind")):
        full = lambda c: all(c[p][k] for p in ("learn", "check", "all")) and c["n"] >= LEAST
        f = [c for c in cells if full(c) and c["learn"][k]["mean"] > 0 and c["learn"][k]["p"] < .05]
        p = V.holm([c["check"][k]["p"] for c in f]) if f else []
        name = {"net": "money", "ex": "lead"}[k]
        for c in cells:
            c[name] = "few" if not full(c) else bad if c["all"][k]["high"] < 0 else "inconclusive"
            c[name + "_found"], c[name + "_chance"] = False, None
        for c, q in zip(f, p):
            c[name + "_found"], c[name + "_chance"] = True, round(float(q), 4)
            if q < .05 and c["learn"][k]["low"] > 0 and c["check"][k]["low"] > 0:
                c[name] = good
    for c in cells:
        a, b = (c[p].get("risk") for p in ("learn", "check"))
        c["risk"] = "few" if not (a and b) or c["n"] < LEAST else "good" if min(a["sharpe"], b["sharpe"]) >= GOOD else "poor" if max(a["sharpe"], b["sharpe"]) < 0 else "inconclusive"
        c["confidence"] = "held" if c["money"] == "positive" or c["lead"] == "ahead" else "found only" if c["money_found"] or c["lead_found"] else "none"
        c["label"] = c["money"]                                        # the label on the page is about money and nothing else


def matrix(z: pd.DataFrame, c: pd.DataFrame) -> list[dict]:
    """All cells of some rules. z: rule (key), hold, ticker, d, net, ex, with the columns of `conditions`."""
    out = []
    for (key, hold), g in z.groupby(["rule", "hold"]):
        out.append({"rule": key, "axis": "all", "value": "all", **cell(g, hold)})
        for a, (_, names) in AXES.items():
            for i, v in enumerate(names):
                out.append({"rule": key, "axis": a, "value": v, **cell(g[g[a] == i], hold)})
    return out


def confirm(cells: list[dict]) -> dict:
    """Marks the cells that were found (money and lead together) and then held up in the check years after Holm for the number found, and grades both families: conditional cells, and whole strategies."""
    out = {}
    for family, mine in (("cells", [x for x in cells if x["axis"] != "all"]), ("whole", [x for x in cells if x["axis"] == "all"])):
        f = [x for x in mine if found(x)]
        p = V.holm([x["check"]["ex"]["p"] if x["check"]["ex"] else 1.0 for x in f]) if f else []
        for x in mine:
            x["found"], x["held"] = False, False
        for x, q in zip(f, p):
            x["found"], x["chance"] = True, round(float(q), 4)
            x["held"] = bool(x["check"]["net"] and x["check"]["net"]["mean"] > 0 and x["check"]["ex"]["mean"] > 0 and q < .05)
        grade(mine)
        count = lambda k, names: {n: sum(x[k] == n for x in mine) for n in names}
        out[family] = {"n": len(mine), "found": len(f), "held": sum(x["held"] for x in f), "ahead_again": sum(bool(x["check"]["ex"] and x["check"]["ex"]["mean"] > 0) for x in f), "labels": count("money", LABEL), "lead": count("lead", ("ahead", "behind", "inconclusive", "few")),
                       "risk": count("risk", ("good", "poor", "inconclusive", "few")), "confidence": count("confidence", ("held", "found only", "none"))}
    return {**{k: v for k, v in out["cells"].items() if k != "n"}, "whole": out["whole"]}


def by_luck(z: pd.DataFrame, seed: int) -> int:
    """How many cells of these rules are found when the conditions are dealt out again at random within each rule and month."""
    r, n = np.random.default_rng(seed), 0
    z = z[(z["d"] < SPLIT) & (z["end"] < SPLIT if "end" in z else True)]
    for (_, hold), g in z.groupby(["rule", "hold"]):
        g = g.sort_values("d").reset_index(drop=True)
        month = g["d"].str[:7].to_numpy()
        for a, (_, names) in AXES.items():
            order = np.lexsort((r.random(len(g)), month))                      # a shuffle inside each month: the rows are sorted by month already
            x = g[a].to_numpy()[order]
            for i in range(len(names)):
                q = g[x == i]
                if len(q) < LEAST / 2 or q["net"].mean() <= 0 or q["ex"].mean() <= 0:
                    continue
                e = sure(q["ex"], q["d"], hold)
                n += bool(e and e["p"] < .05)
    return n


def inside(z: pd.DataFrame, m: np.ndarray, col: str = "ex") -> dict:
    """Trades inside a condition against the others of the same setup, side, holding time and month; holding times count equally."""
    key = [z["category"], z["kind"], z["side"], z["d"].str[:7]]
    rest = z[col].where(~m).groupby(key).transform("mean")
    gap = (z[col] - rest)[m].dropna()
    cat = z["category"][gap.index]
    w = len(gap) / (cat.nunique() * cat.map(cat.value_counts()))
    out = {"n": len(gap), "of": len(z)}
    for name, k in (("learn", z["d"][gap.index] < SPLIT), ("check", z["d"][gap.index] >= SPLIT)):
        ww = w[k] / w[k].mean()
        out[name] = sure(gap[k] * ww, z["d"][gap.index][k], 63)
        q = z.loc[gap.index[k]]
        out[name + "_net"] = sure(q["net"] * ww, q["d"], 63)
    return out


HYPOTHESES = {
    1: ("Breakouts right after a report that fits do better than other breakouts", "Investors react slowly to reports"),
    2: ("Failed breakouts pay more when the market's swings are high", "Those who must trade pay for liquidity"),
    3: ("Trends continue better with the market behind them", "Money follows results"),
    4: ("Trends continue better in an industry that strengthens (buys) or weakens (shorts)", "News spreads slowly within an industry"),
    5: ("Trends continue better among calm stocks", "Gamblers overpay for jumpy ones"),
    6: ("Setups lead more in stocks under $50M a day before costs, and lose that lead after costs", "It is too dear to trade away"),
    7: ("Shorts with 15% or more already sold short do worse", "Short squeezes"),
    8: ("Formations of a rise pay more within 5% of the one-year high", "No holders under water who want out"),
    9: ("Trades that two strategies name pay more than those one names", "Two reasons are better than one"),
    10: ("Shorts of jumpy, unprofitable companies pay more in a weak market", "Dreams are sold first")}


def hypotheses(z: pd.DataFrame, high: pd.Series) -> list[dict]:
    """z: setups' trades with conditions, `agree` (strategies naming the stock on the same side) and cost. high: for each day, True when the market's swings are in the top third of the learning years."""
    s, kind = z["side"], z["kind"]
    fits = (z["age"] <= 5) & (s * z["f_e_beat"] > 0) & (s * z["f_e_move"] > 0)
    tests = {1: (kind == "breakout", fits), 2: (kind == "failed", z["d"].map(high).fillna(False).astype(bool)), 3: (kind == "trend", z["market"] == np.where(s > 0, 0, 1)),
             4: (kind == "trend", z["industry"] == np.where(s > 0, 0, 3)), 5: (kind == "trend", z["swings"] == 0), 6: (kind != "", z["dollars"] == 2), 7: (s < 0, z["f_si"] >= .15),
             8: ((kind == "before") & (s > 0), z["f_hi_252"] >= -.05), 9: (z["agree"] >= 1, z["agree"] >= 2), 10: (s < 0, (z["f_margin"] < 0) & (z["swings"] == 2) & z["market"].isin([1, 3]))}
    out = []
    for n, (among, cond) in tests.items():
        q = z[among].reset_index(drop=True)
        m = pd.Series(np.asarray(cond)[np.asarray(among)], q.index)
        r = {"n": n, "what": HYPOTHESES[n][0], "why": HYPOTHESES[n][1], **inside(q, m)}
        if n == 6:
            r["before_costs"] = {k: v for k, v in inside(q.assign(ex=q["ex"] + q["cost"]), m).items() if k in ("learn", "check")}
        out.append(r)
    sign = lambda r: -1 if r["n"] == 7 else 1                                       # number 7 says worse
    for k in ("learn", "check"):
        src = lambda r: (r["before_costs"] if r["n"] == 6 else r)[k]
        p = V.holm([1.0 if not src(r) else src(r)["p"] if sign(r) > 0 else 1 - src(r)["p"] for r in out])
        for r, x in zip(out, p):
            r["chance_" + k] = round(float(x), 4)
    for r in out:
        r["supported"] = r["chance_learn"] < .05 and r["chance_check"] < .05
        if r["n"] == 6:
            r["supported"] = bool(r["supported"] and r["learn"]["p"] > .05 and r["check"]["p"] > .05)
    return out


CROWD = 10                                                            # fewer setups than this in an evening cannot be ranked into fifths


def rankers(z: pd.DataFrame, names: list[str], hold: int, parts: list[str]) -> dict:
    """What an order would have done on the evening itself. z: everybody of one category and side with a setup, one row each: d, state, net, ex (NaN without a trade). Places are given among the setups of that evening, filled later or not,
    because nobody knew then. The best fifth against the others of the same evening; `filled`: how many of the picks became a trade; `unresolved`: picks whose result cannot be known."""
    z = z[z.groupby("d")["d"].transform("size") >= CROWD].reset_index(drop=True)
    day, traded, out = z["d"], z["state"].eq("traded"), {}
    place = z[names].groupby(day).rank(pct=True)
    cols = {n: place[n] for n in names} | {"all": place[parts].mean(axis=1, skipna=False)} | {f"all without {n}": place[[p for p in parts if p != n]].mean(axis=1, skipna=False) for n in parts}
    ex, net = z["ex"].where(traded), z["net"].where(traded)
    for n, s in cols.items():
        r = s.groupby(day).rank(pct=True)
        top = (r > .8) & s.notna()
        rest = ex.where(~top & s.notna()).groupby(day).transform("mean")
        gap, m = ex - rest, top & traded
        out[n] = {p: {"gap": sure(gap[m & w].dropna(), day[m & w][gap[m & w].notna()], hold), "net": sure(net[m & w], day[m & w], hold), "ex": sure(ex[m & w], day[m & w], hold), "won": round(float((net[m & w] > 0).mean()), 4), "picks": int((top & w).sum()),
                      "filled": round(float(traded[top & w].mean()), 4), "unresolved": int(z["state"][top & w].eq("unresolved").sum())} for p, w in (("learn", day < SPLIT), ("check", day >= SPLIT))}
    return out


def together(t: pd.DataFrame, least: int = 200) -> list[dict]:
    """Pairs of rules on the same side: how many stock-weeks they share, how alike their months are, and whether the trades of the rarer rule that the other one had
    also named, the same evening or in the four sessions before, do better than its other trades of that month. A name given later in the week does not count: it is not known at the entry, and a rule that names a stock because it
    rose since would make the first one look good. t: rule, side, ticker, d, ex, net, hold."""
    sessions = {d: i for i, d in enumerate(np.sort(t["d"].unique()))}
    t = t.assign(at=t["d"].map(sessions))
    known = {k: {(a, b + n) for a, b in zip(g["ticker"], g["at"]) for n in range(5)} for k, g in t.groupby("rule")}
    t = t.assign(week=t["ticker"] + pd.to_datetime(t["d"]).dt.strftime("_%G%V"), month=t["d"].str[:7])
    monthly = t.groupby(["rule", "month"])["ex"].mean().unstack(0)
    like = monthly.corr(min_periods=36)
    weeks, size = {k: set(g) for k, g in t.groupby("rule")["week"]}, t["rule"].value_counts()
    side, out, names = t.groupby("rule")["side"].first(), [], sorted(weeks)
    groups_ = dict(list(t.groupby("rule")))
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            both = len(weeks[a] & weeks[b])
            share = both / max(1, min(len(weeks[a]), len(weeks[b])))
            r = {"a": a, "b": b, "same_side": bool(side[a] == side[b]), "share": round(share, 4), "both": both, "alike": None if not np.isfinite(like.at[a, b]) else round(float(like.at[a, b]), 3)}
            if side[a] == side[b] and both >= least:
                small, other = (a, b) if size[a] <= size[b] else (b, a)
                g = groups_[small].reset_index(drop=True)
                m = pd.Series([x in known[other] for x in zip(g["ticker"], g["at"])], g.index)
                rest = g["ex"].where(~m).groupby(g["month"]).transform("mean")
                gap = (g["ex"] - rest)[m].dropna()
                k = g["d"][gap.index] < SPLIT
                r["of"], r["learn"], r["check"] = small, sure(gap[k], g["d"][gap.index][k], int(g["hold"].iloc[0])), sure(gap[~k], g["d"][gap.index][~k], int(g["hold"].iloc[0]))
            r["kind"] = "conflicting" if not r["same_side"] and share >= .05 else "redundant" if r["same_side"] and (share >= .25 or (r["alike"] or 0) >= .7) else ""
            out.append(r)
    for k in ("learn", "check"):                                                     # many pairs are looked at: both periods have to stand after the correction for all of them
        q = [r for r in out if r.get("learn") and r.get("check")]
        for r, p in zip(q, V.holm([r[k]["p"] for r in q]) if q else []):
            r["chance_" + k] = round(float(p), 4)
    for r in out:
        if not r["kind"] and r.get("chance_learn", 1) < .05 and r.get("chance_check", 1) < .05:
            r["kind"] = "complementary"
    return out


def places(root: str, out: str, y: int, book: dict, holds=(5, 21, 63, 126)) -> pd.DataFrame:
    """The six answers for every stock and day of one year, as places of the day."""
    life = pd.read_parquet(f"{root}/lifecycle/{y}.parquet", columns=["sid", "date", *A.EXTRA])
    z = store.read(root, features=[c for c in A.USED if c not in A.EXTRA], first=y, last=y).merge(life, on=["sid", "date"], validate="one_to_one")
    X, r = A.design(z), z[["ticker", "date"]].copy()
    for h in holds:
        for q, w in book["horizons"][str(h)]["weights"].items():
            r[f"{q}_{h}"] = (100 * pd.Series(X @ np.array(w, "float32")).groupby(z["date"]).rank(pct=True)).astype("float32")
    return r


def trades(events: list[str], phase3: str, facts: pd.DataFrame, hard: bool = False) -> pd.DataFrame:
    """Every finished trade of rules and setups on one scale and with the costs of lab/execution.py: rule, hold, side, ticker, d, end, net, ex, cost, and its conditions. hard: borrowing at the hard case."""
    a = pd.concat([pd.read_parquet(f, columns=["n", "side", "ticker", "d", "exit", "days", "hold", "r", "ex", "cost", "counted"]) for f in events], ignore_index=True)
    a = a[a["counted"].astype(bool)].assign(rule=lambda x: x["n"].astype(str) + " " + x["side"], net=lambda x: x["r"], side=lambda x: np.where(x["side"] == "buy", 1, -1), end=lambda x: x["exit"])
    parts = [a[["rule", "hold", "side", "ticker", "d", "end", "days", "net", "ex", "cost"]]]
    for name, h in S.HOLD.items():
        b = pd.read_parquet(f"{phase3}/trades_{name}.parquet", columns=["category", "kind", "side", "exit", "ticker", "d", "exit_day", "days", "net", "ex", "cost", *S.SCORES, "rank"])
        b = b[b["exit"] == b["kind"].map(S.MAIN).fillna("stop")]
        parts.append(b.assign(hold=h, end=b["exit_day"], rule=name + " " + b["kind"] + np.where(b["side"] > 0, " buy", " short")).drop(columns=["exit", "exit_day"]))
    z = pd.concat(parts, ignore_index=True)
    return recost(z.merge(facts.rename(columns={"date": "d"}), on=["ticker", "d"], how="inner", validate="many_to_one"), hard)


def recost(z: pd.DataFrame, hard: bool = False) -> pd.DataFrame:
    """Replaces the costs a trade was first given by those of lab/execution.py: needs f_dollars, f_vol_21, f_si, days, side. What the prices did stays as it was."""
    borrow = (X.borrow_hard if hard else X.borrow_rate)(z["f_si"], z["f_dollars"]) * z["days"].to_numpy(float) / X.YEAR
    cost = 2 * X.one_way(z["f_dollars"], z["f_vol_21"]) + np.where(z["side"] < 0, borrow, 0.0)
    more = cost - z["cost"].to_numpy(float)
    return z.assign(net=z["net"] - more, ex=z["ex"] - more, cost=cost)


def tonight(day: pd.DataFrame, sectors: dict[str, str], market: str) -> pd.DataFrame:
    """The condition of every stock of one evening on each axis, in words ("" unknown). day: the evening's facts by ticker, with sector."""
    f = day.reset_index().assign(date="x")
    g = pd.DataFrame([{"date": "x", "kind": "sector", "name": k, "state": v} for k, v in sectors.items()], columns=["date", "kind", "name", "state"])
    c = conditions(f.assign(industry=f.get("industry", "")), g).set_index("ticker")
    c["market"] = AXES["market"][1].index(market)
    return pd.DataFrame({a: [names[i] if i >= 0 else "" for i in c[a]] for a, (_, names) in AXES.items()}, c.index)


def evidence(rule: str, now: pd.Series, cells: dict) -> list[dict]:
    """The record of one setup under each of tonight's conditions. cells: {(rule, axis, value): cell}."""
    out = []
    for a, (title, _) in AXES.items():
        c = cells.get((rule, a, now[a]))
        if c:
            out.append({"axis": title, "value": now[a], "label": c["label"], "lead": c.get("lead"), "n": c["n"], "net": c["net"], "low": c["low"], "high": c["high"]})
    return out


def money(rule: str, cells: dict) -> dict | None:
    """Did this setup make money after costs, whatever the average stock did?"""
    c = cells.get((rule, "all", "all"))
    return c and {k: c[k] for k in ("label", "lead", "risk", "confidence", "net", "ex", "low", "high", "n") if k in c}


SIMPLE = {"momentum": "Six-month return", "calm": "Calm swings", "reversal": "Five-day reversal", "liquid": "Dollars traded"}


def simple(q: pd.DataFrame, f: pd.DataFrame) -> pd.DataFrame:
    """Where four plain rules would put each row within its setup (1 is first), so that the system's own order can be held against them. q: ticker, category, kind, side; f: facts by ticker."""
    s = np.where(q["side"].eq("buy"), 1, -1)
    get = lambda c: q["ticker"].map(f[c]).astype(float)
    x = pd.DataFrame({"momentum": s * get("r_126"), "calm": -get("vol_21"), "reversal": -s * get("r_5"), "liquid": get("dollars")}, q.index)
    return x.groupby([q["category"], q["kind"], q["side"]]).rank(ascending=False, method="first")
