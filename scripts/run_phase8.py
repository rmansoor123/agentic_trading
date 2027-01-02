"""Phase 8 studies (docs/research/2027-01-01-phase-7-1-and-8-rules.md). No calls. SEVEN: the folder of run_phase7.py; ROOT: data/opportunity.
  run_phase8.py regimes ROOT SEVEN OUT        -> OUT/regime/: the market, groups and stocks of every session; OUT/rows.parquet: one row a stock and day; OUT/turns.parquet
  run_phase8.py STEP ROOT SEVEN OUT           one of scripts/run_phase8_ideas.py: market, turns, suit, waves H, momentum, compression, breakouts, controls, finish
"""
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from barstore.regime import groups as G, market as M, stock as S  # noqa: E402
from barstore.trade.world import World  # noqa: E402

t0 = time.time()
say = lambda *a: print(*a, f"({time.time() - t0:.0f} s)", flush=True)
MARKET = ["m_spy_21", "m_spy_63", "m_above50", "m_above200"]


def regimes(root, seven, out):
    W, got = World.load(Path(seven) / "world"), []
    for y in range(2015, 2027):
        f = pd.read_parquet(Path(root) / f"features/{y}.parquet", columns=["sid", "ticker", "date", "industry", "sector", *S.NEED, *MARKET, "e_age", "e_beat", "e_move", "v_1", "r_1"]).sort_values(["date", "sid"], kind="stable", ignore_index=True)
        w = pd.read_parquet(Path(root) / f"lifecycle/{y}.parquet", columns=["sid", "date", *[f"{c}_{u}_stage" for c in ("micro", "short", "medium") for u in ("up", "dn")]])
        got.append(f.merge(w, on=["sid", "date"], how="left", validate="one_to_one"))
    z = pd.concat(got, ignore_index=True)
    z["t"], z["j"] = z["date"].map(W.day).astype(int), z["ticker"].map(W.pos).astype(int)
    say("rows", z.shape)
    t, j = z["t"].to_numpy(), z["j"].to_numpy()
    (Path(out) / "regime").mkdir(parents=True, exist_ok=True)
    day = z.drop_duplicates("t").set_index("t")[MARKET].reindex(range(W.T))
    m = M.table(pd.Series(np.asarray(W["spy_c"], float)), day["m_above50"], day["m_above200"])
    m.assign(date=W.days).to_parquet(Path(out) / "regime/market.parquet", index=False)
    ok = np.zeros((W.T, W.N), bool)
    ok[t, j] = True
    lab = z.drop_duplicates("j", keep="last").set_index("j")
    name = lambda c: np.array([x if isinstance(x, str) else "" for x in lab[c].reindex(range(W.N))], object)
    close, spy, a = pd.DataFrame(np.asarray(W["close"])), pd.Series(np.asarray(W["spy_c"], float)), {}
    for k in ("industry", "sector"):
        a[k] = G.states(close, pd.DataFrame(ok), name(k), spy)
        a[k]["state"].to_parquet(Path(out) / f"regime/{k}.parquet")
    g = {k: G.of_stocks(a["industry"], a["sector"], name("industry"), name("sector"), k) for k in ("state", "ahead_21", "ahead_63")}
    turned = G.turned(g["state"])
    np.save(Path(out) / "regime/group_state.npy", g["state"].astype("int8"))
    say("groups")
    x = S.describe(z, np.asarray(W["sd"])[t, j], z["t"].to_numpy())
    wide = {}
    for k, c in (("half", x["half"]), ("month", x["month"]), ("quarter", x["quarter"]), ("width", 1 - x["quiet"]), ("buying", x["buying"]), ("d_200", z["d_200"])):
        v = np.full((W.T, W.N), np.nan, "float32")
        v[t, j] = c.to_numpy("float32")
        wide[k] = v
    last, hi, sd = (np.asarray(W[k]) for k in ("last", "hi20", "sd"))
    T_ = S.turns(wide, last, hi, sd)
    T_["group"] = (turned & ok, np.isin(g["state"], G.LEADING))
    cases = []
    for k, (on, slow) in T_.items():
        a_, b_ = np.nonzero(on & ok)
        keep = a_ >= W.day["2017-01-03"]
        a_, b_ = a_[keep], b_[keep]
        cases.append(pd.DataFrame({"turn": k, "t": a_, "j": b_, "after": S.confirm(k, a_, b_, slow, last, sd)}))
        say(k, len(a_))
    pd.concat(cases, ignore_index=True).to_parquet(Path(out) / "turns.parquet", index=False)
    x = pd.concat([z[["sid", "date", "t", "j", "v_1", "r_1", "r_21", "r_126", "d_50", "d_200", "micro_up_stage", "short_up_stage", "medium_up_stage", "micro_dn_stage", "short_dn_stage"]], x], axis=1).assign(group=g["state"][t, j], g_21=g["ahead_21"][t, j], g_63=g["ahead_63"][t, j], market=m["state"].to_numpy()[t], firm=m["confirmed"].to_numpy()[t])
    for c in x.select_dtypes("float64"):
        x[c] = x[c].astype("float32")
    x = x[x["date"] >= "2017-01-01"].reset_index(drop=True)
    al = pd.read_parquet(Path(seven) / "all.parquet", columns=["sid", "date"])
    if len(al) != len(x) or not ((al["sid"].to_numpy(str) == x["sid"].to_numpy(str)) & (al["date"].to_numpy(str) == x["date"].to_numpy(str))).all():
        raise SystemExit("rows are not those of Phase 7")
    x.to_parquet(Path(out) / "rows.parquet", index=False)
    say("done", x.shape)


if __name__ == "__main__":
    what, root, seven, out, *more = sys.argv[1:]
    if what == "regimes":
        regimes(root, seven, out)
    else:
        import run_phase8_ideas as I
        I.SEVEN_ = seven
        getattr(I, what)(root, seven, out, say, *more)
