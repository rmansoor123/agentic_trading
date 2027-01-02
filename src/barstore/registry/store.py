"""The register of opportunities: one evening written before the open, wholly or not at all (trade/commit.py), and never changed afterwards.
  records     every opportunity as it was that evening, whole
  events      every change of state, with its reason
  strategies  what was known about every strategy that evening: its version, class and eligibility
Who is the same opportunity: the same strategy naming the same stock on the same side on evenings that follow each other. A strategy that writes a new trade every evening gets a new opportunity every evening. The id says which: TICKER-side-strategy-first evening."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from barstore import plan as PL
from barstore.registry import contract as C
from barstore.trade import commit

TABLES = ("records", "events", "strategies")
GONE = {"Waiting for trigger": ("Expired", "Its trigger never came while its module named it"), "Selected for paper trading": ("Open", "The open it was written for has passed"), "Triggered": ("Open", "The open it was written for has passed")}


def home(data) -> Path:
    return Path(data, "opportunity/registry")


def ident(ticker: str, side: str, strategy: str, day: str) -> str:
    return f"{ticker}-{side}-{strategy}-{day}"


def now(events: pd.DataFrame | None) -> dict[str, dict]:
    """The latest state of every opportunity ever written: {id: {state, since, reason, ticker, side, strategy, first, every, expiry}}."""
    out: dict[str, dict] = {}
    for r in (events.to_dict("records") if events is not None else ()):
        x = out.setdefault(r["id"], {"first": r["as_of"], "history": []})
        x.update({k: r[k] for k in ("state", "reason", "ticker", "side", "strategy", "every", "expiry")}, since=r["as_of"])
        x["history"].append({"as_of": r["as_of"], "state": r["state"], "reason": r["reason"]})
    return out


def join(records: list[dict], every: list[bool], past: dict[str, dict], day: str, seen: set[str] | None = None, last: dict[str, str] | None = None) -> tuple[list[dict], list[dict], list[str]]:
    """Gives every record its id and its changes. past: now() before tonight; last: {ticker: day of its latest price}; seen: modules that gave something tonight (a module that failed ends nothing).
    Returns (records, events, what was named twice by one strategy and left out the second time)."""
    live = {(x["strategy"], x["ticker"], x["side"]): i for i, x in past.items() if x["state"] not in C.OVER and not x["every"]}
    out, events, twice, here = [], [], [], set()
    def say(i, r, state, reason, was, ever, expiry):
        events.append({"id": i, "as_of": day, "ticker": r["ticker"], "side": r["side"], "strategy": r["strategy"], "was": was, "state": state, "reason": reason, "every": bool(ever), "expiry": expiry})
    for r, e in zip(records, every):
        k = (r["identity"]["strategy"], r["identity"]["ticker"], r["classification"]["side"])
        i = None if e else live.get(k)
        new = i is None
        i = i or ident(k[1], k[2], k[0], day)
        if i in here:
            twice.append(i)
            continue
        here.add(i)
        was = None if new else past[i]["state"]
        r["identity"]["id"] = i
        r["time"]["discovered"] = day if new else past[i]["first"]
        r["lifecycle"]["since"] = day if was != r["lifecycle"]["state"] else past[i]["since"]
        out.append(r)
        if was != r["lifecycle"]["state"]:
            say(i, {"ticker": k[1], "side": k[2], "strategy": k[0]}, r["lifecycle"]["state"], r["lifecycle"]["reason"], was, e, r["time"]["expiry"])
    for i, x in past.items():
        if i in here or x["state"] in C.OVER or (seen is not None and x["strategy"] not in seen and not x["every"]):
            continue
        t = x["ticker"].split("/")[0]
        if x["expiry"] and day >= x["expiry"]:
            state, why = ("Closed", "Its holding time is over") if x["every"] else ("Expired", "Its time is over")
        elif last is not None and t in last and PL.sessions_after(last[t], 5) <= day:
            state, why = "Unresolved", f"No price since {last[t]}"
        elif x["every"]:
            if x["state"] == "Open":
                continue
            state, why = GONE.get(x["state"], ("Open", "The open it was written for has passed"))
        else:
            state, why = GONE["Waiting for trigger"] if x["state"] == "Waiting for trigger" else ("Expired", "Its module no longer names it")
        say(i, x, state, why, x["state"], x["every"], x["expiry"])
    return out, events, twice


def tables(records: list[dict], events: list[dict], evidence: dict) -> dict[str, pd.DataFrame]:
    rec = pd.DataFrame([{"id": r["identity"]["id"], "as_of": r["time"]["as_of"], "recorded_at": r["time"]["recorded_at"], "ticker": r["identity"]["ticker"], "side": r["classification"]["side"], "module": r["origin"]["module"], "strategy": r["identity"]["strategy"], "strategy_version": r["identity"]["strategy_version"], "state": r["lifecycle"]["state"], "history": r["evidence"]["history"],
                         "close": r["plan"]["entry"]["price"], "h": None if not isinstance(r["classification"]["horizon"], (int, float)) else float(r["classification"]["horizon"]), "expiry": r["time"]["expiry"], "source_rank": r["ranking"]["source_rank"], "record": json.dumps(r, sort_keys=True, default=str)} for r in records])
    day = rec["as_of"].iloc[0]
    st = pd.DataFrame([{"as_of": day, "strategy": k, "version": s["version"], "history": s["history"], "forward": s["forward"]["class"], "genuine_evenings": s["forward"]["genuine_evenings"], "eligibility": s["eligibility"]} for k, s in evidence["strategies"].items()])
    return {"records": rec, "events": pd.DataFrame(events, columns=["id", "as_of", "ticker", "side", "strategy", "was", "state", "reason", "every", "expiry"]), "strategies": st}


def load(data) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    return commit.read(home(data), "records"), commit.read(home(data), "events")


def write(data, day: str, tabs: dict[str, pd.DataFrame], line: dict, stamp: str) -> dict:
    """Once an evening. The caller has checked that the next open is still ahead."""
    h = home(data)
    with commit.only_one(h):
        commit.set_aside(h, TABLES, stamp)
        return commit.write(h, day, tabs, line)


def written(data) -> list[dict]:
    return commit.log(home(data))


def missed(data, until: str) -> list[str]:
    """Sessions after the first written evening without one of their own. They stay missing."""
    have = [x["as_of"] for x in written(data)]
    if not have:
        return []
    out, d = [], have[0]
    while (d := PL.sessions_after(d, 1)) <= until:
        if d not in have:
            out.append(d)
    return out


def changed(data) -> list[dict]:
    """Every change of a strategy's version, class or eligibility between two written evenings: its promotion history."""
    x = commit.read(home(data), "strategies")
    out = []
    if x is None:
        return out
    for k, g in x.sort_values("as_of").groupby("strategy"):
        rows = g.to_dict("records")
        for a, b in zip(rows, rows[1:]):
            out += [{"as_of": b["as_of"], "strategy": k, "what": c, "was": a[c], "now": b[c]} for c in ("version", "history", "forward", "eligibility") if a[c] != b[c] and not (pd.isna(a[c]) and pd.isna(b[c]))]
    return out


def faults(data) -> list[str]:
    from barstore.opportunity.journal import opens_at
    h = home(data)
    out = commit.faults(h, TABLES)
    rec, ev = commit.read(h, "records"), commit.read(h, "events")
    if rec is None:
        return out
    if rec.duplicated(["id", "as_of"]).any():
        out.append("an opportunity is written twice on one evening")
    for r in rec.itertuples():
        if r.recorded_at >= opens_at(r.as_of):
            out.append(f"{r.id} was written after the open it is for")
    at = now(ev)
    if lost := set(rec["id"]) - set(at):
        out.append(f"{len(lost)} opportunities have no state")
    return out
