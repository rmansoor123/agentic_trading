"""Importer for the Opp Leads sheet: bucket blocks down, dates across."""
import pandas as pd

import import_opportunity_list as imp


def _sheet():
    nan = float("nan")
    d1, d2 = pd.Timestamp("2026-08-10"), pd.Timestamp("2026-08-11")
    rows = [
        [nan, "Date", "YTD", d1, d2],               # ETF block header — ignored
        [nan, "SPY", 0.13, 0.001, -0.002],
        [nan, nan, nan, nan, nan],
        [nan, "Date", nan, d1, d2],                 # leads header
        ["Call Options", "Watch", nan, "NVDA", "MP/USAR"],
        [nan, nan, nan, "SAP??", "AMC - Z"],
        ["Fid", nan, nan, "Uber", nan],
        ["Put Options", nan, nan, nan, "IGV"],
        ["Trading Ideas", nan, nan, nan, nan],
        ["Core positions", nan, nan, "NKE (exp 1-2%)", "ZZZZ"],
    ]
    return pd.DataFrame(rows)


def test_parse_maps_buckets_directions_and_dates():
    rows, skipped = imp.parse_opp_leads(_sheet(), known={"NVDA", "MP", "USAR", "UBER", "IGV", "NKE"})
    got = {(r["entry_date"], r["bucket"], r["ticker"], r["direction"]) for r in rows}
    assert got == {
        ("2026-08-10", "Call Options", "NVDA", "long"),
        ("2026-08-11", "Call Options", "MP", "long"),
        ("2026-08-11", "Call Options", "USAR", "long"),
        ("2026-08-10", "Fid Port", "UBER", "long"),
        ("2026-08-11", "Put Options", "IGV", "short"),
        ("2026-08-10", "Core positions", "NKE", "long"),
    }
    assert all(r["entry_basis"] == "close" for r in rows)
    nke = next(r for r in rows if r["ticker"] == "NKE")
    assert nke["note"] == "exp 1-2%"
    assert {(s["cell"], s["reason"]) for s in skipped} == {
        ("SAP??", "not a ticker"), ("ZZZZ", "no price data"),
        ("AMC - Z", "skipped by agreement")}


def test_source_keys_are_unique_per_listing():
    rows, _ = imp.parse_opp_leads(_sheet(), known={"NVDA", "MP", "USAR", "UBER", "IGV", "NKE"})
    keys = [r["source_key"] for r in rows]
    assert len(keys) == len(set(keys))
    assert "excel|2026-08-11|Put Options|IGV|short" in keys
