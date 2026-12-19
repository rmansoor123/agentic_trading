"""Markdown scorecard for one intraday lab run."""
from __future__ import annotations

import math

TITLES = {
    "orb": "1. Opening-range breakout",
    "gap": "2. Gap fade / gap-and-go",
    "vwap": "3. VWAP reclaim / rejection",
    "rel_strength": "4. Stock vs its sector ETF",
    "lead_lag": "5. Lead-lag (mega-caps vs index)",
    "momentum": "6. First half-hour → last half-hour momentum",
    "reversal_short": "7. Entry timing for reversal shorts after a big up day",
    "net_buying": "8. Net buying in the first 30/60 minutes → rest of day",
}


def _f(v, fmt="{:.2f}"):
    return "–" if v is None or (isinstance(v, float) and math.isnan(v)) else fmt.format(v)


def _params(p: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in p.items())


def row(label: str, st: dict) -> str:
    return (f"| {label} | {st['trades']} | {_f(st['per_day'])} | {_f(st['bps'], '{:+.1f}')} | "
            f"{_f(st['win'] * 100 if st['trades'] else float('nan'), '{:.0f}%')} | {_f(st['t'])} | "
            f"{_f(st['r'], '{:+.2f}')} | {_f(st['up'] * 1e4 if st['trades'] else float('nan'), '{:+.1f}')} | "
            f"{_f(st['down'] * 1e4 if st['trades'] else float('nan'), '{:+.1f}')} | "
            f"{st['halves_pos']}/{st['halves_n']} | {_f(st['edge'] * 1e4 if st['trades'] else float('nan'), '{:+.1f}')} |")


HEAD = ("| combo | trades | trades/day | avg bps | win | t (days) | avg R | up-day bps | "
        "down-day bps | half-years + | edge vs baseline bps |\n|---|---|---|---|---|---|---|---|---|---|---|")


def render(run_date: str, results: dict, meta: dict) -> str:
    out = [f"# Intraday strategy lab — {run_date}", "",
           f"Universe: {meta['n_names']} watchlist names, 1-minute bars {meta['first']} – {meta['last']}. "
           f"Train ≤ 2024-12-31 ({meta['train_sessions']} sessions) chooses each strategy's combo; "
           f"test 2025 → ({meta['test_sessions']} sessions) gives the verdict. "
           "Pass = test t ≥ 3 (day-aggregated) AND positive on SPY-up and SPY-down days AND ≥ 3 of 4 "
           "test half-years positive AND beats its baseline (same ticker/side/entry/exit every day). "
           "No costs (out of scope).", "", "## Scorecard (train-chosen combo, test period)", "",
           "| strategy | chosen combo | test trades | trades/day | avg bps | win | t | up/down-day bps | "
           "half-years + | edge bps | verdict |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, res in results.items():
        i = res["chosen"]
        if i is None:
            out.append(f"| {TITLES[name]} | none eligible | | | | | | | | | FAIL |")
            continue
        st = res["test"][i]
        out.append(f"| {TITLES[name]} | {_params(res['grid'][i])} | {st['trades']} | {_f(st['per_day'])} | "
                   f"{_f(st['bps'], '{:+.1f}')} | {_f(st['win'] * 100, '{:.0f}%') if st['trades'] else '–'} | "
                   f"{_f(st['t'])} | {_f(st['up'] * 1e4, '{:+.1f}')} / {_f(st['down'] * 1e4, '{:+.1f}')} | "
                   f"{st['halves_pos']}/{st['halves_n']} | {_f(st['edge'] * 1e4, '{:+.1f}')} | "
                   f"{'**PASS**' if res['pass'] else 'FAIL'} |")
    for name, res in results.items():
        out += ["", f"## {TITLES[name]}", ""]
        if res["chosen"] is not None:
            out.append(f"Chosen on train: `{_params(res['grid'][res['chosen']])}`.")
        out += ["", "**Train**", "", HEAD]
        out += [row(_params(p), st) for p, st in zip(res["grid"], res["train"])]
        out += ["", "**Test** (shown for transparency; the verdict reads only the chosen combo)", "", HEAD]
        out += [row(_params(p), st) for p, st in zip(res["grid"], res["test"])]
        for title, table in res.get("extra", {}).items():
            out += ["", f"**{title}**", "", HEAD] + [row(k, st) for k, st in table.items()]
    return "\n".join(out) + "\n"
