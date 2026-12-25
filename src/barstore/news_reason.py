"""Why did a stock move? A fixed keyword reading of the headlines about the company.
Spec: docs/superpowers/specs/2026-12-25-overreaction-design.md"""
from __future__ import annotations

import re

from barstore.watchlist import _LISTICLE, _word, is_takeover_target

ADVERT = re.compile(r"shareholder alert|investor alert|class action|law firm|\bllp\b|investors? (?:with|who)|"
                    r"encourages? .*investors|deadline|securities (?:fraud|litigation)|rosen|pomerantz|hagens|levi & korsinsky|"
                    r"\bon behalf of\b|loss(?:es)? .*contact|reminds", re.I)
RULES = [
    ("share_sale", r"(?:public|registered|direct|secondary|share|stock|equity|convertible|notes?) (?:\w+ )?offering|private placement|"
                   r"prices? .*offering|at-the-market|convertible (?:senior )?notes|share sale|dilut"),
    ("legal_short", r"short[- ]seller|short report|hindenburg|muddy waters|citron|culper|spruce point|fraud|\bsec (?:probe|charges|investigat)|"
                    r"investigation|subpoena|\bdoj\b|lawsuit|restat|delist|bankrupt|chapter 11|going concern"),
    ("drug", r"\bfda\b|phase (?:[123]|i{1,3})\b|clinical|trial|topline|top-line|\bdrug\b|vaccine|therap(?:y|ies) .*(?:data|approv|results)|"
             r"approval|breakthrough designation|patients"),
    ("earnings", r"earnings|\bq[1-4]\b|quarter|results|revenue|guidance|outlook|forecast|profit|sales (?:rise|fall|jump|drop|beat|miss)|\beps\b|full[- ]year"),
    ("deal", r"contract|award|partner|collaborat|agreement|\bdeal\b|order from|selected (?:by|for)|\bto (?:acquire|buy)\b|acquires|acquisition|merger|joint venture"),
    ("analyst", r"upgrade|downgrade|price target|initiat|analyst|overweight|underweight|\bbuy rating|outperform"),
    ("management", r"\bceo\b|\bcfo\b|chief (?:executive|financial)|resign|steps? down|appoint|activist|board of directors"),
]
_RULES = [(k, re.compile(p, re.I)) for k, p in RULES]
LABELS = {"takeover": "Being bought", "share_sale": "Selling new shares", "legal_short": "Legal trouble or short-seller report",
          "drug": "Drug or trial news", "earnings": "Earnings or guidance", "deal": "Contract, partnership or deal",
          "analyst": "Analyst call", "management": "Management change", "other": "Other story", "none": "No story found"}


def about(title: str, ticker: str, name: str) -> bool:
    w = _word(name)
    return bool(re.search(rf"\b{re.escape(ticker)}\b", title)) or (len(w) > 2 and re.search(rf"\b{re.escape(w)}", title.lower()) is not None)


def reason(articles: list[dict], ticker: str, name: str, reported: bool = False) -> tuple[str, dict | None]:
    """(reason, the headline that shows it). `reported`: the company reported earnings for that
    session, which decides unless a rule above earnings matches."""
    good = [a for a in articles if about(a["title"], ticker, name) and not ADVERT.search(a["title"])
            and not _LISTICLE.search(a["title"])]
    good.sort(key=lambda a: a["date"])                       # the first report, not the later comment
    for a in good:
        if is_takeover_target(a["title"], ticker, name):
            return "takeover", a
    for key, rx in _RULES:
        hit = next((a for a in good if rx.search(a["title"])), None)
        if hit or (key == "earnings" and reported):
            return key, hit or (good[0] if good else None)
    return ("other", good[0]) if good else ("none", None)
