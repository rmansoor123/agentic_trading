"""Is there a real story behind a stock's move? A strict reading for the Trending page.

solid     something happened at the company: results or guidance, a contract or deal, a drug or trial decision, a
          change at the top, being bought; for a fall also a share sale or legal trouble
explained a news story names the reason for the move ("falls 8% amid a pullback in chip shares")
other     a story about the company that does not explain the move
none      nothing about the company
Opinion, stock tips, market-size reports, law-firm adverts and event notices never count, nor does a story whose
words point the other way. Stricter than `news_reason`, which the studies use and which must not change.
"""
from __future__ import annotations

import re

from barstore.news_reason import ADVERT
from barstore.watchlist import _FILLER, _LISTICLE, _word, is_takeover_target

JUNK = re.compile(
    r"market (?:forecast|report|size|research|analysis|share|outlook|to (?:reach|grow|hit|surpass))|\bcagr\b|industry report|strategic business report|global .*\bmarket\b.*20[2-4]\d|"
    r"should know|worth knowing|facts to|trending stock|need to know|attractively priced|is a buy\b|outperforms|exceeds market|live coverage|stock market today|insider trades|invested \$|\bhere(?:['’]s| is| are)\b|reasons? (?:why|to)|growth investors|\bcramer\b|(?:stock|shares) (?:may|might|could|looks?|seems?|appears?)\b|"
    r"\b(?:might|could)\b|\bpremium on\b|turns heads|top (?:pick|\d+)|\bpicks?\b|early entry|catalysts|fully priced|pricey|key to\b|case for|stock gets|"
    r"(?:trails?|lags?|outpaces?|beats?) (?:behind )?(?:the )?market|(?:rises|falls|gains|dips|sinks) (?:yet|but|as) .*(?:market|lags|trails)|to (?:host|present|participate|attend|report|announce)\b|participation in|"
    r"conference call|transcript|earnings (?:analysis|preview)|ahead of earnings|what to expect|(?:fund|investor|insider|management|capital|llc) .*\b(?:sold|sells|bought|buys)\b.*(?:shares|stake|\()|"
    r"legal investigations|position initiated|under the radar|long[- ]term|dividend|\d+% (?:run|upside)|\bmoat\b|content update|q&a|podcast|webinar", re.I)

GOOD = r"beats?|tops?|raises?|raised|lifts?|hikes?|boosts?|wins?|won|lands?|awarded|secures?|approv(?:es|ed|al)|clears?|upgrade[sd]?|surges?|soars?|jumps?|rall(?:y|ies)|rises?|climbs?|gains?|advances?|rockets?|pops?|strong|positive|higher"
BAD = r"miss(?:es|ed)?|cuts?|lowers?|slash(?:es|ed)?|trims?|withdraws?|warns?|weak(?:er)?|rejects?|fails?|failed|halts?|recalls?|downgrade[sd]?|plunges?|plummets?|tumbles?|sinks?|slumps?|falls?|fell|drops?|slides?|slips?|loses|pressured|pulled back|lower|disappoint\w*|probe|lawsuit"
_GOOD, _BAD = (re.compile(rf"\b(?:{w})\b", re.I) for w in (GOOD, BAD))
_UP = r"surges?|soars?|jumps?|rall(?:y|ies)|rises?|climbs?|gains?|advances?|rockets?|pops?|resumes rally"
_DOWN = r"plunges?|plummets?|tumbles?|sinks?|slumps?|falls?|fell|drops?|slides?|slips?|loses|pressured"
_BECAUSE = r"\b.*\b(?:as|on|after|amid|following|by|with)\b"

