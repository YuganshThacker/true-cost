"""Rates of return: the one question behind every money product.

"What annual rate makes these cash flows worth zero today?" That rate is the
true cost of the product, however its price is described: a flat fee, a
discount, a factor, or "no cost".

    XNPV(r) = sum_i  v_i / (1 + r) ** t_i        t_i = (d_i - d_0) / 365
    XIRR    = the r where XNPV(r) = 0

Same day-count convention as spreadsheet XIRR (actual days / 365), so results
can be checked against Excel or Google Sheets.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np


class NoSolution(ValueError):
    """The cash flows have no rate of return (e.g. all of one sign)."""


def year_fractions(dates: Sequence[date]) -> np.ndarray:
    d0 = dates[0]
    return np.array([(d - d0).days / 365.0 for d in dates])


def xnpv(rate: float, values: Sequence[float], dates: Sequence[date]) -> float:
    t = year_fractions(dates)
    return float(np.sum(np.asarray(values, dtype=float) / (1.0 + rate) ** t))


def _solve(f, df, guess: float) -> float:  # type: ignore[no-untyped-def]
    """Newton's method from a guess; if it strays, bracket the root and bisect.

    Newton converges in a handful of steps for ordinary loans. Bisection is the
    safety net: slower, but it cannot jump past the root or below -100%.
    """
    r = guess
    for _ in range(50):
        y, dy = f(r), df(r)
        if dy == 0 or not np.isfinite(y) or not np.isfinite(dy):
            break
        step = y / dy
        nxt = r - step
        if nxt <= -0.999999:
            break
        if abs(step) < 1e-12:
            return nxt
        r = nxt
    lo, hi = -0.999999, 1.0
    f_lo = f(lo)
    while np.sign(f(hi)) == np.sign(f_lo):
        hi *= 2
        if hi > 1e9:
            raise NoSolution("no rate of return in range (-100%, 1e9%)")
    for _ in range(300):
        mid = (lo + hi) / 2
        f_mid = f(mid)
        if abs(f_mid) < 1e-12 or hi - lo < 1e-14:
            return mid
        if np.sign(f_mid) == np.sign(f_lo):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return (lo + hi) / 2


def xirr(values: Sequence[float], dates: Sequence[date], guess: float = 0.1) -> float:
    """Annual rate of return for cash flows on arbitrary dates (spreadsheet XIRR)."""
    v = np.asarray(values, dtype=float)
    if len(v) != len(dates) or len(v) < 2:
        raise ValueError("need matching values and dates, at least two of each")
    if not (np.any(v > 0) and np.any(v < 0)):
        raise NoSolution("need at least one inflow and one outflow")
    t = year_fractions(dates)

    def f(r: float) -> float:
        return float(np.sum(v / (1.0 + r) ** t))

    def df(r: float) -> float:
        return float(np.sum(-t * v / (1.0 + r) ** (t + 1.0)))

    return _solve(f, df, guess)


def xirr_years(values: np.ndarray, years: np.ndarray, guess: float = 0.1) -> float:
    """XIRR when the time of each cash flow is already in years (fast path for simulation)."""
    v = np.asarray(values, dtype=float)
    t = np.asarray(years, dtype=float)
    if not (np.any(v > 0) and np.any(v < 0)):
        raise NoSolution("need at least one inflow and one outflow")

    def f(r: float) -> float:
        return float(np.sum(v / (1.0 + r) ** t))

    def df(r: float) -> float:
        return float(np.sum(-t * v / (1.0 + r) ** (t + 1.0)))

    return _solve(f, df, guess)


def irr(values: Sequence[float], guess: float = 0.01) -> float:
    """Rate per period for equally spaced cash flows (spreadsheet IRR)."""
    v = np.asarray(values, dtype=float)
    if not (np.any(v > 0) and np.any(v < 0)):
        raise NoSolution("need at least one inflow and one outflow")
    t = np.arange(len(v), dtype=float)

    def f(r: float) -> float:
        return float(np.sum(v / (1.0 + r) ** t))

    def df(r: float) -> float:
        return float(np.sum(-t * v / (1.0 + r) ** (t + 1.0)))

    return _solve(f, df, guess)


def annualise(rate_per_period: float, periods_per_year: float) -> float:
    """Compound a per-period rate to an effective annual rate."""
    return float((1.0 + rate_per_period) ** periods_per_year - 1.0)
