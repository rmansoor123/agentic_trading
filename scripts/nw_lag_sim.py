# scripts/nw_lag_sim.py
"""Size check for the Newey-West t used by the signal lab (barstore.lab.verdict.pass_t).
Results are recorded in verdict.py's module docstring; not part of the test suite
(about 10 minutes at 100,000 draws).

Pure-noise overlapping h-day returns (sum of h iid normals, one per date, n = N - h
dates for N sessions of history) have true mean zero, so P(t >= 3) is the false-pass
rate of the t test alone; the ruling requires <= 0.003 (nominal one-sided P(Z >= 3) =
0.00135). Columns: raw Newey-West at lag 1h, 2h, 3h, and the production rule
(lag = nw_lag(h), t / small_sample_factor(lag, n)).

Autocovariances are computed for all draws at once by FFT; the estimator is checked
against verdict.newey_west_t before the run.

    .venv/bin/python scripts/nw_lag_sim.py [--draws 20000] [--multiples 1,2,3,4]
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from barstore.lab.verdict import newey_west_t, nw_lag, small_sample_factor   # noqa: E402

# (horizon, history N in sessions): the five bucket horizons on 10 years, and the long
# horizons on the 13 years the weekly run uses
CASES = [(2, 2520), (5, 2520), (21, 2520), (63, 2520), (126, 2520),
         (63, 3276), (126, 3276), (180, 3276), (252, 3276)]
RAW_MULTIPLES = (1, 2, 3)


def nw_t_batch(x: np.ndarray, lag: int) -> np.ndarray:
    """newey_west_t for every row of x (same Bartlett estimator, vectorised)."""
    n = x.shape[1]
    e = x - x.mean(axis=1, keepdims=True)
    L = min(lag, n - 1)
    f = np.fft.rfft(e, n=2 * n, axis=1)
    acov = np.fft.irfft(f * np.conj(f), n=2 * n, axis=1)[:, :L + 1] / n
    w = np.r_[1.0, 2 * (1 - np.arange(1, L + 1) / (L + 1))]
    s = acov @ w
    se = np.sqrt(np.where(s > 0, s, np.nan) / n)
    return x.mean(axis=1) / se


def simulate(h: int, N: int, lag: int, draws: int, rng, batch: int = 2000) -> np.ndarray:
    n = N - h
    out = []
    for i in range(0, draws, batch):
        k = min(batch, draws - i)
        z = rng.normal(size=(k, n + h - 1))
        c = np.cumsum(np.c_[np.zeros(k), z], axis=1)
        x = c[:, h:] - c[:, :-h]                      # overlapping h-sums, length n
        out.append(nw_t_batch(x, lag))
    return np.concatenate(out)


def main() -> int:
    args = sys.argv[1:]
    draws = int(args[args.index("--draws") + 1]) if "--draws" in args else 100000
    rng = np.random.default_rng(20261206)
    probe = rng.normal(size=(3, 500))
    for row in probe:
        assert np.isclose(nw_t_batch(row[None, :], 7)[0], newey_west_t(pd.Series(row), 7))
    print(f"P(t >= 3), {draws} draws per cell; nominal P(Z >= 3) = 0.00135")
    print("h     N      " + "  ".join(f"lag={m}h " for m in RAW_MULTIPLES) + "  rule")
    for h, N in CASES:
        n = N - h
        cells = [(simulate(h, N, m * h, draws, rng) >= 3).mean() for m in RAW_MULTIPLES]
        lag = nw_lag(h)
        t = simulate(h, N, lag, draws, rng) / small_sample_factor(lag, n)
        cells.append((t >= 3).mean())
        print(f"{h:<5} {N:<6} " + "  ".join(f"{c:.4f}" for c in cells), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