EVENTS = [(k, re.compile(p, re.I)) for k, p in (
    ("share_sale", r"(?:public|registered|direct|secondary|share|stock|equity|convertible|notes?) (?:\w+ )?offering|private placement|at-the-market|convertible (?:senior )?notes|share sale"),
    ("legal_short", r"short[- ]seller|short report|hindenburg|muddy waters|spruce point|\bsec (?:probe|charges|investigat)|subpoena|\bdoj\b|\bftc\b|lawsuit|\bsued\b|\bsues\b|restat(?:e|ement)|delist|bankrupt|chapter 11|going concern"),
    ("drug", r"\bfda\b|\bema\b|phase (?:[123]|i{1,3})\b|clinical|\btrial\b|top-?line|breakthrough designation|(?:drug|therapy|vaccine).*(?:data|approv|results|deal)"),
    ("earnings", r"(?:reports?|posts?|announces?|delivers?) .*(?:results|quarter|earnings|profit|loss|sales)|(?:beats?|miss(?:es)?|tops?|exceeds?) .*(?:estimate|expectation|earnings|revenue|sales|profit|forecast|consensus)|"
                 r"(?:raises?|cuts?|lowers?|withdraws?|lifts?|slash(?:es)?|trims?|hikes?|boosts?|projects?|issues?|reaffirms?|sees) .*(?:guidance|outlook|forecast|earnings|sales|revenue|profit)|"
                 r"(?:weak|strong|soft|record|upbeat|disappointing) .*(?:guidance|outlook|forecast|earnings|results|quarter|revenue)|profit warning|revenue (?:beat|miss)"),
    ("deal", r"(?:lands?|wins?|won|awarded|secures?|receives?|signs?|signed|inks?|awards?|books?) .*(?:contract|order|deal|agreement|mission|award)|\bpartner(?:s|ed|ship)?\b|joint venture|"
             r"(?:agrees?|deal) to (?:buy|acquire|sell)|to acquire|acquires|completes? .*acquisition|\bmerger\b|collaborat|agrees to buy"),
    ("management", r"(?:\bceo\b|\bcfo\b|chief (?:executive|financial)).*(?:resign|steps? down|depart|retire|leav|oust|replac|appoint|named)|(?:names?|appoints?) .*(?:\bceo\b|\bcfo\b|chief (?:executive|financial))"),
)]
FALL_ONLY = {"share_sale", "legal_short"}
LABELS = {"takeover": "Being bought", "share_sale": "Selling new shares", "legal_short": "Legal trouble or short-seller report", "drug": "Drug or trial news",
          "earnings": "Earnings or guidance", "deal": "Contract, partnership or deal", "management": "Change at the top"}
_COMMON = {"general", "first", "american", "advanced", "united", "national", "new", "international", "global", "applied", "southern", "western", "north", "west",
           "south", "pacific", "atlantic", "core", "energy", "gold", "digital", "summit", "target", "block", "match", "gap", "strategy", "nova", "power", "capital", "universal", "liberty"}


def about(title: str, ticker: str, name: str) -> bool:
    """Names the company. A one or two letter ticker must stand in brackets, and a company whose first word is
    an everyday one must be named by two words."""
    if re.search(rf"[(:]\s*{re.escape(ticker)}\s*\)", title) or (len(ticker) > 2 and re.search(rf"\b{re.escape(ticker)}\b(?!-\d)", title)):
        return True
    words = re.sub(r"[,.]", " ", name).split()
    w = _word(name)
    if w in _COMMON:
        return len(words) > 1 and re.search(rf"\b{re.escape(' '.join(words[:2]))}\b", title, re.I) is not None
    return len(w) > 2 and re.search(rf"\b{re.escape(w)}\b(?!-\d)", title.lower()) is not None


def points(title: str) -> int:
    """1 good, -1 bad, 0 neither or both."""
    return int(bool(_GOOD.search(title))) - int(bool(_BAD.search(title)))


def grade(articles: list[dict], ticker: str, name: str, side: int, healthcare: bool = False) -> dict:
    """{grade, why, label, headline}: the first solid story, else the first that explains the move, else the latest."""
    named = sorted((a for a in articles if about(a["title"], ticker, name) and not ADVERT.search(a["title"])), key=lambda a: a["date"])
    real = [a for a in named if not JUNK.search(a["title"]) and not _FILLER.search(a["title"]) and not _LISTICLE.search(a["title"])]
    fits = [a for a in real if points(a["title"]) != -side]

    def found(g, why, label, a):
        return {"grade": g, "why": why, "label": label, "headline": {k: a[k] for k in ("date", "title", "link")} if a else None}
    for a in fits:
        if is_takeover_target(a["title"], ticker, name):
            return found("solid", "takeover", LABELS["takeover"], a)
    cause = re.compile(rf"\b(?:{_UP if side > 0 else _DOWN}){_BECAUSE}", re.I)
    solid = [(k, a) for a in fits for k, rx in EVENTS if rx.search(a["title"]) and (side < 0 or k not in FALL_ONLY) and (healthcare or k != "drug")]
    if solid:                                        # one that also reports the move is the likeliest reason
        k, a = next(((k, a) for k, a in solid if cause.search(a["title"])), solid[0])
        return found("solid", k, LABELS[k], a)
    a = next((a for a in fits if cause.search(a["title"])), None)
    if a:
        return found("explained", "cause", "Reason given in the news", a)
    return found("other", "other", "No clear reason", real[-1]) if real else found("none", "none", "No story found", None)
