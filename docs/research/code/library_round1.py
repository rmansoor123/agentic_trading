"""Round 1 of the 100-strategy library: one fixed rule each, buys and shorts, all measured the same way. Rules and pass mark were committed before the first run.
Every trade: decided on a close, entered at the NEXT close, left at a close. Stocks at $5+ with $20M+ a day. One trade a stock at a time.
Excess = the trade's return less the average eligible stock over the same days (sign turned for shorts). t is on monthly averages, divided by sqrt(hold / 21) for longer holds.
Pass: excess > 0 in 2014-2020 AND 2021-2026, t >= 3 over both. Promising: > 0 in both, t >= 2. Shorts must also make money outright to be traded alone.
2003-2013 is not read here; it is the final exam for what passes (`python library_round1.py 2003`)."""
import sys, time, numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore"); sys.path[:0] = ["src"]
from barstore.lab import fast_bars
EXAM = len(sys.argv) > 1 and sys.argv[1] == "2003"
FROM, TO, CUT = ("2002-01-01", "2014-06-30", "2009-01-01") if EXAM else ("2012-06-01", "2026-12-30", "2021-01-01")
FIRST = "2003-01-01" if EXAM else "2014-01-01"; LAST = "2013-12-31" if EXAM else "2026-12-31"
t0 = time.time()
sec = pd.read_parquet("data/securities.parquet").drop_duplicates("ticker").set_index("ticker"); common = sec.index[sec.type.eq("common")]
b = pd.read_parquet("data/bars.parquet", columns=["ticker", "date"], filters=[("ticker", "==", "SPY")]); days = sorted(d for d in b.date.astype(str) if FROM <= d <= TO)
w = fast_bars.tables("data", [*common, "SPY"], days[0], days[-1], days, true_dividends=True)
real = w["volume"] > 0; C0 = w["close"].where(real); spy = C0["SPY"].ffill(); dv = (w["raw_close"] * w["volume"]).rolling(20, min_periods=15).median()
cols = [t for t in C0 if t != "SPY" and (dv[t] > 2e7).any()]
c = C0[cols].ffill(limit=3); h, l, raw, v = (w[k][cols].where(real[cols]) for k in ("high", "low", "raw_close", "volume")); ok = ((raw > 5) & (dv[cols] > 2e7) & c.shift(252).notna())
ind = sec.industry.reindex(cols).fillna("").to_numpy(); del w
r1 = c.pct_change(fill_method=None); r1 = r1.where(r1.abs() < 1.5); T, NC = c.shape; idx = c.index
sma = lambda n: c.rolling(n).mean(); hi = lambda n: c.rolling(n).max(); lo = lambda n: c.rolling(n).min(); ret = lambda n: c / c.shift(n) - 1
vr = v / v.rolling(50, min_periods=30).mean(); s20, s50, s200 = sma(20), sma(50), sma(200); sd20 = c.rolling(20).std(); ema20 = c.ewm(span=20, min_periods=20).mean()
tr = np.maximum(h - l, np.maximum((h - c.shift()).abs(), (l - c.shift()).abs())); W = lambda x: x.ewm(alpha=1 / 14, min_periods=14).mean(); atr = W(tr)
up, dn = h.diff(), -l.diff(); pdi, mdi = W(up.where((up > dn) & (up > 0), 0.0)) / atr, W(dn.where((dn > up) & (dn > 0), 0.0)) / atr; adx = W((pdi - mdi).abs() / (pdi + mdi)) * 100
rank = lambda x: x.where(ok).rank(axis=1, pct=True)
def by_group(x):                                        # industry mean of a table, spread back to its stocks (5+ members)
    g = pd.Series(ind, index=cols); g = g[g != ""]; m = x[g.index].where(ok[g.index]); s = m.T.groupby(g).agg(["mean", "count"]) if False else None
    mean, n = m.T.groupby(g).mean().T, m.T.groupby(g).count().T; return mean.where(n >= 5).reindex(columns=ind).set_axis(cols, axis=1)
