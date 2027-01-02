"""Evenings that are written wholly or not at all. The log (evenings.jsonl) is the only word on what was written: one line an evening with the fingerprint of every file of it and of the line before.
  write    every file to a name of its own, forced to the disk, then put in place; the line comes last and replaces the whole log in one step. Until the line is there, the evening does not exist.
  read     only files the log speaks of, and only while they still have the fingerprint written down. A file without a line is what a broken run left behind: it is never read, and the next run puts it aside under orphans/, never deletes it.
  lock     one writer at a time
A log whose last line was cut off in the middle (the older way of writing could leave that) is read without it, and the cut piece is put aside too."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path

import pandas as pd

LOG = "evenings.jsonl"


class Broken(RuntimeError):
    """What is on the disk is not what was written down. Nothing may be added on top of it."""


def fingerprint(x: pd.DataFrame) -> str:
    return hashlib.sha256(x.to_json(orient="records").encode()).hexdigest()[:16]


def _sync(folder: Path) -> None:
    f = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(f)
    finally:
        os.close(f)


def _place(path: Path, put) -> None:
    """put(name of a temporary file) writes it; then it is forced to the disk and takes its place in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    put(tmp)
    with open(tmp, "rb") as f:
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _sync(path.parent)


@contextlib.contextmanager
def only_one(home: Path):
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with open(home / ".lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Broken(f"another run is writing {home.name}") from None
        yield


def raw_lines(home: Path) -> tuple[list[str], str]:
    """(whole lines, what is left of one that was cut off)."""
    p = Path(home) / LOG
    text = p.read_text() if p.exists() else ""
    rows = text.split("\n")
    tail = rows.pop()                                                                       # after the last line break: nothing, or a line without its end
    if tail:
        try:
            json.loads(tail)
            rows, tail = [*rows, tail], ""
        except ValueError:
            pass
    return [r for r in rows if r.strip()], tail


def log(home: Path) -> list[dict]:
    return [json.loads(x) for x in raw_lines(home)[0]]


def files(home: Path, name: str) -> list[tuple[str, Path, str]]:
    """(evening, file, fingerprint) of every written evening that has this table."""
    return [(x["as_of"], Path(home, name, f"{x['as_of']}.parquet"), x[name]) for x in log(home) if x.get(name)]


_seen: dict[tuple, pd.DataFrame] = {}                                                       # files already checked in this run; a file that changed has another stamp


def _checked(f: Path, mark: str) -> pd.DataFrame | None:
    """The table, or None when it is not the one written down."""
    st = f.stat()
    k = (str(f.resolve()), st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_size, mark)
    if k not in _seen:
        x = pd.read_parquet(f)
        if fingerprint(x) != mark:
            return None
        _seen[k] = x
    return _seen[k]


def read(home: Path, name: str) -> pd.DataFrame | None:
    """All written evenings of a table, each checked. None when there are none."""
    out = []
    for day, f, mark in files(home, name):
        if not f.exists():
            raise Broken(f"{name} of {day} is written down but its file is gone")
        try:
            x = _checked(f, mark)
        except Exception as e:                                                              # noqa: BLE001: whatever makes it unreadable
            raise Broken(f"{name} of {day} cannot be read: {type(e).__name__}") from None
        if x is None:
            raise Broken(f"{name} of {day} is not what was written")
        out.append(x)
    return pd.concat(out, ignore_index=True) if out else None


def orphans(home: Path, names: tuple[str, ...]) -> list[str]:
    """Files no line speaks of."""
    done = {n: {f.name for _, f, _ in files(home, n)} for n in names}
    return [f"{n}/{f.name}" for n in names for f in sorted(Path(home, n).glob("*")) if f.is_file() and f.name not in done[n]] + (["a log line cut off in the middle"] if raw_lines(home)[1] else [])


def set_aside(home: Path, names: tuple[str, ...], stamp: str) -> list[str]:
    """Moves what a broken run left behind out of the way. Nothing is deleted."""
    home, left = Path(home), orphans(home, names)
    if not left:
        return []
    to = home / "orphans" / stamp.replace(":", "")
    rows, cut = raw_lines(home)
    for x in left:
        if "/" in x:
            (to / x).parent.mkdir(parents=True, exist_ok=True)
            n, at = 0, to / x
            while at.exists():
                n += 1
                at = to / f"{x}.{n}"
            os.replace(home / x, at)
    if cut:
        to.mkdir(parents=True, exist_ok=True)
        (to / "cut_line.txt").write_text(cut)
        _place(home / LOG, lambda t: t.write_text("".join(r + "\n" for r in rows)))
    return left


def write(home: Path, as_of: str, tables: dict[str, pd.DataFrame], line: dict) -> dict:
    """One evening. line: what else its line says. The caller holds only_one() and has called set_aside()."""
    home, rows = Path(home), raw_lines(home)[0]
    if rows and json.loads(rows[-1])["as_of"] >= as_of:
        raise Broken(f"{as_of} is already written")
    marks = {}
    for n, x in tables.items():
        f = home / n / f"{as_of}.parquet"
        _place(f, lambda t, x=x: x.to_parquet(t, index=False))
        marks[n] = fingerprint(pd.read_parquet(f))
    row = {**line, "as_of": as_of, **marks, "before": hashlib.sha256(rows[-1].encode()).hexdigest()[:16] if rows else None}
    _place(home / LOG, lambda t: t.write_text("".join(r + "\n" for r in [*rows, json.dumps(row)])))
    return row


def faults(home: Path, names: tuple[str, ...]) -> list[str]:
    """Everything that is wrong with the files and the log, in words. Nothing: an empty list."""
    home, out, (rows, _) = Path(home), [], raw_lines(home)
    days = []
    for i, r in enumerate(rows):
        try:
            x = json.loads(r)
            days.append(x["as_of"])
        except (ValueError, KeyError):
            return [f"line {i + 1} of the log cannot be read"]
        if x.get("before") != (hashlib.sha256(rows[i - 1].encode()).hexdigest()[:16] if i else None):
            out.append(f"the line of {x['as_of']} does not follow from the one before")
    if days != sorted(set(days)):
        out.append("evenings are written twice or out of order")
    for n in names:
        try:
            read(home, n)
        except Broken as e:
            out.append(str(e))
    return out + [f"left behind by a broken run: {x}" for x in orphans(home, names)]
