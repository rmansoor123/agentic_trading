"""The lists older than Phase 1, measured again on the corrected data (dead companies, unproven endings left out) with the shared engine: next open, costs, borrowing. Rules as they were; nothing is tuned.
  python older_lists.py OUT DATA rules        Leader dip, Sector leaders with the market rule. 
  python older_lists.py OUT DATA jump         every 10% jump without an earnings report in the last three sessions. Its news filter cannot be repeated: headlines exist only for living companies
  python older_lists.py OUT DATA shorts       the ten-name short lists, from the picks scripts/run_stop_study.py saved in DATA/lab/runs, with and without the 20% stop"""
import sys, os, json, glob, time, types, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore"); sys.path.insert(0, os.environ.get("ENGINE_SRC", "src")); t0 = time.time()
from barstore.system import detectors as X, measure as Y; from barstore.lab import engine as E, evidence as V, endings as N, fast_bars
OUT, DATA, MODE = sys.argv[1:4]; CUT = "2021-01-01"


def line(name, side, z, hold):
    z = z[z["counted"]]; e, m, s = (V.bootstrap(z[k], z["d"], hold) for k in ("ex", "r", "spy")); f = lambda v: None if v is None or not np.isfinite(v) else round(float(v) * 100, 2)
    r = {"name": name, "side": side, "trades": len(z), "stocks": int(z.ticker.nunique()), "dead": f(z.ticker.str.endswith("~").mean()), "from": z.d.min(), "to": z.d.max(), "win": f((z.r > 0).mean()), "worst": f(z.r.min()), "avg": f(m["mean"]),
         "avg_low": f(m["low"]), "avg_high": f(m["high"]), "ex": f(e["mean"]), "low": f(e["low"]), "high": f(e["high"]), "p": round(e["p"], 4), "spy": f(s["mean"]), "early": f(z.ex[z.d < CUT].mean()), "late": f(z.ex[z.d >= CUT].mean()),
         "years": {y: f(v) for y, v in z.groupby(z.d.str[:4]).ex.mean().items()}}
    print(json.dumps(r), flush=True); return r


def grown(D):
    """1 where the company was growing by its last statement, known since the session after it was filed, for 100 sessions (trend_windows.py)."""
    q = pd.read_parquet(f"{DATA}/fundamentals/quarters.parquet", columns=["ticker", "quarter", "filed", "revenue", "net_income", "operating_cash"]); q = q[q.ticker.isin(D.cols) & q.filed.notna()].copy(); q["filed"] = q.filed.astype(str).str[:10]
    q = q.sort_values(["ticker", "quarter"]).drop_duplicates(["ticker", "quarter"], keep="last"); g = q.groupby("ticker"); dn, dr = q.net_income - g.net_income.shift(4), q.revenue - g.revenue.shift(4)
    t4 = g.operating_cash.transform(lambda v: v.rolling(4).sum()); dc = t4 - t4.groupby(q.ticker).shift(4); up = (dn > 0).astype(float).groupby(q.ticker).transform(lambda v: v.rolling(4).sum())
    q["s"] = ((dn > 0) & (dr > 0) & (dc > 0) & (up >= 3) & (q.net_income > 0)).astype(float); q["d"] = np.searchsorted(D.I, q.filed, side="right"); q = q[q.d < D.T]
    return q.sort_values(["d", "quarter"]).drop_duplicates(["d", "ticker"], keep="last").pivot(index="d", columns="ticker", values="s").reindex(range(D.T)).ffill(limit=100).reindex(columns=D.cols).fillna(0).to_numpy() == 1


