"""The state of the market on several separate dimensions (the user's regime model), each with its reading. It describes today; it does not forecast: of eleven
market-level rules tested since 1994 none told the S&P's next month apart (best t 1.0), but stress readings do go with larger swings."""
from __future__ import annotations

import numpy as np
import pandas as pd

DIMENSIONS = ("Direction", "Trend strength", "Momentum", "Volatility", "Stress", "Breadth", "Leadership", "Moving together", "Credit", "Financial conditions", "Interest rates", "Dealer hedging")


def asof(series: pd.DataFrame, name: str, day: str) -> pd.Series:
    """The values of one macro series known by `day`, oldest first."""
    x = series[(series["series"] == name) & (series["available"].astype(str).str[:10] <= day)]
    return x.sort_values("date").drop_duplicates("date", keep="last").set_index("date")["value"].astype(float).dropna()


def adx(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> float:
    up, down = high.diff(), -low.diff()
    rng = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    w = lambda x: x.ewm(alpha=1 / n, min_periods=n).mean()
    p, m = w(up.where((up > down) & (up > 0), 0.0)) / w(rng), w(down.where((down > up) & (down > 0), 0.0)) / w(rng)
    return float(w((p - m).abs() / (p + m)).iloc[-1] * 100)


def states(spy: pd.DataFrame, series: pd.DataFrame, breadth: pd.DataFrame, daily: pd.DataFrame, groups: list[dict], day: str) -> dict:
    """{dimensions: [{name, state, reading, tone}], tags: which strategy conditions hold}. tone: good, bad or plain, for buyers. `daily`: stock returns, last 63 sessions.
    A dimension without fresh data says so."""
    c, out = spy["close"], []
    add = lambda name, state, reading, tone="plain": out.append({"name": name, "state": state, "reading": reading, "tone": tone})
    a50, a200 = c.rolling(50).mean(), c.rolling(200).mean()
    over, rising = c.iloc[-1] > a200.iloc[-1], a200.iloc[-1] > a200.iloc[-22]
    direction = "Rising" if over and a50.iloc[-1] > a200.iloc[-1] else "Falling" if not over and a50.iloc[-1] < a200.iloc[-1] else "Turning"
    add("Direction", direction, f"S&P 500 {c.iloc[-1] / a200.iloc[-1] - 1:+.1%} from its 200-day average, which is {'rising' if rising else 'falling'}", {"Rising": "good", "Falling": "bad"}.get(direction, "plain"))
    s = adx(spy["high"], spy["low"], c)
    add("Trend strength", "Strong" if s >= 25 else "Moderate" if s >= 20 else "Weak", f"ADX {s:.0f}; 25 and more is strong")
    m, before = c.iloc[-1] / c.iloc[-22] - 1, c.iloc[-22] / c.iloc[-43] - 1
    add("Momentum", "Speeding up" if m > before + 0.01 else "Slowing" if m < before - 0.01 else "Steady", f"{m:+.1%} this month, {before:+.1%} the month before", "good" if m > before + 0.01 else "bad" if m < before - 0.01 else "plain")

    def fresh(name: str, days: int = 12):
        x = asof(series, name, day)
        return x if len(x) > 260 and (pd.Timestamp(day) - pd.Timestamp(str(x.index[-1]))).days <= days else None
    missing = lambda name: add(name, "Not known", "No recent data")
    v, v3 = fresh("VIX"), fresh("VIX3M")
    vol = None
    if v is None:
        missing("Volatility")
    else:
        p = float((v.tail(252) <= v.iloc[-1]).mean())
        vol = "Extreme" if v.iloc[-1] >= 35 else "High" if p >= 0.8 else "Low" if p <= 0.2 else "Normal"
        add("Volatility", vol, f"VIX {v.iloc[-1]:.1f}, higher than {p:.0%} of the past year", "bad" if vol in ("High", "Extreme") else "plain")
    if v is None or v3 is None:
        missing("Stress")
    else:
        hot = v.iloc[-1] > v3.iloc[-1]
        add("Stress", "Stressed" if hot else "Calm", f"VIX {v.iloc[-1]:.1f} against {v3.iloc[-1]:.1f} for three months; above it, swings have been twice as large", "bad" if hot else "good")
    b = breadth[breadth["date"].astype(str) <= day].sort_values("date").tail(30)["pct_above_50"].astype(float)
    if len(b) < 22:
        missing("Breadth")
    else:
        ch = b.iloc[-1] - b.iloc[-22]
        add("Breadth", "Widening" if ch >= 0.05 else "Narrowing" if ch <= -0.05 else "Stable", f"{b.iloc[-1]:.0%} of stocks above their 50-day average, {b.iloc[-22]:.0%} a month ago", "good" if ch >= 0.05 else "bad" if ch <= -0.05 else "plain")
    ind = [g for g in groups if g["kind"] == "industry"]
    nu, nd = sum(g["wave"] == "up" for g in ind), sum(g["wave"] == "down" for g in ind)
    add("Leadership", "Split" if nu >= 5 and nd >= 5 else "Broad rise" if nu > nd else "Broad fall" if nd > nu else "None", f"{nu} industries in a wave up and {nd} in a wave down, of {len(ind)}")
    x = daily.dropna(axis=1, thresh=int(len(daily) * 0.9)).fillna(0.0)
    if x.shape[1] >= 20:                             # average correlation from the variance of the equal-weight average
        k, sd = x.shape[1], x.std()
        rho = float((x.mean(axis=1).var() * k * k - (sd ** 2).sum()) / (sd.sum() ** 2 - (sd ** 2).sum()))
        add("Moving together", "High" if rho >= 0.4 else "Low" if rho <= 0.15 else "Normal", f"average correlation {rho:.2f} over three months; low means picking stocks matters more")
    else:
        missing("Moving together")
    for name, key, unit, step, worse, better in (("Credit", "BAA_SPREAD", " points", 0.1, "Worsening", "Improving"), ("Financial conditions", "NFCI", "", 0.03, "Tightening", "Easing"), ("Interest rates", "UST2Y", "%", 0.15, "Rising", "Falling")):
        y = fresh(key, 20)
        if y is None:
            missing(name)
            continue
        old = float(y[[str(d) <= (pd.Timestamp(day) - pd.Timedelta(days=91)).strftime("%Y-%m-%d") for d in y.index]].iloc[-1])
        d = float(y.iloc[-1]) - old
        what = {"Credit": "Corporate bond spread", "Financial conditions": "Chicago Fed index (below zero is loose)", "Interest rates": "Two-year Treasury"}[name]
        add(name, worse if d >= step else better if d <= -step else "Stable", f"{what} {y.iloc[-1]:.2f}{unit}, {old:.2f}{unit} three months ago", "bad" if d >= step else "good" if d <= -step else "plain")
    g = fresh("GEX")
    if g is None:
        missing("Dealer hedging")
    else:
        p = float((g.tail(252) <= g.iloc[-1]).mean())
        add("Dealer hedging", "Feeds moves" if p <= 0.2 else "Calms moves" if p >= 0.8 else "Normal", f"gamma estimate higher than {p:.0%} of the past year", "bad" if p <= 0.2 else "plain")
    tags = ["any", {"Rising": "up", "Falling": "down"}.get(direction, "side")] + (["side"] if s < 20 and direction != "Turning" else []) + (["quiet"] if vol == "Low" else ["wild"] if vol in ("High", "Extreme") else [])
    return {"dimensions": out, "tags": tags}
