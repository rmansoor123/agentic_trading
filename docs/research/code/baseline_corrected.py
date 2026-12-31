"""Baseline tests: the 22 batch strategies of round 1 (barstore.system.detectors, hypotheses left out) with the corrected measuring of barstore.system.measure, 2014 to 2026; 2003 to 2013 is not read. Run the parts at the same time:
    python baseline_corrected.py DATA OUT batch_price
    python baseline_corrected.py DATA OUT check       # do the detectors give round 1's signals exactly?"""
import sys, time, os, pandas as pd, numpy as np, warnings
warnings.filterwarnings("ignore"); sys.path.insert(0, "src"); from barstore.system import detectors as X, measure as Y
data, out, parts = sys.argv[1], sys.argv[2], sys.argv[3:]; t0 = time.time(); pd.set_option("display.width", 260, "display.max_columns", 40, "display.max_rows", 99)
if parts == ["check"]:
    src = open("docs/research/code/library_round1.py").read().split("def trades(sig")[0].replace('"data/', f'"{data}/').replace('tables("data"', f'tables("{data}"'); sys.argv = sys.argv[:1]; g = {}; exec(src, g)
    D = X.Data(data); mine = {(s.n, s.side): s for s in X.signals(D)}; same = 0; old = g["cols"]; pos = [D.pos[t] for t in old]; print("stocks", len(old), len(D.cols), "days", g["T"], D.T)
    for n, name, side, sig, hold, stop, target in g["S"]:
        m = mine.pop((103 if n == 28.5 else n, side)); a = m.sig[:, pos]; diff = int((a != sig).sum()); lv = stop is None or np.allclose(np.where(sig, stop, 0), np.where(sig, m.stop[:, pos], 0), equal_nan=True); same += diff == 0 and lv and hold == m.hold and target == m.target
        if diff or not lv: print("DIFFERENT", n, name, side, diff, lv, int(sig.sum()))
    print("identical", same, "of", len(g["S"]), "left over", list(mine), round(time.time() - t0), "s"); sys.exit()
D = X.Data(data); rows = []
for s in X.signals(D, parts):
    r = Y.record(Y.trades(D.ruler(s), s), s.hold); rows.append({"n": s.n, "name": s.name, "side": "buy" if s.side > 0 else "short", **(r or {"trades": int(s.sig.sum()), "grade": "few"})})
R = pd.DataFrame(rows); R.to_parquet(os.path.join(out, f"r2_{parts[0]}.parquet")); print(R.to_string(index=False)); print(round(time.time() - t0), "s")
if "batch_monthly" in parts:                 # Sector leaders as it runs: number 22 only with SPY above its 200-day average
    s = next(s for s in X.signals(D, ["batch_monthly"]) if s.n == 22 and s.side == 1); z = Y.trades(D.ruler(s), s); up = (D.spy > D.spy.rolling(200).mean()); z = z.assign(up=z.d.map(up)); print({k: {a: v.get(a) for a in ("trades", "avg", "ex", "early", "late", "t")} for k, v in {"above": Y.record(z[z.up], 21), "below": Y.record(z[~z.up], 21)}.items()})
