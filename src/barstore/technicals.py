"""Textbook technical indicators and one setup from each, buys and mirror shorts, as dates x tickers tables. The Screener shows the last
row; scripts/run_moving_average_study.py --part technicals tests every row. Spec docs/superpowers/specs/2026-12-26-indicators-design.md."""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.averages import recent, straight
from barstore.lab.trade_plans import rsi

# id: (buy name, buy rule, short name, short rule)
WORDS = {
    "agree": ("Indicators Agree: Up", "At least 9 of 10 trend readings point up: RSI over 50, MACD over its signal, MACD over zero, +DI over -DI, stochastic over 50, Supertrend up, above the Ichimoku cloud, money flowing in, above the 20-day VWAP, Aroon up.",
              "Indicators Agree: Down", "At least 9 of the same 10 trend readings point down."),
    "rsi_turn": ("RSI Turning Up", "RSI (14 days) closed back above 30 today: heavy selling is easing.", "RSI Turning Down", "RSI (14 days) closed back below 70 today: heavy buying is easing."),
    "divergence": ("RSI Divergence Up", "Price made a new low this week but RSI did not: its low is 5+ points higher than at the previous low, and today closed up.",
                   "RSI Divergence Down", "Price made a new high this week but RSI did not: its high is 5+ points lower than at the previous high, and today closed down."),
    "macd_cross": ("MACD Cross Up", "MACD (12, 26, 9) crossed above its signal line today, while still below zero.", "MACD Cross Down", "MACD (12, 26, 9) crossed below its signal line today, while still above zero."),
    "macd_zero": ("MACD Above Zero", "MACD crossed above zero today: the 12-day average moved above the 26-day.", "MACD Below Zero", "MACD crossed below zero today: the 12-day average moved below the 26-day."),
    "stochastic": ("Stochastic Turning Up", "Stochastic %K crossed above %D today from under 20.", "Stochastic Turning Down", "Stochastic %K crossed below %D today from over 80."),
    "cci": ("CCI Turning Up", "CCI (20 days) closed back above -100 today.", "CCI Turning Down", "CCI (20 days) closed back below 100 today."),
    "money_flow": ("Money Flow Turning Up", "Money Flow Index (RSI weighted by dollars traded) closed back above 20 today.", "Money Flow Turning Down", "Money Flow Index (RSI weighted by dollars traded) closed back below 80 today."),
    "band_return": ("Back Inside the Lower Band", "Yesterday closed below the lower Bollinger band (20 days, 2 deviations), today closed back inside.", "Back Inside the Upper Band", "Yesterday closed above the upper Bollinger band (20 days, 2 deviations), today closed back inside."),
    "squeeze": ("Bollinger Squeeze, Up", "The bands were the narrowest in six months within the last week, and today closed above the upper band.", "Bollinger Squeeze, Down", "The bands were the narrowest in six months within the last week, and today closed below the lower band."),
    "adx": ("Strong Uptrend Starting", "ADX (14 days) rose above 25 today with +DI above -DI.", "Strong Downtrend Starting", "ADX (14 days) rose above 25 today with -DI above +DI."),
    "aroon": ("Aroon Cross Up", "Aroon Up (25 days) crossed above Aroon Down today, at 70 or more: recent highs are newer than recent lows.", "Aroon Cross Down", "Aroon Down (25 days) crossed above Aroon Up today, at 70 or more: recent lows are newer than recent highs."),
    "donchian": ("20-Day Breakout", "Highest close of 20 sessions, and the first in two weeks (Donchian channel, the Turtle traders' entry).", "20-Day Breakdown", "Lowest close of 20 sessions, and the first in two weeks (Donchian channel, the Turtle traders' entry)."),
    "supertrend": ("Supertrend Turned Up", "The Supertrend line (10 days, 3 average daily ranges) flipped from down to up today.", "Supertrend Turned Down", "The Supertrend line (10 days, 3 average daily ranges) flipped from up to down today."),
    "ichimoku": ("Above the Ichimoku Cloud", "Price closed above the cloud today, with the conversion line above the base line.", "Below the Ichimoku Cloud", "Price closed below the cloud today, with the conversion line below the base line."),
    "vwap": ("VWAP Reclaimed", "First close above the 20-day volume-weighted average price after two weeks below: the average recent buyer is back in profit.", "VWAP Lost", "First close below the 20-day volume-weighted average price after two weeks above: the average recent buyer is now losing."),
    "thrust": ("Volume Thrust Up", "Three times the usual money traded, up 3%+, closing near the day's high.", "Volume Thrust Down", "Three times the usual money traded, down 3%+, closing near the day's low."),
    "volume_leads": ("Volume Leads Price Up", "On-balance volume is at a three-month high while price is still 3 to 15% under its own.", "Volume Leads Price Down", "On-balance volume is at a three-month low while price is still 3 to 15% over its own."),
}
ORDER = tuple(WORDS)
COLUMNS = ["t_score", "t_rsi", "t_macd", "t_stoch", "t_band", "t_adx", "t_mfi", "t_cmf", "t_vwap"]
# from data/lab/runs/2026-12-24_moving_averages_technicals.json, the time exit
TESTED = {
    "ti_agree_buy": "held 10 sessions, the average trade made 0.3%, 53% gained, -0.1 points against the S&P 500 (196,453 trades). Did not pass.",
    "ti_agree_short": "held 10 sessions, the average trade lost 0.6%, 46% gained, level with the S&P 500 (151,122 trades). Did not pass.",
    "ti_rsi_turn_buy": "held 10 sessions, the average trade made 0.4%, 54% gained, -0.2 points against the S&P 500 (36,799 trades). Did not pass.",
    "ti_rsi_turn_short": "held 10 sessions, the average trade lost 0.4%, 47% gained, -0.1 points against the S&P 500 (58,110 trades). Did not pass.",
    "ti_divergence_buy": "held 10 sessions, the average trade made 0.7%, 55% gained, -0.1 points against the S&P 500 (18,378 trades). Did not pass.",
    "ti_divergence_short": "held 10 sessions, the average trade lost 0.2%, 48% gained, +0.1 points against the S&P 500 (38,730 trades). Did not pass.",
    "ti_macd_cross_buy": "held 10 sessions, the average trade made 0.5%, 54% gained, -0.1 points against the S&P 500 (84,240 trades). Did not pass.",
    "ti_macd_cross_short": "held 10 sessions, the average trade lost 0.4%, 47% gained, +0.1 points against the S&P 500 (105,637 trades). Did not pass.",
    "ti_macd_zero_buy": "held 10 sessions, the average trade made 0.4%, 53% gained, level with the S&P 500 (67,498 trades). Did not pass.",
    "ti_macd_zero_short": "held 10 sessions, the average trade lost 0.3%, 47% gained, +0.2 points against the S&P 500 (69,813 trades). Did not pass.",
    "ti_stochastic_buy": "held 10 sessions, the average trade made 0.5%, 53% gained, -0.1 points against the S&P 500 (126,599 trades). Did not pass.",
    "ti_stochastic_short": "held 10 sessions, the average trade lost 0.4%, 47% gained, level with the S&P 500 (156,294 trades). Did not pass.",
    "ti_cci_buy": "held 10 sessions, the average trade made 0.4%, 53% gained, -0.1 points against the S&P 500 (137,929 trades). Did not pass.",
    "ti_cci_short": "held 10 sessions, the average trade lost 0.5%, 47% gained, level with the S&P 500 (162,702 trades). Did not pass.",
    "ti_money_flow_buy": "held 10 sessions, the average trade made 0.5%, 53% gained, -0.1 points against the S&P 500 (26,620 trades). Did not pass.",
    "ti_money_flow_short": "held 10 sessions, the average trade lost 0.5%, 47% gained, level with the S&P 500 (41,524 trades). Did not pass.",
    "ti_band_return_buy": "held 10 sessions, the average trade made 0.4%, 54% gained, -0.1 points against the S&P 500 (86,745 trades). Did not pass.",
    "ti_band_return_short": "held 10 sessions, the average trade lost 0.3%, 48% gained, level with the S&P 500 (103,428 trades). Did not pass.",
    "ti_squeeze_buy": "held 10 sessions, the average trade made 0.2%, 52% gained, -0.1 points against the S&P 500 (13,262 trades). Did not pass.",
    "ti_squeeze_short": "held 10 sessions, the average trade lost 0.5%, 48% gained, +0.1 points against the S&P 500 (12,134 trades). Did not pass.",
    "ti_adx_buy": "held 10 sessions, the average trade made 0.3%, 53% gained, -0.1 points against the S&P 500 (38,351 trades). Did not pass.",
    "ti_adx_short": "held 10 sessions, the average trade lost 0.5%, 45% gained, level with the S&P 500 (30,757 trades). Did not pass.",
    "ti_aroon_buy": "held 10 sessions, the average trade made 0.5%, 54% gained, level with the S&P 500 (70,771 trades). Did not pass.",
    "ti_aroon_short": "held 10 sessions, the average trade lost 0.4%, 47% gained, +0.1 points against the S&P 500 (71,692 trades). Did not pass.",
    "ti_donchian_buy": "held 10 sessions, the average trade made 0.4%, 53% gained, -0.1 points against the S&P 500 (98,809 trades). Did not pass.",
    "ti_donchian_short": "held 10 sessions, the average trade lost 0.5%, 47% gained, +0.1 points against the S&P 500 (95,286 trades). Did not pass.",
    "ti_supertrend_buy": "held 10 sessions, the average trade made 0.3%, 53% gained, -0.1 points against the S&P 500 (61,233 trades). Did not pass.",
    "ti_supertrend_short": "held 10 sessions, the average trade lost 0.5%, 47% gained, +0.1 points against the S&P 500 (63,637 trades). Did not pass.",
    "ti_ichimoku_buy": "held 10 sessions, the average trade made 0.4%, 53% gained, -0.1 points against the S&P 500 (44,945 trades). Did not pass.",
    "ti_ichimoku_short": "held 10 sessions, the average trade lost 0.4%, 47% gained, +0.1 points against the S&P 500 (44,853 trades). Did not pass.",
    "ti_vwap_buy": "held 10 sessions, the average trade made 0.3%, 53% gained, -0.2 points against the S&P 500 (69,661 trades). Did not pass.",
    "ti_vwap_short": "held 10 sessions, the average trade lost 0.4%, 47% gained, +0.1 points against the S&P 500 (83,916 trades). Did not pass.",
    "ti_thrust_buy": "held 10 sessions, the average trade made 0.3%, 50% gained, -0.2 points against the S&P 500 (10,718 trades). Did not pass.",
    "ti_thrust_short": "held 10 sessions, the average trade lost 0.3%, 49% gained, +0.2 points against the S&P 500 (8,149 trades). Did not pass.",
    "ti_volume_leads_buy": "held 10 sessions, the average trade made 0.4%, 52% gained, -0.1 points against the S&P 500 (25,755 trades). Did not pass.",
    "ti_volume_leads_short": "held 10 sessions, the average trade lost 0.7%, 46% gained, level with the S&P 500 (22,692 trades). Did not pass.",
}


