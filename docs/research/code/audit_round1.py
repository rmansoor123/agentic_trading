"""Is the batch test itself sound? Each suspected fault corrected alone, then together, on all 40 rules. Written 2026-12-30 after the user doubted the tests.
 renew   a stock picked again at the next month end was skipped, because a month is often 21 sessions or fewer and a trade blocked the stock for 21 full ones
 hold    the average stock was rebalanced daily, which flatters it against a trade that is held; here it is held too
 open    entry at the next open instead of the next close
 gone    trades whose stock stopped trading before the exit were dropped; here they end at the last price
Then: how large must an edge be to pass, does a planted edge of that size pass, and how often does a random rule pass?"""
import multiprocessing as mp
src = open("docs/research/code/library_round1.py").read().replace("; del w", "; OP = w['open'][cols].where(real[cols]); del w"); exec(src.split("rows, every = [], {}")[0])
O_, okn = OP.to_numpy(), ok.to_numpy(); L_c = c.ffill().to_numpy(); nb = np.cumsum(bad, 0); mset = set(np.nonzero(mend)[0]); HB = {}
def held(h_):               # average eligible stock bought at each close and held h_ sessions
    if h_ not in HB:
        f = np.full((T, NC), np.nan); f[:-h_] = L_c[h_:] / P[:-h_] - 1; f[:-h_][(nb[h_:] - nb[:-h_]) > 0] = np.nan; e = np.vstack([np.zeros((1, NC), bool), okn[:-1]]); f[~e] = np.nan; HB[h_] = np.nanmean(f, 1)
    return HB[h_]
def run(sig, side, hold, stop, target, renew=False, hb=False, op=False, gone=False):
    sig = sig.copy(); sig[: np.searchsorted(I, FIRST)] = False; sig[max(T - hold - 2, 0):] = False; j, i = np.nonzero(sig.T); is_m = len(i) > 0 and set(i) <= mset; gap = hold - 4 if renew and is_m else hold; keep = np.zeros(len(i), bool); lj, li = -1, -10**9
    for k in range(len(i)):
        if j[k] != lj or i[k] > li + gap: keep[k] = True; lj, li = j[k], i[k]
    i, j = i[keep], j[keep]; en = i + 1; path = (L_c if gone else P)[en[:, None] + np.arange(hold + 1), j[:, None]]; g = np.isfinite(path).all(1) & np.isfinite(P[en, j]) & ((nb[en + hold, j] - nb[en, j]) == 0); i, j, en, path = i[g], j[g], en[g], path[g]; x = np.full(len(i), hold)
    if stop is not None:
        lv = stop[i, j]; risk = side * (path[:, 0] - lv); f = risk > 0; i, j, en, path, lv, risk = i[f], j[f], en[f], path[f], lv[f], risk[f]; hit = side * (path[:, 1:] - lv[:, None]) <= 0
        if target: hit |= side * (path[:, 1:] - path[:, :1]) >= target * risk[:, None]
        x = np.where(hit.any(1), hit.argmax(1) + 1, hold)
    end = path[np.arange(len(i)), x]; r = end / path[:, 0] - 1; av = A[en + x] / A[en] - 1
    if hb: av = np.array([held(int(h_))[a] for a, h_ in zip(en, x)])
    if op: o = O_[en, j]; q = np.where(np.isfinite(o) & (o > 0), end / o - 1, r); av = av + (A[en] / A[en - 1] - 1) * .5 * 0; r = q
    return pd.DataFrame({"d": I[i], "r": side * r, "ex": side * (r - av)})
V = {"as run": {}, "renew": dict(renew=True), "hold": dict(hb=True), "open": dict(op=True), "gone": dict(gone=True), "fixed": dict(renew=True, hb=True, gone=True)}
def one(k):
    n, name, side, sig, hold, stop, target = S[k]; out = {"rule": f"{n:g} {name[:34]} {'buy' if side > 0 else 'short'}", "hold": hold}
    for v_, a in V.items():
        z = run(sig, side, hold, stop, target, **a); m = z.groupby(z.d.str[:7]).ex.mean(); f = max(1, hold / 21) ** .5; out |= {v_: z.ex.mean() * 100, v_ + " t": m.mean() / (m.std() / len(m) ** .5) / f}
        if v_ in ("as run", "fixed"): out |= {v_ + " n": len(z), v_ + " ret": z.r.mean() * 100, v_ + " early": z.ex[z.d < CUT].mean() * 100, v_ + " late": z.ex[z.d >= CUT].mean() * 100, v_ + " need": 3 * m.std() / len(m) ** .5 * f * 100}
    return out
def null(seed):             # a random rule: 40 stocks each month end, held 21; and the same with 0.5, 1 and 2 points added to every trade
    g = np.random.default_rng(seed); s_ = np.zeros((T, NC), bool)
    for t in mset:
        e = np.nonzero(okn[t])[0]
        if len(e) > 60: s_[t, g.choice(e, 40, False)] = True
    z = run(s_, 1, 21, None, None, renew=True, hb=True); m = z.groupby(z.d.str[:7]).ex.mean(); q = m.std() / len(m) ** .5; return [(m.mean() + a) / q for a in (0, .005, .01, .02)]
if __name__ == "__main__":
    for h_ in (10, 21, 42, 63): held(h_)
    a = np.array([A[h_:] / A[:-h_] - 1 for h_ in [21]][0]); b0 = np.searchsorted(I, FIRST); print("average stock over 21 sessions: rebalanced daily", round(np.nanmean(a[b0:]) * 100, 3), "held", round(np.nanmean(held(21)[b0:-21]) * 100, 3), "| 63:", round(np.nanmean((A[63:] / A[:-63] - 1)[b0:]) * 100, 3), round(np.nanmean(held(63)[b0:-63]) * 100, 3))
    with mp.get_context("fork").Pool(5) as p: R_ = pd.DataFrame(p.map(one, range(len(S)), chunksize=1)); N = np.array(p.map(null, range(60)))
    pd.set_option("display.width", 300, "display.max_columns", 40, "display.max_rows", 99); print(R_[["rule", "hold", "as run n", "fixed n", *[y for v_ in V for y in (v_, v_ + " t")]]].sort_values("fixed t", ascending=False).round(2).to_string(index=False))
    print(R_[["rule", "fixed ret", "fixed", "fixed early", "fixed late", "fixed t", "fixed need"]].sort_values("fixed t", ascending=False).round(2).head(16).to_string(index=False)); print("edge needed to pass, points a trade: middle", round(R_["fixed need"].median(), 2), "range", round(R_["fixed need"].min(), 2), round(R_["fixed need"].max(), 2))
    print("random rules passing t>=3, with 0 / 0.5 / 1 / 2 points planted:", (N >= 3).mean(0).round(2), "spread of random t", N[:, 0].std().round(2), N[:, 0].mean().round(2)); print(round(time.time() - t0), "s"); R_.to_pickle("/private/tmp/claude-501/s/872523850418/scratchpad/audit.pkl")
