import io

import pandas as pd

_EXCHANGE_MAP = {"N": "NYSE", "P": "NYSE Arca", "A": "NYSE American", "Z": "BATS"}


def _read_pipe(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), sep="|", dtype=str)
    # drop the "File Creation Time" footer row (last row, non-symbol)
    return df[~df.iloc[:, 0].astype(str).str.startswith("File Creation Time")].copy()


def build_universe(nasdaqlisted_text: str, otherlisted_text: str) -> pd.DataFrame:
    rows = []

    nd = _read_pipe(nasdaqlisted_text)
    nd = nd[nd["Test Issue"] == "N"].dropna(subset=["Symbol"])
    for _, r in nd.iterrows():
        rows.append({
            "ticker": r["Symbol"].strip(),
            "name": r["Security Name"].strip(),
            "exchange": "NASDAQ",
            "type": "ETF" if r["ETF"] == "Y" else "common",
        })

    ot = _read_pipe(otherlisted_text)
    ot = ot[ot["Test Issue"] == "N"].dropna(subset=["ACT Symbol"])
    for _, r in ot.iterrows():
        rows.append({
            "ticker": r["ACT Symbol"].strip(),
            "name": r["Security Name"].strip(),
            "exchange": _EXCHANGE_MAP.get(r["Exchange"].strip(), r["Exchange"].strip()),
            "type": "ETF" if r["ETF"] == "Y" else "common",
        })

    return pd.DataFrame(rows, columns=["ticker", "name", "exchange", "type"])
