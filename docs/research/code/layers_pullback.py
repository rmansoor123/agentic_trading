"""Trend pullback through the user's steps A to I (feedback of 2026-12-30, section 6) in the new engine. Fixed before the first run.
Choices are made on 2014-2020 only: a step is kept if it raises the average net trade against the average stock there. 2021-2026 is shown beside it and decides nothing. 2003-2013 is read once, at the
end, for the finished design (run with 2003). Entry at a price that could be traded, 0.1% cost each way, both sides."""
import sys; src = open("docs/research/code/library_round1.py").read(); exec(src.split("S = []  ")[0].replace("; del w", "; OP = w['open'][cols].where(real[cols]); del w"))
import importlib.util as u; sp_ = u.spec_from_file_location("engine", sys.path[0] + "/barstore/lab/engine.py") if False else None
from dataclasses import replace; sys.path.insert(0, ENGINE := __import__("os").environ["ENGINE_SRC"]); [sys.modules.pop(k) for k in list(sys.modules) if k.startswith("barstore")]; from barstore.lab import engine as E
W_ = {"open": OP.to_numpy(), "high": h.to_numpy(), "low": l.to_numpy(), "close": C0[cols].to_numpy(), "atr": E.average_range(h, l, C0[cols]).to_numpy()}; OK = ok.to_numpy(); I = np.array(idx); a200 = spy.rolling(200).mean()
vix = pd.read_parquet("data/macro/series.parquet"); vix = vix[vix.series == "VIX"].assign(d=lambda x: x.available.astype(str).str[:10]).drop_duplicates("d", keep="last").set_index("d").value.sort_index(); vix = vix.reindex(vix.index.union(idx)).ffill().reindex(idx); vr_ = vix.rolling(252, min_periods=120).rank(pct=True)
slope = a200 > a200.shift(21); state = np.select([(vr_ >= .9), (spy > a200) & slope, (spy < a200) & ~slope & (spy < spy.rolling(50).mean()), (spy < a200) & (spy >= spy.rolling(50).mean())], ["High vol", "Bull", "Bear", "Recovery"], "Range")
calm = v.rolling(3).mean() < v.rolling(20).mean(); quiet = calm.shift(1, fill_value=False); g6 = by_group(ret(126)); IND, RS, OWN = rank(g6), rank(ret(126)), rank(ret(126) - g6); r3 = (c / c.shift(63) - 1); path = r1.abs().rolling(63).sum(); EFF = rank((r3.abs() / path)); near_hi = c / hi(252)
base = {1: (c > s200) & (s50 > s200) & (adx > 25) & (l.rolling(3).min() <= ema20 * 1.01) & quiet & (c > h.shift(1)) & (v > v.shift(1)), -1: (c < s200) & (s50 < s200) & (adx > 25) & (h.rolling(3).max() >= ema20 * .99) & quiet & (c < l.shift(1)) & (v > v.shift(1))}
bullm = pd.DataFrame(np.repeat((spy > a200).to_numpy()[:, None], NC, 1), idx, cols); news = {1: recent_(good) if False else good.rolling(63, min_periods=1).max().astype(bool), -1: poor.rolling(63, min_periods=1).max().astype(bool)}
span = (I >= FIRST) & (I <= LAST)
def run(sig, side, entry="open", out=E.Exit(days=20, stop=2, target=2), rk=None): return E.simulate(W_, (sig & ok).to_numpy() & span[:, None], side, entry, out, rank=None if rk is None else rk.to_numpy())
def score(z, side, entry="open"):
    z = z.assign(d=I[z.t.to_numpy()]); z["ex"] = z.gross - E.against_average(z, W_, OK, side, entry); z["ex_net"] = z.ex - 2 * E.COST; return z
def line(name, z):
    o = {"step": name}
    for k, q in ((("03-13", z),) if EXAM else (("14-20", z[z.d < CUT]), ("21-26", z[z.d >= CUT]))):
        t_, need = E.steadiness(q.ex_net, q.d, (q.leave - q.enter).mean()); w_ = q.net > 0
        o |= {k + " n": len(q), k + " net": q.net.mean() * 100, k + " won": w_.mean() * 100, k + " gain": q.net[w_].mean() * 100, k + " loss": q.net[~w_].mean() * 100, k + " vs avg": q.ex_net.mean() * 100, k + " t": t_}
    return o
early = lambda z: z.ex_net[z.d < CUT].mean()
FROZEN = {1: None, -1: None}
if EXAM: import json; FROZEN = {int(k): x for k, x in json.load(open(f"{__import__('os').environ['OUT']}/pullback_frozen.json")).items()}
exits = {"stop 2, target 2, 20 days": E.Exit(days=20, stop=2, target=2), "20 days": E.Exit(days=20), "stop 2, 40 days": E.Exit(days=40, stop=2), "trailing 3, 60 days": E.Exit(days=60, stop=3, trail=3), "until it closes through the 50-day": None}
def exit_for(k, side): return exits[k] or E.Exit(days=60, leave=((c < s50) if side > 0 else (c > s50)).to_numpy())
def filters(side): return {"B market": bullm if side > 0 else ~bullm, "C industry": (IND >= .6) if side > 0 else (IND <= .4), "D strength": (RS >= .7) if side > 0 else (RS <= .3), "E earnings reaction": news[side]}
out, frozen, accounts = [], {}, []
def parts(side):       # what the ranking may look at, each 0-1 with 1 = better for this side if the usual belief holds
    f = {"industry": IND, "own strength": OWN, "smooth": EFF, "near high": rank(near_hi), "light volume": rank(-(v.rolling(3).mean() / v.rolling(50).mean()).shift(1)), "shallow dip": rank(lo(5) / hi(20)), "calm": rank(-r1.rolling(126).std()), "trend": rank(adx), "month": rank(ret(21)), "group rising": rank(by_group(ret(21)))}
    return f
