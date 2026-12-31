"""One stock through every batch strategy and through its waves, trade by trade: python one_stock.py PANW. Also, for every stock: does riding a medium wave until it breaks beat a fixed 40 sessions?
Ride rule, fixed before the run: enter at the close after the first day of a medium wave (none in the 20 sessions before); leave at the close after the first close under the 50-day average
(over it, for down waves), 250 sessions at most."""
import sys; TK = sys.argv[1]; sys.argv = sys.argv[:1]
src = open("docs/research/code/library_round1.py").read(); exec(src.split("rows, every = [], {}")[0])
import importlib.util as u; sp_ = u.spec_from_file_location("w", "src/barstore/waves.py"); W = u.module_from_spec(sp_); sp_.loader.exec_module(W); pd.set_option("display.width", 220, "display.max_rows", 200)
J, tot = cols.index(TK), []
for n, name, side, sig, hold, stop, target in S:
    z = trades(sig, side, hold, stop, target); a = z[z.j == J]
    if len(a): tot.append((n, name, "buy" if side > 0 else "short", len(a), a.r.mean() * 100, (a.r > 0).mean() * 100, a.spy.mean() * 100, a.ex.mean() * 100, z.r.mean() * 100, z.ex.mean() * 100, a.d.iloc[-1], a.r.iloc[-1] * 100))
print(pd.DataFrame(tot, columns="n strategy side trades avg won vs_spy vs_avg all_avg all_vs_avg last_date last_ret".split()).sort_values("avg", ascending=False).round(1).to_string(index=False))
m = W.measure(c, spy, ("medium", "long")); w = m["medium"]["wave"]; OK = ok.to_numpy(); s50n = s50.to_numpy()
def ride(s, end):
    on = (w == s) & OK; first = on & ~W._was(w == s, 20); first[: np.searchsorted(I, FIRST)] = False; out = []
    for i, j in zip(*np.nonzero(first)):
        if i + 2 >= T: continue
        e = i + 1; last = min(e + (250 if end == "break" else 40), T - 1); p = P[e:last + 1, j]
        if end == "break":
            hit = np.nonzero(s * (p[1:] - s50n[e + 1:last + 1, j]) < 0)[0]; x = min(hit[0] + 2, last - e) if len(hit) else last - e
        else: x = last - e
        done = (end == "break" and len(hit) > 0 and e + hit[0] + 2 <= T - 1) or e + (250 if end == "break" else 40) <= T - 1
        if x < 1 or not np.isfinite(p[: x + 1]).all() or bad[e + 1:e + x + 1, j].any(): continue
        r = p[x] / p[0] - 1; out.append((I[e], j, s * r, s * (r - (A[e + x] / A[e] - 1)), s * (r - (SP[e + x] / SP[e] - 1)), x, float(m["medium"]["z"][i, j]), done))
    return pd.DataFrame(out, columns="d j r ex spy days z done".split())
for s in (1, -1):
    for end in ("40 days", "break"):
        z = ride(s, end); q = z[z.done]; mo = q.groupby(q.d.str[:7]).ex.mean(); a, b_ = q[q.d < CUT], q[q.d >= CUT]
        print("up" if s > 0 else "down", end, "n", len(q), "avg", round(q.r.mean() * 100, 2), "won", round((q.r > 0).mean() * 100), "gain", round(q.r[q.r > 0].mean() * 100, 1), "loss", round(q.r[q.r <= 0].mean() * 100, 1), "days", round(q.days.mean()), "vs spy", round(q.spy.mean() * 100, 2), "vs avg", round(q.ex.mean() * 100, 2), "early/late", round(a.ex.mean() * 100, 2), round(b_.ex.mean() * 100, 2), "t", round(mo.mean() / mo.std() * len(mo) ** .5 / max(1, q.days.mean() / 21) ** .5, 2), "best 5% share", round(q.r.nlargest(len(q) // 20).sum() / q.r.sum(), 1))
        print(z[z.j == J].drop(columns="j").assign(r=lambda x: x.r * 100, ex=lambda x: x.ex * 100, spy=lambda x: x.spy * 100).round(1).to_string(index=False))
k = c[TK]; print("PANW a year", (k.groupby(k.index.str[:4]).last().pct_change() * 100).round(0).to_dict(), round(time.time() - t0), "s")