month = pd.Series(idx).str[:7]; mend = (month != month.shift(-1)).to_numpy().copy(); mend[-1] = False
monthly = lambda x: x.where(np.repeat(mend[:, None], NC, 1), False)
# --- company figures, each from the session after it was filed
q = pd.read_parquet("data/fundamentals/quarters.parquet"); q = q[q.ticker.isin(cols) & q.filed.notna()].copy(); q["filed"] = q.filed.astype(str).str[:10]
q = q.sort_values(["ticker", "quarter"]).drop_duplicates(["ticker", "quarter"], keep="last"); g = q.groupby("ticker"); ttm = lambda k: g[k].transform(lambda x: x.rolling(4).sum())
for k in ("gross_profit", "net_income", "free_cash", "operating_income", "revenue"): q["t_" + k] = ttm(k)
q["gpa"] = q.t_gross_profit / q.assets.where(q.assets > 0); q["rev_g"] = q.t_revenue / q.groupby("ticker").t_revenue.shift(4) - 1; q["ni_g"] = q.t_net_income - q.groupby("ticker").t_net_income.shift(4)
q["turn"] = ((q.t_operating_income > 0) & (q.groupby("ticker").t_operating_income.shift(1) <= 0) & (q.groupby("ticker").t_operating_income.shift(4) < 0)).astype(float); q["fall"] = ((q.t_operating_income < 0) & (q.groupby("ticker").t_operating_income.shift(1) >= 0)).astype(float)
q["sh_g"] = (q.shares / g.shares.shift(4) - 1).where(lambda x: x.abs() < 0.6); q["d"] = np.searchsorted(np.array(idx), q.filed, side="right"); q = q[(q.d < T) & (q.filed >= FROM)]
Q = q.sort_values(["d", "quarter"]).drop_duplicates(["d", "ticker"], keep="last")
fund = lambda k, lim=100: Q.pivot(index="d", columns="ticker", values=k).reindex(range(T)).ffill(limit=lim).reindex(columns=cols).set_axis(idx)
shares = fund("shares"); cap = (shares * raw).where(lambda x: x > 0)
# --- earnings: the reaction day is the report day (before the open) or the next (after the close)
e = pd.read_parquet("data/earnings.parquet"); e = e[e.ticker.isin(cols) & e.actual.notna() & e.estimate.notna()].copy(); rd = e.report_date.astype(str).str[:10]; late = ~e.timing.astype(str).str.contains("before", case=False)
e["d"] = np.where(late, np.searchsorted(np.array(idx), rd, side="right"), np.searchsorted(np.array(idx), rd, side="left")); e = e[(e.d < T) & (rd >= FROM)]; pos = {t: i for i, t in enumerate(cols)}
beat, near = np.zeros((T, NC)), np.zeros((T, NC), bool); ej = e.ticker.map(pos).to_numpy(); beat[e.d, ej] = np.sign(e.actual - e.estimate); near[e.d, ej] = True; beat, near = pd.DataFrame(beat, idx, cols), pd.DataFrame(near, idx, cols)
recent = lambda n: near.rolling(n, min_periods=1).max().astype(bool)
rx = c / c.shift(1) - 1; good = (beat > 0) & (rx >= .05) & (vr >= 2); poor = (beat < 0) & (rx <= -.05) & (vr >= 2)
S = []                                                  # number, name, side, signal, hold, stop level or None, target in multiples of the risk or None
def add(n, name, side, sig, hold, stop=None, target=None): S.append((n, name, side, (sig.fillna(False) & ok).to_numpy(bool), hold, None if stop is None else stop.to_numpy(float), target))
calm = v.rolling(3).mean() < v.rolling(20).mean()
add(25, "Trend pullback, your rules", 1, (c > s200) & (s50 > s200) & (adx > 25) & (l.rolling(3).min() <= ema20 * 1.01) & calm.shift(1, fill_value=False) & (c > h.shift(1)) & (v > v.shift(1)), 20, lo(10), 2)
add(25, "Trend pullback, your rules", -1, (c < s200) & (s50 < s200) & (adx > 25) & (h.rolling(3).max() >= ema20 * .99) & calm.shift(1, fill_value=False) & (c < l.shift(1)) & (v > v.shift(1)), 20, hi(10), 2)
bw = (4 * sd20 / s20); tight = bw.rolling(252, min_periods=200).rank(pct=True).rolling(5).min() <= .2; squeeze = tight & (bw.rolling(3).mean() < bw.shift(20))
add(20, "Breakout from quiet trading", 1, squeeze & (c > hi(20).shift(1)) & (vr >= 1.5) & (c > s200), 20, s20); add(20, "Breakout from quiet trading", -1, squeeze & (c < lo(20).shift(1)) & (vr >= 1.5) & (c < s200), 20, s20)
H, L_ = hi(50).shift(11), lo(50).shift(11); broke = (hi(10) > H * 1.02); fell = (lo(10) < L_ * .98)
add(27, "Breakout and retest", 1, broke & (lo(3) <= H * 1.02) & (lo(3) >= H * .97) & (c > c.shift(1)) & (c > H) & (c > s200), 20, H * .95); add(27, "Breakout and retest", -1, fell & (hi(3) >= L_ * .98) & (hi(3) <= L_ * 1.03) & (c < c.shift(1)) & (c < L_) & (c < s200), 20, L_ * 1.05)
z = (c - s20) / sd20; quiet = (adx < 20) & ~recent(6)
add(26, "Mean reversion in sideways stocks", 1, quiet & (z.shift(1) <= -2) & (c > c.shift(1)), 10); add(26, "Mean reversion in sideways stocks", -1, quiet & (z.shift(1) >= 2) & (c < c.shift(1)), 10)
add(28, "Earnings drift with follow-through", 1, good.shift(3, fill_value=False) & (c >= c.shift(3)), 42); add(28, "Earnings drift with follow-through", -1, poor.shift(3, fill_value=False) & (c <= c.shift(3)), 42)
gs, ps = (by_group(x.astype(float).rolling(15, min_periods=1).max()) * by_group(ok.astype(float) * 0 + 1).where(lambda x: x > 0) for x in (good, poor)); size = pd.Series(ind).map(pd.Series(ind).value_counts()).to_numpy(); cnt = by_group(ok.astype(float)); 
add(28.5, "Industry earnings wave", 1, good & (gs >= .15) & (gs * size >= 2), 21); add(28.5, "Industry earnings wave", -1, poor & (ps >= .15) & (ps * size >= 2), 21)
add(78, "Expectations mismatch", 1, (beat < 0) & (rx >= .04) & (vr >= 1.5), 21); add(78, "Expectations mismatch", -1, (beat > 0) & (rx <= -.04) & (vr >= 1.5), 21)
own = r1 - by_group(r1); res = own.rolling(231, min_periods=200).sum().shift(21) / own.rolling(231, min_periods=200).std().shift(21); R = rank(res)
add(95, "Residual momentum", 1, monthly(R >= .9), 21); add(95, "Residual momentum", -1, monthly(R <= .1), 21)
g6 = by_group(ret(126)); G6, M6 = rank(g6), rank(ret(126) - g6); add(22, "Leaders in the leading industries", 1, monthly((G6 >= .8) & (M6 >= .8)), 21); add(22, "Leaders in the leading industries", -1, monthly((G6 <= .2) & (M6 <= .2)), 21)
mom = rank(c.shift(21) / c.shift(252) - 1); gpa = rank(fund("gpa")); add(37, "Quality plus momentum", 1, monthly((gpa >= .7) & (mom >= .7)), 21); add(37, "Quality plus momentum", -1, monthly((gpa <= .3) & (mom <= .3)), 21)
fy = rank(fund("t_free_cash") / cap); ey = fund("t_net_income") / cap; add(36, "Value: cash flow against price", 1, monthly(fy >= .8), 63); add(36, "Value: cash flow against price", -1, monthly(fy <= .1), 63)
rg = fund("rev_g"); add(38, "Growth at a fair price", 1, monthly((rg >= .15) & (fund("ni_g") > 0) & (rank(ey) >= .5)), 63); add(38, "Growth at a fair price", -1, monthly((rg <= 0) & (fund("ni_g") < 0) & (rank(ey) <= .3)), 63)
add(35, "Turnaround", 1, (fund("turn", 5) == 1) & (c > s200), 63); add(35, "Turnaround", -1, (fund("fall", 5) == 1) & (c < s200), 63)
sg = fund("sh_g"); add(64, "Buybacks against share sales", 1, monthly(sg <= -.03), 63); add(64, "Buybacks against share sales", -1, monthly(sg >= .1), 63)
weak = pd.Series(np.repeat((spy / spy.shift(21) - 1 < 0).to_numpy()[:, None], NC, 1).tolist(), idx) if False else pd.DataFrame(np.repeat((spy / spy.shift(21) - 1 < 0).to_numpy()[:, None], NC, 1), idx, cols)
rs = rank(ret(21)); add(14, "Strength in a weak market", 1, monthly(weak & (c >= hi(252) * .95) & (rs >= .8)), 42); add(14, "Weakness in a strong market", -1, monthly(~weak & (c <= lo(252) * 1.05) & (rs <= .2)), 42)
add(66, "Crowded winner breaks down", -1, (rank(ret(252)).shift(5) >= .9) & (c < s50) & (c.shift(1) >= s50.shift(1)) & (vr >= 1.5), 21)
add(69, "Forced selling, then a turn", 1, (ret(5).shift(1) <= -.2) & (vr.rolling(5).max() >= 3) & ~recent(8) & (c > c.shift(1)), 10); add(73, "Euphoria breaks", -1, (ret(21).rolling(10).max() >= .5) & (c < lo(10).shift(1)), 21)
pv, d_ = (raw * 0 + c) * v, near.astype(int).cumsum(); cpv, cv = pv.fillna(0).cumsum(), v.fillna(0).cumsum(); at = lambda x: x.shift(1).where(near).ffill(); av = (cpv - at(cpv)) / (cv - at(cv)); un = (c < av).rolling(10).min().shift(1) == 1; ov = (c > av).rolling(10).min().shift(1) == 1
add(44, "Back across the average price since earnings", 1, un & (c > av) & (vr >= 1.2), 21); add(44, "Back across the average price since earnings", -1, ov & (c < av) & (vr >= 1.2), 21)
if not EXAM:
    i = pd.read_parquet("data/insider.parquet", columns=["ticker", "filing_date", "owner_cik", "code", "shares", "price"], filters=[("code", "==", "P")]); i = i[i.ticker.isin(cols) & i.filing_date.notna() & (i.shares * i.price >= 25e3)]; i["d"] = np.searchsorted(np.array(idx), i.filing_date.astype(str).str[:10], side="right"); i = i[i.d < T]; own3 = np.zeros((T, NC), bool)
    for t, x in i.sort_values("d").groupby("ticker"):
        D, O = x.d.to_numpy(), x.owner_cik.to_numpy()
        for k in range(len(D)):
            if len(set(O[(D <= D[k]) & (D > D[k] - 21)])) >= 3: own3[D[k], pos[t]] = True
    add(63, "Three or more insiders buying", 1, pd.DataFrame(own3, idx, cols), 63)
    si = pd.read_parquet("data/flow/short_interest.parquet", columns=["ticker", "available_from", "short_interest"]); si = si[si.ticker.isin(cols) & si.available_from.notna()]; si["d"] = np.searchsorted(np.array(idx), si.available_from.astype(str).str[:10], side="left"); si = si[si.d < T].drop_duplicates(["d", "ticker"], keep="last")
    sp = si.pivot(index="d", columns="ticker", values="short_interest").reindex(range(T)).ffill(limit=15).reindex(columns=cols).set_axis(idx) / shares; add(65, "Short squeeze", 1, (sp >= .15) & (sp < 1) & (c > hi(20).shift(1)) & (vr >= 2), 10); add(65, "Heavily shorted and falling", -1, monthly((sp >= .15) & (sp < 1) & (c < s50) & (c < s200)), 21)
    se = pd.read_parquet("data/sentiment.parquet"); se = se[se.ticker.isin(cols)]; se["d"] = np.searchsorted(np.array(idx), se.date.astype(str).str[:10], side="right") - 1; se = se[(se.d >= 0) & (se.d < T)]; tone = se.groupby(["d", "ticker"]).tone.mean().unstack().reindex(range(T)).reindex(columns=cols).set_axis(idx)
    dt = rank(tone.rolling(21, min_periods=5).mean() - tone.rolling(126, min_periods=30).mean()); add(71, "News tone against price", 1, monthly((dt >= .8) & (rank(ret(21)) <= .3)), 21); add(71, "News tone against price", -1, monthly((dt <= .2) & (rank(ret(21)) >= .7)), 21)
