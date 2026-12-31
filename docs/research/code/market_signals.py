"""Market-level rules from the 100: does SPY do better or worse over the next 21 sessions when the condition holds? One fixed rule each, two halves of its own history.
t on the difference uses one start day in 21, averaged over the 21 offsets. Written before the first run, 2026-12-30."""
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
b = pd.read_parquet("data/bars.parquet", columns=["ticker", "date", "close"], filters=[("ticker", "==", "SPY")]); b["date"] = b.date.astype(str); p = b.sort_values("date").set_index("date").close; I = p.index
s = pd.read_parquet("data/macro/series.parquet"); s["a"] = s.available.astype(str).str[:10]; s["date"] = s.date.astype(str)
def x(k):
    v = s[s.series == k].sort_values(["a", "date"]).drop_duplicates("a", keep="last").set_index("a").value; return v.reindex(v.index.union(I)).ffill().reindex(I)
br = pd.read_parquet("data/macro/breadth.parquet"); br["date"] = br.date.astype(str); br = br.set_index("date").reindex(I)
vix, low = x("VIX"), lambda v, n=252: v.rolling(n, min_periods=n // 2).rank(pct=True)
R = {"72 Panic easing: VIX was over 30, now 20% under its 10-day high (buy)": ((vix.rolling(10).max() >= 30) & (vix <= .8 * vix.rolling(10).max()), 1), "51 Dealer hedging amplifies moves: GEX in its lowest fifth of the year (avoid)": (low(x("GEX")) <= .2, -1),
     "61 Off-exchange buying: DIX in its highest fifth of the year (buy)": (low(x("DIX")) >= .8, 1), "82 Yield curve inverted, 10-year under 3-month (avoid)": (x("CURVE_10Y3M") < 0, -1),
     "83 Credit disagrees: SPY up over 63 days while the credit spread widened (avoid)": ((p > p.shift(63)) & (x("BAA_SPREAD") > x("BAA_SPREAD").shift(63) + .1), -1), "89 Financial conditions tighter than 63 days ago (avoid)": (x("NFCI") > x("NFCI").shift(63), -1),
     "70 Leveraged funds most short S&P futures in 3 years (buy)": (low(x("COT_ES_LEVFUND_NET"), 756) <= .2, 1), "8 Narrow rally: SPY within 3% of its high, under half of stocks over their 50-day (avoid)": ((p >= .97 * p.rolling(252).max()) & (br.pct_above_50 < .5), -1),
     "56 VIX above its 3-month version (avoid)": (vix > x("VIX3M"), -1), "87 Two-year yield up over 63 days (avoid)": (x("UST2Y") > x("UST2Y").shift(63), -1), "Trend: SPY under its 200-day average (avoid)": (p < p.rolling(200).mean(), -1)}
f = p.shift(-22) / p.shift(-1) - 1; dv = p.pct_change().shift(-22).rolling(21).std() * 252 ** .5; rows = []
for k, (on, side) in R.items():
    known = {"51": "GEX", "61": "DIX", "70": "COT_ES_LEVFUND_NET", "56": "VIX3M"}.get(k.split()[0]); start = x(known).first_valid_index() if known else "1994-01-01"; d = pd.DataFrame({"f": f, "on": on, "v": dv})[lambda z: z.index >= start].dropna(); h = len(d) // 2
    g = lambda z: (z.f[z.on].mean() - z.f[~z.on].mean()) * 100; ts = []
    for o in range(21):
        z = d.iloc[o::21]; a, c = z.f[z.on], z.f[~z.on]
        if len(a) > 3: ts.append((a.mean() - c.mean()) / (a.var() / len(a) + c.var() / len(c)) ** .5)
    rows.append((k, f"{d.on.mean():.0%}", d.f[d.on].mean() * 100, d.f[~d.on].mean() * 100, g(d.iloc[:h]), g(d.iloc[h:]), side * np.mean(ts), d.v[d.on].mean() * 100, d.v[~d.on].mean() * 100, bool(on.iloc[-1]), start[:4]))
pd.set_option("display.width", 250, "display.max_colwidth", 95); print(pd.DataFrame(rows, columns="rule on ret_on ret_off diff1 diff2 t vol_on vol_off now since".split()).round(2).to_string(index=False))
