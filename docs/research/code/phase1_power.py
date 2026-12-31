"""Phase 1: on real prices with dead companies, how often does the engine call a rule without any edge a winner, and how often does it find a rule with a known one? Forty random stocks each month end, held a month;
the edge is added to each trade."""
import sys, os, time, numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore"); sys.path.insert(0, os.environ.get("ENGINE_SRC", "src")); t0 = time.time()
from barstore.system import detectors as X; from barstore.lab import engine as E, evidence as V
D = X.Data("data/testset"); W = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy(), "atr": D.o.to_numpy() * np.nan}; ok = D.ok.to_numpy(); g = np.random.default_rng(int(os.environ.get("SEED", 7))); m = np.nonzero(D.mend & (D.I >= "2014"))[0]; turn = np.full(D.T, -1); turn[m[:-1]] = m[1:] + 1; NAME = sys.argv[1:] or ['40 a month', '150 a month']; ts = {k: [] for k in (0, .0025, .005, .0075, .01, .015, .02)}
for name, per in (("40 a month", 40), ("150 a month", 150)):
    if name not in NAME: continue
    ts, held = {k: [] for k in ts}, []
    for rep in range(60):
        s = np.zeros(ok.shape, bool)
        for d in m[:-1]: s[d, g.choice(np.nonzero(ok[d])[0], per, False)] = True
        z = E.simulate(W, s, 1, out=E.Exit(days=25, rotate=turn), cost=0); ex = z.gross - E.against_average(z, W, ok, 1); d = pd.Series(D.I[z.t])
        for k in ts: ts[k].append(V.bootstrap(ex + k, d, 21, draws=2000)['p'])
        b = V.bootstrap(ex, d, 21, draws=2000); held.append(b['low'] <= 0 <= b['high'])
    print(name, {f"{k * 100:g} points": {"chance under 5%": round(np.mean(np.array(v) < .05), 2), "under 5% after 86 tries": round(np.mean(np.array(v) < .05 / 86), 2)} for k, v in ts.items()}, "| the 95% range holds the truth:", round(np.mean(held), 2), round(time.time() - t0), "s")
