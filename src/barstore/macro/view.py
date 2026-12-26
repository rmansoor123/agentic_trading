"""The macro view: 25 fixed checks in 8 groups, one score, read before the open.

Each check is +1 (good for stocks), -1 (bad) or 0 (flat). A group is the mean of its checks and
the score is the mean of the groups, from -1 to +1. The rules were fixed on 2026-12-25 before any
result was seen; changing one is the user's decision. Tested on SPY since 2008
(scripts/run_macro_view_study.py): the score does not predict direction, it says how likely a
fall of 5%+ is in the next month. Economic figures are used only from their release dates.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from barstore.macro.series import asof

COUNTRIES = {"EWJ": "Japan", "FXI": "China", "EWT": "Taiwan", "EWY": "South Korea", "INDA": "India",
             "EWA": "Australia", "EWG": "Germany", "EWU": "UK", "VGK": "Europe", "EWC": "Canada",
             "EWZ": "Brazil", "EFA": "Developed ex-US", "EEM": "Emerging markets"}
OTHERS = ["SPY", "QQQ", "IWM", "GLD", "CPER", "USO", "USL", "BNO", "XLE", "HYG", "IEF", "TLT", "UUP",
          "XLY", "XLP", "SPHB", "SPLV"]
TICKERS = [*COUNTRIES, *OTHERS]
SERIES_USED = ["VIX", "VIX3M", "UST10Y", "UST2Y", "REAL_10Y", "MOVE", "DXY", "NFCI", "BAA_SPREAD", "FED_ASSETS",
               "TGA", "RRP", "CLAIMS_4W", "SAHM", "CORE_CPI", "PERMITS", "OIL", "BRENT"]
CUT = 0.25
STANCE = {
    "risk-on": "Trade both buys and shorts normally.",
    "mixed": "Trade both sides, but only the strongest setups.",
    "risk-off": "Trade both sides, but take fewer trades, and no buys in stocks below their 200-day average.",
}
MONTH, QUARTER = 21, 63


def _mean(x: pd.Series, n: int) -> pd.Series:
    return x.rolling(n, min_periods=int(n * 0.9)).mean()


def _sign(x: pd.Series, flat: float = 0.0) -> pd.Series:
    return pd.Series(np.where(x.isna(), np.nan, np.where(x > flat, 1.0, np.where(x < -flat, -1.0, 0.0))), index=x.index)


def _growth(series: pd.DataFrame, sid: str, months: int) -> pd.DataFrame:
    """Annualised growth over `months`, on the release dates of `sid`."""
    s = series[series["series"] == sid].sort_values("date")
    v = (s["value"] / s["value"].shift(months)) ** (12 / months) - 1
    return s.assign(value=v).dropna(subset=["value"])


def label(score: float) -> str:
    return "risk-on" if score > CUT else "risk-off" if score < -CUT else "mixed"


def checks(px: pd.DataFrame, series: pd.DataFrame, breadth200: pd.Series) -> dict[str, list[tuple]]:
    """{group: [(name, sign series, value series, how to write the value)]}. px: adjusted closes,
    one column a ticker, index ISO dates."""
    ix = px.index
    s = {k: asof(series, k, ix) for k in SERIES_USED}

    def over(x, n=200):
        return x / _mean(x, n) - 1

    abroad = pd.concat([over(px[c]) for c in COUNTRIES], axis=1)
    share = (abroad > 0).sum(axis=1) / abroad.notna().sum(axis=1).replace(0, np.nan)
    liquidity = (s["FED_ASSETS"] - s["TGA"]) / 1e3 - s["RRP"]
    cpi3, cpi12 = (asof(_growth(series, "CORE_CPI", n), "CORE_CPI", ix) for n in (3, 12))
    b = breadth200.reindex(ix).ffill()
    move_mid = s["MOVE"].rolling(252, min_periods=200).median()
    claims = s["CLAIMS_4W"] / _mean(s["CLAIMS_4W"], 126) - 1

    def ma(name, t):
        return (name, _sign(over(px[t])), over(px[t]), "pct")

    def chg(name, x, flat, good_up, how, n=QUARTER, rel=False):
        d = x.pct_change(n, fill_method=None) if rel else x.diff(n)
        return (name, _sign(d, flat) * (1 if good_up else -1), d, how)

    ratio = lambda a, c: px[a] / px[c]                                             # noqa: E731
    return {
        "US trend": [ma("SPY vs its 200-day average", "SPY"), ma("QQQ vs its 200-day average", "QQQ"),
                     ma("Small caps (IWM) vs their 200-day average", "IWM"),
                     ("Stocks above their 200-day average", _sign(b - 0.5), b, "share")],
        "Global markets": [("World markets above their 200-day average", _sign(share - 0.5), share, "share"),
                           chg("Developed markets, 3 months", px["EFA"], 0, True, "pct", rel=True),
                           chg("Emerging markets, 3 months", px["EEM"], 0, True, "pct", rel=True),
                           chg("Copper vs gold, 3 months", ratio("CPER", "GLD"), 0, True, "pct", rel=True)],
        "Interest rates": [chg("10-year yield, 3-month change", s["UST10Y"], 0.1, False, "pts"),
                           chg("2-year yield, 3-month change", s["UST2Y"], 0.1, False, "pts"),
                           chg("10-year yield after inflation, 3-month change", s["REAL_10Y"], 0.1, False, "pts"),
                           ("Bond volatility (MOVE) vs its one-year middle", -_sign(s["MOVE"] - move_mid),
                            s["MOVE"] / move_mid - 1, "pct")],
        "Dollar and liquidity": [chg("Dollar index, 3 months", s["DXY"], 0.01, False, "pct", rel=True),
                                 chg("Fed liquidity, 3 months", liquidity, 0.005, True, "pct", rel=True),
                                 chg("Financial conditions, 3-month change", s["NFCI"], 0.02, False, "num")],
        "Credit and fear": [("Risky vs safe bonds (HYG/IEF) vs 200-day", _sign(over(ratio("HYG", "IEF"))),
                             over(ratio("HYG", "IEF")), "pct"),
                            chg("Corporate credit spread, 3-month change", s["BAA_SPREAD"], 0.05, False, "pts"),
                            ("VIX vs 3-month VIX", -_sign(s["VIX"] / s["VIX3M"] - 1), s["VIX"] / s["VIX3M"] - 1, "pct"),
                            ("VIX (under 20 is calm)", -_sign(s["VIX"] - 20), s["VIX"], "level")],
        "Economy": [("Jobless claims vs their 6-month average", -_sign(claims, 0.02), claims, "pct"),
                    ("Recession indicator (Sahm, under 0.3 is fine)", -_sign(s["SAHM"] - 0.3), s["SAHM"], "num"),
                    ("Core inflation, 3-month pace vs 12-month", -_sign(cpi3 - cpi12, 0.002), (cpi3 - cpi12) * 100, "pts"),
                    chg("Building permits, 6 months", s["PERMITS"], 0.02, True, "pct", 126, True)],
        "Risk appetite": [("Consumer luxuries vs staples (XLY/XLP) vs 200-day", _sign(over(ratio("XLY", "XLP"))),
                           over(ratio("XLY", "XLP")), "pct"),
                          ("Volatile vs steady stocks (SPHB/SPLV) vs 200-day", _sign(over(ratio("SPHB", "SPLV"))),
                           over(ratio("SPHB", "SPLV")), "pct")],
        "Oil shock": [chg("Oil fund (USO), 3 months; a 15%+ jump is bad", px["USO"], 0.15, False, "pct", rel=True)],
    }


def scores(groups: dict[str, list[tuple]]) -> tuple[pd.DataFrame, pd.Series]:
    g = pd.DataFrame({k: pd.concat([c[1] for c in v], axis=1).mean(axis=1) for k, v in groups.items()})
    return g, g.mean(axis=1)


def _text(v: float, how: str) -> str:
    if pd.isna(v):
        return "no data"
    return {"pct": f"{v:+.1%}", "share": f"{v:.0%}", "pts": f"{v:+.2f} points", "num": f"{v:+.2f}", "level": f"{v:.1f}"}[how]


def _ret(x: pd.Series, n: int) -> float | None:
    x = x.dropna()
    return float(x.iloc[-1] / x.iloc[-1 - n] - 1) if len(x) > n else None


def _latest(series: pd.DataFrame, sid: str) -> dict | None:
    s = series[series["series"] == sid].sort_values("date")
    return None if s.empty else {"value": float(s["value"].iloc[-1]), "date": str(s["date"].iloc[-1])}


def oil_view(px: pd.DataFrame, series: pd.DataFrame) -> dict:
    """Trend of the oil fund against its 50- and 200-day averages, and whether near contracts are
    gaining on later ones (tight supply) or losing."""
    u = px["USO"].dropna()
    a50, a200 = (float(u.iloc[-1] / u.tail(n).mean() - 1) for n in (50, 200))
    curve = _ret(px["USO"] / px["USL"], QUARTER)
    trend = "rising" if a50 > 0 and a200 > 0 else "falling" if a50 < 0 and a200 < 0 else "mixed"
    return {"trend": trend, "vs_50": a50, "vs_200": a200, "month": _ret(u, MONTH), "quarter": _ret(u, QUARTER),
            "curve": curve, "supply": None if curve is None else "tightening" if curve > 0.02 else "loosening" if curve < -0.02 else "steady",
            "wti": _latest(series, "OIL"), "brent": _latest(series, "BRENT"), "energy_quarter": _ret(px["XLE"], QUARTER)}


def with_live(px: pd.DataFrame, today: str, prices: pd.Series) -> pd.DataFrame:
    """px plus a row for this morning: the pre-market price where there is one, else the last close."""
    if today <= str(px.index[-1]) or prices.dropna().empty:
        return px
    row = prices.reindex(px.columns).fillna(px.ffill().iloc[-1])
    return pd.concat([px, row.to_frame(today).T.astype("float64")])


def assess(px: pd.DataFrame, series: pd.DataFrame, breadth200: pd.Series) -> dict:
    groups = checks(px, series, breadth200)
    g, sc = scores(groups)
    now = float(sc.iloc[-1])
    out = []
    for name, cs in groups.items():
        out.append({"name": name, "score": float(g[name].iloc[-1]), "month_ago": float(g[name].iloc[-1 - MONTH]),
                    "checks": [{"name": n, "sign": None if pd.isna(x.iloc[-1]) else int(x.iloc[-1]),
                                "value": _text(v.iloc[-1], how)} for n, x, v, how in cs]})
    missing = [c["name"] for k in out for c in k["checks"] if c["sign"] is None]
    world = [{"ticker": t, "name": n, "month": _ret(px[t], MONTH), "quarter": _ret(px[t], QUARTER),
              "vs_200": float(px[t].iloc[-1] / px[t].tail(200).mean() - 1)} for t, n in COUNTRIES.items()]
    levels = {k: _latest(series, k) for k in ("UST10Y", "UST2Y", "VIX", "DXY", "MOVE")}
    return {"score": now, "label": label(now), "stance": STANCE[label(now)], "cut": CUT,
            "week_ago": float(sc.iloc[-6]), "month_ago": float(sc.iloc[-1 - MONTH]),
            "history": [{"date": str(d), "score": round(float(v), 3)} for d, v in sc.tail(126).items()],
            "groups": out, "missing": missing, "oil": oil_view(px, series), "world": world, "levels": levels}
