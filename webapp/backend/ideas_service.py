"""IdeasService — the user's trade-idea book (/ideas), stored in data/ideas.duckdb.

Ideas are entered by hand (ticker, long/short, bucket) or imported from the old
spreadsheet, and measured at fixed checkpoints by `barstore.ideas`. Outcomes are
recomputed from adjusted bars on every stamp, so a split or dividend recorded later
corrects old ideas too.

Connections are opened per call and closed straight away: DuckDB allows one writing
process per file, and the web app and the nightly job both write here.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime, timezone

import duckdb
import pandas as pd

from barstore import ideas as book
from barstore import sessions
from barstore.store.barstore import BarStore
from service import BadRequest

DEFAULT_BUCKETS = ["Fid Cust", "Fid Port", "Trending", "Speculative", "Call Options",
                   "Put Options", "Potential WL", "IPOs", "1-3 % Swing Opp", "Core positions"]
_CHECK = book.CHECKPOINTS
_OUTCOME_COLS = (["entry_px"] + [f"ret_{k}d" for k in _CHECK] + [f"spy_{k}d" for k in _CHECK]
                 + [f"excess_{k}d" for k in _CHECK])

_SCHEMA = f"""
CREATE SEQUENCE IF NOT EXISTS idea_id_seq;
CREATE TABLE IF NOT EXISTS buckets (
    name VARCHAR PRIMARY KEY,
    sort_order INTEGER NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE IF NOT EXISTS ideas (
    id BIGINT PRIMARY KEY DEFAULT nextval('idea_id_seq'),
    ticker VARCHAR NOT NULL,
    direction VARCHAR NOT NULL CHECK (direction IN ('long', 'short')),
    bucket VARCHAR NOT NULL,
    entry_date VARCHAR NOT NULL,
    entry_basis VARCHAR NOT NULL CHECK (entry_basis IN ('open', 'close')),
    note VARCHAR NOT NULL DEFAULT '',
    source VARCHAR NOT NULL,
    source_key VARCHAR UNIQUE,
    logged_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS idea_outcomes (
    idea_id BIGINT PRIMARY KEY,
    {", ".join(f"{c} DOUBLE" for c in _OUTCOME_COLS)},
    updated_at TIMESTAMPTZ NOT NULL
);
-- the session actually entered: differs from entry_date when the ticker did not
-- trade that day (an IPO logged before it listed)
ALTER TABLE idea_outcomes ADD COLUMN IF NOT EXISTS entered_date VARCHAR;
"""


class IdeasService:
    def __init__(self, data_dir: str, db_path: str | None = None):
        self.data_dir = data_dir
        self.store = BarStore(data_dir)
        self.db_path = db_path or os.path.join(data_dir, "ideas.duckdb")
        self._session_cache: tuple[str, list[str]] | None = None
        with self._con() as con:
            con.execute(_SCHEMA)
            if con.execute("SELECT count(*) FROM buckets").fetchone()[0] == 0:
                con.executemany("INSERT INTO buckets (name, sort_order) VALUES (?, ?)",
                                [(b, i) for i, b in enumerate(DEFAULT_BUCKETS)])

    @contextmanager
    def _con(self):
        con = duckdb.connect(self.db_path)
        try:
            yield con
        finally:
            con.close()

    # ---- calendar / prices -----------------------------------------------------
    def _sessions(self) -> list[str]:
        """Trading sessions in the store (holiday stub rows excluded); cached until
        the store's history range changes."""
        key = self.store.store_meta().get("history_range", "")
        if self._session_cache is None or self._session_cache[0] != key:
            cov = sessions.session_coverage(self.store._read_table("bars"))
            self._session_cache = (key, sorted(cov[cov >= sessions.MIN_COVERAGE].index.tolist()))
        return self._session_cache[1]

    def _as_of(self) -> str:
        s = self._sessions()
        if not s:
            raise BadRequest("store has no bars")
        return s[-1]

    def _known(self, ticker: str) -> bool:
        return ticker in self.store._ensure_bars_index()

    # ---- buckets -------------------------------------------------------------------
    def buckets(self) -> list[dict]:
        with self._con() as con:
            rows = con.execute("SELECT name, sort_order, active FROM buckets "
                               "ORDER BY sort_order, name").fetchall()
        return [{"name": n, "sort_order": s, "active": a} for n, s, a in rows]

    def add_bucket(self, name: str) -> dict:
        name = (name or "").strip()
        if not name:
            raise BadRequest("bucket name is required")
        existing = self.buckets()
        if any(b["name"].lower() == name.lower() for b in existing):
            raise BadRequest(f"bucket '{name}' already exists")
        order = max((b["sort_order"] for b in existing), default=-1) + 1
        with self._con() as con:
            con.execute("INSERT INTO buckets (name, sort_order) VALUES (?, ?)", [name, order])
        return {"name": name, "sort_order": order, "active": True}

    # ---- ideas -----------------------------------------------------------------------
    def _validate(self, ticker: str, direction: str, bucket: str) -> tuple[str, str]:
        ticker = (ticker or "").strip().upper()
        direction = (direction or "").strip().lower()
        if direction not in ("long", "short"):
            raise BadRequest("direction must be 'long' or 'short'")
        if not ticker or not self._known(ticker):
            raise BadRequest(f"no price data for '{ticker}'")
        if bucket not in {b["name"] for b in self.buckets() if b["active"]}:
            raise BadRequest(f"unknown bucket '{bucket}'")
        return ticker, direction

    def add_idea(self, ticker: str, direction: str, bucket: str, note: str = "",
                 logged_at: pd.Timestamp | None = None) -> dict:
        ticker, direction = self._validate(ticker, direction, bucket)
        logged_at = pd.Timestamp(logged_at) if logged_at is not None \
            else pd.Timestamp.now(tz="America/New_York")
        entry_date, basis = book.entry_point(logged_at, self._sessions())
        with self._con() as con:
            idea_id = con.execute(
                "INSERT INTO ideas (ticker, direction, bucket, entry_date, entry_basis, note, "
                "source, logged_at) VALUES (?, ?, ?, ?, ?, ?, 'app', ?) RETURNING id",
                [ticker, direction, bucket, entry_date, basis, (note or "").strip(),
                 logged_at.to_pydatetime()]).fetchone()[0]
        self.stamp_outcomes(ids=[idea_id])
        return self._get(idea_id)

    def import_ideas(self, rows: list[dict], source: str) -> int:
        """Insert already-resolved ideas (entry_date/basis given); rows whose
        source_key is already stored are skipped. Returns the number inserted."""
        if not rows:
            return 0
        with self._con() as con:
            before = con.execute("SELECT count(*) FROM ideas").fetchone()[0]
            con.executemany(
                "INSERT INTO ideas (ticker, direction, bucket, entry_date, entry_basis, note, "
                "source, source_key, logged_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (source_key) DO NOTHING",
                [[r["ticker"], r["direction"], r["bucket"], r["entry_date"], r["entry_basis"],
                  r.get("note", ""), source, r["source_key"],
                  pd.Timestamp(r["entry_date"] + " 16:00", tz="America/New_York").to_pydatetime()]
                 for r in rows])
            after = con.execute("SELECT count(*) FROM ideas").fetchone()[0]
        return int(after - before)

    def delete_idea(self, idea_id: int) -> None:
        with self._con() as con:
            gone = con.execute("DELETE FROM ideas WHERE id = ? RETURNING id", [idea_id]).fetchall()
            con.execute("DELETE FROM idea_outcomes WHERE idea_id = ?", [idea_id])
        if not gone:
            raise BadRequest(f"no idea {idea_id}")

    def _frame(self) -> pd.DataFrame:
        with self._con() as con:
            return con.execute(
                "SELECT i.*, o.entered_date, " + ", ".join(f"o.{c}" for c in _OUTCOME_COLS) +
                " FROM ideas i LEFT JOIN idea_outcomes o ON o.idea_id = i.id").df()

    def _get(self, idea_id: int) -> dict:
        df = self._frame()
        return _records(df[df["id"] == idea_id])[0]

    def list_ideas(self, bucket: str | None = None, direction: str | None = None,
                   limit: int | None = None) -> list[dict]:
        df = self._frame()
        if bucket:
            df = df[df["bucket"] == bucket]
        if direction:
            df = df[df["direction"] == direction]
        df = df.sort_values(["entry_date", "id"], ascending=False)
        if limit:
            df = df.head(limit)
        return _records(df)

    # ---- outcomes ------------------------------------------------------------------------
    def stamp_outcomes(self, ids: list[int] | None = None) -> int:
        """Recompute checkpoint outcomes from adjusted bars (all ideas by default)."""
        df = self._frame()
        if ids is not None:
            df = df[df["id"].isin(ids)]
        if df.empty:
            return 0
        as_of = self._as_of()
        start = df["entry_date"].min()
        spy = self.store.benchmark(start, as_of, as_of=as_of)[["date", "open", "close"]]
        now = datetime.now(timezone.utc)
        out = []
        for ticker, grp in df.groupby("ticker"):
            bars = self.store.history(ticker, start, as_of, as_of)[["date", "open", "close"]]
            for r in grp.itertuples():
                stock = book.checkpoint_returns(bars, r.entry_date, r.entry_basis, _CHECK, sessions=spy["date"])
                # SPY over the same window the stock was actually held
                bench = book.checkpoint_returns(
                    spy, stock["entry_date"] or r.entry_date,
                    stock["entry_basis"] or r.entry_basis, _CHECK)
                row = book.outcome_row(stock, bench, r.direction, _CHECK)
                out.append([int(r.id)] + [row[c] for c in _OUTCOME_COLS]
                           + [stock["entry_date"], now])
        cols = ["idea_id"] + _OUTCOME_COLS + ["entered_date", "updated_at"]
        with self._con() as con:
            con.executemany(
                f"INSERT OR REPLACE INTO idea_outcomes ({', '.join(cols)}) "
                f"VALUES ({', '.join('?' * len(cols))})", out)
        return len(out)

    def scorecard(self, first_only: bool = False, direction: str | None = None) -> dict:
        df = self._frame()
        if direction:
            df = df[df["direction"] == direction]
        if first_only and not df.empty:
            df = book.first_mentions(df)
        names = [b["name"] for b in self.buckets()]
        if df.empty:
            df = pd.DataFrame(columns=["bucket"] + _OUTCOME_COLS)
        sc = book.scorecard(df, _CHECK, buckets=names)
        return {"checkpoints": list(_CHECK), "buckets": [book.ALL] + names,
                "first_only": first_only, "ideas": int(len(df)),
                "rows": _records(sc)}


def _records(df: pd.DataFrame) -> list[dict]:
    """JSON-safe records: NaN -> None, timestamps -> ISO strings."""
    out = []
    for rec in df.to_dict(orient="records"):
        clean = {}
        for k, v in rec.items():
            if isinstance(v, pd.Timestamp):
                v = v.isoformat()
            elif isinstance(v, float) and v != v:
                v = None
            elif hasattr(v, "item"):
                v = v.item()
            clean[k] = v
        out.append(clean)
    return out
