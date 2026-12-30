import datetime as dt
import json

from barstore import job_status as J
from barstore.market_calendar import ET

NOW = dt.datetime(2026, 12, 28, 10, tzinfo=ET)


def _write(p, name, d):
    (p / name).write_text(json.dumps(d))


def test_a_missing_morning_section_is_a_problem(tmp_path):
    _write(tmp_path, "briefing.json", {"today": "2026-12-28", "status": "ok", "priced": 400})
    assert J._briefing(str(tmp_path), NOW)[0] == "ok"                 # before the first morning run
    day = {"today": "2026-12-28"}
    _write(tmp_path, "morning.json", {"macro": day, "board": day, "company_cds": day, "fx": day, "countries": day, "industries": day, "news": None, "movers": day, "news_trades": day, "trending": day, "correlation": day})
    assert J._briefing(str(tmp_path), NOW)[:2] == ("problem", "Missing this morning: market news")
    _write(tmp_path, "morning.json", {"macro": day, "board": day, "company_cds": day, "fx": day, "countries": day, "industries": day, "news": day, "movers": day, "news_trades": day, "trending": day, "correlation": day})
    assert J._briefing(str(tmp_path), NOW)[0] == "ok"
