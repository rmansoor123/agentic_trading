"""Currencies and countries for the macro view. Information only: nothing here enters the score."""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd

from barstore.macro import board
from barstore.market_news import _DJ, _CNBC, _words

# (pair, group, the currency named first, the second)
PAIRS = [("EURUSD", "Major", "Euro", "US dollar"), ("GBPUSD", "Major", "British pound", "US dollar"),
         ("USDJPY", "Major", "US dollar", "Japanese yen"), ("USDCHF", "Major", "US dollar", "Swiss franc"),
         ("AUDUSD", "Major", "Australian dollar", "US dollar"), ("NZDUSD", "Major", "New Zealand dollar", "US dollar"),
         ("USDCAD", "Major", "US dollar", "Canadian dollar"),
         ("USDCNH", "Emerging", "US dollar", "Chinese yuan"), ("USDINR", "Emerging", "US dollar", "Indian rupee"),
         ("USDKRW", "Emerging", "US dollar", "Korean won"), ("USDTWD", "Emerging", "US dollar", "Taiwan dollar"),
         ("USDBRL", "Emerging", "US dollar", "Brazilian real"), ("USDMXN", "Emerging", "US dollar", "Mexican peso"),
         ("EURJPY", "Cross", "Euro", "Japanese yen"), ("AUDJPY", "Cross", "Australian dollar", "Japanese yen"),
         ("EURGBP", "Cross", "Euro", "British pound")]
FLAT = 0.005                       # a month's move under 0.5% is "little changed"
DOLLAR_FLAT = 0.01

# code, name, stock fund, dollar pair, words in a headline that name it
COUNTRIES = [(c, n, etf, fx, re.compile(rx, re.I)) for c, n, etf, fx, rx in [
    ("CN", "China", "FXI", "USDCNH", r"\bchin(?:a|ese)\b|beijing|\byuan\b|hong kong|\bpboc\b"),
    ("JP", "Japan", "EWJ", "USDJPY", r"\bjapan(?:ese)?\b(?! tobacco)|tokyo|\byen\b|nikkei|\bboj\b|takaichi"),
    ("EU", "Eurozone", "VGK", "EURUSD", r"euro ?zone|\becb\b|european (?:central|union)|\beu\b|german|france|french|ital(?:y|ian)|\bspain|\beurope\b"),
    ("UK", "United Kingdom", "EWU", "GBPUSD", r"\buk\b|\bbrit(?:ain|ish)\b|bank of england|\bgilts?\b|sterling|\bftse\b"),
    ("IN", "India", "INDA", "USDINR", r"\bindia(?:n|['’]s)?\b|rupee|\bnifty\b|sensex|\brbi\b"),
    ("KR", "South Korea", "EWY", "USDKRW", r"\bkorean?\b|\bkospi\b|seoul|samsung|sk hynix"),
    ("TW", "Taiwan", "EWT", "USDTWD", r"taiwan|\btsmc\b|taipei"),
    ("CA", "Canada", "EWC", "USDCAD", r"canad(?:a|ian)|loonie|ottawa"),
    ("AU", "Australia", "EWA", "AUDUSD", r"australia|\brba\b|\basx\b"),
    ("BR", "Brazil", "EWZ", "USDBRL", r"brazil|\blula\b|petrobras"),
    ("MX", "Mexico", "EWW", "USDMXN", r"mexic(?:o|an)|sheinbaum|banxico"),
    ("ME", "Middle East", None, None, r"\biran|israel|saudi|hormuz|\bgulf\b|\buae\b|houthi|\bqatar"),
    ("RU", "Russia and Ukraine", None, None, r"russia|ukrain|\bkyiv\b|moscow|kremlin"),
]]
_BBC = "https://feeds.bbci.co.uk/news/{}/rss.xml"
_ET = "https://economictimes.indiatimes.com/{}.cms"
FEEDS = [("CNBC", _CNBC.format(i)) for i in (19832390, 19794221, 100727362, 20910258, 19836768)] + [
    ("WSJ", _DJ.format("RSSWorldNews")), ("WSJ", _DJ.format("socialeconomyfeed")), ("WSJ", _DJ.format("RSSMarketsMain")),
    ("BBC", _BBC.format("business")), ("BBC", _BBC.format("world")),
    ("South China Morning Post", "https://www.scmp.com/rss/318421/feed"), ("South China Morning Post", "https://www.scmp.com/rss/92/feed"),
    ("Economic Times", _ET.format("news/economy/rssfeeds/1373380680")), ("Economic Times", _ET.format("markets/rssfeeds/1977021501")),
    ("Japan Times", "https://www.japantimes.co.jp/feed/"), ("CBC", "https://www.cbc.ca/webfeed/rss/rss-business"),
    ("ABC Australia", "https://www.abc.net.au/news/feed/51892/rss.xml"), ("DW", "https://rss.dw.com/rdf/rss-en-bus"),
    ("MercoPress", "https://en.mercopress.com/rss/brazil")]