if EXAM: S = [x for x in S if (x[0], x[2]) in ((22, 1), (14, -1))]          # only the two promising price rules sit the exam; nothing else is looked at
print("signals", len(S), round(time.time() - t0), "s", c.shape, flush=True)
P, A, SP = c.to_numpy(), np.nancumprod(1 + r1.where(ok.shift(1, fill_value=False)).mean(axis=1).fillna(0).to_numpy()), spy.to_numpy(); bad = ((c / c.shift(1) - 1).abs() >= 1.5).to_numpy(); bull = (spy > spy.rolling(200).mean()).to_numpy(); I = np.array(idx)
def trades(sig, side, hold, stop, target):
    sig = sig.copy(); sig[: np.searchsorted(I, FIRST)] = False; sig[np.searchsorted(I, LAST, side="right"):] = False; sig[max(T - hold - 2, 0):] = False; j, i = np.nonzero(sig.T); keep = np.zeros(len(i), bool); lj, li = -1, -10**9
    for k in range(len(i)):
        if j[k] != lj or i[k] > li + hold: keep[k] = True; lj, li = j[k], i[k]
    i, j = i[keep], j[keep]; path = P[(i + 1)[:, None] + np.arange(hold + 1), j[:, None]]; good_ = np.isfinite(path).all(1) & ~np.array([bad[a + 1:a + hold + 2, b_].any() for a, b_ in zip(i, j)], bool) if len(i) else np.zeros(0, bool); i, j, path = i[good_], j[good_], path[good_]
    x = np.full(len(i), hold)
    if stop is not None and len(i):
        lv = stop[i, j]; risk = side * (path[:, 0] - lv); fine = risk > 0; i, j, path, lv, risk, x = i[fine], j[fine], path[fine], lv[fine], risk[fine], x[fine]; hit = side * (path[:, 1:] - lv[:, None]) <= 0
        if target: hit |= side * (path[:, 1:] - path[:, :1]) >= target * risk[:, None]
        x = np.where(hit.any(1), hit.argmax(1) + 1, hold)
    r = path[np.arange(len(i)), x] / path[:, 0] - 1; en = i + 1
    return pd.DataFrame({"d": I[i], "j": j, "r": side * r, "ex": side * (r - (A[en + x] / A[en] - 1)), "spy": side * (r - (SP[en + x] / SP[en] - 1)), "days": x, "bull": bull[i]})
