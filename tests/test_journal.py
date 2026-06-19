from barstore.paper.journal import PaperJournal, JOURNAL_COLUMNS
from barstore.report.recommendation import Recommendation, DailyReport


def _report(as_of, recs):
    return DailyReport(as_of=as_of, summary="s", risk_status="within limits",
                       survivorship_biased=True, recommendations=recs)


def _rec(ticker, direction, weight):
    return Recommendation(ticker=ticker, direction=direction, rank=1, score=10.0,
                          contributions={}, current_price=100.0, suggested_weight=weight,
                          suggested_dollars=weight * 1000, stop=92.0 if direction == "BUY" else None,
                          recent_return=0.0)


def test_record_logs_actionable_recs_and_skips_hold(tmp_path):
    j = PaperJournal(str(tmp_path / "journal.parquet"))
    j.record(_report("2020-01-02", [_rec("AAA", "BUY", 0.5),
                                    _rec("BBB", "HOLD", 0.0),
                                    _rec("CCC", "SELL", 0.0)]))
    df = j.load()
    assert list(df.columns) == JOURNAL_COLUMNS
    assert set(df["ticker"]) == {"AAA", "CCC"}             # HOLD skipped
    assert df[df["ticker"] == "AAA"].iloc[0]["entry_ref_price"] == 100.0


def test_record_appends(tmp_path):
    j = PaperJournal(str(tmp_path / "journal.parquet"))
    j.record(_report("2020-01-02", [_rec("AAA", "BUY", 0.5)]))
    j.record(_report("2020-01-03", [_rec("AAA", "BUY", 0.5)]))
    assert len(j.load()) == 2


def test_load_empty_when_missing(tmp_path):
    j = PaperJournal(str(tmp_path / "nope.parquet"))
    assert j.load().empty
