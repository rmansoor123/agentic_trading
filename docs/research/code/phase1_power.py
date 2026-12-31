"""Phase 1: on real prices with dead companies, how often does the engine call a rule without any edge a winner, and how often does it find a rule with a known one? Forty random stocks each month end, held a month;
the edge is added to each trade. Also prints the most extreme moves behind the tests, to see whether they are real."""
import sys, os, time, numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore"); sys.path.insert(0, os.environ.get("ENGINE_SRC", "src")); t0 = time.time()
from barstore.system import detectors as X; from barstore.lab import engine as E
D = X.Data("data/testset"); W = {"open": D.o.to_numpy(), "high": D.h.to_numpy(), "low": D.l.to_numpy(), "close": D.c.where(D.o.notna()).to_numpy(), "atr": D.o.to_numpy() * np.nan}; ok = D.ok.to_numpy(); g = np.random.default_rng(7); m = np.nonzero(D.mend & (D.I >= "2014"))[0]; turn = np.full(D.T, -1); turn[m[:-1]] = m[1:] + 1; ts = {k: [] for k in (0, .0025, .005, .0075, .01, .015, .02)}
for name, per in (("40 a month", 40), ("150 a month", 150)):
    ts = {k: [] for k in ts}
    for rep in range(60):
        s = np.zeros(ok.shape, bool)
        for d in m[:-1]: s[d, g.choice(np.nonzero(ok[d])[0], per, False)] = True
        z = E.simulate(W, s, 1, out=E.Exit(days=25, rotate=turn), cost=0); ex = z.gross - E.against_average(z, W, ok, 1); d = pd.Series(D.I[z.t])
        for k in ts: ts[k].append(E.steadiness(ex + k, d, 21)[0])
    print(name, {f"{k * 100:g} points": {"t>=2": round(np.mean(np.array(v) >= 2), 2), "t>=3": round(np.mean(np.array(v) >= 3), 2)} for k, v in ts.items()}, round(time.time() - t0), "s")
r = D.c.pct_change(fill_method=None).where(D.ok.shift(1, fill_value=False)); x = r.stack(); x = x[x.index.get_level_values(0) >= "2014"]; print("daily moves of tradable stocks over +150%:", int((x > 1.5).sum()), "| under -80%:", int((x < -.8).sum())); y = pd.concat([x.nlargest(14), x.nsmallest(14)]).reset_index().set_axis(["d", "t", "move"], axis=1); y["raw"] = [D.raw.at[a, b] for a, b in zip(y.d, y.t)]; y["musd"] = [round(D.dv.at[a, b] / 1e6) for a, b in zip(y.d, y.t)]; y["next"] = [r[b].shift(-1).get(a) for a, b in zip(y.d, y.t)]; print(y.round(2).to_string())
