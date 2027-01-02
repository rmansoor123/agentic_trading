"""Phase 6.1 and 7 studies (docs/research/2027-01-01-phase-6-1-and-7-rules.md). No calls.
  run_phase7.py world TESTSET OUT                     -> OUT/world/: prices and daily facts, sessions x stocks
  run_phase7.py opps DATABASE QUANT PHASE6 OUT        -> OUT/opps.parquet: every opportunity once; OUT/fits_old.json: what the old rule about reports did
  run_phase7.py trades OUT H SIDE                     -> OUT/trades/H_SIDE.parquet: what every plan made of each
  run_phase7.py judge OUT H SIDE                      -> OUT/judge/H_SIDE.json: plans compared, the plan used at night, by category and group
  run_phase7.py all DATABASE QUANT PHASE6 OUT         -> OUT/all.parquet: every stock and day, for the ideas
  run_phase7.py breakouts|waves OUT H, catalysts|conditions|momentum OUT     the ideas C, D, B, E, A
  run_phase7.py accounts|ranges OUT H SIDE            plans and sizes in an account (SIDE 0: both); how far and how likely
"""
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.alpha import board as B, engines as E, fusion as U  # noqa: E402
from barstore.lab import execution as X  # noqa: E402
from barstore.quant import model as L, waves as QW  # noqa: E402
from barstore.trade import follow as F, qualify as QF, rules as R  # noqa: E402
from barstore.trade.world import World  # noqa: E402

t0, HOLDS = time.time(), (5, 10, 21, 42, 63)
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
NEED = ["sid", "ticker", "date"]


def same(a, b):
    if not (len(a) == len(b) and (a["sid"].to_numpy(str) == b["sid"].to_numpy(str)).all() and (a["date"].to_numpy(str) == b["date"].to_numpy(str)).all()):
        raise SystemExit("tables are not in the same order")


def year(root, quant, six, y: int, large: dict) -> pd.DataFrame:
    """One row a stock and day, as the evening builds it."""
    key = ["sid", "date"]
    p = pd.read_parquet(Path(quant) / f"factors/{y}.parquet", columns=[*NEED, "session", "sector", "beta", "momentum", "residual", "drift", "t_m_spy_200"])
    e = pd.read_parquet(Path(six) / f"engines/{y}.parquet", columns=[*key, *[f"{k}_{a}" for k in E.NAMES for a in E.OUT], *[f"{c}_{u}_state" for c in ("micro", "short", "medium") for u in ("up", "dn")]])
    f = pd.read_parquet(Path(root) / f"features/{y}.parquet", columns=[*key, *B.NEEDS, "r_1", "d_20", "dollars", "vol_21", "si", "industry", "m_spy_200", "m_vol", "e_beat", "e_move", "s_63"]).sort_values(["date", "sid"], kind="stable", ignore_index=True)
    w = pd.read_parquet(Path(root) / f"lifecycle/{y}.parquet", columns=[*key, *B.LIFE])
    w = p[key].merge(w, on=key, how="left", validate="one_to_one")
    for x in (e, f, w):
        same(p, x)
    z = pd.concat([p, e.drop(columns=key), f.drop(columns=key), w.drop(columns=key)], axis=1)
    for h, v in large.items():
        m = p[key].merge(v, on=key, how="left", validate="one_to_one")
        z[f"large_{h}"] = QW.place(m["move"].to_numpy(float), z["date"].to_numpy())
    return z


def find(W, z: pd.DataFrame, holds=HOLDS) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    day = pd.factorize(z["date"], sort=True)[0]
    t, j = np.array([W.day[d] for d in z["date"]]), np.array([W.pos[x] for x in z["ticker"]])
    doubt = W["doubted"][t + 1, j] > W["doubted"][np.maximum(t + 1 - QF.RECENT, 0), j]
    return QF.rows(z, W["sd"][t, j], day, doubt, holds), t, j


