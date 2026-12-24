"""Keep API tokens out of error text.

EODHD and FRED take their key in the query string, and `requests` puts the whole URL in
its error messages — so a logged connection error used to write the key to disk. Every
call that sends a key runs inside `hide_tokens()`.
"""
from __future__ import annotations

import re
from contextlib import contextmanager

_SECRET = re.compile(r"((?:api_token|api_key)=)[^&\s'\"\\)>]+")


def redact(text) -> str:
    return _SECRET.sub(r"\1***", str(text))


@contextmanager
def hide_tokens():
    """Re-raise the same exception (type and `.response` kept) with the key masked. The
    chained low-level errors carry the URL too, so they are dropped from the traceback."""
    try:
        yield
    except Exception as e:
        text = str(e)
        clean = redact(text)
        if clean != text:
            e.args = (clean,)
        raise e from None
