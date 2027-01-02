"""The Daily Book on probation (spec addendum 2, part A): today's book built each evening
with the replay's own composite, construction and hedge; journaled; scored daily with the
replay's return (next open to the open after).

Pure functions over frames; scripts/precompute_book.py does the I/O.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from barstore.book import construct as C
from barstore.book.composite import Candidate, composite, group_of, signal_ranks
from barstore.book.inputs import IND
from barstore.book.replay import book_returns

STATUS = "Candidate — on probation"
REVIEW = "Review due: bar met"    # a person decides; the program promotes nothing
REVIEW_AFTER = 60                 # live sessions before the probation review
LIVE_BAR = {"pos_days": 0.55}     # plus a positive cumulative return
VARIANTS = {"sector_neutral": C.sector_neutral, "unconstrained": C.unconstrained}
# books promoted by replay v2 (addendum 2): universe -> variant -> (builder, replay book)
# industry_sector_neutral = the first replay's signals plus the industry group (v2_industry)
PROMOTED = {"all": {"industry_sector_neutral": (C.sector_neutral, "v2_industry:sector_neutral")}}
# key -> (replay universe label, minimum point-in-time market cap)
UNIVERSES = {"all": ("all stocks", 0.0), "large": ("large caps ($2B+)", 2e9)}
DEFAULT = ("all", "industry_sector_neutral")
HEDGE = "SPY"
JOURNAL_COLUMNS = ["as_of", "universe", "variant", "ticker", "side", "weight", "sector",
                   "beta", "score"]


def candidates(selection: pd.DataFrame, chosen: list[str], label: str) -> list[Candidate]:
    """The replay's chosen signals for one universe, with their columns and orientation."""
    s = selection[(selection["universe"] == label) & selection["signal"].isin(chosen)]
    if "leg" in s.columns:
        s = s[s["leg"].fillna("both") == "both"]
    s = s.drop_duplicates("signal").set_index("signal")
    return [Candidate(n, s.at[n, "column"], int(s.at[n, "orientation"]), s.at[n, "family"])
            for n in chosen if n in s.index]


def build_books(today: pd.DataFrame, cands: dict[str, list[Candidate]], as_of: str) -> pd.DataFrame:
    """Journal rows for `as_of`: every universe x variant, positions plus one SPY hedge row.
    `today` is one date of the lab panel with sector, beta and cap attached; ranks are
    formed within each universe, as in the replay."""
    rows = []
    for key, (_, min_cap) in UNIVERSES.items():
        chosen = cands.get(key) or []
        if not chosen:
            continue
        frame = today if min_cap <= 0 else today[today["cap"].astype("float64") >= min_cap]
        if frame.empty:
            continue
        frame = frame.reset_index(drop=True)
        scores = {"base": composite(frame, chosen)["score"].to_numpy()}
        books = [(v, b, "base") for v, b in VARIANTS.items()]
        promoted = PROMOTED.get(key, {})
        if promoted and IND.column in frame.columns:
            scores["industry"] = composite(frame, chosen + [IND])["score"].to_numpy()
            books += [(v, b, "industry") for v, (b, _) in promoted.items()]
        for variant, builder, which in books:
            base = frame[["date", "ticker", "sector", "beta"]].assign(score=scores[which])
            pos = builder(base)
            if pos.empty:
                continue
            pos = pos.merge(base[["ticker", "score"]], on="ticker", how="left")
            h = float(C.hedge(pos).iloc[0])
            pos = pd.concat([pos, pd.DataFrame([{"ticker": HEDGE, "side": "hedge", "weight": h,
                                                 "sector": "", "beta": 1.0, "score": np.nan}])],
                            ignore_index=True)
            rows.append(pos.assign(as_of=as_of, universe=key, variant=variant))
    if not rows:
        return pd.DataFrame(columns=JOURNAL_COLUMNS)
    out = pd.concat(rows, ignore_index=True)[JOURNAL_COLUMNS]
    out["beta"] = out["beta"].astype("float64")
    return out


