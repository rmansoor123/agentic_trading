"""Every strategy of the user's notes that stored daily data can run, as one fixed rule each: the same code measures the past and finds today's stocks. Measuring is in measure.py.
The `batch_*` rules are those of docs/research/code/library_round1.py, unchanged. The numbers in NEW are hypotheses: rules only, written 2026-12-30, run once and set aside (see DECISIONS), left out of every record and list until the user decides to test them.
Stocks at $5+ with $20M+ traded a day. HOW holds each rule in words."""
from __future__ import annotations

import os
from functools import cached_property
from types import SimpleNamespace

import numpy as np
import pandas as pd

from barstore.lab.testset import believable_reports, estimated, public_day
from barstore.lab import fast_bars
from barstore.system.measure import Ruler

FROM = "2012-06-01"
ASSETS = ("SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "LQD", "HYG", "GLD", "SLV", "USO", "UNG", "DBC")
RISKY, SAFE = ("SPY", "QQQ", "IWM", "EFA", "EEM"), ("TLT", "IEF", "LQD", "GLD")
COUNTRIES = tuple("EWJ EWG EWU EWC EWA EWH EWT EWY EWZ EWW EWI EWP EWQ EWL EWS EWD FXI INDA EZA TUR EPOL".split())
COMMODITY = {**dict.fromkeys(("Oil & Gas E&P", "Oil & Gas Integrated", "Oil & Gas Equipment & Services", "Oil & Gas Drilling"), "USO"), "Gold": "GLD", "Silver": "SLV", "Other Precious Metals & Mining": "SLV", "Copper": "CPER"}

# number: (buy rule, short rule), as run
HOW = {
    14: ("At month end, when the S&P fell over the month: within 5% of its 52-week high and in the top fifth for the month. Hold 42 days.", "At month end, when the S&P rose over the month: within 5% of its 52-week low and in the bottom fifth. Hold 42 days."),
    18: ("Closes above its highest close of 60 days on twice normal volume. Hold 20 days, out 5% under the old high.", "Closes below its lowest close of 60 days on twice normal volume. Hold 20 days, out 5% above the old low."),
    20: ("Bands in the tightest fifth of the year, then a 20-day closing high on 1.5 times normal volume, above the 200-day average. Out under the 20-day average or after 20 days.", "The same squeeze, then a 20-day closing low on 1.5 times volume, below the 200-day average. Out above the 20-day average or after 20 days."),
    21: ("First 52-week closing high in 20 days. Hold 63 days.", "First 52-week closing low in 20 days. Hold 63 days."),
    22: ("At month end: industry in the top fifth over six months, stock in the top fifth against its own industry. Hold 21 days.", "At month end: industry and stock both in the bottom fifth. Hold 21 days."),
    23: ("At month end: top tenth over 12 months, leaving out the last one. Hold 21 days.", "At month end: bottom tenth. Hold 21 days."),
    24: ("Fourteen funds, at month end: above its price of 1, 3 and 12 months ago. Hold 21 days.", "Below all three. Hold 21 days."),
    25: ("Uptrend (price and 50-day over the 200-day average, ADX over 25), a dip to the 20-day average on lighter volume, then a close above yesterday's high on more volume. Stop at the 10-day low, target twice the risk, 20 days at most.", "The mirror image in a downtrend. Stop at the 10-day high."),
    26: ("ADX under 20, two deviations under the 20-day average, then an up day, no earnings within six days. Hold 10 days.", "Two deviations over the average, then a down day. Hold 10 days."),
    27: ("Broke its 50-day high by 2% within ten days, came back to it and turned up, above the 200-day average. Out 5% under the level or after 20 days.", "The mirror image under a 50-day low. Out 5% above the level or after 20 days."),
    28: ("Beat the estimate, rose 5% on double volume, and still holds that price three days later. Hold 42 days.", "Missed, fell 5% on double volume, and is no higher three days later. Hold 42 days."),
    29: ("RSI (14 days) climbs back above 30. Hold 10 days.", "RSI falls back under 70. Hold 10 days."),
    30: ("Its closest partner in the industry (highest correlation over a year, 0.7 or more, chosen at month end) has pulled two deviations ahead of it, measured on 60 days. No earnings within six days. Hold 20 days.", "It has pulled two deviations ahead of its partner. Hold 20 days."),
    31: ("Fourteen funds, at month end: above a 200-day average. Hold 21 days.", "Below its 200-day average. Hold 21 days."),
    33: ("At month end: every stock of the industries in the top fifth over six months. Hold 21 days.", "Every stock of the industries in the bottom fifth. Hold 21 days."),
    35: ("Yearly operating profit turns positive after a loss a year earlier, price over its 200-day average. Hold 63 days.", "Yearly operating profit turns negative, price under its 200-day average. Hold 63 days."),
    36: ("At month end: top fifth on yearly free cash flow against market value. Hold 63 days.", "Bottom tenth. Hold 63 days."),
    37: ("At month end: top 30% on gross profit against assets and on 12-month return. Hold 21 days.", "Bottom 30% on both. Hold 21 days."),
    38: ("At month end: sales up 15% or more, profit up, and cheaper than the middle stock on earnings. Hold 63 days.", "Sales and profit falling, and among the dearest 30%. Hold 63 days."),
    42: ("Closes above the zone where 70% of 120 days' trading took place, on 1.5 times volume, above the 200-day average. Out 3% back inside, or after 20 days.", "Closes below that zone on 1.5 times volume, under the 200-day average. Out 3% back inside, or after 20 days."),
    43: ("ADX under 20, below the 70% zone, then an up day, no earnings within six days. Out at the most-traded price or after 10 days.", "Above the zone, then a down day. Out at the most-traded price or after 10 days."),
    44: ("Back over the average price paid since the last earnings, after ten days under it, on 1.2 times volume. Hold 21 days.", "Back under it after ten days above, on 1.2 times volume. Hold 21 days."),
    48: ("Rises into a price zone that saw under a quarter of normal trading in 120 days, on 1.5 times volume. Hold 10 days.", "Falls into such a zone on 1.5 times volume. Hold 10 days."),
    49: ("First return, after five days or more above, to the price where a rise of 1.5 normal days on double volume began (within 60 days), closing at or above it. Out under that day's zone, or after 20 days.", "First return to the price where such a fall began, closing at or under it. Out above the zone, or after 20 days."),
    63: ("Three or more insiders bought $25,000 or more each within 21 days. Hold 63 days.", ""),
    64: ("At month end: share count down 3% or more in a year. Hold 63 days.", "Share count up 10% or more. Hold 63 days."),
    65: ("15% or more of the shares sold short, then a 20-day closing high on double volume. Hold 10 days.", "At month end: 15% or more sold short, below its 50- and 200-day averages. Hold 21 days."),
    66: ("", "Top tenth over the year, falls through its 50-day average on 1.5 times volume. Hold 21 days."),
    69: ("Down 20% in five days on triple volume, no earnings within eight days, then an up day. Hold 10 days.", ""),
    71: ("At month end: news tone improved most (top fifth) while the price is in the bottom 30% for the month. Hold 21 days.", "Tone worsened most while the price is in the top 30%. Hold 21 days."),
    73: ("", "Up 50% in a month within the last ten days, then a 10-day closing low. Hold 21 days."),
    74: ("Fell 10% or more in a day with no earnings. Hold 21 days.", "Rose 10% or more in a day with no earnings. Hold 21 days. The Jump fade leads also need that no news was found."),
    76: ("At month end: industry in the top fifth for growth in news stories and for its three-month return, stock itself up. Hold 21 days.", "Industry in the top fifth for growth in stories and the bottom fifth for return, stock itself down. Hold 21 days."),
    78: ("Missed the estimate but rose 4% on 1.5 times volume. Hold 21 days.", "Beat but fell 4% on 1.5 times volume. Hold 21 days."),
    80: ("At month end: holders sit on the largest gains (top tenth, against the average price paid, worked out from share turnover). Hold 21 days.", "Holders sit on the largest losses (bottom tenth). Hold 21 days."),
    81: ("At month end, when the 10-year yield moved 0.30 points or more in three months: the tenth of stocks that gain most from that direction. Hold 21 days.", "The tenth that loses most from it. Hold 21 days."),
    84: ("At month end, when the dollar index moved 3% or more in three months: the tenth that gains most from that direction. Hold 21 days.", "The tenth that loses most. Hold 21 days."),
    85: ("Its commodity rose 5% or more in 21 days and the producer lags its usual response by one deviation. Hold 21 days.", "Its commodity fell 5% or more and the producer is one deviation ahead of its usual response. Hold 21 days."),
    86: ("At month end, when expected inflation moved 0.15 points or more in three months: the tenth that gains most from that direction. Hold 21 days.", "The tenth that loses most. Hold 21 days."),
    88: ("The S&P rose 2% or more in five days: the three country funds furthest behind their usual response. Hold 5 days.", "The S&P fell 2% or more: the three furthest ahead of their usual response. Hold 5 days."),
    90: ("At month end. Appetite for risk is on when risky company bonds lead safe ones over 100 days and the S&P is above its 200-day average: then stock funds, otherwise long bonds, company bonds and gold. Hold 21 days.", "The other basket. Hold 21 days."),
    93: ("A filing shows debt down 10% or more in a year and the operating margin up 2 points from under 5%, price over its 200-day average. Hold 63 days.", "Debt up 25% or more and margin down 2 points, price under its 200-day average. Hold 63 days."),
    95: ("At month end: top tenth for steady gains beyond its own industry over a year, leaving out the last month. Hold 21 days.", "Bottom tenth. Hold 21 days."),
    96: ("At month end, take the style that worked best over six months (momentum, value, quality, calm or small): its top tenth of stocks. Hold 21 days.", "The bottom tenth on that style. Hold 21 days."),
    103: ("A beat with a 5% rise on double volume, when 15% of its industry, and at least two companies, did the same within 15 days. Hold 21 days.", "The mirror image with misses. Hold 21 days."),
}
NEW = (18, 21, 23, 24, 29, 30, 31, 33, 42, 43, 48, 49, 74, 76, 80, 81, 84, 85, 86, 88, 90, 93, 96)


class Data:
    """The tables every rule reads. `next_day`: the session after the last one, so that a month's last close counts as such on the day itself."""

    def __init__(self, data_dir: str, start: str = FROM, end: str | None = None, next_day: str | None = None, as_first_tested: bool = False, known_dates_only: bool = False):
        self.read = rd = lambda n, **k: pd.read_parquet(os.path.join(data_dir, n), **k)
        self.known_dates_only = known_dates_only           # leave out statements whose filing day is an estimate
        self.as_first_tested = as_first_tested             # the vendor's dates as they are, only to repeat round 1: 1 in 8 filings is dated the last day of its quarter
        sec = rd("securities.parquet").drop_duplicates("ticker").set_index("ticker")
        d = rd("bars.parquet", columns=["ticker", "date"], filters=[("ticker", "==", "SPY")]).date.astype(str)
        days = sorted(x for x in d if start <= x <= (end or "9999"))
        self.start, funds = start, sorted({*ASSETS, *COUNTRIES, *COMMODITY.values()})
        w = fast_bars.tables(data_dir, [*sec.index[sec.type.eq("common")], *funds], days[0], days[-1], days, true_dividends=True)
        real = w["volume"] > 0
        C0 = w["close"].where(real)
        self.spy = C0["SPY"].ffill()
        self.funds = C0[[t for t in funds if t in C0]].ffill(limit=3)
        dv = (w["raw_close"] * w["volume"]).rolling(20, min_periods=15).median()
        self.spy_bars = {k: w[k][["SPY"]].ffill().to_numpy() for k in ("open", "high", "low", "close")}
        self.cols = cols = [t for t in C0 if t not in self.funds and (dv[t] > 2e7).any()]
        self.c = c = C0[cols].ffill(limit=3)
        self.h, self.l, self.raw, self.v, self.sold = (w[k][cols].where(real[cols]) for k in ("high", "low", "raw_close", "volume_even", "volume"))      # v: in today's shares, to compare days; sold: as traded, for dollars
        self.ahead = w["ahead"][cols].ffill().bfill()
        self.o, self.dv = w["open"][cols].where(real[cols]), dv[cols]
        self.ok = (self.raw > 5) & (dv[cols] > 2e7) & c.shift(252).notna()
        self.ind = sec.industry.reindex(cols).fillna("").to_numpy()
        self.ind_sector = sec.sector.reindex(cols).fillna("").to_numpy()
        r1 = c.pct_change(fill_method=None)
        self.r1, self.idx, self.I = r1.where(r1.abs() < 1.5), c.index, np.array(c.index)
        self.T, self.N = c.shape
        self.pos = {t: i for i, t in enumerate(cols)}
        month = pd.Series(self.idx).str[:7]
        self.mend = (month != month.shift(-1)).to_numpy().copy()
        self.mend[-1] = bool(next_day) and next_day[:7] != self.I[-1][:7]
        self._rulers: dict = {}
        self.data_dir = data_dir

    def ruler(self, s) -> Ruler:
        w = s.world
        key = w.key if w else ""
        if key not in self._rulers:
            self._rulers[key] = Ruler(w.c, w.ok, self.spy, self.mend) if w else Ruler(self.c, self.ok, self.spy, self.mend)
        return self._rulers[key]

    @cached_property
    def lost(self) -> np.ndarray:
        """Per stock: its prices stop and nothing proves that the company left (lab/endings.py)."""
        from barstore.lab import endings
        return endings.lost(self.data_dir, self.cols)

    @cached_property
    def doubted(self) -> np.ndarray:
        """doubted[k]: doubtful price days of each stock before session k (lab/doubts.py); None when the folder has no such list."""
        f = os.path.join(self.data_dir, "doubts.parquet")
        if not os.path.exists(f):
            return None
        z = self.read("doubts.parquet")
        at = pd.Index(self.I).get_indexer(z["date"])
        z, at = z[(at >= 0) & z["ticker"].isin(self.pos) & z["doubt"]], at[(at >= 0) & z["ticker"].isin(self.pos) & z["doubt"]]
        bad = np.zeros((self.T + 1, self.N), np.int32)
        bad[at + 1, z["ticker"].map(self.pos).to_numpy()] = 1
        return bad.cumsum(0)

    def frame(self, a):
        return pd.DataFrame(a, self.idx, self.cols)

    def monthly(self, x):
        return x.where(np.repeat(self.mend[:, None], x.shape[1], 1), False)

    def rank(self, x):
        return x.where(self.ok).rank(axis=1, pct=True)

    def by_group(self, x):
        """The industry's average (5+ eligible stocks), spread back to its stocks."""
        g = pd.Series(self.ind, index=self.cols)
        g = g[g != ""]
        m = x[g.index].where(self.ok[g.index])
        mean, n = m.T.groupby(g).mean().T, m.T.groupby(g).count().T
        return mean.where(n >= 5).reindex(columns=self.ind).set_axis(self.cols, axis=1)

    def ret(self, n): return self.c / self.c.shift(n) - 1
    def hi(self, n): return self.c.rolling(n).max()
    def lo(self, n): return self.c.rolling(n).min()

    @cached_property
    def s20(self): return self.c.rolling(20).mean()
    @cached_property
    def s50(self): return self.c.rolling(50).mean()
    @cached_property
    def s200(self): return self.c.rolling(200).mean()
    @cached_property
    def sd20(self): return self.c.rolling(20).std()
    @cached_property
    def vr(self): return self.v / self.v.rolling(50, min_periods=30).mean()

    @cached_property
    def _adx(self):
        c, h, l = self.c, self.h, self.l
        tr = np.maximum(h - l, np.maximum((h - c.shift()).abs(), (l - c.shift()).abs()))
        W = lambda x: x.ewm(alpha=1 / 14, min_periods=14).mean()
        atr, up, dn = W(tr), h.diff(), -l.diff()
        p, m = W(up.where((up > dn) & (up > 0), 0.0)) / atr, W(dn.where((dn > up) & (dn > 0), 0.0)) / atr
        return atr, W((p - m).abs() / (p + m)) * 100

    @property
    def atr(self): return self._adx[0]
    @property
    def adx(self): return self._adx[1]

    @cached_property
    def _earn(self):
        e = self.read("earnings.parquet")
        e = e[e.ticker.isin(self.cols) & e.actual.notna() & e.estimate.notna()].copy()
        if not self.as_first_tested:
            e = e[believable_reports(e)]
        rd = e.report_date.astype(str).str[:10]
        late = ~e.timing.astype(str).str.contains("before", case=False)
        e["d"] = np.where(late, np.searchsorted(self.I, rd, side="right"), np.searchsorted(self.I, rd, side="left"))
        e = e[(e.d < self.T) & (rd >= self.start)]
        beat, near = np.zeros((self.T, self.N)), np.zeros((self.T, self.N), bool)
        j = e.ticker.map(self.pos).to_numpy()
        beat[e.d, j] = np.sign(e.actual - e.estimate)
        near[e.d, j] = True
        return self.frame(beat), self.frame(near)

    @property
    def beat(self): return self._earn[0]
    @property
    def near(self): return self._earn[1]

    def recent(self, n): return self.near.rolling(n, min_periods=1).max().astype(bool)

    @cached_property
    def rx(self): return self.c / self.c.shift(1) - 1
    @cached_property
    def good(self): return (self.beat > 0) & (self.rx >= .05) & (self.vr >= 2)
    @cached_property
    def poor(self): return (self.beat < 0) & (self.rx <= -.05) & (self.vr >= 2)

    def _reported(self, q):
        """The day each quarter's earnings came out, in the order of q."""
        e = self.read("earnings.parquet", columns=["ticker", "report_date", "period_end"]).dropna()
        e = e[believable_reports(e)]
        month = lambda x: x.astype(str).str[:7]
        day = e.assign(m=month(e.period_end)).drop_duplicates(["ticker", "m"], keep="last").set_index(["ticker", "m"]).report_date.astype(str).str[:10]
        return pd.Series(day.reindex(pd.MultiIndex.from_arrays([q.ticker, month(q.quarter)])).to_numpy(), index=q.index)

    @cached_property
    def _filings(self):
        q = self.read("fundamentals/quarters.parquet")
        q = q[q.ticker.isin(self.cols) & (q.filed.notna() | (not self.as_first_tested))].copy()
        guess = estimated(q.quarter, q.filed)
        q["filed"] = q.filed.astype(str).str[:10] if self.as_first_tested else public_day(q.quarter, q.filed, self._reported(q))
        if self.known_dates_only:
            q = q[~guess]
        q = q.sort_values(["ticker", "quarter"]).drop_duplicates(["ticker", "quarter"], keep="last")
        g = q.groupby("ticker")
        for k in ("gross_profit", "net_income", "free_cash", "operating_income", "revenue"):
            q["t_" + k] = g[k].transform(lambda x: x.rolling(4).sum())
        g = q.groupby("ticker")
        q["gpa"] = q.t_gross_profit / q.assets.where(q.assets > 0)
        money = q["currency"].replace("", np.nan).groupby(q["ticker"]).transform(lambda x: x.ffill().bfill()) if "currency" in q else pd.Series("USD", q.index)      # the newest quarter often comes without it
        q["usd"] = money.eq("USD").astype(float)
        q["rev_g"], q["ni_g"] = q.t_revenue / g.t_revenue.shift(4) - 1, q.t_net_income - g.t_net_income.shift(4)
        o = g.t_operating_income
        q["turn"] = ((q.t_operating_income > 0) & (o.shift(1) <= 0) & (o.shift(4) < 0)).astype(float)
        q["fall"] = ((q.t_operating_income < 0) & (o.shift(1) >= 0)).astype(float)
        q["sh_g"] = (q.shares / g.shares.shift(4) - 1).where(lambda x: x.abs() < 0.6)
        q["margin"] = (q.t_operating_income / q.t_revenue.where(q.t_revenue > 0)).clip(-5, 5)
        was, debt = q.groupby("ticker").margin.shift(4), q.debt / g.debt.shift(4).where(lambda x: x > 0) - 1
        q["repair"] = ((debt <= -.10) & (q.margin - was >= .02) & (was < .05)).astype(float)
        q["strain"] = ((debt >= .25) & (q.margin - was <= -.02)).astype(float)
        q["d"] = np.searchsorted(self.I, q.filed, side="right")
        q = q[(q.d < self.T) & (q.filed >= self.start)]
        return q.sort_values(["d", "quarter"]).drop_duplicates(["d", "ticker"], keep="last")

    def fund(self, k, lim=100):
        return self._filings.pivot(index="d", columns="ticker", values=k).reindex(range(self.T)).ffill(limit=lim).reindex(columns=self.cols).set_axis(self.idx)

    @cached_property
    def shares(self): return self.fund("shares") / self.ahead                     # as they were that day: the vendor restates old counts for later splits
    @cached_property
    def cap(self): return (self.shares * self.raw).where(lambda x: x > 0)

    def of_value(self, k):
        """A statement figure against the company's market value, only where the statement is in dollars: Toyota's yen against a dollar price would look like the cheapest stock of all."""
        return (self.fund(k) / self.cap).where(self.fund("usd") > 0)

    @cached_property
    def _series(self):
        s = self.read("macro/series.parquet")
        s["a"], s["date"] = s.available.astype(str).str[:10], s.date.astype(str)
        return s

    def macro(self, name):
        """A macro series as known on each day."""
        s = self._series
        v = s[s.series == name].sort_values(["a", "date"]).drop_duplicates("a", keep="last").set_index("a").value
        return v.reindex(v.index.union(self.idx)).ffill().reindex(self.idx)

    @cached_property
    def beyond(self):
        """Daily return beyond beta x SPY."""
        mk, r = self.spy.pct_change(), self.r1
        return r - slope(r, mk).clip(-1, 4).shift(1).mul(mk, axis=0)

    def world(self, key, names):
        """A small universe of funds with the same shape a stock table has."""
        c = self.funds[[t for t in names if t in self.funds]]
        return SimpleNamespace(key=key, c=c, ok=c.shift(252).notna(), cols=list(c.columns))


def slope(y: pd.DataFrame, x: pd.Series, n: int = 252, least: int = 200) -> pd.DataFrame:
    """Each column's rolling response to x."""
    m = lambda z: z.rolling(n, min_periods=least).mean()
    return (m(y.mul(x, axis=0)) - m(y).mul(m(x), axis=0)).div(x.rolling(n, min_periods=least).var(), axis=0)


class Out(list):
    def __init__(self, D):
        super().__init__()
        self.D = D

    def add(self, n, name, side, sig, hold, stop=None, target=None, goal=None, world=None):
        ok = world.ok if world else self.D.ok
        t = lambda x: None if x is None else x.to_numpy(float)
        self.append(SimpleNamespace(n=n, name=name, side=side, sig=(sig.fillna(False) & ok).to_numpy(bool), hold=hold, stop=t(stop), target=target, goal=t(goal), world=world))


def batch_price(D, o):
    c, h, l, v, vr, s20, s50, s200, adx = D.c, D.h, D.l, D.v, D.vr, D.s20, D.s50, D.s200, D.adx
    ema20, calm = c.ewm(span=20, min_periods=20).mean(), (v.rolling(3).mean() < v.rolling(20).mean()).shift(1, fill_value=False)
    n = "Trend pullback, your rules"
    o.add(25, n, 1, (c > s200) & (s50 > s200) & (adx > 25) & (l.rolling(3).min() <= ema20 * 1.01) & calm & (c > h.shift(1)) & (v > v.shift(1)), 20, D.lo(10), 2)
    o.add(25, n, -1, (c < s200) & (s50 < s200) & (adx > 25) & (h.rolling(3).max() >= ema20 * .99) & calm & (c < l.shift(1)) & (v > v.shift(1)), 20, D.hi(10), 2)
    bw = 4 * D.sd20 / s20
    squeeze = (bw.rolling(252, min_periods=200).rank(pct=True).rolling(5).min() <= .2) & (bw.rolling(3).mean() < bw.shift(20))
    n = "Breakout from quiet trading"
    o.add(20, n, 1, squeeze & (c > D.hi(20).shift(1)) & (vr >= 1.5) & (c > s200), 20, s20)
    o.add(20, n, -1, squeeze & (c < D.lo(20).shift(1)) & (vr >= 1.5) & (c < s200), 20, s20)
    H, L = D.hi(50).shift(11), D.lo(50).shift(11)
    n = "Breakout and retest"
    o.add(27, n, 1, (D.hi(10) > H * 1.02) & (D.lo(3) <= H * 1.02) & (D.lo(3) >= H * .97) & (c > c.shift(1)) & (c > H) & (c > s200), 20, H * .95)
    o.add(27, n, -1, (D.lo(10) < L * .98) & (D.hi(3) >= L * .98) & (D.hi(3) <= L * 1.03) & (c < c.shift(1)) & (c < L) & (c < s200), 20, L * 1.05)
    z, quiet, n = (c - s20) / D.sd20, (adx < 20) & ~D.recent(6), "Mean reversion in sideways stocks"
    o.add(26, n, 1, quiet & (z.shift(1) <= -2) & (c > c.shift(1)), 10)
    o.add(26, n, -1, quiet & (z.shift(1) >= 2) & (c < c.shift(1)), 10)
    o.add(66, "Crowded winner breaks down", -1, (D.rank(D.ret(252)).shift(5) >= .9) & (c < s50) & (c.shift(1) >= s50.shift(1)) & (vr >= 1.5), 21)
    o.add(69, "Forced selling, then a turn", 1, (D.ret(5).shift(1) <= -.2) & (vr.rolling(5).max() >= 3) & ~D.recent(8) & (c > c.shift(1)), 10)
    o.add(73, "Euphoria breaks", -1, (D.ret(21).rolling(10).max() >= .5) & (c < D.lo(10).shift(1)), 21)


def batch_events(D, o):
    c, vr, beat, rx, near = D.c, D.vr, D.beat, D.rx, D.near
    n = "Earnings drift with follow-through"
    o.add(28, n, 1, D.good.shift(3, fill_value=False) & (c >= c.shift(3)), 42)
    o.add(28, n, -1, D.poor.shift(3, fill_value=False) & (c <= c.shift(3)), 42)
    one = D.by_group(D.ok.astype(float) * 0 + 1).where(lambda x: x > 0)
    gs, ps = (D.by_group(x.astype(float).rolling(15, min_periods=1).max()) * one for x in (D.good, D.poor))
    size = pd.Series(D.ind).map(pd.Series(D.ind).value_counts()).to_numpy()
    o.add(103, "Industry earnings wave", 1, D.good & (gs >= .15) & (gs * size >= 2), 21)
    o.add(103, "Industry earnings wave", -1, D.poor & (ps >= .15) & (ps * size >= 2), 21)
    o.add(78, "Expectations mismatch", 1, (beat < 0) & (rx >= .04) & (vr >= 1.5), 21)
    o.add(78, "Expectations mismatch", -1, (beat > 0) & (rx <= -.04) & (vr >= 1.5), 21)
    cpv, cv = ((D.raw * 0 + c) * D.v).fillna(0).cumsum(), D.v.fillna(0).cumsum()
    at = lambda x: x.shift(1).where(near).ffill()
    av = (cpv - at(cpv)) / (cv - at(cv))
    un, ov = (c < av).rolling(10).min().shift(1) == 1, (c > av).rolling(10).min().shift(1) == 1
    n = "Back across the average price since earnings"
    o.add(44, n, 1, un & (c > av) & (vr >= 1.2), 21)
    o.add(44, n, -1, ov & (c < av) & (vr >= 1.2), 21)


def batch_monthly(D, o):
    c, rank, M = D.c, D.rank, D.monthly
    own = D.r1 - D.by_group(D.r1)
    res = rank(own.rolling(231, min_periods=200).sum().shift(21) / own.rolling(231, min_periods=200).std().shift(21))
    o.add(95, "Residual momentum", 1, M(res >= .9), 21)
    o.add(95, "Residual momentum", -1, M(res <= .1), 21)
    g6 = D.by_group(D.ret(126))
    G, S = rank(g6), rank(D.ret(126) - g6)
    o.add(22, "Leaders in the leading industries", 1, M((G >= .8) & (S >= .8)), 21)
    o.add(22, "Laggards in the weakest industries", -1, M((G <= .2) & (S <= .2)), 21)
    o.add(33, "Leading industries, every stock", 1, M(G >= .8), 21)
    o.add(33, "Weakest industries, every stock", -1, M(G <= .2), 21)
    mom, gpa = rank(c.shift(21) / c.shift(252) - 1), rank(D.fund("gpa"))
    o.add(37, "Quality plus momentum", 1, M((gpa >= .7) & (mom >= .7)), 21)
    o.add(37, "Quality plus momentum", -1, M((gpa <= .3) & (mom <= .3)), 21)
    o.add(23, "Best over 12 months", 1, M(mom >= .9), 21)
    o.add(23, "Worst over 12 months", -1, M(mom <= .1), 21)
    fy, ey, rg, ng = rank(D.of_value("t_free_cash")), D.of_value("t_net_income"), D.fund("rev_g"), D.fund("ni_g")
    o.add(36, "Value: cash flow against price", 1, M(fy >= .8), 63)
    o.add(36, "Value: cash flow against price", -1, M(fy <= .1), 63)
    o.add(38, "Growth at a fair price", 1, M((rg >= .15) & (ng > 0) & (rank(ey) >= .5)), 63)
    o.add(38, "Growth at a fair price", -1, M((rg <= 0) & (ng < 0) & (rank(ey) <= .3)), 63)
    o.add(35, "Turnaround", 1, (D.fund("turn", 5) == 1) & (c > D.s200), 63)
    o.add(35, "Turnaround", -1, (D.fund("fall", 5) == 1) & (c < D.s200), 63)
    sg = D.fund("sh_g")
    o.add(64, "Buybacks against share sales", 1, M(sg <= -.03), 63)
    o.add(64, "Buybacks against share sales", -1, M(sg >= .1), 63)
    weak = D.frame(np.repeat((D.spy / D.spy.shift(21) - 1 < 0).to_numpy()[:, None], D.N, 1))
    rs = rank(D.ret(21))
    o.add(14, "Strength in a weak market", 1, M(weak & (c >= D.hi(252) * .95) & (rs >= .8)), 42)
    o.add(14, "Weakness in a strong market", -1, M(~weak & (c <= D.lo(252) * 1.05) & (rs <= .2)), 42)


def batch_flows(D, o):
    c, T, I = D.c, D.T, D.I
    i = D.read("insider.parquet", columns=["ticker", "filing_date", "owner_cik", "code", "shares", "price"], filters=[("code", "==", "P")])
    i = i[i.ticker.isin(D.cols) & i.filing_date.notna() & (i.shares * i.price >= 25e3)]
    i["d"] = np.searchsorted(I, i.filing_date.astype(str).str[:10], side="right")
    i, own3 = i[i.d < T], np.zeros((T, D.N), bool)
    for t, x in i.sort_values("d").groupby("ticker"):
        d, who = x.d.to_numpy(), x.owner_cik.to_numpy()
        for k in range(len(d)):
            if len(set(who[(d <= d[k]) & (d > d[k] - 21)])) >= 3:
                own3[d[k], D.pos[t]] = True
    o.add(63, "Three or more insiders buying", 1, D.frame(own3), 63)
    si = D.read("flow/short_interest.parquet", columns=["ticker", "available_from", "short_interest"])
    si = si[si.ticker.isin(D.cols) & si.available_from.notna()]
    si["d"] = np.searchsorted(I, si.available_from.astype(str).str[:10], side="left")
    si = si[si.d < T].drop_duplicates(["d", "ticker"], keep="last")
    sp = si.pivot(index="d", columns="ticker", values="short_interest").reindex(range(T)).ffill(limit=15).reindex(columns=D.cols).set_axis(D.idx) / D.shares
    some = (sp >= .15) & (sp < 1)
    o.add(65, "Short squeeze", 1, some & (c > D.hi(20).shift(1)) & (D.vr >= 2), 10)
    o.add(65, "Heavily shorted and falling", -1, D.monthly(some & (c < D.s50) & (c < D.s200)), 21)
    se = D.read("sentiment.parquet")
    se = se[se.ticker.isin(D.cols)]
    se["d"] = np.searchsorted(I, se.date.astype(str).str[:10], side="right") - 1
    se = se[(se.d >= 0) & (se.d < T)]
    wide = lambda x: x.unstack().reindex(range(T)).reindex(columns=D.cols).set_axis(D.idx)
    g, r21 = se.groupby(["d", "ticker"]), D.rank(D.ret(21))
    tone = wide(g.tone.mean())
    dt = D.rank(tone.rolling(21, min_periods=5).mean() - tone.rolling(126, min_periods=30).mean())
    o.add(71, "News tone against price", 1, D.monthly((dt >= .8) & (r21 <= .3)), 21)
    o.add(71, "News tone against price", -1, D.monthly((dt <= .2) & (r21 >= .7)), 21)
    # 76: stories a day in the last month against the last half year, by industry; the history starts in June 2020
    n = wide(g["count"].sum())
    began = int(np.nonzero(n.notna().any(axis=1).to_numpy())[0][0])
    n = n.fillna(0.0)
    n.iloc[:began] = np.nan
    B, r63 = D.rank(D.by_group(np.log1p(n.rolling(21).mean()) - np.log1p(n.rolling(126).mean()))), D.ret(63)
    P = D.rank(D.by_group(r63))
    o.add(76, "A theme's news and prices rise together", 1, D.monthly((B >= .8) & (P >= .8) & (r63 > 0)), 21)
    o.add(76, "A theme's news grows while prices fall", -1, D.monthly((B >= .8) & (P <= .2) & (r63 < 0)), 21)


def new_price(D, o):
    c, h, l, vr, atr = D.c, D.h, D.l, D.vr, D.atr
    H, L = D.hi(60).shift(1), D.lo(60).shift(1)
    o.add(18, "Breakout on heavy volume", 1, (c > H) & (vr >= 2), 20, H * .95)
    o.add(18, "Breakdown on heavy volume", -1, (c < L) & (vr >= 2), 20, L * 1.05)
    first = lambda x: x & (x.astype(float).shift(1).rolling(20).max() == 0)
    o.add(21, "New 52-week high", 1, first(c >= D.hi(252)), 63)
    o.add(21, "New 52-week low", -1, first(c <= D.lo(252)), 63)
    d = c.diff()
    w = lambda x: x.ewm(alpha=1 / 14, min_periods=14).mean()
    rsi = 100 - 100 / (1 + w(d.clip(lower=0)) / w(-d.clip(upper=0)))
    o.add(29, "Oversold recovery", 1, (rsi > 30) & (rsi.shift(1) <= 30), 10)
    o.add(29, "Overbought and turning", -1, (rsi < 70) & (rsi.shift(1) >= 70), 10)
    quiet = ~D.recent(2)
    o.add(74, "Big drop without earnings", 1, (D.r1 <= -.10) & quiet, 21)
    o.add(74, "Big jump without earnings", -1, (D.r1 >= .10) & quiet, 21)
    # 49: the zone runs from the previous day's close to its low (high, for shorts), for the latest strong day of the last 60
    day = np.arange(D.T, dtype=float)[:, None]
    for side, strong, name in ((1, (d >= 1.5 * atr.shift(1)) & (vr >= 2), "Return to a buying zone"), (-1, (d <= -1.5 * atr.shift(1)) & (vr >= 2), "Return to a selling zone")):
        edge, far = c.shift(1).where(strong).ffill(), (l if side > 0 else h).shift(1).where(strong).ffill()
        age = day - D.frame(np.where(strong, day, np.nan)).ffill()
        fresh = (age >= 6) & (age <= 60)
        if side > 0:
            sig = fresh & (l.rolling(5).min().shift(1) > edge * 1.01) & (l <= edge * 1.01) & (c >= edge)
        else:
            sig = fresh & (h.rolling(5).max().shift(1) < edge * .99) & (h >= edge * .99) & (c <= edge)
        o.add(49, name, side, sig, 20, far)


def profile(c: np.ndarray, v: np.ndarray, window: int = 120, step: int = 5, bins: int = 24) -> SimpleNamespace:
    """Every fifth session, from the 120 before it: the prices with 15% and 85% of the volume below them, the most-traded of 24 equal zones, and whether each day's close lies in a thin zone."""
    T, N = c.shape
    low, high, poc = (np.full((T, N), np.nan) for _ in range(3))
    thin, j, v = np.zeros((T, N), bool), np.arange(N), np.nan_to_num(v)
    for e in range(window, T, step):                              # sessions e-window to e-1 set the levels for e to e+step-1
        p, w, stop = c[e - window:e], v[e - window:e], min(e + step, T)
        good = np.isfinite(p).all(0) & (w.sum(0) > 0)
        q = np.where(good, p, 1.0)
        a, b = q.min(0), q.max(0)
        good &= b > a
        width = np.where(good, (b - a) / bins, 1.0)
        k = np.clip(((q - a) / width).astype(int), 0, bins - 1)
        total = np.maximum(w.sum(0), 1)
        share = np.bincount((k * N + j).ravel(), weights=w.ravel(), minlength=bins * N).reshape(bins, N) / total
        order = np.argsort(q, 0)
        cw, sp = np.cumsum(np.take_along_axis(w, order, 0), 0) / total, np.take_along_axis(q, order, 0)
        at = lambda x: np.where(good, sp[(cw >= x).argmax(0), j], np.nan)
        low[e:stop], high[e:stop], poc[e:stop] = at(.15), at(.85), np.where(good, a + (share.argmax(0) + .5) * width, np.nan)
        zone = np.floor((np.nan_to_num(c[e:stop]) - a) / width)
        inside = good & np.isfinite(c[e:stop]) & (zone >= 0) & (zone < bins)
        thin[e:stop] = inside & (share[np.clip(zone, 0, bins - 1).astype(int), j] < .25 / bins)
    return SimpleNamespace(low=low, high=high, poc=poc, thin=thin)


def new_profile(D, o):
    p = profile(D.c.to_numpy(), D.v.to_numpy())
    c, vr, low, high, poc, thin = D.c, D.vr, D.frame(p.low), D.frame(p.high), D.frame(p.poc), D.frame(p.thin)
    n = "Out of the busiest price zone"
    o.add(42, n, 1, (c > high) & (c.shift(1) <= high) & (vr >= 1.5) & (c > D.s200), 20, high * .97)
    o.add(42, n, -1, (c < low) & (c.shift(1) >= low) & (vr >= 1.5) & (c < D.s200), 20, low * 1.03)
    quiet, n = (D.adx < 20) & ~D.recent(6), "Back to the most-traded price"
    o.add(43, n, 1, quiet & (c < low) & (c > c.shift(1)), 10, goal=poc)
    o.add(43, n, -1, quiet & (c > high) & (c < c.shift(1)), 10, goal=poc)
    into, n = thin & ~thin.shift(1, fill_value=False) & (vr >= 1.5), "Into a thinly traded zone"
    o.add(48, n, 1, into & (c > c.shift(1)), 10)
    o.add(48, n, -1, into & (c < c.shift(1)), 10)


def new_pairs(D, o):
    r, lp, ok, z = D.r1.fillna(0).to_numpy(), np.log(D.c.to_numpy()), D.ok.to_numpy(), np.full((D.T, D.N), np.nan)
    ends, groups = np.nonzero(D.mend)[0], [np.nonzero(D.ind == k)[0] for k in sorted(set(D.ind) - {""})]
    for e, nxt in zip(ends, [*ends[1:], D.T - 1]):               # partners chosen at close e serve the days e+1 to nxt
        if e < 252 or nxt <= e:
            continue
        who, mate = [], []
        for g in groups:
            g = g[ok[e, g]]
            if len(g) < 5:
                continue
            with np.errstate(all="ignore"):
                k = np.nan_to_num(np.corrcoef(r[e - 251:e + 1, g].T), nan=-1)
            np.fill_diagonal(k, -1)
            b = k.argmax(1)
            fit = k[np.arange(len(g)), b] >= .7
            who += list(g[fit])
            mate += list(g[b[fit]])
        if who:
            s = pd.DataFrame(lp[e - 60:nxt + 1][:, who] - lp[e - 60:nxt + 1][:, mate])
            zz = ((s - s.rolling(60).mean()) / s.rolling(60).std()).to_numpy()
            now = np.full((nxt - e, len(who)), 0.0)              # 1 on the first day past two deviations, by side
            now[:] = np.where((zz[61:] <= -2) & (zz[60:-1] > -2), -1.0, np.where((zz[61:] >= 2) & (zz[60:-1] < 2), 1.0, 0.0))
            z[e + 1:nxt + 1, who] = now
    z, calm = D.frame(z), ~D.recent(6)
    o.add(30, "Behind its closest partner", 1, (z == -1) & calm, 20)
    o.add(30, "Ahead of its closest partner", -1, (z == 1) & calm, 20)


def new_macro(D, o):
    x = D.beyond
    for n, name, level, need, rel in ((81, "Interest rates", D.macro("UST10Y"), .30, False), (84, "The dollar", D.macro("DXY"), .03, True), (86, "Expected inflation", D.macro("UST10Y") - D.macro("REAL_10Y"), .15, False)):
        d, move = (level.pct_change(fill_method=None), level / level.shift(63) - 1) if rel else (level.diff(), level - level.shift(63))
        s = D.rank(slope(x, d))
        up, dn = (D.frame(np.repeat(a.to_numpy()[:, None], D.N, 1)) for a in (move >= need, move <= -need))
        o.add(n, name + ": what gains", 1, D.monthly((up & (s >= .9)) | (dn & (s <= .1))), 21)
        o.add(n, name + ": what loses", -1, D.monthly((up & (s <= .1)) | (dn & (s >= .9))), 21)
    z, big, r21 = np.full((D.T, D.N), np.nan), np.full((D.T, D.N), np.nan), D.ret(21)
    for f in sorted(set(COMMODITY.values())):
        m = [j for j, k in enumerate(D.ind) if COMMODITY.get(k) == f]
        if not m or f not in D.funds:
            continue
        f21 = D.funds[f] / D.funds[f].shift(21) - 1
        gap = r21.iloc[:, m] - slope(D.r1.iloc[:, m], D.funds[f].pct_change(fill_method=None)).mul(f21, axis=0)
        z[:, m], big[:, m] = (gap / gap.rolling(252, min_periods=200).std()).to_numpy(), f21.to_numpy()[:, None]
    z, big = D.frame(z), D.frame(big)
    first = lambda s: s & ~s.shift(1, fill_value=False)
    o.add(85, "Producers behind their commodity", 1, first((big >= .05) & (z <= -1)), 21)
    o.add(85, "Producers ahead of their commodity", -1, first((big <= -.05) & (z >= 1)), 21)


def paid(close: np.ndarray, turnover: np.ndarray) -> np.ndarray:
    """The average price holders paid: each day's turnover replaces that share of it with the day's price."""
    ref, now = np.full(close.shape, np.nan), np.full(close.shape[1], np.nan)
    for t in range(len(close)):
        u, p = np.nan_to_num(turnover[t]), close[t]
        now = np.where(np.isfinite(now), np.where(np.isfinite(p), now * (1 - u) + p * u, now), p) if t else p.copy()
        ref[t] = now
    return ref


def new_company(D, o):
    c, M = D.c, D.monthly
    gain = D.rank((1 - D.frame(paid(c.to_numpy(), (D.sold / D.shares).clip(0, .5).to_numpy())) / c).where(D.shares.notna()))
    o.add(80, "Holders sitting on gains", 1, M(gain >= .9), 21)
    o.add(80, "Holders sitting on losses", -1, M(gain <= .1), 21)
    o.add(93, "Restructuring: debt down, margin up", 1, (D.fund("repair", 5) == 1) & (c > D.s200), 63)
    o.add(93, "Strain: debt up, margin down", -1, (D.fund("strain", 5) == 1) & (c < D.s200), 63)
    K = {k: D.rank(x) for k, x in {"momentum": c.shift(21) / c.shift(252) - 1, "value": D.of_value("t_free_cash"), "quality": D.fund("gpa"), "calm": -D.r1.rolling(126, min_periods=100).std(), "small": -D.cap}.items()}
    me, spread = np.repeat(D.mend[:, None], D.N, 1), {}
    for k, x in K.items():                                        # each style's daily gain, top fifth less bottom fifth, chosen at the last month end
        side = D.frame(np.where(me, np.where(x >= .8, 1.0, np.where(x <= .2, -1.0, 0.0)), np.nan)).ffill(limit=25).shift(1)
        spread[k] = D.r1.where(side == 1).mean(axis=1) - D.r1.where(side == -1).mean(axis=1)
    s = pd.DataFrame(spread).rolling(126, min_periods=100).sum()
    pick, known = s.fillna(-9).to_numpy().argmax(1), s.notna().all(axis=1).to_numpy()
    top, low = np.zeros((D.T, D.N), bool), np.zeros((D.T, D.N), bool)
    for j, x in enumerate(K.values()):
        i = np.nonzero((pick == j) & known & D.mend)[0]
        top[i], low[i] = (x.iloc[i] >= .9).to_numpy(), (x.iloc[i] <= .1).to_numpy()
    o.add(96, "Best of the style that is working", 1, D.frame(top), 21)
    o.add(96, "Worst of the style that is working", -1, D.frame(low), 21)


def new_funds(D, o):
    a, spy = D.world("assets", ASSETS), D.spy
    c, M = a.c, D.monthly
    o.add(24, "Funds rising over 1, 3 and 12 months", 1, M((c > c.shift(21)) & (c > c.shift(63)) & (c > c.shift(252))), 21, world=a)
    o.add(24, "Funds falling over 1, 3 and 12 months", -1, M((c < c.shift(21)) & (c < c.shift(63)) & (c < c.shift(252))), 21, world=a)
    s200 = c.rolling(200).mean()
    o.add(31, "Funds above their 200-day average", 1, M(c > s200), 21, world=a)
    o.add(31, "Funds below their 200-day average", -1, M(c < s200), 21, world=a)
    q = c["HYG"] / c["LQD"]
    on = ((q > q.rolling(100).mean()) & (spy > spy.rolling(200).mean())).to_numpy()[:, None]
    risky, safe = (np.array([t in g for t in a.cols])[None, :] for g in (RISKY, SAFE))
    o.add(90, "What the appetite for risk favours", 1, M(pd.DataFrame((on & risky) | (~on & safe), c.index, a.cols)), 21, world=a)
    o.add(90, "What the appetite for risk is against", -1, M(pd.DataFrame((on & safe) | (~on & risky), c.index, a.cols)), 21, world=a)
    w = D.world("countries", COUNTRIES)
    c, m5 = w.c, spy / spy.shift(5) - 1
    gap = (c / c.shift(5) - 1 - slope(c.pct_change(fill_method=None), spy.pct_change(fill_method=None)).mul(m5, axis=0)).where(w.ok)
    when = lambda x: np.repeat(x.to_numpy()[:, None], len(w.cols), 1)
    o.add(88, "Countries lagging a rising S&P", 1, (gap.rank(axis=1) <= 3) & when(m5 >= .02), 5, world=w)
    o.add(88, "Countries not yet following a falling S&P", -1, (gap.rank(axis=1, ascending=False) <= 3) & when(m5 <= -.02), 5, world=w)


PARTS = {f.__name__: f for f in (batch_price, batch_events, batch_monthly, batch_flows, new_price, new_profile, new_pairs, new_macro, new_company, new_funds)}
SPLIT = (("batch_price",), ("batch_monthly",), ("batch_events", "batch_flows"))      # three processes


def signals(D: Data, parts=None, hypotheses: bool = False) -> list:
    """The rules' signals. The hypotheses are only included when asked for."""
    o = Out(D)
    for k in parts or [k for k in PARTS if hypotheses or k.startswith("batch")]:
        PARTS[k](D, o)
    return [s for s in o if hypotheses or s.n not in NEW]


def market(spy: pd.Series, macro) -> list[dict]:
    """The rules about the whole market: the days each holds, and whether that argues for (1) or against (-1) owning stocks. As in docs/research/code/market_signals.py."""
    low = lambda v, n=252: v.rolling(n, min_periods=n // 2).rank(pct=True)
    vix, p, up = macro("VIX"), spy, lambda k, by=0.0: macro(k) > macro(k).shift(63) + by
    M = lambda n, name, on, side, since=None: {"n": n, "name": name, "on": on.fillna(False).astype(bool), "side": side, "since": since}
    return [M(51, "Dealer hedging feeds moves: the gamma estimate is in its lowest fifth of the year", low(macro("GEX")) <= .2, -1, "GEX"),
            M(56, "VIX is above its three-month version", vix > macro("VIX3M"), -1, "VIX3M"),
            M(61, "Off-exchange buying of the whole market is in its highest fifth of the year", low(macro("DIX")) >= .8, 1, "DIX"),
            M(70, "Leveraged funds are at their most short of S&P futures in three years", low(macro("COT_ES_LEVFUND_NET"), 756) <= .2, 1, "COT_ES_LEVFUND_NET"),
            M(72, "Panic is easing: VIX was over 30 and is a fifth under its 10-day high", (vix.rolling(10).max() >= 30) & (vix <= .8 * vix.rolling(10).max()), 1),
            M(82, "Three-month rates are above ten-year rates", macro("CURVE_10Y3M") < 0, -1),
            M(83, "The S&P rose over 63 days while credit spreads widened", (p > p.shift(63)) & up("BAA_SPREAD", .1), -1),
            M(87, "The two-year yield is higher than 63 days ago", up("UST2Y"), -1),
            M(89, "Financial conditions are tighter than 63 days ago", up("NFCI"), -1)]