def at(f, z): return np.column_stack([np.nan_to_num(x.to_numpy()[z.t, z.j], nan=.5) - .5 for x in f.values()])
for side in (1, -1):
    tag = "buy" if side > 0 else "short"; f = filters(side); fr = FROZEN[side]
    if fr is None:
        z = score(run(base[side], side), side); out.append(line(tag + " A base", z)); kept, best = [], early(z)
        print(tag, "A by market state\n", pd.DataFrame({(k, p): {"n": len(q), "net %": q.net.mean() * 100, "vs avg": q.ex_net.mean() * 100} for k in ("Bull", "Range", "Recovery", "Bear", "High vol") for p, q in (("14-20", z[(state[z.t] == k) & (z.d < CUT)]), ("21-26", z[(state[z.t] == k) & (z.d >= CUT)]))}).round(2).to_string())
        sig = base[side]
        for k, m_ in f.items():
            q = score(run(sig & m_, side), side); up_ = early(q) > best and (q.d < CUT).sum() >= 300; out.append(line(f"{tag} {k} {'kept' if up_ else 'no'}", q))
            if up_: sig, best = sig & m_, early(q); kept.append(k)
        entry = "open"
        for k in ("close", "break", "limit"):
            q = score(run(sig, side, k), side, k); up_ = early(q) > best; out.append(line(f"{tag} F entry {k} {'kept' if up_ else 'no'}", q))
            if up_: entry, best = k, early(q)
        ex_ = "stop 2, target 2, 20 days"
        for k in list(exits)[1:]:
            q = score(run(sig, side, entry, exit_for(k, side)), side, entry); per = lambda q: q.ex_net[q.d < CUT].mean() / (q.leave - q.enter + 1)[q.d < CUT].mean(); up_ = per(q) > per(score(run(sig, side, entry, exit_for(ex_, side)), side, entry)); out.append(line(f"{tag} G {k} {'kept' if up_ else 'no'}", q))
            if up_: ex_ = k
        z = score(run(sig, side, entry, exit_for(ex_, side)), side, entry); pf = parts(side); X_ = at(pf, z); tr_ = (z.d < CUT).to_numpy(); y = z.ex_net.clip(*z.ex_net[tr_].quantile([.02, .98])).to_numpy(); w_ = np.linalg.solve(X_[tr_].T @ X_[tr_] + 50 * np.eye(X_.shape[1]), X_[tr_].T @ (y[tr_] - y[tr_].mean()))
        fr = {"kept": kept, "entry": entry, "exit": ex_, "weights": dict(zip(pf, w_.round(5).tolist())), "cut": float(np.quantile(X_[tr_] @ w_, .8))}; frozen[side] = fr; print(tag, fr)
    sig = base[side]
    for k in fr["kept"]: sig = sig & f[k]
    pf = parts(side); w_ = np.array([fr["weights"][k] for k in pf]); z = score(run(sig, side, fr["entry"], exit_for(fr["exit"], side)), side, fr["entry"]); z["rank"] = at(pf, z) @ w_; out.append(line(tag + " finished, all picks", z)); q = z[z["rank"] >= fr["cut"]]; out.append(line(tag + " H best fifth", q)); out.append(line(tag + " H the rest", z[z["rank"] < fr["cut"]]))
    b_ = pd.Series(pd.qcut(z["rank"], 5, labels=False), z.index); print(tag, "fifths by rank, vs average, net %", {p: (g.ex_net.groupby(b_[g.index]).mean() * 100).round(2).tolist() for p, g in ([("03-13", z)] if EXAM else [("14-20", z[z.d < CUT]), ("21-26", z[z.d >= CUT])])})
    for p, a, b2 in ([("03-13", FIRST, LAST)] if EXAM else [("14-20", FIRST, "2020-12-31"), ("21-26", CUT, LAST)]):
        s0, s1 = np.searchsorted(I, a), np.searchsorted(I, b2, side="right"); g = q[(q.d >= a) & (q.leave < s1)]; ac = E.portfolio(g[["t", "j", "enter", "leave", "paid", "got", "how", "rank"]], {"close": W_["close"][:s1]}, side, 20, start=s0); k_ = E.account(ac.value); sv = spy.iloc[s0:s1] / spy.iloc[s0]; accounts.append({"I account": tag, "years": p, **{x: round(y_ * (100 if x != "sharpe" else 1), 2) for x, y_ in k_.items()}, "invested %": round(ac.invested.mean() * 100), **{"SPY " + x: round(y_ * (100 if x != "sharpe" else 1), 2) for x, y_ in E.account(sv).items()}})
pd.set_option("display.width", 300, "display.max_columns", 40, "display.max_rows", 99); print(pd.DataFrame(out).round(2).to_string(index=False)); print(pd.DataFrame(accounts).to_string(index=False)); print(round(time.time() - t0), "s")
if not EXAM: import json; json.dump(frozen, open(f"{__import__('os').environ['OUT']}/pullback_frozen.json", "w"))