def all_scores(panel: pd.DataFrame, cands: list[Candidate], as_of: str, now: str) -> pd.DataFrame:
    """Tonight's score of every stock in the default book, for the forward account (book/account.py)."""
    frame = panel.reset_index(drop=True)
    return frame[["ticker", "sector", "beta"]].assign(date=as_of, score=composite(frame, [*cands, IND])["score"].to_numpy(), recorded_at=now)[["date", "ticker", "sector", "beta", "score", "recorded_at"]]


def add_scores(old: pd.DataFrame | None, new: pd.DataFrame) -> pd.DataFrame:
    """Evenings are added once and only before the open they trade at; what is there stays."""
    from barstore.opportunity.journal import opens_at
    day = new["date"].iloc[0]
    if new["recorded_at"].iloc[0] >= opens_at(day) or (old is not None and (old["date"] == day).any()):
        return old if old is not None else new.iloc[:0]
    return new if old is None else pd.concat([old, new], ignore_index=True)


def append_journal(journal: pd.DataFrame | None, new: pd.DataFrame) -> pd.DataFrame:
    """Add today's book. Past days are never rewritten; re-running the latest day (the
    6 AM safety net) replaces that day only. A day older than the journal's latest is
    ignored."""
    if journal is None or journal.empty:
        return new.reset_index(drop=True)
    if new.empty:
        return journal
    day = str(new["as_of"].iloc[0])
    last = str(journal["as_of"].max())
    if day < last:
        return journal
    keep = journal[journal["as_of"].astype(str) != day]
    return pd.concat([keep, new], ignore_index=True)


def times(old: pd.DataFrame | None, day: str, stamp: str, in_journal: bool, log: str = "") -> pd.DataFrame:
    """When each book was written down: as_of, recorded_at, basis. basis `written`: noted by the run itself; `job log`: a book from before this was noted, with the time the job log gives for the end of that run (the book was there by then). A book neither knows has no row: its time is unknown and it counts as no forward record."""
    cols = ["as_of", "recorded_at", "basis"]
    x = (pd.DataFrame(from_log(log), columns=cols) if old is None else old)[cols]
    if in_journal:
        x = pd.concat([x[x["as_of"] != day], pd.DataFrame([(day, stamp, "written")], columns=cols)], ignore_index=True)
    return x.sort_values("as_of", ignore_index=True)


def from_log(text: str) -> list[tuple[str, str, str]]:
    """(day, end of the run in UTC, "job log") for each `book DAY: replay` line of scripts/eod.log; the last run of a day counts."""
    import datetime as dt
    import re
    out, waiting = {}, []
    for line in text.splitlines():
        if m := re.match(r"book (\d{4}-\d\d-\d\d): replay", line):
            waiting.append(m[1])
        elif waiting and (m := re.match(r"=== \w{3} (\w{3} +\d+ [\d:]{8}) (P[SD]T) (\d{4}) ", line)):
            t = dt.datetime.strptime(f"{m[1]} {m[3]}", "%b %d %H:%M:%S %Y") + dt.timedelta(hours=8 if m[2] == "PST" else 7)
            out |= {d: t.replace(tzinfo=dt.timezone.utc).isoformat(timespec="seconds") for d in waiting}
            waiting = []
    return [(d, t, "job log") for d, t in sorted(out.items())]


def in_time(track: pd.DataFrame, when: pd.DataFrame | None) -> pd.Series:
    """Which days of a record were written down before the open they trade at. Unknown is no."""
    from barstore.opportunity.journal import opens_at
    at = {} if when is None or when.empty else dict(zip(when["as_of"], when["recorded_at"]))
    return track["as_of"].astype(str).map(lambda d: d in at and at[d] < opens_at(d)).astype(bool)


