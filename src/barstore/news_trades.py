"""Tradeable news before the open: groups of stocks moving together on one story, then single stocks on solid news of their own, for
buys and shorts, and what became of earlier ones. Rules: docs/superpowers/specs/2026-12-30-news-trades-design.md. No orders."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from barstore.news_reason import ADVERT, LABELS, reason
from barstore.themes import THEMES
from barstore.watchlist import _FILLER

MIN_GROUP, MIN_MOVING, SHARE = 4, 3, 0.40
STOCK_GAP, GROUP_GAP, MAX_GAP = 0.015, 0.0075, 0.40
ASK, CARDS, EACH, LOOK = 5, 3, 3, 8                    # stocks asked for news, trades a side, stocks a trade, groups looked at a side
SINGLE_GAP, MIN_EARLY = 0.03, 250_000                  # a stock on its own news; dollars traded before the open
COLUMNS = ["as_of", "side", "ticker", "name", "source", "stop", "target", "recorded_at"]      # as barstore.plan
SOLID = {1: {"drug", "earnings", "deal"}, -1: {"drug", "earnings", "legal_short", "share_sale"}}
# stocks that belong to a theme but are not on its short list (live page only; the study used the themes as they were)
EXTRA = {"Cybersecurity": "NTSK RPD BB TENB QLYS VRNS NET CHKP RBRK SAIL", "Chips": "INTC ARM MRVL TXN ADI AMAT ON NXPI MCHP MPWR", "Oil producers": "XOM CVX COP MTDR SM PR CHRD",
         "Airlines": "ULCC JBLU SKYW", "Homebuilders": "KBH TMHC MTH", "Defense": "LHX LDOS AVAV", "Gold miners": "AGI IAG EGO", "Quantum computing": "INFQ"}
WORDS = {"Cybersecurity": r"cyber|hack|breach", "Chips": r"\bchips?\b|chipmaker|semiconductor|memory price", "Software": "software", "Artificial intelligence": r"\bai (?:stocks|trade|spending|bubble)",
         "Quantum computing": "quantum", "Data centers": r"data cent", "Solar": "solar", "Clean energy": r"clean energy|solar|hydrogen", "Uranium": "uranium|nuclear", "Nuclear power": "nuclear|uranium",
         "Electric and self-driving cars": r"\bevs?\b|electric (?:car|vehicle)|robotaxi", "Batteries and lithium": "lithium|batter(?:y|ies)", "Bitcoin": "bitcoin|crypto", "Blockchain companies": "bitcoin|crypto|stablecoin",
         "Bitcoin miners": "bitcoin|crypto|miners", "Biotech": "biotech|drug pric", "Weight-loss drugs": r"weight[- ]loss|obesity|glp-1", "Cannabis": "cannabis|marijuana", "Oil producers": r"\boil\b|crude|opec|brent",
         "Oil services": r"\boil\b|crude|opec|brent", "Gold miners": r"\bgold\b", "Silver miners": r"\bsilver\b", "Copper miners": "copper", "Rare earths": r"rare[- ]earth|critical minerals", "Steel": "steel",
         "Farming and fertilizer": "fertilizer|potash|grain", "Coal": r"\bcoal\b", "Shipping": "shipping|tanker|freight|red sea|hormuz", "Defense": r"defen[cs]e stocks|pentagon|missile", "Space": r"\bspace\b|satellite|rocket",
         "Homebuilders": "homebuilder|housing|mortgage rate", "Retail": "retail", "Airlines": "airline|jet fuel", "Regional banks": r"regional bank|\bbanks\b", "China internet": r"china|chinese"}
_LIST = re.compile(r"^(?:top )?\d+ |stocks? to (?:buy|watch)|top (?:midday|gainers)|market forecast|market to reach|best .* stocks|etfs?\b", re.I)
_CAUSE = re.compile(r"\b(?:after|as|on|amid|following)\b", re.I)


def groups(industry: pd.Series, extra: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Group name -> its stocks, among the tickers of `industry` (ticker -> the vendor's industry). Themes first."""
    have = set(industry.index)
    out = {t.name: [s for s in dict.fromkeys([*t.stocks, *(extra or {}).get(t.name, "").split()]) if s in have] for t in THEMES}
    for name, x in industry[industry.fillna("").ne("")].groupby(industry):
        out.setdefault(name, list(x.index))
    return {k: v for k, v in out.items() if len(v) >= MIN_GROUP}


