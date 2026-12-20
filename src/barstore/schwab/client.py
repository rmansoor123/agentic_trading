"""Schwab OAuth token handling and a GET-only market-data client.

Safety rule (user requirement: "not mess with my account in any way"): the only requests
this module can send are
  * POST https://api.schwabapi.com/v1/oauth/token   (token exchange / refresh), and
  * GET  https://api.schwabapi.com/marketdata/v1/... (quotes, chains, price history, movers).
`_guard` enforces this for every request; anything else raises ForbiddenRequest before the
network is touched. There is deliberately no code for /trader/ (accounts, orders,
transactions, user preference) or the streamer.
"""
from __future__ import annotations

import base64
import json
import os
import stat
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlparse

import requests

HOST = "api.schwabapi.com"
BASE = f"https://{HOST}"
AUTHORIZE_URL = f"{BASE}/v1/oauth/authorize"
TOKEN_PATH = "/v1/oauth/token"
MARKETDATA_PREFIX = "/marketdata/v1/"
REFRESH_TOKEN_DAYS = 7               # Schwab's refresh-token lifetime
ACCESS_SKEW_S = 60                   # refresh the 30-minute access token a minute early


class ForbiddenRequest(RuntimeError):
    """A request outside the read-only allowlist."""


class SchwabAuthError(RuntimeError):
    """No usable token — the user must run `scripts/schwab_auth.py login`."""


def _guard(method: str, url: str) -> None:
    u = urlparse(url)
    if u.scheme != "https" or u.netloc != HOST or u.params or u.fragment:
        raise ForbiddenRequest(f"refused: {method} {url}")
    path = u.path
    if ".." in path or "//" in path:
        raise ForbiddenRequest(f"refused: {method} {url}")
    if method == "GET" and path.startswith(MARKETDATA_PREFIX):
        return
    if method == "POST" and path == TOKEN_PATH:
        return
    raise ForbiddenRequest(f"refused: {method} {url} (read-only market data only)")


def _send(session, method: str, url: str, **kw):
    _guard(method, url)
    return session.request(method, url, **kw)


@dataclass
class Credentials:
    app_key: str
    app_secret: str
    callback_url: str = "https://127.0.0.1"

    @classmethod
    def from_env(cls) -> "Credentials":
        key, secret = os.environ.get("SCHWAB_APP_KEY"), os.environ.get("SCHWAB_APP_SECRET")
        if not key or not secret:
            raise SchwabAuthError("SCHWAB_APP_KEY / SCHWAB_APP_SECRET are not set in .env")
        return cls(key, secret, os.environ.get("SCHWAB_CALLBACK_URL", "https://127.0.0.1"))

    def basic(self) -> str:
        return base64.b64encode(f"{self.app_key}:{self.app_secret}".encode()).decode()


class TokenStore:
    """data/schwab/token.json, owner read/write only."""

    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "schwab", "token.json")

    def load(self) -> dict | None:
        if not os.path.exists(self.path):
            return None
        with open(self.path) as f:
            return json.load(f)

    def save(self, tok: dict) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w") as f:
            json.dump(tok, f)
        os.replace(tmp, self.path)
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)


def authorize_url(creds: Credentials) -> str:
    return f"{AUTHORIZE_URL}?{urlencode({'client_id': creds.app_key, 'redirect_uri': creds.callback_url})}"


def code_from_redirect(redirected: str) -> str:
    q = parse_qs(urlparse(redirected.strip()).query)
    if "code" not in q:
        raise SchwabAuthError("no ?code= in the pasted URL")
    return q["code"][0]


def _token_request(session, creds: Credentials, data: dict, now: float) -> dict:
    r = _send(session, "POST", BASE + TOKEN_PATH, data=data, timeout=30,
              headers={"Authorization": f"Basic {creds.basic()}",
                       "Content-Type": "application/x-www-form-urlencoded"})
    if r.status_code != 200:
        raise SchwabAuthError(f"token request failed: HTTP {r.status_code} {r.text[:200]}")
    tok = r.json()
    tok["access_expires_at"] = now + float(tok.get("expires_in", 1800))
    return tok


def exchange_code(session, creds: Credentials, code: str, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    tok = _token_request(session, creds, {"grant_type": "authorization_code", "code": code,
                                          "redirect_uri": creds.callback_url}, now)
    tok["refresh_expires_at"] = now + REFRESH_TOKEN_DAYS * 86400
    return tok


class MarketData:
    """GET-only Schwab market data with automatic access-token refresh."""

    def __init__(self, creds: Credentials, store: TokenStore, session=None,
                 clock=time.time, min_interval: float = 0.5):
        self.creds, self.store, self.clock = creds, store, clock
        self.session = session or requests.Session()
        self.min_interval = min_interval          # 120 requests/minute
        self._last = 0.0

    def refresh_days_left(self) -> float | None:
        tok = self.store.load()
        if not tok or "refresh_expires_at" not in tok:
            return None
        return (tok["refresh_expires_at"] - self.clock()) / 86400

    def _access_token(self) -> str:
        tok = self.store.load()
        if not tok:
            raise SchwabAuthError("no Schwab token — run scripts/schwab_auth.py login")
        now = self.clock()
        if now >= tok.get("refresh_expires_at", 0):
            raise SchwabAuthError("Schwab login expired (7-day limit) — run scripts/schwab_auth.py login")
        if now >= tok.get("access_expires_at", 0) - ACCESS_SKEW_S:
            new = _token_request(self.session, self.creds,
                                 {"grant_type": "refresh_token",
                                  "refresh_token": tok["refresh_token"]}, now)
            new["refresh_expires_at"] = tok["refresh_expires_at"]   # refresh does not extend it
            new.setdefault("refresh_token", tok["refresh_token"])
            self.store.save(new)
            tok = new
        return tok["access_token"]

    def get(self, path: str, params: dict | None = None) -> dict:
        url = BASE + MARKETDATA_PREFIX + path.lstrip("/")
        _guard("GET", url)
        wait = self.min_interval - (self.clock() - self._last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            r = _send(self.session, "GET", url, params=params or {}, timeout=30,
                      headers={"Authorization": f"Bearer {self._access_token()}",
                               "Accept": "application/json"})
            self._last = self.clock()
            if r.status_code == 429 and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise RuntimeError(f"Schwab GET {path} failed: HTTP {r.status_code} {r.text[:200]}")
            return r.json()
        raise RuntimeError(f"Schwab GET {path}: rate limited")

    def quotes(self, symbols: list[str]) -> dict:
        return self.get("quotes", {"symbols": ",".join(symbols), "fields": "quote,reference",
                                   "indicative": "false"})

    def chain(self, symbol: str, from_date: str, to_date: str, strike_count: int | None = None) -> dict:
        p = {"symbol": symbol, "contractType": "ALL", "includeUnderlyingQuote": "true",
             "fromDate": from_date, "toDate": to_date}
        if strike_count:
            p["strikeCount"] = strike_count
        return self.get("chains", p)