def score_track(journal: pd.DataFrame, rets: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    """as_of, universe, variant, long, short, hedge, total, spy, n_long, n_short — one row
    per journaled day whose return is known (two opens after it). `rets` and `spy` are
    the replay's open-to-open returns booked against the decision date."""
    cols = ["as_of", "universe", "variant", "long", "short", "hedge", "total", "spy",
            "n_long", "n_short"]
    if journal is None or journal.empty:
        return pd.DataFrame(columns=cols)
    out = []
    for (uni, var), j in journal.groupby(["universe", "variant"], sort=False):
        pos = j[j["side"] != "hedge"].rename(columns={"as_of": "date"})
        hw = j[j["side"] == "hedge"].set_index("as_of")["weight"]
        br = book_returns(pos, rets, spy, hw)
        if br.empty:
            continue
        n = pos.groupby(["date", "side"]).size().unstack(fill_value=0)
        br = br.join(n.rename(columns={"long": "n_long", "short": "n_short"}), how="left")
        out.append(br.rename_axis("as_of").reset_index().assign(universe=uni, variant=var))
    if not out:
        return pd.DataFrame(columns=cols)
    t = pd.concat(out, ignore_index=True)
    for c in ("n_long", "n_short"):
        t[c] = t[c].fillna(0).astype(int) if c in t.columns else 0
    return t[cols].sort_values(["universe", "variant", "as_of"]).reset_index(drop=True)


def _f(x) -> float | None:
    return None if x is None or not math.isfinite(float(x)) else float(x)


def summary(track: pd.DataFrame) -> dict:
    """The live record of one universe x variant."""
    if track is None or track.empty:
        return {"days": 0, "cumulative": None, "spy_cumulative": None, "pos_days": None,
                "pos_months": None, "months": 0, "sharpe": None, "first": None, "last": None,
                "review_in": REVIEW_AFTER, "status": STATUS}
    t = track.sort_values("as_of")
    d = t["total"].astype("float64")
    months = d.groupby(pd.to_datetime(t["as_of"]).dt.to_period("M").to_numpy()).sum()
    std = float(d.std()) if len(d) > 1 else float("nan")
    sharpe = float(d.mean()) / std * math.sqrt(252) if len(d) >= 20 and std > 0 else None
    cum = float((1 + d).prod() - 1)
    pos_days = float((d > 0).mean())
    days = len(d)
    status = STATUS
    if days >= REVIEW_AFTER:
        ok = pos_days >= LIVE_BAR["pos_days"] and cum > 0
        status = REVIEW if ok else STATUS
    return {"days": days, "cumulative": _f(cum),
            "spy_cumulative": _f((1 + t["spy"].astype("float64")).prod() - 1),
            "pos_days": _f(pos_days), "pos_months": _f((months > 0).mean()),
            "months": int(len(months)), "sharpe": _f(sharpe),
            "first": str(t["as_of"].iloc[0]), "last": str(t["as_of"].iloc[-1]),
            "review_in": max(0, REVIEW_AFTER - days), "status": status}


def explain(today: pd.DataFrame, chosen: list[Candidate], tickers) -> pd.DataFrame:
    """Why the default book ranks a stock where it does: one row a ticker and signal with the raw value and its rank from 0 (worst to own) to 1 (best).
    `today` is the same single-date panel the book was built from, so the ranks are the ones behind its score."""
    frame = today.reset_index(drop=True)
    want, rows = frame["ticker"].isin(set(tickers)), []
    for c in chosen + ([IND] if IND.column in frame.columns else []):
        r = signal_ranks(frame, c.column, c.orientation, min_names=20)
        rows.append(pd.DataFrame({"ticker": frame.loc[want, "ticker"], "signal": c.name, "group": group_of(c), "value": frame.loc[want, c.column].astype("float64"), "rank": r[want].astype("float64")}))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["ticker", "signal", "group", "value", "rank"])