def _wilder(x: pd.DataFrame, n: int) -> pd.DataFrame:
    return x.ewm(alpha=1 / n, min_periods=n, adjust=False).mean()


def _since(extreme: pd.DataFrame, x: pd.DataFrame, n: int) -> pd.DataFrame:
    """Sessions since x last equalled its rolling extreme over n + 1 sessions."""
    out = np.full(x.shape, np.nan)
    for k in range(n, -1, -1):
        out[(x.shift(k) == extreme).to_numpy()] = k
    return pd.DataFrame(out, index=x.index, columns=x.columns)


def supertrend(h: pd.DataFrame, l: pd.DataFrame, c: pd.DataFrame, tr: pd.DataFrame, n: int = 10, width: float = 3.0) -> pd.DataFrame:
    """1 up, -1 down, blank until known."""
    mid, a = (h + l).to_numpy() / 2, _wilder(tr, n).to_numpy() * width
    C = c.to_numpy()
    out, below, above = np.full(C.shape, np.nan), np.full(C.shape[1], np.nan), np.full(C.shape[1], np.nan)
    side, last = np.full(C.shape[1], np.nan), np.full(C.shape[1], np.nan)
    for t in range(len(C)):
        seen = np.isfinite(C[t]) & np.isfinite(a[t])
        lo, hi = mid[t] - a[t], mid[t] + a[t]
        new_below = np.where(last > below, np.fmax(lo, below), lo)       # the line only follows the price while it holds
        new_above = np.where(last < above, np.fmin(hi, above), hi)
        flip = np.where(C[t] > new_above, 1.0, np.where(C[t] < new_below, -1.0, side))
        side = np.where(seen, flip, side)
        below, above, last = np.where(seen, new_below, below), np.where(seen, new_above, above), np.where(seen, C[t], last)
        out[t] = np.where(seen, side, np.nan)
    return pd.DataFrame(out, index=c.index, columns=c.columns)


