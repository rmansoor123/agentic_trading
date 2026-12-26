"""Headlines that move the whole market, from public feeds: fetched, filtered by fixed topic words,
merged when several outlets carry one story. Titles and links only, nothing is rewritten."""
from __future__ import annotations

import datetime as dt
import html
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

import requests

_CNBC = "https://www.cnbc.com/id/{}/device/rss/rss.html"
_DJ = "https://feeds.content.dowjones.io/public/rss/{}"
FEEDS = [("CNBC", _CNBC.format(i)) for i in (100003114, 20910258, 10000664, 19836768, 100727362)] + [
    ("MarketWatch", _DJ.format("mw_topstories")), ("MarketWatch", _DJ.format("mw_bulletins")),
    ("WSJ", _DJ.format("RSSMarketsMain")), ("BBC", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_monetary.xml")]
MAX_BYTES = 3_000_000
# first match wins; the weight ranks topics by how directly they move the index
TOPICS = [(k, w, re.compile(p, re.I)) for k, w, p in [
    ("Fed and rates", 3, r"\bfed\b|\bfomc\b|federal reserve|powell|warsh|rate (?:hike|cut|rise|decision)|raises? rates|cuts? rates|interest rates?|"
                         r"treasur(?:y|ies)|bond (?:yield|market|sell)|\byields?\b|central bank|\becb\b|bank of (?:japan|england)|mortgage rates"),
    ("Inflation and economy", 3, r"inflation|\bcpi\b|\bpce\b|\bppi\b|jobs report|payroll|jobless|unemployment|\bgdp\b|recession|consumer (?:spending|confidence|sentiment)|"
                                 r"retail sales|housing starts|home sales|manufacturing|economic growth|economy"),
    ("Trade and tariffs", 3, r"tariff|trade (?:truce|war|deal|talks)|export (?:ban|control|curb)|chip (?:law|ban)|sanction"),
    ("Oil and energy", 2, r"\boil\b|crude|\bbrent\b|\bopec|hormuz|natural gas|gasoline|diesel|energy prices"),
    ("War and politics", 2, r"(?<!card )(?<!price )(?<!bidding )(?<!streaming )\bwar\b|\biran\b|israel|ukraine|russia|taiwan|military|missile|ceasefire|shutdown|debt ceiling|supreme court"),
    ("Stock market", 2, r"stocks? (?:rise|fall|rally|slide|slip|drop|jump|sink|surge|tumble|end|close|open|extend)|stock (?:market|rally|futures)|wall street|"
                        r"s&p 500|nasdaq|\bdow\b|sell-?off|bear market|bull market|futures|volatility|santa rally"),
    ("AI and chips", 1, r"nvidia|semiconductor|chip ?(?:maker|stock)|\bai\b (?:spending|bubble|stocks|trade)|data cent(?:er|re)"),
    ("Overseas", 1, r"\bchina\b|japan|\beurope|germany|kospi|nikkei|hang seng|emerging market|\byuan\b|\byen\b|\bdollar\b"),
]]
_SKIP = re.compile(r"\?$|^(?:my|i|i['’]m|how to|should i|is it|can i|we['’]re)\b|moneyist|conversation starters|social security|most popular|"
                   r"my (?:daughter|son|husband|wife|mother|father)|here are (?:their|the) stock picks|newsletter|what to watch on", re.I)
_STOP = set("the a an of to in on for and as at by with after from over is are its it that this says say new us".split())


def parse(source: str, body: bytes) -> list[dict]:
    out = []
    for it in ET.fromstring(body).iter():
        if it.tag.rpartition("}")[2] != "item":
            continue
        f = {c.tag.rpartition("}")[2]: c.text or "" for c in it}          # RSS 1 and 2, namespaced or not
        title, link = html.unescape(f.get("title", "")).strip(), f.get("link", "").strip()
        try:
            when = parsedate_to_datetime(f["pubDate"]) if f.get("pubDate") else dt.datetime.fromisoformat(f.get("date", ""))
        except (TypeError, ValueError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
        if title and link.startswith("https://"):
            out.append({"source": source, "title": title, "link": link, "at": when.astimezone(dt.timezone.utc).isoformat()})
    return out


def _get(feed: tuple[str, str]) -> list[dict] | None:
    source, url = feed
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        return parse(source, r.content) if len(r.content) <= MAX_BYTES else None
    except (requests.RequestException, ET.ParseError):
        return None


def fetch(get=_get, feeds=None) -> tuple[list[dict], int]:
    """(articles, how many feeds answered)."""
    with ThreadPoolExecutor(5) as ex:
        got = [g for g in ex.map(get, feeds or FEEDS) if g is not None]
    return [a for g in got for a in g], len(got)


def topic(title: str) -> tuple[str, int] | None:
    if _SKIP.search(title):
        return None
    return next(((k, w) for k, w, rx in TOPICS if rx.search(title)), None)


def _words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9&]+", title.lower()) if w not in _STOP and len(w) > 1}


def pick(articles: list[dict], since: str, limit: int = 14, per_topic: int = 4) -> list[dict]:
    """The market stories since `since` (UTC ISO), biggest first: topic weight, then how many
    outlets carry it, then newest."""
    stories: list[dict] = []
    seen = set()
    for a in sorted(articles, key=lambda a: a["at"]):
        t = topic(a["title"])
        if a["at"] < since or t is None or a["link"] in seen:
            continue
        seen.add(a["link"])
        w = _words(a["title"])
        same = next((s for s in stories if len(w & s["_w"]) >= 0.5 * min(len(w), len(s["_w"])) and len(w & s["_w"]) >= 3), None)
        if same:
            same["sources"] = sorted({*same["sources"], a["source"]})
        else:
            stories.append({**a, "topic": t[0], "sources": [a["source"]], "_w": w, "_rank": t[1]})
    stories.sort(key=lambda s: s["at"], reverse=True)
    stories.sort(key=lambda s: s["_rank"] + len(s["sources"]) - 1, reverse=True)
    out, n = [], {}
    for s in stories:
        n[s["topic"]] = n.get(s["topic"], 0) + 1
        if n[s["topic"]] <= per_topic:
            out.append({k: s[k] for k in ("title", "link", "at", "topic", "sources")})
    return out[:limit]
