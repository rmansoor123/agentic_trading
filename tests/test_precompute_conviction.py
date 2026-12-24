import json
import os

import numpy as np
import pandas as pd
import pytest

import precompute_conviction as pc
from barstore.lab.lab_leads import LAB_LEAD_COLUMNS
from barstore.leads import LEAD_COLUMNS


def _legacy(d, rows):
    recs = []
    for t, b, setup, cap in rows:
        r = {c: None for c in LEAD_COLUMNS}
        r.update(as_of="2026-12-16", ticker=t, bucket=b, setup=setup, direction="long",
                 strength=0.8, entry=10.0, stop=9.5, target=11.0, rr=2.0, risk_atr=1.0,
                 atr_pct=0.03, dollar_volume=50e6, market_cap=cap, sector="Tech")
        recs.append(r)
    pd.DataFrame(recs, columns=LEAD_COLUMNS).to_parquet(os.path.join(d, "leads_by_bucket.parquet"))


def _lab(d, name, source, rows):
    recs = []
    for t, b, cap in rows:
        r = {c: None for c in LAB_LEAD_COLUMNS}
        r.update(as_of="2026-12-16", ticker=t, bucket=b, setup="lab_short", direction="short",
                 side="short", source=source, strength=0.9, entry=10.0, stop=10.5, target=8.5,
                 rr=3.0, risk_atr=1.0, atr_pct=0.05, dollar_volume=30e6, market_cap=cap,
                 signals=json.dumps([{"signal": "reversal_1d", "family": "price_volume",
                                      "percentile": 0.01}]), disagree="[]", hold_bars=2)
        recs.append(r)
    pd.DataFrame(recs, columns=LAB_LEAD_COLUMNS).to_parquet(os.path.join(d, name))


def test_scores_every_file_in_place_and_builds_the_playbook(tmp_path):
    d = str(tmp_path)
    _legacy(d, [("AAA", 2, "oversold_bounce", 5e9), ("BBB", 4, "base_breakout", 1e9)])
    _lab(d, "lab_leads.parquet", "lab", [("CCC", 2, 3e8), ("AAA", 3, 5e9)])
    _lab(d, "lab_leads_large.parquet", "lab_large", [("DDD", 2, 9e9)])
    book = pc.run(d, progress=lambda *a: None)
    assert len(book) == 5
    assert list(book["conviction"]) == sorted(book["conviction"], reverse=True)
    assert set(book["kind"]) == {"setup", "tested"}
    assert set(book.loc[book.source == "legacy", "side"]) == {"long"}
    # AAA is long (legacy) and short (lab): both carry the conflict
    for _, r in book[book.ticker == "AAA"].iterrows():
        assert json.loads(r["conviction_parts"])["conflicts"] == -10
    assert book.set_index(["ticker", "source"]).loc[("DDD", "lab_large"), "large_cap"]
    assert not book.set_index(["ticker", "source"]).loc[("CCC", "lab"), "large_cap"]
    for name in pc.LEAD_FILES:
        f = pd.read_parquet(os.path.join(d, name))
        assert f["conviction"].notna().all() and set(f["tier"]) <= {"High", "Medium", "Low"}
    lab = pd.read_parquet(os.path.join(d, "lab_leads.parquet"))
    assert set(LAB_LEAD_COLUMNS) <= set(lab.columns)          # additive only
    assert os.path.exists(os.path.join(d, "playbook.parquet"))


def test_context_reads_insiders_earnings_and_the_record(tmp_path):
    d = str(tmp_path)
    pd.DataFrame({"ticker": ["AAA", "BBB", "CCC"], "filing_date": ["2026-12-10", "2026-10-01", "2026-12-12"],
                  "code": ["P", "P", "S"]}).to_parquet(os.path.join(d, "insider.parquet"))
    pd.DataFrame({"ticker": ["AAA", "AAA", "BBB"],
                  "report_date": ["2026-11-01", "2026-12-01", "2027-01-20"],
                  "actual": [1.0, 2.0, np.nan], "estimate": [0.5, 2.5, 1.0]}
                 ).to_parquet(os.path.join(d, "earnings.parquet"))
    pd.DataFrame({"as_of": ["2026-12-01"] * 30, "source": "legacy", "bucket": 4,
                  "setup": "base_breakout", "direction": "long", "excess_hold": np.nan,
                  "excess_5d": 0.01}).to_parquet(os.path.join(d, "lead_outcomes.parquet"))

    class NoStore:
        def benchmark(self, *a, **k):
            raise RuntimeError
    ctx = pc.context(d, "2026-12-16", store=NoStore())
    assert ctx.insider_buyers == {"AAA"}
    assert ctx.earnings_last["AAA"] == ("2026-12-01", -0.5)
    assert ctx.earnings_next == {"BBB": "2027-01-20"}
    assert ctx.record[("legacy", 4, "base_breakout", "long")] == (30, pytest.approx(0.01), 5)
    assert ctx.regime is None


def test_no_leads_writes_an_empty_playbook(tmp_path):
    out = pc.run(str(tmp_path), progress=lambda *a: None)
    assert out.empty and os.path.exists(os.path.join(str(tmp_path), "playbook.parquet"))


def test_pipeline_scores_after_the_lead_builders_and_before_the_ledger():
    with open(os.path.join(os.path.dirname(pc.__file__), "pipeline.sh")) as f:
        sh = f.read()
    assert sh.index("precompute_lab_leads.py") < sh.index("precompute_conviction.py") \
        < sh.index("update_ledger.py")


def test_a_stale_lead_file_is_neither_scored_nor_shown(tmp_path):
    d = str(tmp_path)
    _legacy(d, [("AAA", 2, "oversold_bounce", 5e9)])
    _lab(d, "lab_leads.parquet", "lab", [("AAA", 2, 5e9)])
    lab = pd.read_parquet(os.path.join(d, "lab_leads.parquet")).assign(as_of="2026-12-15")
    lab.to_parquet(os.path.join(d, "lab_leads.parquet"))
    logs = []
    book = pc.run(d, progress=logs.append)
    assert list(book["source"]) == ["legacy"]
    # yesterday's short does not count against today's long
    assert json.loads(book["conviction_parts"].iloc[0])["conflicts"] == 0
    assert "conviction" not in pd.read_parquet(os.path.join(d, "lab_leads.parquet")).columns
    assert any("lab_leads.parquet" in m for m in logs)


def test_context_takes_the_earliest_scheduled_report_from_the_upcoming_file(tmp_path):
    d = str(tmp_path)
    pd.DataFrame({"ticker": ["BBB"], "report_date": ["2027-01-20"], "actual": [np.nan],
                  "estimate": [1.0]}).to_parquet(os.path.join(d, "earnings.parquet"))
    pd.DataFrame({"ticker": ["BBB", "CCC", "DDD"],
                  "report_date": ["2027-01-27", "2026-12-20", "2026-12-10"]}
                 ).to_parquet(os.path.join(d, "earnings_upcoming.parquet"))

    class NoStore:
        def benchmark(self, *a, **k):
            raise RuntimeError
    ctx = pc.context(d, "2026-12-16", store=NoStore())
    assert ctx.earnings_next == {"BBB": "2027-01-20", "CCC": "2026-12-20"}
