"""Serves the register of opportunities (scripts/precompute_registry.py) in parts a page can take, and which session every output is of."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from barstore.registry import contract as C, fresh, store

STUDY = Path(C.__file__).with_name("study10.json")
SLIM = ("id", "ticker", "name", "side", "module", "strategy", "h", "state", "reason", "history", "forward", "entry", "trigger", "stop", "target", "why_not", "ask", "borrow", "qualities")


class RegistryService:
    def __init__(self, data_dir: str):
        self.data_dir, self.path = data_dir, os.path.join(data_dir, "opportunity", "registry.json")
        self._at, self._page, self._fresh, self._life = None, None, (0.0, None), (None, {})

    def page(self) -> dict | None:
        try:
            at = os.stat(self.path).st_mtime_ns
        except OSError:
            return None
        if at != self._at:
            with open(self.path) as f:
                self._page = json.load(f)
            self._page["by_id"] = {r["identity"]["id"]: r for r in self._page["records"]}
            self._at = at
        return self._page

    def slim(self, r: dict) -> dict:
        i, q, b = r["identity"], r["ranking"]["qualities"], r["feasibility"]["borrow"]
        return {"id": i["id"], "ticker": i["ticker"], "name": i["name"], "side": r["classification"]["side"], "module": r["origin"]["module"], "strategy": i["strategy"], "strategy_name": r["classification"]["kind"], "h": r["classification"]["horizon"], "state": r["lifecycle"]["state"], "reason": r["lifecycle"]["reason"], "history": r["evidence"]["history"], "forward": r["evidence"]["forward"], "entry": r["plan"]["entry"]["price"], "trigger": r["plan"]["trigger"], "stop": r["plan"]["stop"], "target": r["plan"]["target"], "why_not": q["why_not"], "ask": q["ask_broker"], "borrow": b and {"status": b["status"], "fee_year": b["fee_year"], "stressed": b["stressed"]}, "setup": q["setup"]["words"], "value": q["value"], "dollars": r["feasibility"]["dollars_a_day"]}

    def overview(self) -> dict:
        p = self.page()
        if p is None:
            return {"available": False}
        ids = {i for t in p["traders"] for s in t["sides"].values() for i in s["ids"]}
        return {"available": True, **{k: p[k] for k in ("as_of", "for", "generated_at", "recorded", "recorded_at", "evenings", "missed", "modules", "summary", "traders", "order", "qualities", "states", "shorts", "waves", "options", "faults", "changes")}, "rows": {i: self.slim(p["by_id"][i]) for i in ids if i in p["by_id"]}, "words": p["evidence"]["words"], "history": p["evidence"]["history"], "forward": p["evidence"]["forward"], "validated": p["evidence"]["validated"]}

    def stocks(self, kind: str | None = None, q: str | None = None, top: int = 60) -> dict:
        p = self.page()
        if p is None:
            return {"available": False}
        rows = [r for r in p["stocks"] if (not kind or r["kind"] == kind) and (not q or q.upper() in r["ticker"] or q.lower() in (r["name"] or "").lower())]
        return {"available": True, "as_of": p["as_of"], "summary": p["summary"], "count": len(rows), "rows": rows[:top]}

    def opportunity(self, i: str) -> dict:
        """Whole, with everything that happened to it since it was first written."""
        p = self.page()
        r = p and p["by_id"].get(i)
        rec = None
        if p and p["evenings"]:
            if self._life[0] != p["generated_at"]:
                rec, ev = store.load(self.data_dir)
                self._life = (p["generated_at"], store.now(ev))
            if r is None:
                rec = rec if rec is not None else store.load(self.data_dir)[0]
                old = rec[rec["id"] == i] if rec is not None else ()
                r = json.loads(old["record"].iloc[-1]) if len(old) else None
        if r is None:
            return {"available": False}
        x = self._life[1].get(i, {})
        return {"available": True, "record": r, "strategy": p["evidence"]["strategies"].get(r["identity"]["strategy"]), "state": x.get("state", r["lifecycle"]["state"]), "history": x.get("history", [])}

    def evidence(self) -> dict:
        p = self.page()
        if p is None:
            return {"available": False}
        return {"available": True, "as_of": p["as_of"], **p["evidence"], "strategies": list(p["evidence"]["strategies"].values()), "changes": p["changes"]}

    def review(self) -> dict:
        p = self.page()
        return {"available": False} if p is None or "problem" in p["review"] else {"available": True, **p["review"]}

    def contribution(self) -> dict:
        p = self.page()
        c = p and p.get("contribution")
        return {"available": False, "problem": (c or {}).get("problem")} if not c or "problem" in c else {"available": True, **c}

    def studies(self) -> dict:
        """The results of phase 10, kept with the code (scripts/ship_phase10.py)."""
        if not STUDY.exists():
            return {"available": False}
        d = json.loads(STUDY.read_text())
        return {"available": True, "made": d["made"], "words": d["words"], "hypotheses": d["hypotheses"], "sides": d["order"]["sides"], "index": d["index"], "tests": d["early"]["tests"], "lists": d["early"]["lists"], "later": d["options"]["later"], "manifest": {k: d["manifest"][k] for k in ("code", "python", "packages")}}

    def stamps(self) -> dict:
        """{strategy key: class and words}, for the pages that show a strategy's leads."""
        p = self.page()
        return {} if p is None else {k: {"history": s["history"], "words": C.CLASSES[s["history"]][0], "means": C.CLASSES[s["history"]][1], "context": s["context"][0]["what"] if s["context"] else None, "differs": s["context"][0]["differs"] if s["context"] else []} for k, s in p["evidence"]["strategies"].items()}

    def freshness(self, page: str | None = None) -> dict:
        if time.time() - self._fresh[0] > 30:
            self._fresh = (time.time(), fresh.report(self.data_dir))
        return self._fresh[1] if page is None else fresh.for_page(self._fresh[1], page)
