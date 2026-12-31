"""The user's wave definition made exact, and what followed each kind of wave. Definitions, states and pass mark fixed before the first run, 2026-12-30.
Expected move = beta to SPY (252 sessions, known before the wave began). Abnormal move over L sessions = sum of daily returns less the expected ones. Significance Z = abnormal move / (daily spread
before the wave x sqrt(L)). For each category the wave is the look-back with the largest |Z|: that gives its start, length and size together.
Categories: short 5-10 sessions, swing 13-20, medium 27-60, long 80-250. (Micro and intraday need minute prices; structural is described, not tested.)
In a wave: |Z| >= 2, the stock's own return has the same sign, and efficiency (net move / sum of daily moves) is at least 1.5 times that of a random walk (1 / sqrt(L)).
Every tenth session, stocks of $5+ and $20M+ a day, entered at the NEXT close. Excess = return less the average eligible stock. t on monthly averages, divided by sqrt(hold / 21).
Pass: excess in the trade's direction > 0 in 2014-20 AND 2021-26, t >= 3, at 20, 40 or 60 sessions. 2 to 3 is promising. 2003-13 is read only for what passes."""
import sys; exec(open("docs/research/code/library_round1.py").read().split("# --- company figures")[0])
mk = spy.pct_change(); X = r1.fillna(0); n = 252
cov = (r1.mul(mk, axis=0)).rolling(n, min_periods=200).mean() - r1.rolling(n, min_periods=200).mean().mul(mk.rolling(n).mean(), axis=0); beta = cov.div(mk.rolling(n).var(), axis=0).clip(-1, 4)
BANDS = {"short": (5, 7, 10), "swing": (13, 16, 20), "medium": (27, 35, 45, 60), "long": (80, 110, 150, 200, 250)}
lr, cr, ca, cm = None, X.cumsum(), X.abs().cumsum(), mk.fillna(0).cumsum(); sd = (r1 - beta.shift(1).mul(mk, axis=0)).rolling(126, min_periods=100).std()
Z, LEN, IN = {}, {}, {}
for k, Ls in BANDS.items():
    bz = np.zeros(c.shape, "f4"); bl = np.zeros(c.shape, "i2"); good = np.zeros(c.shape, bool)
    for L in Ls:
        move = cr - cr.shift(L); ab = move - beta.shift(L).mul(cm - cm.shift(L), axis=0); z = (ab / (sd.shift(L) * L ** .5)).to_numpy("f4"); eff = (move.abs() / (ca - ca.shift(L))).to_numpy(); better = np.nan_to_num(np.abs(z)) > np.abs(bz)
        bz[better] = z[better]; bl[better] = L; good[better] = ((np.sign(z) == np.sign(ret(L).to_numpy())) & (eff >= 1.5 / L ** .5))[better]
    Z[k], LEN[k], IN[k] = bz, bl, good & (np.abs(bz) >= 2)
up, dn = {k: IN[k] & (Z[k] > 0) for k in BANDS}, {k: IN[k] & (Z[k] < 0) for k in BANDS}
near_hi, near_lo = (c >= hi(60) * .97).to_numpy(), (c <= lo(60) * 1.03).to_numpy(); was = lambda a, d: pd.DataFrame(a).rolling(d, min_periods=1).max().shift(1).fillna(0).to_numpy(bool)
quiet = ((r1.rolling(20).std() / r1.rolling(126).std()) <= .7).to_numpy(); heavy = (v.rolling(5).mean() / v.rolling(60).mean() >= 1.5).to_numpy(); fast = (cr - cr.shift(10)).to_numpy(); slow = (cr.shift(10) - cr.shift(40)).to_numpy() / 3; share = lambda a: by_group(pd.DataFrame(a.astype(float), idx, cols)).to_numpy() >= 1 / 3
m, l_ = "medium", "long"
def states(u, d, s, edge):          # u: waves in the trade's direction, d: against it, s: +1 or -1
    return {"Preparing: long wave, last month unusually quiet, near its extreme": u[l_] & quiet & edge & ~u["short"], "Igniting: first short wave, heavy volume, no longer wave yet": u["short"] & ~was(u["short"], 20) & ~u[m] & ~u[l_] & heavy,
            "Emerging: medium wave in its first 10 sessions": u[m] & ~was(u[m], 60)|(u[m] & ~was(u[m] & pd.DataFrame(u[m]).shift(10).fillna(0).to_numpy(bool), 60)), "Expanding: medium wave, older than 10 sessions": u[m] & was(u[m] & pd.DataFrame(u[m]).shift(10).fillna(0).to_numpy(bool), 60),
            "Accelerating: medium wave, last 10 days twice its pace": u[m] & (s * fast >= 2 * s * slow) & (s * slow > 0), "Aligned: swing, medium and long waves together": u["swing"] & u[m] & u[l_],
            "Pullback: long wave, short wave against it": u[l_] & d["short"], "Resting: long wave, no medium or swing wave now": u[l_] & ~u[m] & ~u["swing"] & ~d["swing"] & ~d["short"],
            "Next wave: earlier medium wave, a rest, new short wave": u["short"] & ~u[m] & was(u[m], 60) & ~was(u["short"], 10), "Tiring: long wave, medium pace has turned": u[l_] & (s * (cr - cr.shift(20)).to_numpy() < 0) & ~d["short"],
            "Industry wave: a third of the industry in a medium wave": u[m] & share(u[m]), "Alone: medium wave without its industry": u[m] & ~share(u[m]), "Strongest: medium wave with Z of 3 or more": u[m] & (np.abs(Z[m]) >= 3)}
