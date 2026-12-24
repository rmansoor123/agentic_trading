import logging
import traceback

import ingest_intraday
import ingest_intraday_hist
import ingest_missing
import pytest
import requests

from barstore.adapters import eodhd
from barstore.intraday import budget, poller
from barstore.macro import series
from barstore.redact import hide_tokens, redact

DEAD = "http://127.0.0.1:9"      # nothing listens: a real requests ConnectionError with the URL
KEY = "SECRET.123"


def test_redact_masks_only_the_key():
    assert redact("x?a=1&api_token=abc.12&fmt=json") == "x?a=1&api_token=***&fmt=json"
    assert redact("x?api_key=abc') y") == "x?api_key=***') y"
    assert redact("plain") == "plain"


def test_error_keeps_type_and_response():
    r = requests.Response()
    r.status_code, r.url, r.reason = 403, f"{DEAD}/x?api_token={KEY}", "Forbidden"
    with pytest.raises(requests.exceptions.HTTPError) as e, hide_tokens():
        r.raise_for_status()
    assert e.value.response.status_code == 403
    assert KEY not in str(e.value) and "403" in str(e.value)



@pytest.mark.parametrize("call", [
    lambda: eodhd.EODHDAdapter(KEY).fetch_eod_bulk("2026-12-23"),
    lambda: budget.api_usage(KEY),
    lambda: series.fetch_eodhd("VIX.INDX", KEY),
    lambda: series.fetch_fred("DGS10", api_key=KEY, retries=1, pause=0),
    lambda: ingest_missing.find_missing(None, KEY),
])
def test_raised_errors_never_carry_the_key(call, monkeypatch):
    monkeypatch.setattr(eodhd, "BASE", DEAD)
    monkeypatch.setattr(budget, "USER_URL", DEAD)
    monkeypatch.setattr(series, "EODHD_EOD", DEAD)
    monkeypatch.setattr(series, "FRED_API", DEAD)
    monkeypatch.setattr(ingest_missing, "SYMBOLS_URL", DEAD)
    with pytest.raises(Exception) as e:
        call()
    text = "".join(traceback.format_exception(e.value))
    assert "127.0.0.1" in text and KEY not in text


def test_logged_errors_never_carry_the_key(monkeypatch, caplog, capsys):
    monkeypatch.setattr(poller, "BASE", DEAD)
    monkeypatch.setattr(ingest_intraday_hist, "BASE", DEAD)
    monkeypatch.setattr(ingest_intraday, "_BASE", DEAD)
    s = requests.Session()
    with caplog.at_level(logging.WARNING):
        poller.fetch_round(s, KEY, ["AAPL"], retries=0)
        ingest_intraday_hist.Fetcher(KEY, s)("AAPL", 0, 1, retries=1)
    ingest_intraday._fetch(s, "AAPL", KEY, 0, 1, retries=1)
    out = caplog.text + capsys.readouterr().out
    assert out.count("api_token=") >= 3 and KEY not in out