if __name__ == "__main__":
    what, rest = sys.argv[1], sys.argv[2:]
    if what == "world":
        from barstore.system.detectors import Data
        D = Data(rest[0], start="2012-06-01")
        say("prices")
        W = World.build(D)
        W.save(Path(rest[1]) / "world")
        say("world", W.T, W.N, "lost", int(W["lost"].sum()))
    elif what == "opps":
        import multiprocessing as mp
        root, quant, six, out = rest
        W = World.load(Path(out) / "world")
        large = {h: pd.read_parquet(Path(quant) / f"wave_scores_{h}.parquet", columns=["sid", "date", "move"]) for h in HOLDS}
        cut = lambda y: {h: v[v["date"].str[:4] == str(y)] for h, v in large.items()}

        def job(y):
            z = year(root, quant, six, y, cut(y))
            q, t, j = find(W, z)
            i = q["i"].to_numpy(int)
            avg = U.average(z)
            order = B.place(avg, z["date"].to_numpy())
            a = z.iloc[i]
            keep = ["sid", "ticker", "date", "sector", "beta", "dollars", "vol_21", "si", "m_spy_200", "m_vol", "r_126", "d_20", "e_age", "e_beat", "e_move", "s_63", "momentum", "residual"]
            q = pd.concat([q.drop(columns="i").reset_index(drop=True), a[keep].reset_index(drop=True)], axis=1).assign(t=t[i], j=j[i], sd=W["sd"][t[i], j[i]], order=(q["side"].to_numpy() * order[i]).astype("float32"), large=np.select([q["h"].to_numpy() == h for h in HOLDS], [a[f"large_{h}"].to_numpy(float) for h in HOLDS]))
            # the old rule: no report within two sessions, by the days on which companies later did report
            o = np.lexsort((z["session"], pd.factorize(z["sid"])[0]))[::-1]
            sid, ses = pd.factorize(z["sid"])[0][o], z["session"].to_numpy()[o]
            nxt = pd.Series(np.where(z["e_age"].to_numpy()[o] == 0, ses, np.nan)).groupby(sid).transform(lambda x: x.ffill().shift(1)).to_numpy()
            soon = np.zeros(len(z), bool)
            soon[o] = nxt - ses <= B.SOON
            return y, q.assign(soon=soon[i]), len(z)
        with mp.get_context("fork").Pool(5) as pool:
            got = []
            for y, q, n in pool.imap_unordered(job, range(L.FIRST, 2027)):
                got.append(q)
                say(y, n, "fits", int(q["fits"].sum()), "open", int(q["open"].sum()))
        q = pd.concat(got, ignore_index=True)
        code = pd.factorize(q["kind"])[0] + 50 * (q["side"].to_numpy() > 0) + 100 * q["h"].to_numpy()
        q["key"] = q["j"].to_numpy("int64") * 100_000 + code
        q = q.sort_values(["key", "t"], ignore_index=True)
        m = q["open"].to_numpy(bool)
        w = q[m].reset_index(drop=True)
        w["first"] = QF.episodes(w["key"].to_numpy(), w["t"].to_numpy(), w["h"].to_numpy())
        q[["key", "t", "side", "kind", "h", "state", "yes", "no", "near", "hard", "fits", "open", "soon", "order", "sid", "date", "j", "sd", "dollars", "vol_21", "si", "sector", "m_spy_200", "large"]].to_parquet(Path(out) / "rows.parquet", index=False)
        opp = w[w["t"] == w["first"]].reset_index(drop=True)
        opp.to_parquet(Path(out) / "opps.parquet", index=False)
        say("rows", len(q), "open", int(m.sum()), "opportunities", len(opp), "stocks", opp["sid"].nunique())
        print(opp.groupby(["kind", "h", "side"]).size().unstack())
    elif what == "seed":
        # the opportunities that were alive before the paper trades began, so that the first evening does not call them new: OUT, FILE, the first evening
        out, dest, day = rest
        if Path(dest).exists():
            raise SystemExit("there is a seed already; it is never changed")
        r = pd.read_parquet(Path(out) / "rows.parquet", columns=["key", "sid", "t", "j", "side", "kind", "h", "open", "date"])
        W = World.load(Path(out) / "world")
        r = r[r["open"] & r["kind"].ne("watch") & (r["date"] < day)].reset_index(drop=True)
        r["first"] = QF.episodes(r["key"].to_numpy(), r["t"].to_numpy(), r["h"].to_numpy())
        last, names = r.groupby(["key", "first"], as_index=False).last(), np.array(W.names)
        t = W.day[day] if day in W.day else W.T
        last = last[(t - last["first"] < last["h"]) & (t - last["t"] <= QF.GAP)]
        x = pd.DataFrame({"ticker": names[last["j"]], "side": np.where(last["side"] > 0, "buy", "short"), "kind": last["kind"], "h": last["h"], "first": W.days[last["first"]], "seen": W.days[last["t"]]})
        x.insert(0, "id", [f"{a}-{b}-{c}-{d}-{e}" for a, b, c, d, e in x[["ticker", "side", "kind", "h", "first"]].to_numpy()])
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        x[~x["ticker"].str.contains("~")].reset_index(drop=True).to_parquet(dest, index=False)
        say("seed", len(x), "last session of the study", W.days[-1])
    elif what == "trades":
        import run_phase7_study as Z
        Z.trades(rest[0], int(rest[1]), int(rest[2]), say)
    elif what == "all":
        import run_phase7_ideas as I
        I.gather(World.load(Path(rest[3]) / "world"), *rest, say)
    elif what in ("breakouts", "waves", "catalysts", "conditions", "accounts", "ranges", "momentum"):
        import run_phase7_ideas as I
        h, side = [*[int(x) for x in rest[1:]], 0, 0][:2]
        getattr(I, what)(rest[0], h, side, say)
    else:
        import run_phase7_study as Z
        getattr(Z, what)(rest[0], *[*[int(x) for x in rest[1:]], 0, 0][:2], say)
