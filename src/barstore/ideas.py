"""Idea book — the user's own short-term trade ideas, measured at fixed checkpoints.

Pure, no I/O. An idea is (ticker, long/short, bucket, when it was logged). It enters
at a price fixed by when it was logged, then is scored at 1/2/3/5/10 sessions:

* entry: logged before 09:30 ET on a session -> that day's open; during or after the
  session -> that day's close; on a non-session day -> the next session's open.
* checkpoint k: the close k sessions after a close entry. An open entry counts its
  own session as day one, so its 1-day checkpoint is the same day's close.
* returns are signed by direction (a short whose stock falls 2% scores +2%), and
  `excess` is that signed return against SPY taken the same way.
"""
from __future__ import annotations

import re
from datetime import time

import numpy as np
import pandas as pd

from barstore.lab.engine import walk
from barstore.ledger import on_sessions

CHECKPOINTS = (1, 2, 3, 5, 10)
ALL = "All buckets"
_TZ = "America/New_York"
_OPEN = time(9, 30)


def entry_point(logged_at: pd.Timestamp, sessions: list[str]) -> tuple[str, str]:
    """(entry_date, basis) for an idea logged at `logged_at`; basis is 'open' or 'close'.

    `sessions` is the known trading calendar (sorted ISO dates). A weekday past its end
    is assumed to be a session whose bars have not arrived yet.
    """
    ts = pd.Timestamp(logged_at)
    ts = ts.tz_localize(_TZ) if ts.tzinfo is None else ts.tz_convert(_TZ)
    day = ts.strftime("%Y-%m-%d")
    last = sessions[-1] if sessions else ""
    is_session = day in set(sessions) or (day > last and ts.weekday() < 5)
    if is_session:
        return day, ("open" if ts.time() < _OPEN else "close")
    later = [s for s in sessions if s > day]
    if later:
        return later[0], "open"
    nxt = ts.normalize() + pd.offsets.BDay(1)
    return nxt.strftime("%Y-%m-%d"), "open"


def checkpoint_returns(bars: pd.DataFrame, entry_date: str, basis: str,
                       checkpoints=CHECKPOINTS, sessions=None) -> dict:
    """Raw (unsigned) returns from the entry price to each checkpoint close.

    `bars` has date, open, close for one ticker. Returns {"entry_px", "entry_date"
    (the session actually entered), k: return}; a checkpoint not reached yet is None.
    With no bar on `entry_date` the idea enters at the next session's open. Days are market sessions when `sessions`
    is given, and a halted stock is sold when it opens again (barstore.lab.engine.walk).
    """
    b = bars.sort_values("date").reset_index(drop=True)
    if sessions is not None and len(b):
        b = on_sessions(b, sorted(sessions))
    out: dict = {"entry_px": None, "entry_date": None, "entry_basis": None,
                 **{k: None for k in checkpoints}}
    hit = b.index[(b["date"] == entry_date) & (b["open"] > 0)]
    if len(hit) == 0:
        # not trading on the logged day (an IPO logged before it lists, a halt):
        # enter at the first open after it
        later = b.index[(b["date"] > entry_date) & (b["open"] > 0)]
        if len(later) == 0:
            return out
        hit, basis = later, "open"
    i = int(hit[0])
    px = float(b.at[i, "open" if basis == "open" else "close"])
    if not np.isfinite(px) or px <= 0:
        return out
    out["entry_px"] = px
    out["entry_date"] = str(b.at[i, "date"])
    out["entry_basis"] = basis
    o, c = b["open"].to_numpy(float)[i:].copy(), b["close"].to_numpy(float)[i:]
    o[0] = px
    for k in checkpoints:
        x = walk(o, np.fmax(o, c), np.fmin(o, c), c, 1, k - (basis == "open"))
        if x.how != "open":
            out[k] = x.price / px - 1
    return out


def outcome_row(stock: dict, spy: dict, direction: str, checkpoints=CHECKPOINTS) -> dict:
    """Signed returns, SPY returns, and excess per checkpoint."""
    sign = -1.0 if direction == "short" else 1.0
    row = {"entry_px": stock.get("entry_px")}
    for k in checkpoints:
        r, s = stock.get(k), spy.get(k)
        row[f"ret_{k}d"] = None if r is None else sign * r
        row[f"spy_{k}d"] = s
        row[f"excess_{k}d"] = None if r is None or s is None else sign * (r - s)
    return row


def first_mentions(book: pd.DataFrame) -> pd.DataFrame:
    """The earliest listing of each (bucket, ticker, direction)."""
    return (book.sort_values(["entry_date", "id"])
            .drop_duplicates(["bucket", "ticker", "direction"], keep="first"))


def scorecard(book: pd.DataFrame, checkpoints=CHECKPOINTS,
              buckets: list[str] | None = None) -> pd.DataFrame:
    """Per bucket (plus an all-buckets row) and checkpoint: n, win rate, averages.

    `book` has bucket plus ret_{k}d / excess_{k}d columns. `buckets` lists buckets to
    show even when empty (in that order); defaults to those present.
    """
    names = list(buckets) if buckets is not None else sorted(book["bucket"].unique())
    rows = []
    for name in [ALL] + names:
        part = book if name == ALL else book[book["bucket"] == name]
        for k in checkpoints:
            r = pd.to_numeric(part.get(f"ret_{k}d"), errors="coerce").dropna() \
                if len(part) else pd.Series(dtype=float)
            x = pd.to_numeric(part.get(f"excess_{k}d"), errors="coerce").dropna() \
                if len(part) else pd.Series(dtype=float)
            rows.append({
                "bucket": name, "checkpoint": k, "n": int(len(r)),
                "win_rate": float((r > 0).mean()) if len(r) else float("nan"),
                "avg_ret": float(r.mean()) if len(r) else float("nan"),
                "median_ret": float(r.median()) if len(r) else float("nan"),
                "avg_excess": float(x.mean()) if len(x) else float("nan"),
            })
    return pd.DataFrame(rows)


_TICKER = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")
_NOTE = re.compile(r"^(.*?)\s*\((.*)\)\s*$")
_DASH_NOTE = re.compile(r"^([A-Za-z./]+)\s+-\s*(.+)$")


def parse_cell(cell: str) -> tuple[list[str], str]:
    """Tickers and note from one spreadsheet cell.

    'MP/USAR' -> two tickers; 'GOOG/L' -> GOOG, GOOGL; 'NKE (exp 1-2%)' -> NKE with a
    note. Anything that is not a clean ticker list ('SAP??', 'My stocks') -> no tickers.
    """
    text = str(cell).strip()
    note = ""
    m = _NOTE.match(text)
    if m:
        text, note = m.group(1).strip(), m.group(2).strip()
    m = _DASH_NOTE.match(text)                  # "CAVA - AH", "XLU -" (+ parenthetical)
    if m:
        text, note = m.group(1), (m.group(2).strip() + (" " + note if note else "")).strip()
    elif text.endswith("-"):
        text = text[:-1].strip()
    out: list[str] = []
    for part in text.upper().split("/"):
        part = part.strip()
        if len(part) == 1 and out:              # GOOG/L -> GOOGL
            part = out[-1] + part
        if not _TICKER.match(part):
            return [], ""
        out.append(part)
    return out, note
