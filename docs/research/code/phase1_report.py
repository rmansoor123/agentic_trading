"""Phase 1: what each correction does to the 40 existing baseline tests (2014 to 2026; 2003-2013 is not read). The rules themselves are unchanged.
  python phase1_report.py run dates OUT       filings and earnings only from the day they were public
  python phase1_report.py run dead OUT        and with the companies that no longer trade
  python phase1_report.py traded OUT PART     and traded for real: bought at the next open, stops filled during the day, costs and borrowing paid (barstore.lab.engine)
  python phase1_report.py table OUT"""
import sys, os, json, time, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore"); sys.path.insert(0, os.environ.get("ENGINE_SRC", "src")); t0 = time.time()
from barstore.system import detectors as X, measure as Y; from barstore.lab import engine as E
mode, out = sys.argv[1], sys.argv[3] if sys.argv[1] == "run" else sys.argv[2]
key = lambda s: (s.n, "buy" if s.side > 0 else "short")
if mode == "run":
    D = X.Data("data" if sys.argv[2] == "dates" else "data/testset"); rows = []; dead = np.array([t.endswith("~") for t in D.cols])
    for s in X.signals(D, sys.argv[4:] or None):
        z = Y.trades(D.ruler(s), s); r = Y.record(z, s.hold); q = z[z.counted & z.ticker.str.endswith("~")]; n, side = key(s); rows.append({"n": n, "side": side, "name": s.name, **(r or {"trades": int(z.counted.sum())}), "dead_trades": len(q), "dead_avg": q.r.mean() * 100})
    pd.DataFrame(rows).to_parquet(f"{out}/p1_{sys.argv[2]}_{'_'.join(sys.argv[4:]) or 'all'}.parquet"); print(sys.argv[2], len(D.cols), "stocks", int(dead.sum()), "dead", round(time.time() - t0), "s")
elif mode == "traded":
    D = X.Data("data/testset"); W = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy(), "atr": D.o.to_numpy() * np.nan}; ok, fee = D.ok.to_numpy().copy(), E.costs(D.dv.to_numpy()); ok[:, [D.pos[t] for t in ("CSAN", "AGNT") if t in D.pos]] = False; rows = []       # two living stocks with a wrong split; every other jump is real and counts, against shorts too
    turn = np.full(D.T, -1); m = np.nonzero(D.mend)[0]; turn[m[:-1]] = m[1:] + 1
    for s in X.signals(D, sys.argv[3:]):
        if s.world: continue
        sig = np.asarray(s.sig) & ok; sig[: np.searchsorted(D.I, Y.FIRST)] = False; assert s.goal is None
        monthly = s.hold > Y.RENEW and D.mend[np.unique(np.nonzero(sig)[0])].all(); renew = monthly and s.hold == 21      # one-month lists are renewed at the open after the next month end
        z = E.simulate(W, sig, s.side, out=E.Exit(days=25 if renew else s.hold, stop_at=None if s.stop is None else np.asarray(s.stop, float), target=s.target, rotate=turn if renew else None), cost=fee, borrow=E.BORROW)
        z["d"] = D.I[z.t]; av = E.against_average(z, W, ok, s.side); z["ex"] = z.net - av; hold = (z.leave - z.enter).mean(); t, need = E.steadiness(z.ex, z.d, s.hold); w = z.net > 0; n, side = key(s); a, b = z.ex[z.d < Y.CUT], z.ex[z.d >= Y.CUT]
        by = z.groupby("t").net.transform("size"); rows.append({"n": n, "side": side, "name": s.name, "trades": len(z), "gross": z.gross.mean() * 100, "cost": z.cost.mean() * 100, "net": z.net.mean() * 100, "win": w.mean() * 100, "gain": z.net[w].mean() * 100, "loss": z.net[~w].mean() * 100, "ex_net": z.ex.mean() * 100, "early": a.mean() * 100, "late": b.mean() * 100, "t": t, "need": need * 100, "worst": z.net.min() * 100, "days": hold, "stage": E.stage(a.mean(), b.mean(), t, need)})
    pd.DataFrame(rows).to_parquet(f"{out}/p1_traded_{sys.argv[3]}.parquet"); print("traded", sys.argv[3], round(time.time() - t0), "s")
else:
    import glob; pd.set_option("display.width", 300, "display.max_columns", 50, "display.max_rows", 99); J = json.load(open(os.path.join(os.path.dirname(X.__file__), "results.json"))); k = ["n", "side"]
    get = lambda p: pd.concat([pd.read_parquet(f) for f in glob.glob(f"{out}/p1_{p}_*.parquet")]).set_index(k); col = lambda d, name: d[["avg", "ex", "t"]].add_prefix(name + " ")
    f, r = (pd.DataFrame(J[x]).set_index(k) for x in ("first_run", "rows")); f["ex"] = f.get("ex", np.nan); a, d, z = get("dates"), get("dead"), get("traded")
    T = pd.concat([r[["name"]], f[["avg", "t"]].add_prefix("first "), col(r, "engine"), col(a, "dates"), col(d, "dead"), d[["trades", "dead_trades", "dead_avg"]], z[["trades", "net", "cost", "win", "ex_net", "early", "late", "t", "need", "worst", "stage"]].add_prefix("real ")], axis=1); T.to_parquet(f"{out}/phase1.parquet"); print(T.round(2).sort_values("real t", ascending=False).to_string())