MIN_FEEDS = 10
# local outlets often leave the country out of the title
HOME = {"South China Morning Post": "CN", "Economic Times": "IN", "CBC": "CA", "ABC Australia": "AU"}
_MACRO = re.compile(
    r"econom|\bgdp\b|inflation|deflation|(?:interest|policy|mortgage) rates?|rate (?:hike|cut|rise|decision)|(?:raises?|cuts?|holds?) rates|central bank|"
    r"\becb\b|\bboj\b|\brba\b|\brbi\b|\bpboc\b|bank of (?:england|canada|japan)|\bexports?\b|\bimports?\b|tariff|\btrade\b|stock (?:market|rally)|stocks? (?:rise|fall|rally|slide|drop|jump|surge)|"
    r"shares (?:rise|fall|slide|drop|jump|surge)|\bkospi\b|nikkei|hang seng|sensex|nifty|\bftse\b|\byields?\b|\bbonds?\b|\byen\b|\byuan\b|\brupee\b|\bpound\b|currency|budget|\bdebt\b|fiscal|"
    r"stimulus|property (?:market|sector|crisis)|housing (?:market|crisis|prices?)|recession|unemployment|jobless|manufactur|factory|\bpmi\b|\btax(?:es)?\b|chips?\b|semiconductor|rare earth|"
    r"\boil\b|crude|\bgas\b|energy|sanction|election|prime minister|foreign investment|\bipos?\b", re.I)
_CONFLICT = re.compile(r"attack|strike|missile|drone|ceasefire|truce|\bwar\b|military|nuclear|airspace|invasion|peace talks|hormuz|tanker", re.I)
_US = re.compile(r"\bu\.?s\.?\b|wall street|\bfed\b|\btrump\b", re.I)
_SKIP = re.compile(r"\?$|^opinion\b|^(?:top|up to|these|how|why)\b|^\d+ |\b\d+ (?:stocks|expectations|figures|others)|check details|newsletter|tourist|boxing|movie|recipe|donation|"
                   r"these \d+|crypto(?:graphy)|obituar", re.I)


def _change(x: pd.Series, n: int) -> float | None:
    return float(x.iloc[-1] / x.iloc[-1 - n] - 1) if len(x) > n else None


def pair_row(pair: str, history: pd.DataFrame, quote: dict | None, today: str) -> dict:
    """history: date, value (one close a day). Weekend rows are dropped; a quote from `today`
    replaces or adds today's value."""
    _, group, first, second = next(p for p in PAIRS if p[0] == pair)
    s = history.drop_duplicates("date", keep="last").set_index("date")["value"].astype("float64").sort_index()
    s = s[pd.to_datetime(s.index).dayofweek < 5]
    if quote:
        day = dt.datetime.fromtimestamp(quote["time"], dt.timezone.utc).date()
        if day.weekday() < 5 and day.isoformat() >= str(s.index[-1]) and day.isoformat() <= today:
            s.loc[day.isoformat()] = quote["price"]
    month = _change(s, 21)
    strong = None if month is None else "little changed" if abs(month) < FLAT else f"{first if month > 0 else second} stronger"
    return {"pair": f"{pair[:3]}/{pair[3:]}", "code": pair, "group": group, "price": float(s.iloc[-1]), "date": str(s.index[-1]),
            **{k: v for k, v in board.moves(s, "pct").items() if k in ("moves", "z", "range")},
            "day": _change(s, 1), "week": _change(s, 5), "month": month, "quarter": _change(s, 63),
            "vs_200": float(s.iloc[-1] / s.tail(200).mean() - 1) if len(s) >= 200 else None, "reading": strong}