def measures(w: dict) -> dict[str, pd.DataFrame]:
    h, l, c = w["high"], w["low"], w["close"]
    money = w["raw_close"] * w["volume"]             # dollars, so a split does not look like volume
    prev, typical = c.shift(1), (h + l + c) / 3
    tr = np.fmax(h - l, np.fmax((h - prev).abs(), (l - prev).abs()))
    def roll(x, n):
        return x.rolling(n, min_periods=n)
    m: dict[str, pd.DataFrame] = {"rsi": rsi(c, 14)}
    line = c.ewm(span=12, min_periods=26, adjust=False).mean() - c.ewm(span=26, min_periods=26, adjust=False).mean()
    m["macd"], m["signal"] = line, line.ewm(span=9, min_periods=9, adjust=False).mean()
    lo14, hi14 = roll(l, 14).min(), roll(h, 14).max()
    m["k"] = roll(100 * (c - lo14) / (hi14 - lo14).where(hi14 > lo14), 3).mean()
    m["d"] = roll(m["k"], 3).mean()
    mean = roll(typical, 20).mean()
    spread = sum((typical.shift(i) - mean).abs() for i in range(20)) / 20
    m["cci"] = (typical - mean) / (0.015 * spread.where(spread > 0))
    up, down = roll(money.where(typical > typical.shift(1), 0.0), 14).sum(), roll(money.where(typical < typical.shift(1), 0.0), 14).sum()
    m["mfi"] = 100 * up / (up + down).where(up + down > 0)
    mid, sd = roll(c, 20).mean(), roll(c, 20).std(ddof=0)
    m["band"] = (c - (mid - 2 * sd)) / (4 * sd).where(sd > 0)         # 0 the lower band, 1 the upper
    m["width"] = 4 * sd / mid
    rise, fall = h - h.shift(1), l.shift(1) - l
    a14 = _wilder(tr, 14)
    m["plus"] = 100 * _wilder(rise.where((rise > fall) & (rise > 0), 0.0).where(rise.notna()), 14) / a14
    m["minus"] = 100 * _wilder(fall.where((fall > rise) & (fall > 0), 0.0).where(fall.notna()), 14) / a14
    both = m["plus"] + m["minus"]
    m["adx"] = _wilder(100 * (m["plus"] - m["minus"]).abs() / both.where(both > 0), 14)
    m["aroon_up"], m["aroon_down"] = 100 * (1 - _since(roll(h, 26).max(), h, 25) / 25), 100 * (1 - _since(roll(l, 26).min(), l, 25) / 25)
    m["supertrend"] = supertrend(h, l, c, tr)
    lines = {n: (roll(h, n).max() + roll(l, n).min()) / 2 for n in (9, 26, 52)}
    m["conversion"], m["base"] = lines[9], lines[26]
    a, b = ((lines[9] + lines[26]) / 2).shift(26), lines[52].shift(26)
    m["cloud_top"], m["cloud_low"] = np.maximum(a, b), np.minimum(a, b)
    shares = money / c                               # in today's shares
    m["vwap"] = roll(typical * shares, 20).sum() / roll(shares, 20).sum()
    place = ((c - l) - (h - c)) / (h - l).where(h > l)
    m["place"] = place
    m["cmf"] = roll(place.fillna(0.0) * money, 20).sum() / roll(money, 20).sum()
    m["obv"] = (np.sign(c - prev).fillna(0.0) * shares.fillna(0.0)).cumsum()
    m["busy"] = money / roll(money, 20).mean().shift(1)
    return m


