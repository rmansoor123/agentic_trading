"""The 13 hypotheses of phase 10 (docs/research/2027-01-02-phase-10-rules.md). Each part writes OUT/NAME.json; `finish` corrects them together.
    run_phase10.py PART DATA OUT      PART: order, index, early, finish"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
warnings.filterwarnings("ignore")
from barstore.lab import execution as X, manifest  # noqa: E402
from barstore.lab.testset import believable_reports, public_day  # noqa: E402
from barstore.quant import study as Y  # noqa: E402
from barstore.trade import follow as F, study as Z  # noqa: E402
from barstore.trade.world import World  # noqa: E402

H, BIG, TOP, LEAST, DRAWS, LIST = 21, .20, .2, 10, 200, 20
PAIR = ("early", "late")
NEWS = {"early": ("2021-01-01", "2023-12-31"), "late": ("2024-01-01", "2099-01-01")}
T0 = time.time()
say = lambda *x: print(f"{time.time() - T0:5.0f}s", *x, flush=True)
r5 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 5)


def dump(out, name, x):
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / f"{name}.json").write_text(json.dumps(x, indent=1, sort_keys=True, allow_nan=False) + "\n")


def inside(x: pd.Series, p: dict | None = None) -> dict:
    """A daily number in both periods."""
    if p is None:
        return Y.split(x, H)
    return {k: Y.sure(x[(x.index >= a) & (x.index <= b)], x.index[(x.index >= a) & (x.index <= b)], H) for k, (a, b) in p.items()}


def in_period(day, k):
    return (day >= "2017-01-01") & (day <= "2020-12-31") if k == "early" else day >= "2021-01-01"


def three_months(seven, q):
    """Each stock's own return over 63 sessions. (The column s_63 is its sector's: the first run used it by mistake, docs/PHASE_10_REPORT.md.)"""
    c, t, j = np.asarray(World.load(seven / "world")["last"], float), q["t"].to_numpy(int), q["j"].to_numpy(int)
    return at(c, t, j) / at(c, t, j, 63) - 1


def order(data, out):
    """A. The best fifth of the day's opportunities by several orders."""
    seven, res = Path(data, "lab/phase7"), {"sides": {}}
    for side, name in ((1, "buy"), (-1, "short")):
        q = pd.read_parquet(seven / "opps.parquet")
        q = q[q["kind"].ne("watch") & (q["h"] == H) & (q["side"] == side)].reset_index(drop=True)
        z = pd.read_parquet(seven / f"trades/{H}_{side}.parquet", columns=[f"usual plan|{c}" for c in ("net", "avg", "entry", "cost", "how", "ret")])
        if len(z) != len(q):
            raise SystemExit("the trades do not fit the opportunities")
        z.columns = [c.split("|")[1] for c in z]
        opened, over = z["entry"].eq(F.OPENED).to_numpy(), np.isin(z["how"], F.OVER)
        net = z["net"].to_numpy(float)
        x = np.where(opened, net - z["avg"].to_numpy(float), 0.0)                      # not opened: nothing gained or lost
        x = np.where(opened & ~over, np.nan, x)
        orders = {"board": q["order"], "momentum": side * q["momentum"], "strength": side * three_months(seven, q), "calm": -q["vol_21"], "wild": q["vol_21"], "dollars": q["dollars"]}
        ok = np.isfinite(x) & np.isfinite(pd.DataFrame(orders).to_numpy(float)).all(1)
        q, x, net, z = q[ok].reset_index(drop=True), x[ok], net[ok], z[ok].reset_index(drop=True)
        day = q["date"].to_numpy(str)
        size = q.groupby("date")["j"].transform("size").to_numpy()
        keep = size >= LEAST
        g = q["date"][keep]
        pick, avg = {}, pd.Series(x[keep]).groupby(g.to_numpy()).mean()
        n_top = np.ceil(size * TOP)
        for k, s in orders.items():
            s = pd.Series(np.asarray(s, float)[ok])
            rk = s.groupby(day).rank(ascending=False, method="first").to_numpy()
            pick[k] = pd.Series(x[keep & (rk <= n_top)]).groupby(day[keep & (rk <= n_top)]).mean()
        rng, rand = np.random.default_rng(10), []
        for _ in range(DRAWS):
            rk = pd.Series(rng.random(len(x))).groupby(day).rank(method="first").to_numpy()
            m = keep & (rk <= n_top)
            rand.append(pd.Series(x[m]).groupby(day[m]).mean())
        o = res["sides"][name] = {"days": int(len(avg)), "opportunities": int(keep.sum()), "eligible": {k: r5(avg[in_period(avg.index, k)].mean()) for k in PAIR}, "picked": {}, "fifths": [], "random": {}}
        for k, s in pick.items():
            o["picked"][k] = {p: r5(s[in_period(s.index, p)].mean()) for p in PAIR} | {"against_eligible": inside(s - avg)}
        o["board_against_momentum"] = inside(pick["board"] - pick["momentum"])
        for p in PAIR:
            v = np.array([s[in_period(s.index, p)].mean() for s in rand])
            o["random"][p] = [r5(np.quantile(v, .025)), r5(v.mean()), r5(np.quantile(v, .975))]
        # expected net value by fifth of the board's order: gains, losses and costs apart
        place = pd.Series(np.asarray(orders["board"], float)[ok]).groupby(day).rank(pct=True, ascending=False, method="first").to_numpy()
        for i in range(5):
            row = {"fifth": i + 1}
            for p in PAIR:
                m = keep & in_period(day, p) & (place > i / 5) & (place <= (i + 1) / 5) & z["entry"].eq(F.OPENED).to_numpy()
                v, c = net[m], z["cost"].to_numpy(float)[m]
                gross = v + c
                row[p] = {"n": int(m.sum()), "won": r5((v > 0).mean()), "gains": r5(np.where(gross > 0, gross, 0).mean()), "losses": r5(-np.where(gross < 0, gross, 0).mean()), "costs": r5(c.mean()), "net": r5(v.mean()), "ahead": r5(x[m].mean()), "range": [r5(np.quantile(v, .1)), r5(np.quantile(v, .9))]}
            o["fifths"].append(row)
        say(name, o["eligible"], {k: (v["early"], v["late"]) for k, v in o["picked"].items()}, o["random"])
    dump(out, "order", res)


