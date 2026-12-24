"""Schwab client: read-only guarantees, token handling, chain flattening."""
import os
import stat

import pandas as pd
import pytest

from barstore.schwab import client as S
from barstore.schwab.chains import flatten_chain, summarize


class FakeResp:
    def __init__(self, code=200, data=None):
        self.status_code, self._d, self.text = code, data or {}, ""

    def json(self):
        return self._d


class FakeSession:
    def __init__(self, responses=None):
        self.calls, self.responses = [], list(responses or [])

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.responses.pop(0) if self.responses else FakeResp(200, {"ok": True})


@pytest.mark.parametrize("method,url", [
    ("GET", "https://api.schwabapi.com/trader/v1/accounts"),
    ("GET", "https://api.schwabapi.com/trader/v1/accounts/123/orders"),
    ("POST", "https://api.schwabapi.com/trader/v1/accounts/123/orders"),
    ("DELETE", "https://api.schwabapi.com/trader/v1/accounts/123/orders/9"),
    ("PUT", "https://api.schwabapi.com/marketdata/v1/quotes"),
    ("POST", "https://api.schwabapi.com/marketdata/v1/quotes"),
    ("GET", "https://api.schwabapi.com/trader/v1/userPreference"),
    ("GET", "https://api.schwabapi.com/marketdata/v1/../../trader/v1/accounts"),
    ("GET", "http://api.schwabapi.com/marketdata/v1/quotes"),
    ("GET", "https://evil.example.com/marketdata/v1/quotes"),
    ("GET", "https://api.schwabapi.com/v1/oauth/token"),
])
def test_everything_but_market_data_and_token_is_refused_before_sending(method, url):
    sess = FakeSession()
    with pytest.raises(S.ForbiddenRequest):
        S._send(sess, method, url)
    assert sess.calls == []


def test_market_data_get_and_token_post_are_allowed():
    S._guard("GET", "https://api.schwabapi.com/marketdata/v1/chains")
    S._guard("POST", "https://api.schwabapi.com/v1/oauth/token")


def test_package_exposes_no_account_or_order_functions():
    import barstore.schwab.chains as CH
    for mod in (S, CH):
        names = [n.lower() for n in dir(mod)] + [n.lower() for n in dir(S.MarketData)]
        assert not [n for n in names if any(w in n for w in ("order", "account", "trade", "position", "stream"))]


def _md(tmp_path, tok, responses, now=1000.0):
    store = S.TokenStore(str(tmp_path))
    if tok:
        store.save(tok)
    sess = FakeSession(responses)
    return S.MarketData(S.Credentials("k", "s"), store, session=sess, clock=lambda: now,
                        min_interval=0), sess, store


def test_token_file_is_owner_only(tmp_path):
    store = S.TokenStore(str(tmp_path))
    store.save({"access_token": "a"})
    assert stat.S_IMODE(os.stat(store.path).st_mode) == 0o600


def test_get_uses_bearer_and_refreshes_expired_access_token(tmp_path):
    tok = {"access_token": "old", "refresh_token": "r", "access_expires_at": 900,
           "refresh_expires_at": 10_000}
    md, sess, store = _md(tmp_path, tok, [FakeResp(200, {"access_token": "new", "expires_in": 1800}),
                                          FakeResp(200, {"AAPL": {}})])
    assert md.quotes(["AAPL"]) == {"AAPL": {}}
    (m1, u1, _), (m2, u2, kw) = sess.calls
    assert (m1, u1) == ("POST", "https://api.schwabapi.com/v1/oauth/token")
    assert (m2, u2) == ("GET", "https://api.schwabapi.com/marketdata/v1/quotes")
    assert kw["headers"]["Authorization"] == "Bearer new"
    saved = store.load()
    assert saved["refresh_expires_at"] == 10_000 and saved["refresh_token"] == "r"


def test_expired_login_asks_user_to_log_in(tmp_path):
    tok = {"access_token": "a", "refresh_token": "r", "access_expires_at": 5000,
           "refresh_expires_at": 999}
    md, sess, _ = _md(tmp_path, tok, [])
    with pytest.raises(S.SchwabAuthError):
        md.quotes(["AAPL"])
    assert sess.calls == []


def test_code_from_redirect():
    assert S.code_from_redirect("https://127.0.0.1/?code=AB%40C&session=x") == "AB@C"


CHAIN = {"symbol": "XYZ", "underlying": {"last": 100.0},
         "callExpDateMap": {"2027-01-15:10": {
             "100.0": [{"putCall": "CALL", "strikePrice": 100, "daysToExpiration": 10, "bid": 2, "ask": 2.2,
                        "last": 2.1, "totalVolume": 500, "openInterest": 1000, "volatility": 30.0,
                        "delta": 0.5, "gamma": 0.05, "vega": 0.1, "symbol": "XYZ C100"}]}},
         "putExpDateMap": {"2027-01-15:10": {
             "100.0": [{"putCall": "PUT", "strikePrice": 100, "daysToExpiration": 10, "bid": 2, "ask": 2.2,
                        "last": 2.0, "totalVolume": 250, "openInterest": 800, "volatility": 32.0,
                        "delta": -0.5, "gamma": 0.05, "vega": 0.1, "symbol": "XYZ P100"}],
             "90.0": [{"putCall": "PUT", "strikePrice": 90, "daysToExpiration": 10, "bid": 0.4, "ask": 0.5,
                       "last": 0.45, "totalVolume": 100, "openInterest": 300, "volatility": 40.0,
                       "delta": -0.24, "gamma": -999, "vega": 0.05, "symbol": "XYZ P90"}]}}}


def test_flatten_and_summarize_chain():
    c = flatten_chain(CHAIN, "2026-12-18")
    assert len(c) == 3 and set(c.put_call) == {"C", "P"}
    assert pd.isna(c.loc[c.strike == 90, "gamma"]).all()        # -999 means missing
    s = summarize(c, rate=0.0).iloc[0]
    assert s.call_volume == 500 and s.put_volume == 350
    assert s.pc_volume == pytest.approx(0.7)
    assert s.iv_spread == pytest.approx(0.0)                     # same price each side, no carry
    assert pd.isna(summarize(c).iloc[0].iv_spread)                # no rate: not guessed
    assert s["skew"] == pytest.approx(10.0)                         # 25-delta put IV - ATM call IV
