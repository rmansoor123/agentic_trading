"""Step 2 of the user's order of work: which sectors and industries lead and lag.

One tested rule (scripts/run_industry_view_study.py): industries ranked by their return from 126 to 21
sessions ago. While the average industry is above its 200-day average the strongest fifth went on
to beat the average industry and the weakest fifth to trail it; below it the pattern reversed. Weak evidence
(under the lab's bar), so it says where to look first, never what to trade. Everything else is description.
"""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd

from barstore.macro import board as K
from barstore.market_news import _CNBC, _SKIP, _words

MIN_MEMBERS, TOP, BOTTOM = 5, 0.8, 0.2
MIN_CAP = 2e9
FUNDS = {"Technology": "XLK", "Financial Services": "XLF", "Healthcare": "XLV", "Energy": "XLE", "Industrials": "XLI", "Utilities": "XLU",
         "Consumer Defensive": "XLP", "Consumer Cyclical": "XLY", "Communication Services": "XLC", "Basic Materials": "XLB", "Real Estate": "XLRE"}
EACH = 4                 # strongest and weakest stocks shown inside an industry
NEWS_DAYS, PER_SECTOR, MIN_FEEDS = 4, 4, 6
_DIVE = "https://www.{}.com/feeds/news/"
# CNBC files the same story under many sectors, so its headlines must also name the sector's business
FEEDS = {
    "Technology": [("CNBC", _CNBC.format(19854910))],
    "Healthcare": [("BioPharma Dive", _DIVE.format("biopharmadive")), ("CNBC", _CNBC.format(10000108))],
    "Energy": [("OilPrice", "https://oilprice.com/rss/main"), ("CNBC", _CNBC.format(19836768))],
    "Financial Services": [("Banking Dive", _DIVE.format("bankingdive")), ("CNBC", _CNBC.format(10000664))],
    "Real Estate": [("HousingWire", "https://www.housingwire.com/feed/"), ("CNBC", _CNBC.format(10000115))],
    "Consumer Cyclical": [("Retail Dive", _DIVE.format("retaildive")), ("CNBC", _CNBC.format(10000116)), ("CNBC", _CNBC.format(10000101))],
    "Consumer Defensive": [("Food Dive", _DIVE.format("fooddive"))],
    "Communication Services": [("CNBC", _CNBC.format(10000110))],
    "Industrials": [("Manufacturing Dive", _DIVE.format("manufacturingdive")), ("Defense News", "https://www.defensenews.com/arc/outboundfeeds/rss/")],
    "Utilities": [("Utility Dive", _DIVE.format("utilitydive"))],
    "Basic Materials": [("Mining Technology", "https://www.mining-technology.com/feed/"), ("The Northern Miner", "https://www.northernminer.com/feed/")],
}
_ABOUT = {k: re.compile(p, re.I) for k, p in {
    "Technology": r"\bai\b|chip|semiconductor|software|cloud|cyber|data cent|nvidia|apple|microsoft|oracle|tech\b",
    "Healthcare": r"drug|fda|vaccine|cancer|obesity|health|pharma|biotech|medic|hospital|insurer",
    "Energy": r"\boil\b|crude|natural gas|opec|energy|drill|refin|pipeline|solar|nuclear|power",
    "Financial Services": r"\bbank|lender|credit|insur|asset manage|private equity|broker|payment|fintech|capital one|goldman|jpmorgan",
    "Real Estate": r"hous|home|mortgage|real estate|office|landlord|property|proptech|\brent|reit",
    "Consumer Cyclical": r"retail|shopping|store|apparel|shoe|restaurant|starbucks|amazon|auto|car\b|vehicle|\bev\b|tesla|travel|hotel|airbnb",
    "Communication Services": r"stream|media|disney|comcast|netflix|\btv\b|film|movie|box office|telecom|advertis|paramount|warner|alphabet|google|meta\b"}.items()}
_NOISE = re.compile(r"cramer|gifts?\b|interview|newsletter|by the numbers|podcast|webinar|sponsored|renews ['‘]", re.I)


def momentum(level: pd.DataFrame) -> pd.DataFrame:
    """The tested ranking: return from 126 to 21 sessions ago."""
    return level.shift(21) / level.shift(126) - 1


def tide(level: pd.DataFrame) -> pd.Series:
    """The average industry over its own 200-day average, minus 1."""
    m = (1 + level.pct_change(fill_method=None).mean(axis=1)).cumprod()
    return m / m.rolling(200).mean() - 1


def _levels(ind: pd.DataFrame, level: str, col: str) -> pd.DataFrame:
    x = ind[ind["level"] == level]
    p = x.pivot(index="date", columns="group", values=col)
    p = p.where(x.pivot(index="date", columns="group", values="n") >= MIN_MEMBERS)
    p.index = p.index.astype(str)
    return p.loc[:, p.iloc[-1].notna()]