def left(D, y, f, controls, some, least=50):
    """Correlation of the day's places of y and f after the places of the controls are taken out of both: a number a day."""
    a = [D.rank(np.asarray(v, float), some) for v in (y, f, *controls)]
    ok = some & np.isfinite(np.column_stack(a)).all(1)
    out, at = {}, np.searchsorted(D.code, np.arange(D.n + 1))
    M = np.column_stack(a)
    for i in range(D.n):
        m = np.flatnonzero(ok[at[i]:at[i + 1]]) + at[i]
        if len(m) < least:
            continue
        v = M[m] - M[m].mean(0)
        c = v[:, 2:]
        e = v[:, :2] - c @ np.linalg.lstsq(c, v[:, :2], rcond=None)[0]
        d = np.sqrt((e ** 2).sum(0))
        if d.min() > 1e-9:
            out[D.names[i]] = float(e[:, 0] @ e[:, 1] / d.prod())
    return pd.Series(out, dtype=float)


def at(M, t, j, back=0):
    """M at session t - back; missing before the first."""
    u = np.asarray(t) - back
    return np.where(u >= 0, M[np.maximum(u, 0), j], np.nan)


def index(data, out):
    """B. Contribution to an index of the 500 largest."""
    seven = Path(data, "lab/phase7")
    q = pd.read_parquet(seven / "all.parquet", columns=["date", "t", "j", "cap", "r_126"])
    q = q[np.isfinite(q["cap"]) & (q["cap"] > 0)]
    q = q[q.groupby("date")["cap"].rank(ascending=False, method="first") <= 500].sort_values("date", kind="stable").reset_index(drop=True)
    W = World.load(seven / "world")
    c, j, t = np.asarray(W["last"], float), q["j"].to_numpy(int), q["t"].to_numpy(int)
    o = np.asarray(W["open"], float)
    D, res = Y.Days(q["date"].to_numpy(str)), {}
    now = at(c, t, j)
    total = lambda v: pd.Series(v).groupby(D.code).transform("sum").to_numpy()
    w = {b: (lambda u: u / total(np.nan_to_num(u)))(q["cap"].to_numpy(float) * at(c, t, j, b) / now) for b in (21, 42, 63)}            # size then: size now less what the price did since
    ret = lambda a, b: at(c, t, j, a) / at(c, t, j, b) - 1                                                   # from b sessions ago to a sessions ago
    parts = []
    for a, b in ((0, 21), (21, 42), (42, 63)):
        r = ret(a, b)
        idx = total(np.nan_to_num(w[b] * r))
        parts.append(w[b] * (r - idx))                                                 # beyond its fair share
    contribution = w[63] * ret(0, 63)
    T = len(c)
    e, u = t + 1, t + H
    good = u < T
    y = np.where(good, c[np.minimum(u, T - 1), j] / o[np.minimum(e, T - 1), j] - 1, np.nan)
    some = np.isfinite(y) & np.isfinite(contribution)
    con = [q["cap"], q["r_126"], ret(0, 63)]
    tests = {"contribution": contribution, "persistence": sum((p > 0).astype(float) for p in parts) + np.where(np.isfinite(parts[2]), 0, np.nan), "acceleration": parts[0] - (parts[1] + parts[2]) / 2}
    for k, f in tests.items():
        res[k] = {"left": inside(left(D, y, f, con, some)), "alone": inside(D.corr(D.rank(np.asarray(f, float), some & np.isfinite(f)), D.rank(y, some & np.isfinite(f)), some & np.isfinite(f)))}
        say(k, res[k])
    for k, f in (("momentum", q["r_126"]), ("strength", ret(0, 63)), ("size", q["cap"])):
        f = np.asarray(f, float)
        res[f"alone_{k}"] = inside(D.corr(D.rank(f, some & np.isfinite(f)), D.rank(y, some & np.isfinite(f)), some & np.isfinite(f)))
    sizes = D.corr(D.rank(np.abs(contribution), some), D.rank(q["cap"].to_numpy(float), some), some)
    gain = D.corr(D.rank(contribution, some), D.rank(ret(0, 63), some), some)
    big = pd.DataFrame({"d": q["date"], "cap": q["cap"], "c": contribution})
    big["r"] = big.groupby("d")["cap"].rank(ascending=False)
    top = big[big["r"] <= 10].groupby("d")[["cap", "c"]].sum() / big.groupby("d")[["cap", "c"]].sum()
    year = top["cap"].groupby(top.index.str[:4]).mean()
    res["described"] = {"size_of_contribution_follows_weight": r5(sizes.mean()), "contribution_follows_return": r5(gain.mean()), "top_ten_share": {k: r5(v) for k, v in year.items()}, "stocks": 500, "days": D.n}
    say(res["described"])
    dump(out, "index", res)