P, OK = c.to_numpy(), ok.to_numpy(); bad = (r1.isna() & c.notna()).to_numpy() | ((c / c.shift(1) - 1).abs() >= 1.5).to_numpy(); nb = np.cumsum(bad, 0); at = np.arange(int(np.searchsorted(np.array(idx), FIRST)), T, 10); at = at[np.array(idx)[at] <= LAST]; I = np.array(idx)
F = {}
for h_ in (20, 40, 60):
    a = at[at + h_ + 1 < T]; f = P[a + 1 + h_] / P[a + 1] - 1; f[(nb[a + 1 + h_] - nb[a + 1]) > 5] = np.nan; f[~OK[a]] = np.nan; F[h_] = (a, f, np.nanmean(f, 1, keepdims=True), (SP_ := spy.to_numpy())[a + 1 + h_] / SP_[a + 1] - 1)
rows = []
for s, u, d, edge in ((1, up, dn, near_hi), (-1, dn, up, near_lo)):
    for name, on in {**states(u, d, s, edge), "Every stock": np.ones(c.shape, bool)}.items():
        for h_, (a, f, av, sp) in F.items():
            i, j = np.nonzero(on[a] & np.isfinite(f)); r = f[i, j]; ex = s * (r - av[i, 0]); dd = I[a[i]]; z = pd.Series(ex).groupby(pd.Series(dd).str[:7]).mean(); q = np.quantile(r, (.1, .5, .9)) if len(r) else [np.nan] * 3
            if len(r) < 100: continue
            e = dd < CUT; rows.append({"side": "buy" if s > 0 else "short", "state": name, "hold": h_, "n": len(r), "ret": s * r.mean() * 100, "won": (s * r > 0).mean() * 100, "up20": (s * r >= .2).mean() * 100, "dn10": (s * r <= -.1).mean() * 100, "p10": q[0] * 100, "mid": q[1] * 100, "p90": q[2] * 100, "vs_spy": (s * (r - sp[i])).mean() * 100, "ex": ex.mean() * 100, "early": ex[e].mean() * 100, "late": ex[~e].mean() * 100, "t": z.mean() / (z.std() / len(z) ** .5) / (h_ / 21) ** .5 if name != "Every stock" else np.nan})
D = pd.DataFrame(rows); D["grade"] = np.where((D.early > 0) & (D.late > 0) & (D.t >= 3), "PASS", np.where((D.early > 0) & (D.late > 0) & (D.t >= 2), "promising", ""))
pd.set_option("display.width", 260, "display.max_rows", 200, "display.max_colwidth", 70); print({k: (round(up[k][OK].mean(), 3), round(dn[k][OK].mean(), 3)) for k in BANDS}); print(D[D.hold == 40].round(1).to_string(index=False)); print(D[(D.hold != 40) & (D.t.abs() >= 2)].round(1).to_string(index=False)); print(round(time.time() - t0), "s")
print("PANW now", {k: (round(float(Z[k][-1, cols.index("PANW")]), 1), int(LEN[k][-1, cols.index("PANW")]), bool(IN[k][-1, cols.index("PANW")])) for k in BANDS}, "in a wave today", {k: (int((up[k][-1] & OK[-1]).sum()), int((dn[k][-1] & OK[-1]).sum())) for k in BANDS})
