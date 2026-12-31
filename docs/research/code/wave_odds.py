"""Odds after each wave stage, from barstore.waves itself: 40-session returns in units of the stock's own spread. Built on 2014-20 and checked on 2021-26, then the saved table uses all years.
The check (written before the run): the 10-90 range should hold about 80% of later outcomes, and stated chances of +20% / -10% should match what happened."""
import sys, json; exec(open("docs/research/code/library_round1.py").read().split("up, dn = h.diff()")[0])
sys.path.insert(0, sys.argv[1]); import importlib.util as u; sp_ = u.spec_from_file_location("w", sys.argv[1] + "/barstore/waves.py"); W = u.module_from_spec(sp_); sp_.loader.exec_module(W)
B = ("short", "swing", "medium", "long"); m = W.measure(c, spy, B); way, st = W.stages(m, c, v); OK, P, I = ok.to_numpy(), c.to_numpy(), np.array(idx); H = 40
print("today", {k: (int(((m[k]["wave"][-1] == 1) & OK[-1]).sum()), int(((m[k]["wave"][-1] == -1) & OK[-1]).sum())) for k in B})
at = np.arange(int(np.searchsorted(I, FIRST)), T - H - 1, 10); bad = np.cumsum((r1.isna() & c.notna()).to_numpy(), 0); f = P[at + 1 + H] / P[at + 1] - 1; f[~OK[at] | ((bad[at + 1 + H] - bad[at + 1]) > 0)] = np.nan
i, j = np.nonzero(np.isfinite(f)); s = m["sd"].to_numpy()[at][i, j]; av = np.nanmean(f, 1)[i]; D = pd.DataFrame({"d": I[at[i]], "r": f[i, j], "ex": f[i, j] - av, "sd": s, "way": way[at][i, j], "st": st[at][i, j]}).dropna(); D["u"] = D.r / (D.sd * H ** .5); D["key"] = [f"{a}|{W.STAGES[b]}" if b >= 0 else "0|All" for a, b in zip(D.way, D.st)]
AT = [.01, .03, .05, .1, .15, .2, .3, .4, .5, .6, .7, .8, .85, .9, .95, .97, .99]
def table(x, staged):       # second version, after the first run overstated +20% for wild stocks: the spread is pulled to the middle by a power fitted on the same years as the table
    typ = float(x.sd.median()); lx = np.log(x.sd / typ); pw = float(np.polyfit(lx, np.log((x.r - x.r.median()).abs().clip(lower=1e-4)), 1)[0]); z_ = x.assign(u=x.r / (typ * (x.sd / typ) ** pw * H ** .5))
    row = lambda z: {"q": [round(float(q), 4) for q in z.u.quantile(AT)], "n": int(len(z)), "ret": round(float(z.r.mean()) * 100, 2), "ex": round(float(z.ex.mean()) * 100, 2)}
    return {"at": AT, "hold": H, "typical": round(typ, 5), "power": round(pw, 3), "rows": {**({k: row(z) for k, z in z_.groupby("key") if k != "0|All" and len(z) >= 200} if staged else {}), "0|All": row(z_)}, "stages": {k: {q: v for q, v in row(z).items() if q != "q"} for k, z in z_.groupby("key")}}
early, late = D[D.d < CUT], D[D.d >= CUT]
for staged in (True, False):                # needs waves.odds as of the commit before stages were dropped from it
    tb = table(early, staged); L = late.join(pd.DataFrame([W.odds(tb, a, k.split("|")[1], x) for a, k, x in zip(late.way, late.key, late.sd)], index=late.index).drop(columns="n"))
    ins = ((L.r >= L.low) & (L.r <= L.high)).mean(); br = lambda q, y: ((L[q] - y) ** 2).mean(); print("by stage" if staged else "all together", "power", tb["power"], "inside", round(ins, 3), "error: gain", round(br("gain", L.r > 0), 5), "+20", round(br("up20", L.r >= .2), 5), "-10", round(br("down10", L.r <= -.1), 5))
    for q, y in (("up20", L.r >= .2), ("down10", L.r <= -.1)):
        b_ = pd.cut(L[q], [0, .05, .1, .15, .2, .3, 1]); print(q, pd.DataFrame({"said": L.groupby(b_)[q].mean(), "was": y.groupby(b_).mean(), "n": L.groupby(b_).size()}).round(3).T.to_string())
json.dump({**table(D, False), "checked": {"inside": round(float(ins), 3), "from": "2014 to 2020", "on": "2021 to 2026"}}, open(sys.argv[1] + "/barstore/wave_odds.json", "w")); print(round(time.time() - t0), "s")