def tstat(z, hold):
    m = z.groupby(z.d.str[:7]).ex.mean(); return m.mean() / (m.std() / len(m) ** .5) / max(1, hold / 21) ** .5 if len(m) > 12 else np.nan
rows, every = [], {}
for n, name, side, sig, hold, stop, target in S:
    z = trades(sig, side, hold, stop, target)
    if len(z) < 50: print("too few", name, side, len(z)); continue
    a, b_ = z[z.d < CUT], z[z.d >= CUT]; won = z.r > 0; m = z.groupby(z.d.str[:7]).r.mean(); yr = z.groupby(z.d.str[:4]).ex.mean(); every[(n, side)] = z
    rows.append({"n": n, "strategy": name, "side": "buy" if side > 0 else "short", "trades": len(z), "avg": z.r.mean() * 100, "win": won.mean() * 100, "avg_win": z.r[won].mean() * 100, "avg_loss": z.r[~won].mean() * 100, "pf": z.r[won].sum() / -z.r[~won].sum(), "vs_spy": z.spy.mean() * 100, "ex": z.ex.mean() * 100,
                 "ex_early": a.ex.mean() * 100, "ex_late": b_.ex.mean() * 100, "t": tstat(z, hold), "years+": (yr > 0).mean() * 100, "ex_bull": z.ex[z.bull].mean() * 100, "ex_bear": z.ex[~z.bull].mean() * 100, "late_avg": b_.r.mean() * 100, "days": z.days.mean(), "worst_month": m[z.groupby(z.d.str[:7]).size() >= 5].min() * 100, "hold": hold})
