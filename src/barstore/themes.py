"""Market themes: the fund that follows each, the stocks known for it, and what a year of leading was worth afterwards.
Spec docs/superpowers/specs/2026-12-26-themes-design.md."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Theme:
    name: str
    group: str
    fund: str
    stocks: tuple[str, ...]
    industry: str = ""                               # stands in before the fund existed
    since: str = ""                                  # the fund followed something else before this day


def _t(name, group, fund, stocks, industry="", since=""):
    return Theme(name, group, fund, tuple(stocks.split()), industry, since)


THEMES: tuple[Theme, ...] = (
    _t("Internet", "Technology", "FDN", "AMZN GOOGL META NFLX EBAY BKNG AKAM EXPE", "Internet Content & Information"),
    _t("Software", "Technology", "IGV", "MSFT ORCL ADBE CRM NOW INTU PLTR APP", "Software - Application"),
    _t("Chips", "Technology", "SMH", "NVDA AVGO AMD QCOM MU TSM ASML LRCX KLAC", "Semiconductors"),
    _t("Networking gear", "Technology", "", "CSCO CIEN ANET JNPR LITE NOK MSI", "Communication Equipment"),
    _t("Cloud computing", "Technology", "SKYY", "AMZN MSFT SNOW NET DDOG MDB TWLO SHOP"),
    _t("Cybersecurity", "Technology", "HACK", "PANW CRWD FTNT ZS OKTA S CYBR"),
    _t("Robotics", "Technology", "ROBO", "ISRG ROK CGNX TER SYM SERV"),
    _t("Artificial intelligence", "Technology", "AIQ", "NVDA PLTR SMCI AVGO VRT TSM APP MU"),
    _t("Quantum computing", "Technology", "QTUM", "IONQ RGTI QBTS QUBT ARQQ IBM"),
    _t("Social media", "Technology", "SOCL", "META SNAP PINS RDDT GRPN YELP MTCH"),
    _t("Video games", "Technology", "ESPO", "NTDOY EA TTWO RBLX U SE NVDA"),
    _t("3D printing", "Technology", "PRNT", "DDD SSYS PRLB NNDM"),
    _t("Data centers", "Technology", "DTCR", "EQIX DLR VRT IREN CIFR CRWV APLD"),
    _t("Disruptive innovation", "Technology", "ARKK", "TSLA ROKU ZM TDOC COIN SHOP CRSP"),
    _t("Fintech", "Technology", "FINX", "SQ XYZ PYPL SOFI AFRM UPST HOOD NU"),
    _t("Clean energy", "Energy transition", "PBW", "PLUG FCEL ENPH FSLR BE RUN BLDP"),
    _t("Solar", "Energy transition", "TAN", "FSLR ENPH SEDG RUN CSIQ JKS NXT SPWR", "Solar"),
    _t("Wind", "Energy transition", "FAN", "GEV NEE GE TPIC AMSC"),
    _t("Batteries and lithium", "Energy transition", "LIT", "ALB SQM LAC QS ENVX EOSE FLNC"),
    _t("Electric and self-driving cars", "Energy transition", "DRIV", "TSLA NIO RIVN LCID XPEV LI BLNK CHPT"),
    _t("Power grid", "Energy transition", "GRID", "GEV ETN PWR HUBB POWL NVT VRT"),
    _t("Uranium", "Energy transition", "URA", "CCJ UEC DNN NXE UUUU LEU", "Uranium"),
    _t("Nuclear power", "Energy transition", "NLR", "CEG VST OKLO SMR CCJ BWXT LEU"),
    _t("Bitcoin", "Crypto", "BTC", "MSTR COIN MARA RIOT CLSK HUT"),
    _t("Blockchain companies", "Crypto", "BLOK", "MSTR COIN GLXY HOOD CLSK CRCL"),
    _t("Bitcoin miners", "Crypto", "WGMI", "IREN CIFR CLSK MARA RIOT WULF CORZ HUT"),
    _t("Biotech", "Health", "IBB", "AMGN GILD REGN VRTX MRNA BIIB ALNY", "Biotechnology"),
    _t("Genomics", "Health", "ARKG", "CRSP ILMN NTLA BEAM TWST PACB EXAS"),
    _t("Weight-loss drugs", "Health", "OZEM", "LLY NVO VKTX GPCR ALT"),
    _t("Cannabis", "Health", "MJ", "TLRY CGC CRON ACB SNDL SMG", since="2017-12-26"),
    _t("Medical devices", "Health", "IHI", "ISRG BSX SYK ABT DXCM PODD", "Medical Devices"),
    _t("Oil producers", "Commodities", "XOP", "FANG EOG DVN APA OXY CTRA", "Oil & Gas E&P"),
    _t("Oil services", "Commodities", "OIH", "SLB HAL BKR NOV RIG VAL", "Oil & Gas Equipment & Services"),
    _t("Coal", "Commodities", "", "BTU AMR HCC ARLP CNR", "Coking Coal"),
    _t("Gold miners", "Commodities", "GDX", "NEM AEM GFI KGC AU B", "Gold"),
    _t("Silver miners", "Commodities", "SIL", "PAAS HL CDE AG EXK", "Silver"),
    _t("Copper miners", "Commodities", "COPX", "FCX SCCO TECK HBM ERO", "Copper"),
    _t("Rare earths", "Commodities", "REMX", "MP USAR ALB UUUU LYSDY"),
    _t("Steel", "Commodities", "SLX", "NUE STLD CLF RS CMC X", "Steel"),
    _t("Farming and fertilizer", "Commodities", "MOO", "MOS CF NTR DE CTVA ADM", "Agricultural Inputs"),
    _t("Shipping", "Industry and defense", "BDRY", "ZIM SBLK GNK FRO TNK INSW DHT", "Marine Shipping"),
    _t("Defense", "Industry and defense", "ITA", "LMT RTX NOC GD AXON KTOS HWM", "Aerospace & Defense"),
    _t("Space", "Industry and defense", "UFO", "RKLB ASTS LUNR PL RDW SPCX"),
    _t("Infrastructure", "Industry and defense", "PAVE", "PWR CAT URI VMC MLM FIX EME"),
    _t("Homebuilders", "Consumer and finance", "ITB", "DHI LEN PHM NVR TOL", "Residential Construction"),
    _t("Retail", "Consumer and finance", "XRT", "GME ANF CVNA W BBWI ULTA", "Specialty Retail"),
    _t("Airlines", "Consumer and finance", "JETS", "DAL UAL AAL LUV ALK", "Airlines"),
    _t("Regional banks", "Consumer and finance", "KRE", "TFC RF CFG HBAN WAL", "Banks - Regional"),
    _t("Real estate", "Consumer and finance", "IYR", "PLD AMT EQIX SPG O"),
    _t("Newly listed companies", "Consumer and finance", "IPO", "ARM RDDT CRWV FIG CRCL HOOD"),
    _t("China internet", "Consumer and finance", "KWEB", "BABA PDD JD BIDU TCOM NTES"),
)
MIN_ALIVE = 15
HALF = "2017-01-01"
READINGS = {"r12_1": "Return, 12 months ago to 1 month ago", "r6_1": "Return, 6 months ago to 1 month ago", "r3": "Return over 3 months", "r12": "Return over the past year", "r36": "Return over three years",
            "high": "Close to its one-year high", "above200": "Far above its 200-day average", "money": "Trading volume growing", "vol": "Jumpy price", "fall": "Little fallen from its three-year high"}


def year_ends(c: pd.DataFrame) -> pd.DataFrame:
    """Last known close of each calendar year (this year: so far)."""
    y = c.index.astype(str).str[:4]
    return c.ffill(limit=5).groupby(y).last()


def yearly(c: pd.DataFrame) -> pd.DataFrame:
    e = year_ends(c)
    return e / e.shift(1) - 1


def after(c: pd.DataFrame, name: str, year: int, spy: pd.Series) -> dict:
    """What a holder from the end of `year` had 1, 2 and 3 years later, against SPY, and the deepest fall from any high on the way."""
    e, s = year_ends(c[[name]])[name], year_ends(spy.to_frame("s"))["s"]
    now = str(year)
    out: dict = {"next": {}, "spy": {}}
    done = str(c.index[-1])[5:] >= "12-29"
    last = int(str(c.index[-1])[:4])
    for k in (1, 2, 3):
        y = year + k
        known = str(y) in e.index and pd.notna(e.get(str(y))) and (y < last or y == last)
        out["next"][k] = float(e[str(y)] / e[now] - 1) if known else None
        out["spy"][k] = float(s[str(y)] / s[now] - 1) if known else None
    out["unfinished"] = [k for k in (1, 2, 3) if year + k == last and not done]
    p = c[name][(c.index > f"{now}-12-31") & (c.index <= f"{year + 3}-12-31")].dropna()
    p = pd.concat([pd.Series([e[now]]), p])
    out["fall"] = float((p / p.cummax() - 1).min()) if len(p) > 20 else None
    return out


def readings(c: pd.DataFrame, money: pd.DataFrame) -> dict[str, pd.DataFrame]:
    r = c.pct_change(fill_method=None)
    return {"r12_1": c.shift(21) / c.shift(252) - 1, "r6_1": c.shift(21) / c.shift(126) - 1, "r3": c / c.shift(63) - 1, "r12": c / c.shift(252) - 1, "r36": c / c.shift(756) - 1,
            "high": c / c.rolling(252, min_periods=250).max(), "above200": c / c.rolling(200, min_periods=195).mean() - 1, "money": money.rolling(63, min_periods=55).mean() / money.shift(63).rolling(252, min_periods=240).mean(),
            "vol": r.rolling(126, min_periods=120).std(), "fall": c / c.rolling(756, min_periods=750).max()}


def newey_west(x: pd.Series, lag: int) -> float:
    v = x.dropna().to_numpy()
    n = len(v)
    if n < 24:
        return float("nan")
    d = v - v.mean()
    s = (d @ d) / n + 2 * sum((1 - k / (lag + 1)) * (d[k:] @ d[:-k]) / n for k in range(1, lag + 1))
    return float(v.mean() / np.sqrt(s / n)) if s > 0 else float("nan")


def month_ends(index) -> list[str]:
    d = pd.Series(list(index)).astype(str)
    return d.groupby(d.str[:7]).max().tolist()


def tests(c: pd.DataFrame, money: pd.DataFrame, spy: pd.Series, start: str = "2007-01-01") -> list[dict]:
    """Top and bottom fifth of the themes by each reading, against the average theme, over the next 3 and 12 months."""
    when = [d for d in month_ends(c.index) if d >= start][:-1]
    old = c.notna().rolling(252, min_periods=1).sum() >= 250
    out = []
    for key, x in readings(c, money).items():
        for months, n in ((3, 63), (12, 252)):
            ahead, market = c.shift(-n) / c - 1, spy.shift(-n) / spy - 1
            top, low, vs = {}, {}, {}
            for d in when:
                v = x.loc[d].where(old.loc[d]).dropna()
                f = ahead.loc[d].reindex(v.index)
                v, f = v[f.notna()], f.dropna()
                if len(v) < MIN_ALIVE:
                    continue
                k = max(2, round(len(v) / 5))
                order = v.sort_values().index
                top[d], low[d], vs[d] = f[order[-k:]].mean() - f.mean(), f[order[:k]].mean() - f.mean(), (f[order[-k:]].mean() - market[d], f[order[:k]].mean() - market[d])
            for end, s, i in (("top", pd.Series(top), 0), ("bottom", pd.Series(low), 1)):
                sign = 1 if end == "top" else -1
                halves = [float(s[s.index < HALF].mean()), float(s[s.index >= HALF].mean())]
                spy_gap, t = float(np.mean([z[i] for z in vs.values()])), newey_west(s, months)
                out.append({"reading": key, "months": months, "end": end, "n": len(s), "vs_average": float(s.mean()), "vs_spy": spy_gap, "win": float((s * sign > 0).mean()), "t": t, "halves": halves,
                            "passed": bool(sign * t >= 3 and min(sign * h for h in halves) > 0 and sign * spy_gap > 0)})
    return out


def launches(c: pd.DataFrame, first: dict[str, str], spy: pd.Series) -> list[dict]:
    """Each fund against SPY over its first 12, 24 and 36 months, and over the 12 months before it opened where an index is known."""
    out = []
    for months, n in ((12, 252), (24, 504), (36, 756)):
        gaps = {}
        for t, d in first.items():
            s = c[t].loc[d:].dropna()
            if len(s) > n:
                gaps[t] = float(s.iloc[n] / s.iloc[0] - spy.loc[s.index[n]] / spy.loc[s.index[0]])
        g = pd.Series(gaps)
        out.append({"months": months, "funds": len(g), "vs_spy": float(g.mean()), "median": float(g.median()), "behind": float((g < 0).mean()), "t": float(g.mean() / g.std() * np.sqrt(len(g)))})
    return out