def early(data, out):
    """C. Large moves and their side, with three more pieces of knowledge; lists of 20."""
    seven, test = Path(data, "lab/phase7"), Path(data, "testset")
    q = pd.read_parquet(seven / "all.parquet", columns=["date", "t", "j", "dollars", "vol_21", "r_126", "squeeze_move"]).sort_values(["date", "j"], kind="stable").reset_index(drop=True)
    W = World.load(seven / "world")
    c, o, t, j, T = np.asarray(W["last"], "float64"), np.asarray(W["open"], "float64"), q["t"].to_numpy(int), q["j"].to_numpy(int), W.T
    names, D = np.array(W.names), Y.Days(q["date"].to_numpy(str))
    px = np.where(t + 1 < T, o[np.minimum(t + 1, T - 1), j], np.nan)
    top, low, hit_up, hit_dn = (np.full(len(q), np.nan) for _ in range(4))
    for b in range(1, H + 1):                                                          # closes of the 21 sessions after the evening
        r = np.where(t + b < T, c[np.minimum(t + b, T - 1), j], np.nan) / px - 1
        top, low = np.fmax(top, r), np.fmin(low, r)
        hit_up, hit_dn = np.where(np.isnan(hit_up) & (r >= BIG), b, hit_up), np.where(np.isnan(hit_dn) & (r <= -BIG), b, hit_dn)
    some = (t + H < T) & np.isfinite(px)
    end = np.where(some, c[np.minimum(t + H, T - 1), j] / px - 1, np.nan)
    first_up = np.nan_to_num(hit_up, nan=99) < np.nan_to_num(hit_dn, nan=99)
    large = np.isfinite(hit_up) | np.isfinite(hit_dn)
    say("moves", r5(large[some].mean()), r5(first_up[some & large].mean()))
    # the industry without the stock itself, and how its place changed
    sec = pd.read_parquet(test / "securities.parquet", columns=["ticker", "industry"]).drop_duplicates("ticker").set_index("ticker")["industry"]
    ind = pd.factorize(sec.reindex(names).replace("", np.nan).to_numpy(object))[0][j]
    r21 = at(c, t, j) / at(c, t, j, 21) - 1
    was = at(c, t, j, 21) / at(c, t, j, 42) - 1

    def group(r):
        k = (D.code.astype("int64") * 1000 + ind)
        fine = np.isfinite(r) & (ind >= 0)
        r = np.clip(r, -.5, .5)
        s = pd.DataFrame({"k": k[fine], "r": r[fine]}).groupby("k")["r"].agg(["sum", "count"])
        s = s.reindex(k)
        own = np.where(fine, r, 0.0)
        n = s["count"].to_numpy(float) - fine
        m = np.where((ind >= 0) & (n >= 4), (s["sum"].to_numpy(float) - own) / np.maximum(n, 1), np.nan)
        # its place among the day's industries, each counted once however many stocks it has
        g = pd.DataFrame({"d": D.code, "i": ind, "m": (s["sum"] / s["count"]).to_numpy(float), "n": s["count"].to_numpy(float)})
        g = g[(g["i"] >= 0) & (g["n"] >= 5) & np.isfinite(g["m"])].drop_duplicates(["d", "i"]).sort_values(["d", "m"])
        out, sizes = np.full(len(r), np.nan), g.groupby("d").size()
        edge = np.r_[0, np.cumsum(sizes.to_numpy())]
        where = pd.Series(np.arange(len(sizes)), sizes.index)
        at_, v = np.searchsorted(D.code, sizes.index.to_numpy()), g["m"].to_numpy()
        for a, d in zip(at_, sizes.index):
            b, k0 = np.searchsorted(D.code, d, side="right"), where[d]
            out[a:b] = np.searchsorted(v[edge[k0]:edge[k0 + 1]], m[a:b]) / (edge[k0 + 1] - edge[k0])
        return np.where(np.isfinite(m), out, np.nan)
    lead = group(r21) - group(was)
    say("industries", r5(np.isfinite(lead).mean()))
    # sales: growth over the year before, less the same of the quarter before; known from the day after filing
    f = pd.read_parquet(test / "fundamentals/quarters.parquet", columns=["ticker", "quarter", "filed", "revenue"]).dropna(subset=["ticker", "quarter", "revenue"]).sort_values(["ticker", "quarter"])
    f = f[f["ticker"].isin(names)].drop_duplicates(["ticker", "quarter"])
    g = f.groupby("ticker")
    at_q = pd.to_datetime(f["quarter"])
    year_ago = ((at_q - at_q.groupby(f["ticker"]).shift(4)).dt.days.between(330, 400)) & (g["revenue"].shift(4) > 0)

    def told(x):                                                                       # the day the company reported, where known
        e = pd.read_parquet(test / "earnings.parquet", columns=["ticker", "report_date", "period_end"]).dropna()
        e, month = e[believable_reports(e)], lambda s: s.astype(str).str[:7]
        day = e.assign(m=month(e["period_end"])).drop_duplicates(["ticker", "m"], keep="last").set_index(["ticker", "m"])["report_date"].astype(str).str[:10]
        return pd.Series(day.reindex(pd.MultiIndex.from_arrays([x["ticker"], month(x["quarter"])])).to_numpy(), index=x.index)
    f["grow"] = np.where(year_ago, f["revenue"] / g["revenue"].shift(4) - 1, np.nan)
    f["faster"] = (f["grow"] - f.groupby("ticker")["grow"].shift(1)).where((at_q - at_q.groupby(f["ticker"]).shift(1)).dt.days.between(70, 120)).clip(-3, 3)
    f["when"] = pd.to_datetime(public_day(f["quarter"], f["filed"], told(f))) + pd.Timedelta(days=1)       # many filing dates are the last day of the quarter: not believable
    day = pd.to_datetime(q["date"])
    left_ = pd.DataFrame({"when": day, "ticker": names[j], "i": np.arange(len(q))}).sort_values("when", kind="stable")
    m = pd.merge_asof(left_, f[["ticker", "when", "faster"]].sort_values("when", kind="stable"), on="when", by="ticker", tolerance=pd.Timedelta(days=130))
    fast = np.full(len(q), np.nan)
    fast[m["i"].to_numpy()] = m["faster"].to_numpy(float)
    say("sales", r5(np.isfinite(fast).mean()))
    # news: articles of the five days before against the usual number, and their tone
    days = pd.Index(W.days)
    n = pd.read_parquet(test / "sentiment.parquet")
    n = n[n["ticker"].isin(names)]
    u = days.searchsorted(n["date"].astype(str).str[:10], side="right")                # an article of a day counts from the next session on
    pos = pd.Series(np.arange(len(names)), names)
    v = pos.reindex(n["ticker"]).to_numpy(int)
    fine = u < T
    cnt, ton = np.zeros((T, len(names)), "float32"), np.zeros((T, len(names)), "float32")
    np.add.at(cnt, (u[fine], v[fine]), n["count"].to_numpy("float32")[fine])
    np.add.at(ton, (u[fine], v[fine]), (n["count"] * n["tone"]).to_numpy("float32")[fine])
    roll = lambda a, b: (lambda s: s - np.vstack([np.zeros((b, a.shape[1])), s[:-b]]))(np.cumsum(a, 0, dtype="float64"))
    five, usual, tone5 = roll(cnt, 5), roll(cnt, 63), roll(ton, 5)
    start = int(days.searchsorted("2021-01-01"))
    news = np.where((t >= start) & (usual[t, j] > 0), five[t, j] / (usual[t, j] * 5 / 63 + 1), np.nan)
    tone = np.where((t >= start) & (five[t, j] > 0), tone5[t, j] / np.maximum(five[t, j], 1), np.nan)
    say("news", r5(np.isfinite(news[t >= start]).mean()))
    vol, mom, rs = q["vol_21"].to_numpy(float), q["r_126"].to_numpy(float), at(c, t, j) / at(c, t, j, 63) - 1
    res = {"tests": {}, "lists": {}}
    for k, size, sign, p in (("industry", np.abs(lead), lead, None), ("sales", np.abs(fast), fast, None), ("news", news, tone, NEWS)):
        res["tests"][k] = {"large": inside(left(D, large.astype(float), size, [vol, np.abs(mom), np.abs(rs)], some), p), "side": inside(left(D, first_up.astype(float), sign, [mom, rs, vol], some & large, 20), p), "known": r5(np.isfinite(size[some]).mean())}
        say(k, res["tests"][k])
    place = lambda x: np.nan_to_num(D.rank(np.asarray(x, float), np.isfinite(x)), nan=.5)
    basis = [place(vol), place(np.abs(mom)), place(np.abs(rs))]
    lists = {"swings": [place(vol)], "swings, momentum, strength": basis, "with compression": [*basis, place(q["squeeze_move"])], "with industry, sales, news": [*basis, place(np.abs(lead)), place(np.abs(fast)), place(news)]}
    cost = 2 * X.one_way(q["dollars"].to_numpy(float), vol)
    avg = pd.Series(np.where(some, end, np.nan)).groupby(D.code).transform("mean").to_numpy()
    years = q["date"].str[:4].to_numpy().astype(int)
    for k, s in lists.items():
        s = np.mean(s, 0) + 1e-9 * np.arange(len(q)) / len(q)
        rk = pd.Series(np.where(some, s, np.nan)).groupby(D.code).rank(ascending=False, method="first").to_numpy()
        tenth = np.minimum((D.rank(s, some) * 10), 9.999)
        o = res["lists"][k] = {}
        for p in PAIR:
            m = (rk <= LIST) & in_period(q["date"].to_numpy(str), p) & some
            a = some & in_period(q["date"].to_numpy(str), p)
            found = m & large
            go = np.where(first_up, hit_up, hit_dn)
            o[p] = {"named": int(m.sum()), "large": r5(large[m].mean()), "usual": r5(large[a].mean()), "found_of_all": r5(found.sum() / (a & large).sum()), "missed": r5(1 - found.sum() / (a & large).sum()), "false": r5(1 - large[m].mean()), "sessions_to_move": r5(np.median(go[found])), "up_first": r5(first_up[found].mean()), "up_first_usual": r5(first_up[a & large].mean()), "best_close": r5(np.mean(top[m])), "worst_close": r5(np.mean(low[m])), "net": r5(np.nanmean(end[m] - cost[m])), "ahead": r5(np.nanmean(end[m] - cost[m] - avg[m])), "short_net": r5(np.nanmean(-end[m] - cost[m]))}
        # the chance said beforehand: how often each tenth made the move in the years before, against what came
        err, pairs = [], []
        for y in range(2018, 2027):
            b, now = some & (years < y) & ~((years == y - 1) & (q["date"].str[5:7].to_numpy() == "12")), some & (years == y)
            if not now.any():
                continue
            b10, n10 = (pd.Series(large[w].astype(float)).groupby(np.floor(tenth[w])).mean() for w in (b, now))
            err.append(float((b10 - n10).abs().mean()))
            pairs.append([y, r5(b10.iloc[-1]), r5(n10.iloc[-1])])
        o["said_against_came"] = {"average_miss": r5(np.mean(err)), "top_tenth": pairs}
        say(k, o["early"], o["late"], o["said_against_came"]["average_miss"])
    dump(out, "early", res)


