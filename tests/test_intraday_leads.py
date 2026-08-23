from barstore.intraday.leads import Lead, IntradayLeadJournal


def test_journal_append_and_load(tmp_path):
    j = IntradayLeadJournal(str(tmp_path / "leads.parquet"))
    j.append(Lead("AAA", 1.0, "orb", "long", 12.0, "broke OR high", {"or_high": 12.0}))
    j.append(Lead("BBB", 2.0, "vwap", "short", 9.0, "lost vwap", {"vwap": 9.5}))
    df = j.load()
    assert len(df) == 2 and df.iloc[0]["signal"] == "orb"
    assert "12.0" in df.iloc[0]["snapshot_json"]