def against_dollar(row: dict, key: str) -> float | None:
    """The other currency's move against the dollar (+ = it gained)."""
    v = row[key]
    if v is None or "USD" not in row["code"]:
        return None
    return v if row["code"].endswith("USD") else 1 / (1 + v) - 1


def fx_summary(rows: list[dict]) -> dict:
    out = {}
    for key in ("month", "quarter"):
        m = {r["pair"]: against_dollar(r, key) for r in rows}
        m = {k: v for k, v in m.items() if v is not None}
        if not m:
            continue
        lost, gained = sum(v < -DOLLAR_FLAT for v in m.values()), sum(v > DOLLAR_FLAT for v in m.values())
        name = {f"{p[:3]}/{p[3:]}": (a if b == "US dollar" else b) for p, _, a, b in PAIRS}
        best, worst = max(m, key=m.get), min(m, key=m.get)
        out[key] = {"dollar_up": lost, "dollar_down": gained, "of": len(m), "best": name[best], "best_move": m[best],
                    "worst": name[worst], "worst_move": m[worst]}
    return out


def country_of(article: dict) -> list[str]:
    hit = [c for c, _, _, _, rx in COUNTRIES if rx.search(article["title"])]
    home = HOME.get(article["source"])
    return hit or ([home] if home and not _US.search(article["title"]) else [])


def country_news(articles: list[dict], since: str, limit: int = 4) -> dict[str, list[dict]]:
    """{country code: newest economic headlines since `since`}; conflict counts for the two war zones.
    A headline naming two countries is listed under both."""
    out: dict[str, list[dict]] = {c[0]: [] for c in COUNTRIES}
    seen = set()
    for a in sorted(articles, key=lambda a: a["at"], reverse=True):
        t = a["title"]
        if a["at"] < since or a["link"] in seen or _SKIP.search(t):
            continue
        seen.add(a["link"])
        w = _words(t)
        for c in country_of(a):
            if not (_MACRO.search(t) or (c in ("ME", "RU") and _CONFLICT.search(t))):
                continue
            if len(out[c]) < limit and all(len(w & x["_w"]) < max(3, 0.5 * min(len(w), len(x["_w"]))) for x in out[c]):
                out[c].append({**a, "_w": w})
    return {c: [{k: x[k] for k in ("title", "link", "at", "source")} for x in v] for c, v in out.items()}


def country_events(events: pd.DataFrame, now: pd.Timestamp, each: int = 3) -> dict[str, list[dict]]:
    """Medium and high importance figures: the latest released, and the next due. Times are UTC."""
    if events.empty:
        return {"released": [], "next": []}
    e = events[events["importance"].isin(["high", "medium"])].copy()
    e["at"] = pd.to_datetime(e["date"], utc=True)
    e = e.sort_values("at").drop_duplicates(["at", "event"])

    def rec(x):
        num = lambda v: None if pd.isna(v) else float(v)                            # noqa: E731
        return [{"at": r["at"].isoformat(), "event": r["event"], "high": r["importance"] == "high", "actual": num(r["actual"]),
                 "estimate": num(r["estimate"]), "previous": num(r["previous"]), "unit": r["unit"] or ""} for _, r in x.iterrows()]
    done = e[(e["at"] <= now) & e["actual"].notna()]
    return {"released": rec(done.tail(each).iloc[::-1]), "next": rec(e[e["at"] > now].head(each))}