def _early(members: pd.DataFrame, early: pd.Series) -> float | None:
    d = members[members.index.isin(early.index)]
    if len(d) < 3:
        return None
    return float((early.reindex(d.index) / d["close"] - 1).clip(-0.5, 1.0).mean())


def _stock(t: str, r: pd.Series, early: pd.Series) -> dict:
    def f(k):
        return float(r[k]) if pd.notna(r[k]) else None
    return {"ticker": t, "name": str(r["name"]).split(" - ")[0], "market_cap": f("market_cap"), "now": float(early[t] / r["close"] - 1) if t in early.index else None,
            "1D": f("ret_1d"), "5D": f("ret_5d"), "1M": f("mom_21"), "3M": f("mom_63"), "above_200": bool(r["close"] > r["ma200"]) if pd.notna(r["ma200"]) else None}


def assess(ind: pd.DataFrame, stocks: pd.DataFrame, funds: pd.DataFrame, early: pd.Series, last: str) -> dict:
    """ind: data/macro/industries.parquet. stocks: one row a ticker with name, sector, industry,
    market_cap, close and the nightly returns. funds: closes of FUNDS by date. early: this morning's confirmed prices."""
    day = str(ind["date"].astype(str).max())
    if day != last:
        raise RuntimeError(f"industry indexes end {day}, not {last}")
    level = _levels(ind, "industry", "index_ew")
    rank = momentum(level).iloc[-1].rank(pct=True)
    t = float(tide(level).iloc[-1])
    now = ind[ind["date"].astype(str) == day].set_index(["level", "group"])
    big = stocks[stocks["market_cap"] >= MIN_CAP]
    parent = stocks.groupby("industry")["sector"].agg(lambda s: s.mode().iloc[0] if s.notna().any() else None)

    def row(kind, g, s, gap):
        x = now.loc[(kind, g)]
        return {"id": g, "name": g, "unit": "pct", "worse_up": False, "stale": False, **K.moves(K.clean(s), "pct"), "now": gap,
                "members": int(x["n"]), "breadth": float(x["breadth_50"]) if pd.notna(x["breadth_50"]) else None}
    sectors = [row("sector", g, funds[f], float(early[f] / funds[f].iloc[-1] - 1) if f in early.index else None) | {"fund": f}
               for g, f in FUNDS.items() if f in funds and ("sector", g) in now.index]
    sectors.sort(key=lambda r: -(r["moves"]["1M"] or 0))
    rows = []
    for g in level:
        r = row("industry", g, level[g], _early(stocks[stocks["industry"] == g], early))
        k = float(rank[g]) if pd.notna(rank[g]) else None
        r |= {"sector": parent.get(g), "rank": k, "side": None if k is None else "strong" if k > TOP else "weak" if k <= BOTTOM else None}
        m = big[big["industry"] == g].dropna(subset=["mom_63"]).sort_values("mom_63", ascending=False)
        half = min(EACH, len(m) // 2) if len(m) < 2 * EACH else EACH
        r["best"] = [_stock(t_, x, early) for t_, x in m.head(half or len(m)).iterrows()]
        r["worst"] = [_stock(t_, x, early) for t_, x in m.tail(half)[::-1].iterrows()] if half else []
        rows.append(r)
    rows.sort(key=lambda r: -(r["rank"] or 0))
    month = [r["moves"]["1M"] for r in rows if r["moves"]["1M"] is not None]
    return {"tide": t, "tilt": t > 0, "sectors": sectors, "industries": rows, "rising": sum(x > 0 for x in month), "counted": len(month),
            "unusual": K.unusual([{"name": r["sector"] or "", "rows": [r]} for r in rows], limit=8)}


def news(articles: dict[str, list[dict]], now: dt.datetime) -> dict[str, list[dict]]:
    """{sector: newest headlines}, each story once."""
    since = (now.astimezone(dt.timezone.utc) - dt.timedelta(days=NEWS_DAYS)).isoformat()
    out = {}
    for sector, arts in articles.items():
        kept: list[dict] = []
        for a in sorted(arts, key=lambda a: a["at"], reverse=True):
            w = _words(a["title"])
            if (a["at"] < since or _SKIP.search(a["title"]) or _NOISE.search(a["title"])
                    or (a["source"] == "CNBC" and not _ABOUT[sector].search(a["title"]))
                    or any(len(w & _words(k["title"])) >= 0.5 * min(len(w), len(_words(k["title"]))) for k in kept)):
                continue
            kept.append(a)
        out[sector] = kept[:PER_SECTOR]
    return out
