"""Schwab market data, READ-ONLY (spec docs/superpowers/specs/2026-12-19-flow-sources-design.md §1).

This package can only (a) exchange/refresh an OAuth token and (b) GET market data under
/marketdata/v1/. It has no account, position, order or streaming code, and the HTTP layer
refuses any other method or path before a request is made.
"""