def in_play(gap: pd.Series, market: float, members: dict[str, list[str]]) -> list[dict]:
    """Groups moving together: `gap` is each stock's move since the last close, `market` SPY's. Strongest first."""
    x = (gap - market)[gap.abs() <= MAX_GAP].dropna().to_dict()
    out = []
    for name, stocks in members.items():
        g = [(x[s], s) for s in stocks if s in x]
        if len(g) < MIN_GROUP:
            continue
        v = sorted(k for k, _ in g)
        mid = (v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2
        side = 1 if mid > 0 else -1
        moving = sorted((k for k in g if side * k[0] >= STOCK_GAP), key=lambda k: -side * k[0])
        if side * mid >= GROUP_GAP and len(moving) >= max(MIN_MOVING, SHARE * len(g)):
            out.append({"group": name, "side": side, "middle": float(mid), "priced": len(g), "stocks": [s for _, s in moving]})
    return sorted(out, key=lambda r: -abs(r["middle"]))


def story(group: str, arts: dict[str, list[dict]], since: str, until: str = "9999") -> dict | None:
    """The headline that explains a group's move, from its stocks' articles (date, title, link) between two UTC times: one that two or
    more of the stocks carry, or that names the group and gives a cause. The best names it, gives a cause and is on more of the stocks."""
    seen: dict[str, tuple[dict, set]] = {}
    for t, rows in arts.items():
        for a in rows:
            if since <= str(a["date"])[:19] < until and not (ADVERT.search(a["title"]) or _FILLER.search(a["title"]) or _LIST.search(a["title"])):
                seen.setdefault(a["title"], (a, set()))[1].add(t)
    word = re.compile(WORDS[group], re.I) if group in WORDS else None
    fit = []
    for title, (a, who) in seen.items():
        named = bool(word and word.search(title))
        cause = bool(_CAUSE.search(title))
        if (named and cause) or len(who) >= 2:
            fit.append(((named, cause, len(who), str(a["date"])), a))
    return max(fit, key=lambda f: f[0])[1] if fit else None


def choose(side: int, gap: pd.Series, market: float, early_dollars: pd.Series, info: pd.DataFrame, news, since: str) -> tuple[list[dict], list[dict]]:
    """(trades, groups passed over with the reason) for one side. `info`: ticker -> name, industry. `news`: ticker -> its articles."""
    out, left, used = [], [], set()
    found = [f for f in in_play(gap, market, groups(info["industry"], EXTRA)) if f["side"] == side]
    for f in found[:LOOK]:
        if len(out) == CARDS:
            break
        fresh = [s for s in f["stocks"] if s not in used]
        if len(fresh) <= len(f["stocks"]) / 2:            # the same stocks under another name
            continue
        can = [s for s in early_dollars.reindex(fresh).dropna().sort_values(ascending=False).index if early_dollars[s] >= MIN_EARLY]
        if not can:
            left.append({"group": f["group"], "why": "hardly trades before the open", "middle": f["middle"]})
            continue
        with ThreadPoolExecutor(4) as ex:
            arts = dict(zip(can[:ASK], ex.map(news, can[:ASK])))
        head = story(f["group"], arts, since)
        if head is None:
            left.append({"group": f["group"], "why": "no story found", "middle": f["middle"]})
            continue
        used |= set(f["stocks"])
        out.append({"kind": "group", "title": f["group"], "label": f"{len(f['stocks'])} of {f['priced']} stocks moving together", "middle": f["middle"], "headline": head, "stocks": can[:EACH]})
    x = gap[(side * (gap - market) >= SINGLE_GAP) & (gap.abs() <= MAX_GAP) & (early_dollars.reindex(gap.index) >= MIN_EARLY) & ~gap.index.isin(used)]
    for t in x.abs().sort_values(ascending=False).index[:12]:
        if len(out) >= CARDS:
            break
        why, head = reason([a for a in news(t) if a["date"][:19] >= since and not _FILLER.search(a["title"])], t, str(info.at[t, "name"] or t))
        if why in SOLID[side] and head:
            out.append({"kind": "stock", "title": str(info.at[t, "name"] or t), "label": LABELS[why], "middle": float(gap[t] - market), "headline": head, "stocks": [t]})
    return out, left