def finish(data, out):
    a, b, c = (json.loads((Path(out) / f"{n}.json").read_text()) for n in ("order", "index", "early"))
    s, t = a["sides"], c["tests"]
    rows = [("The board's order picks better buys than all eligible", s["buy"]["picked"]["board"]["against_eligible"]), ("The board's order picks better shorts than all eligible", s["short"]["picked"]["board"]["against_eligible"]), ("It picks better buys than momentum does", s["buy"]["board_against_momentum"]), ("It picks better shorts than momentum does", s["short"]["board_against_momentum"]),
            ("Contribution to the index tells more than size, momentum and strength", b["contribution"]["left"]), ("Persistent contributors go on", b["persistence"]["left"]), ("Accelerating contributors go on", b["acceleration"]["left"]),
            ("An industry changing places announces large moves", t["industry"]["large"]), ("An industry moving up announces the side", t["industry"]["side"]), ("Sales changing pace announce large moves", t["sales"]["large"]), ("Sales speeding up announce the side", t["sales"]["side"]), ("Much news announces large moves", t["news"]["large"]), ("The tone of news announces the side", t["news"]["side"])]
    chance = Z.corrected([r for _, r in rows])
    h = [{"n": i + 1, "what": w, "early": r["early"], "late": r["late"], "chance": p, "holds": Z.holds(r, p)} for i, ((w, r), p) in enumerate(zip(rows, chance))]
    files = [Path(data, "lab/phase7") / f for f in ("opps.parquet", "all.parquet", "trades/21_1.parquet", "trades/21_-1.parquet")] + [Path(data, "testset") / f for f in ("securities.parquet", "fundamentals/quarters.parquet", "sentiment.parquet")]
    dump(out, "study10", {"made": "2027-01-02", "hypotheses": h, "order": a, "index": b, "early": c, "options": {"state": "not tested: five evenings", "later": "When options price in a larger move than the stock's own swings suggest, a large move is likelier than the swings alone say. Judged once after 60 evenings."}, "manifest": manifest.make(files, {"hold": H, "big": BIG, "top": TOP, "list": LIST, "draws": DRAWS}, {"random": 10})})
    for r in h:
        say(r["n"], r["what"], r["early"], r["late"], r["chance"], r["holds"])


if __name__ == "__main__":
    part, data, out = sys.argv[1:4]
    {"order": order, "index": index, "early": early, "finish": finish}[part](data, out)