def score(m: dict, c: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(readings of ten that point up, readings that point down)."""
    pairs = [(m["rsi"], 50), (m["macd"], m["signal"]), (m["macd"], 0), (m["plus"], m["minus"]), (m["k"], 50), (m["supertrend"], 0), (m["cmf"], 0), (c, m["vwap"]), (m["aroon_up"], m["aroon_down"])]
    up = sum((x > y).astype("int8") for x, y in pairs) + (c > m["cloud_top"]).astype("int8")
    return up, sum((x < y).astype("int8") for x, y in pairs) + (c < m["cloud_low"]).astype("int8")


def setups(w: dict, ok: pd.DataFrame, m: dict | None = None) -> dict[tuple[str, int], pd.DataFrame]:
    c, m = w["close"], m or measures(w)
    ups, downs = score(m, c)
    out = {}

    def new(x: pd.DataFrame, known: pd.DataFrame) -> pd.DataFrame:
        """x is true today, was false yesterday, and yesterday could be judged."""
        return x & ~x.shift(1, fill_value=False) & known.shift(1).notna()
    for s in (1, -1):
        def flip(x, whole=100, s=s):                 # the same reading seen from the other side
            return x if s > 0 else whole - x
        p, r, k, d = s * c, flip(m["rsi"]), flip(m["k"]), flip(m["d"])
        line, sig, band, cci, mfi = s * m["macd"], s * m["signal"], flip(m["band"], 1), s * m["cci"], flip(m["mfi"])
        mine, other = (m["plus"], m["minus"]) if s > 0 else (m["minus"], m["plus"])
        au, ad = (m["aroon_up"], m["aroon_down"]) if s > 0 else (m["aroon_down"], m["aroon_up"])
        cloud, vwap, obv = (m["cloud_top"] if s > 0 else -m["cloud_low"]), s * m["vwap"], s * m["obv"]
        low5, r5 = p.rolling(5, min_periods=5).min(), r.rolling(5, min_periods=5).min()
        low35, r35 = p.rolling(35, min_periods=35).min().shift(5), r.rolling(35, min_periods=35).min().shift(5)
        top20, move = p >= p.rolling(20, min_periods=20).max(), s * (c / c.shift(1) - 1)
        edge = c.rolling(60, min_periods=60).max() if s > 0 else c.rolling(60, min_periods=60).min()
        off = s * (edge / c - 1) if s > 0 else 1 - edge / c
        out |= {("agree", s): (ups if s > 0 else downs) >= 9,
                ("rsi_turn", s): new(r > 30, r),
                ("divergence", s): (low5 < low35) & (r5 >= r35 + 5) & (r35 < 35) & (p > p.shift(1)),
                ("macd_cross", s): new(line > sig, sig) & (line < 0),
                ("macd_zero", s): new(line > 0, line),
                ("stochastic", s): new(k > d, d) & (k.shift(1) < 20),
                ("cci", s): new(cci > -100, cci),
                ("money_flow", s): new(mfi > 20, mfi),
                ("band_return", s): new(band >= 0, band),
                ("squeeze", s): recent(m["width"] <= m["width"].rolling(126, min_periods=126).min(), 5) & (band > 1),
                ("adx", s): new(m["adx"] > 25, m["adx"]) & (mine > other),
                ("aroon", s): new(au > ad, ad) & (au >= 70),
                ("donchian", s): top20 & straight(~top20.shift(1, fill_value=False), 10),
                ("supertrend", s): new(s * m["supertrend"] > 0, m["supertrend"]),
                ("ichimoku", s): new(p > cloud, cloud) & (s * (m["conversion"] - m["base"]) > 0),
                ("vwap", s): (p > vwap) & straight((p < vwap).shift(1, fill_value=False), 10),
                ("thrust", s): (m["busy"] >= 3) & (move >= 0.03) & (s * m["place"] >= 0.5),
                ("volume_leads", s): (obv >= obv.rolling(60, min_periods=60).max()) & (off >= 0.03) & (off <= 0.15)}
    return {k: v & ok for k, v in out.items()}


def latest(w: dict) -> tuple[pd.DataFrame, dict[tuple[str, int], pd.Series]]:
    """(each stock's readings, today's stocks for each setup)."""
    from barstore.lab.trade_plans import eligible
    m, c = measures(w), w["close"]
    last = {k: v.iloc[-1] for k, v in m.items()}
    px = c.iloc[-1]
    x = pd.DataFrame({"t_score": score(m, c)[0].iloc[-1].where(last["cloud_top"].notna()), "t_rsi": last["rsi"], "t_macd": (last["macd"] - last["signal"]) / px, "t_stoch": last["k"], "t_band": last["band"],
                      "t_adx": last["adx"], "t_mfi": last["mfi"], "t_cmf": last["cmf"], "t_vwap": px / last["vwap"] - 1})
    return x, {k: v.iloc[-1] for k, v in setups(w, eligible(w), m).items()}
