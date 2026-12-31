"""The wave page's odds, measured again to the Phase 1 standard: with companies that no longer trade, bought at the next open, days counted as market sessions, halts and endings as in barstore.lab.engine.
Method and check unchanged from wave_odds.py: built on 2014 to 2020, checked on 2021 to 2026 (the 10-90 range should hold about 80%), then all years are used for the saved table.
  python wave_odds_corrected.py            writes src/barstore/wave_odds.json"""
import sys, os, json, time, warnings, numpy as np, pandas as pd
warnings.filterwarnings("ignore"); SRC = os.environ.get("ENGINE_SRC", "src"); sys.path.insert(0, SRC); t0 = time.time()
from barstore import waves as W; from barstore.system import detectors as X; from barstore.lab import engine as E
D_ = X.Data("data/testset"); B, H, CUT = ("short", "swing", "medium", "long"), 40, "2021"
m = W.measure(D_.c, D_.spy, B); way, st = W.stages(m, D_.c, D_.v); sd, OK, I = m["sd"].to_numpy(), D_.ok.to_numpy(bool), np.array(D_.I); print("waves", round(time.time() - t0), "s")
at = np.arange(int(np.searchsorted(I, "2014-01-01")), D_.T - H - 1, 10); long = pd.DataFrame({"ticker": np.tile(np.arange(D_.N), D_.T), "date": np.repeat(I, D_.N), "open": D_.o.to_numpy().ravel(), "close": D_.c.where(D_.o.notna()).to_numpy().ravel()})
f = E.forward_returns(long, (H,), sessions=I)[f"fwd_{H}d"].to_numpy().reshape(D_.T, D_.N)[at]; f[~OK[at]] = np.nan; del long
i, j = np.nonzero(np.isfinite(f)); av = np.nanmean(f, 1)[i]
D = pd.DataFrame({"d": I[at[i]], "r": f[i, j], "ex": f[i, j] - av, "sd": sd[at[i], j], "way": way[at[i], j], "st": st[at[i], j], "dead": [D_.cols[k].endswith("~") for k in j]}).dropna(); D["key"] = [f"{a}|{W.STAGES[b]}" if b >= 0 else "0|All" for a, b in zip(D.way, D.st)]
AT = [.01, .03, .05, .1, .15, .2, .3, .4, .5, .6, .7, .8, .85, .9, .95, .97, .99]
def table(x):
    typ = float(x.sd.median()); pw = float(np.polyfit(np.log(x.sd / typ), np.log((x.r - x.r.median()).abs().clip(lower=1e-4)), 1)[0]); z_ = x.assign(u=x.r / (typ * (x.sd / typ) ** pw * H ** .5))
    row = lambda z: {"q": [round(float(q), 4) for q in z.u.quantile(AT)], "n": int(len(z)), "ret": round(float(z.r.mean()) * 100, 2), "ex": round(float(z.ex.mean()) * 100, 2)}
    return {"at": AT, "hold": H, "typical": round(typ, 5), "power": round(pw, 3), "rows": {"0|All": row(z_)}, "stages": {k: {q: v for q, v in row(z).items() if q != "q"} for k, z in z_.groupby("key")}}
early, late = D[D.d < CUT], D[D.d >= CUT]; tb = table(early); L = late.join(pd.DataFrame([W.odds(tb, x) for x in late.sd], index=late.index).drop(columns="n")); ins = ((L.r >= L.low) & (L.r <= L.high)).mean()
new, old = {**table(D), "checked": {"inside": round(float(ins), 3), "from": "2014 to 2020", "on": "2021 to 2026"}, "with_dead": True}, W.odds_table()
print(len(D), "cases,", round(D.dead.mean() * 100), "% in companies now gone; 10-90 range held", round(ins, 3), "| median", new["rows"]["0|All"]["q"][8], "was", old["rows"]["0|All"]["q"][8]); print(pd.DataFrame({k: {"n": v["n"], "ex": v["ex"], "was": old["stages"].get(k, {}).get("ex")} for k, v in new["stages"].items()}).T.to_string())
json.dump(new, open(os.path.join(SRC, "barstore/wave_odds.json"), "w")); print(round(time.time() - t0), "s")