def grade(D, n):
    """The strength of an upward trend over n sessions, 0 to 3 (trend_windows.py)."""
    c, d1, spy = D.c, D.c.pct_change(fill_method=None), D.spy; sd = d1.sub(spy.pct_change(fill_method=None), axis=0).clip(-.25, .25).rolling(126, min_periods=100).std(); a, p = c.rolling(n).mean(), n // 3
    h, l = c.rolling(p).max(), c.rolling(p).min(); z = (c / c.shift(n)).sub(spy / spy.shift(n), axis=0) / (sd * n ** .5); I = lambda v: v.astype("int8")
    pts = I((h > h.shift(p)) & (h.shift(p) > h.shift(2 * p))) + I((l > l.shift(p)) & (l.shift(p) > l.shift(2 * p))) + I(z >= .5) + I(c.rolling(max(n // 5, 4)).max() >= c.rolling(n).max())
    return np.where((c > a) & (a > a.shift(max(n // 4, 3))), np.where(pts >= 3, 3, np.where(pts == 2, 2, 1)), 0)


rows = []
if MODE == "rules":
    D = X.Data(DATA); c = D.c; prev = (c.shift(1) / c.shift(1).rolling(20).max() - 1).to_numpy()
    sig = grown(D) & (grade(D, 126) == 3) & (grade(D, 63) >= 2) & (prev <= -.05) & (prev >= -.15) & (c > c.shift(1).rolling(3).max()).to_numpy()
    z = Y.traded(D, types.SimpleNamespace(n=0, name="Leader dip", side=1, sig=sig, hold=21, stop=None, target=None, world=None, goal=None)); z.to_parquet(f"{OUT}/leader_dip.parquet", index=False); rows.append(line("Leader dip", "buy", z, 21))
    s = next(s for s in X.signals(D, ["batch_monthly"]) if s.n == 22 and s.side == 1); s.sig = np.asarray(s.sig) & (D.spy > D.spy.rolling(200).mean()).to_numpy()[:, None]
    z = Y.traded(D, s); z.to_parquet(f"{OUT}/sector_leaders.parquet", index=False); rows.append(line("Sector leaders", "buy", z, 21))
elif MODE == "jump":
    D = X.Data(DATA, start="2012-06-01"); calm = ~(D.near.rolling(3, min_periods=1).max().astype(bool)).to_numpy(); sig = (D.r1 >= .10).to_numpy() & calm
    z = Y.traded(D, types.SimpleNamespace(n=0, name="Jump fade", side=-1, sig=sig, hold=21, stop=None, target=None, world=None, goal=None)); z.to_parquet(f"{OUT}/jump_fade.parquet", index=False); rows.append(line("Jump fade without its news filter", "short", z, 21))
else:
    D = X.Data(DATA, start="2012-06-01"); ok = D.ok.to_numpy()
    for size, name in ((0, "Practice short, strongest"), (20, "Practice short, bigger names")):
        g = pd.read_parquet(sorted(glob.glob(f"{DATA}/lab/runs/*_one_list_picks_{size}.parquet"))[-1]); g["date"] = g.date.astype(str); g = g[g.bad.isna() & g.date.isin(D.I)]
        w = fast_bars.tables(DATA, sorted(g.ticker.unique()), D.I[0], D.I[-1], list(D.I), true_dividends=True); real = w["volume"] > 0; cols = list(w["close"].columns); dv = (w["raw_close"] * w["volume"]).rolling(20, min_periods=15).median()
        W = {k: w[k].where(real).to_numpy() for k in ("open", "high", "low", "close")} | {"atr": np.full(real.shape, np.nan)}; sig = np.zeros(real.shape, bool); at, col = pd.Index(D.I), pd.Index(cols); g = g[g.ticker.isin(cols)]; sig[at.get_indexer(g.date), col.get_indexer(g.ticker)] = True
        lost, f = N.lost(DATA, cols), D.doubted; base = {k: v for k, v in zip(("open", "close"), (D.o.to_numpy(), D.c.where(D.o.notna()).to_numpy()))}
        for stop in (None, .2):
            # the stop is 20% over the entry, which is only known at the next open: that open is written on the signal day
            lv = None if stop is None else np.vstack([W["open"][1:], np.full((1, len(cols)), np.nan)]) * (1 + stop)
            z = E.simulate(W, sig, -1, "open", out=E.Exit(days=5, stop_at=lv), cost=E.costs(dv.to_numpy()), borrow=E.BORROW)
            ex = z["net"] - E.against_average(z, base, ok, -1); spy = z["net"] - E.against_average(z, D.spy_bars, np.ones((D.T, 1), bool), -1); bad = z["how"].eq("stopped trading").to_numpy() & lost[z["j"]]
            k = pd.Index(D.cols).get_indexer(np.array(cols)[z["j"]]); bad |= (k >= 0) & (f[z["leave"] + 1, np.maximum(k, 0)] > f[z["enter"] + 1, np.maximum(k, 0)])
            t = pd.DataFrame({"ticker": np.array(cols, object)[z["j"]], "d": np.array(D.I)[z["t"]], "r": z["net"], "gross": z["gross"], "ex": ex, "spy": spy, "how": z["how"], "counted": z["full"] & ~bad})
            t.to_parquet(f"{OUT}/short_{size}_{stop}.parquet", index=False); rows.append(line(name + (" with a 20% stop" if stop else ""), "short", t, 5))
json.dump(rows, open(f"{OUT}/older_{MODE}.json", "w"), indent=1); print(round(time.time() - t0), "s")