D = pd.DataFrame(rows); both = (D.ex_early > 0) & (D.ex_late > 0); late_only = D.ex_early.isna() & (D.ex_late > 0); D["grade"] = np.where((both) & (D.t >= 3), "PASS", np.where((both | late_only) & (D.t >= 2), "promising", "no edge"))
pd.set_option("display.width", 300, "display.max_columns", 40, "display.max_rows", 99); print(D.sort_values("t", ascending=False).round(2).to_string(index=False)); print(round(time.time() - t0), "s")
D.to_parquet(f"{'/private/tmp/claude-501/s/872523850418/scratchpad'}/round1{'_exam' if EXAM else ''}.parquet")
if len(sys.argv) > 1:                                   # the two leaders: what a month looked like, equal money in every trade opened that month
    for k in ((22, 1), (14, -1)):
        z = every[k]; m = z.groupby(z.d.str[:7]).agg(r=("r", "mean"), ex=("ex", "mean"), spy=("spy", "mean"), n=("r", "size")); print(k, "months", len(m), "up", round((m.r > 0).mean(), 2), "ahead of average", round((m.ex > 0).mean(), 2), "stocks", int(m.n.median()), "worst", m.r.nsmallest(3).round(3).to_dict(), "best", m.r.nlargest(3).round(3).to_dict())
        print(z.groupby(z.d.str[:4])[["r", "ex"]].mean().mul(100).round(1).T.to_string())
