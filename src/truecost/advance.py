"""Cash advance repaid from settlements: what a "flat fee" really costs.

The product (Razorpay Capital, "Cash Advance"): the merchant gets an amount A
today and repays A + F by giving up a fixed share s of every day's settlement
until the total is paid. The fee F is quoted flat ("6%"), but the true annual
cost depends on how fast it is repaid, which depends on how fast the merchant
sells:

    payment on day d   p_d = min(s * settlement_d, what is still owed)
    true annual cost   r  where  A - sum_d p_d / (1 + r)^(d/365) = 0   (XIRR)

Future sales are uncertain, so outlook() repays the advance against thousands
of possible futures built from the merchant's own history (whole weeks drawn
at random, so the weekday pattern survives) and reports the spread.

Two questions lenders and merchants actually ask, solved by bisection:
    fee_for_rate()   what fee earns a target annual rate on this merchant?
    split_for_days() what share of settlements repays within N days, at 90%?
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .rates import NoSolution, xirr_years


@dataclass(frozen=True)
class Advance:
    amount: float
    fee: float
    split: float  # share of each day's settlements taken for repayment, 0-1

    def __post_init__(self) -> None:
        if self.amount <= 0 or self.fee < 0 or not 0 < self.split <= 1:
            raise ValueError("amount > 0, fee >= 0 and 0 < split <= 1")

    @property
    def owed(self) -> float:
        return self.amount + self.fee

    @property
    def flat_rate(self) -> float:
        """The fee as quoted: a share of the amount, with no time in it."""
        return self.fee / self.amount


def repayments(adv: Advance, settlements: np.ndarray) -> tuple[np.ndarray, int | None]:
    """Daily payments, and the day count to repay in full (None if never within the data)."""
    due = adv.split * np.asarray(settlements, dtype=float)
    paid = np.cumsum(due)
    done = np.flatnonzero(paid >= adv.owed - 1e-9)
    if done.size == 0:
        return due, None
    last = int(done[0])
    payments = due[: last + 1].copy()
    payments[last] -= paid[last] - adv.owed  # the final day pays only what is left
    return payments, last + 1


def annual_rate(adv: Advance, settlements: np.ndarray) -> float | None:
    """True annual cost (XIRR) of the advance against one sales path; None if not repaid."""
    payments, days = repayments(adv, settlements)
    if days is None:
        return None
    values = np.concatenate(([adv.amount], -payments))
    years = np.arange(days + 1) / 365.0  # day 0: money in; day d: the d-th settlement
    return xirr_years(values, years)


def futures_from_history(history: np.ndarray, days: int, paths: int, *, growth: float = 0.0,
                         seed: int = 0) -> np.ndarray:
    """Possible future daily settlements, built from whole weeks of the merchant's history.

    The weeks end on the last day of history, so day 0 of every future falls on
    the next weekday. growth is an annual trend applied on top (0.4 = +40% a year).
    """
    h = np.asarray(history, dtype=float)
    weeks = h[len(h) % 7:].reshape(-1, 7)
    if len(weeks) < 4:
        raise ValueError("need at least 4 full weeks of history")
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(weeks), size=(paths, -(-days // 7)))
    futures = weeks[picks].reshape(paths, -1)[:, :days]
    if growth:
        futures = futures * (1.0 + growth) ** (np.arange(days) / 365.0)
    return futures


@dataclass(frozen=True)
class Outlook:
    rates: np.ndarray  # true annual cost per future (NaN where not repaid in the horizon)
    days: np.ndarray  # days to repay per future (NaN where not repaid)

    @property
    def unpaid_share(self) -> float:
        return float(np.mean(np.isnan(self.days)))

    def rate(self, q: float = 50) -> float:
        return float(np.nanpercentile(self.rates, q))

    def day(self, q: float = 50) -> float:
        return float(np.nanpercentile(self.days, q))


def outlook(adv: Advance, futures: np.ndarray) -> Outlook:
    rates, days = [], []
    for path in futures:
        payments, n = repayments(adv, path)
        if n is None:
            rates.append(np.nan)
            days.append(np.nan)
            continue
        try:
            values = np.concatenate(([adv.amount], -payments))
            rates.append(xirr_years(values, np.arange(n + 1) / 365.0))
        except NoSolution:
            rates.append(np.nan)
        days.append(n)
    return Outlook(np.array(rates), np.array(days, dtype=float))


def _bisect(f, lo: float, hi: float, tol: float) -> float:  # type: ignore[no-untyped-def]
    """Smallest x in [lo, hi] with f(x) True, for f False-then-True (monotone)."""
    if not f(hi):
        raise NoSolution("no value in range meets the target")
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if f(mid):
            hi = mid
        else:
            lo = mid
    return hi


def fee_for_rate(amount: float, split: float, futures: np.ndarray, target: float,
                 q: float = 50) -> float:
    """The fee that makes the median (or q-th percentile) true annual rate hit the target.

    Lender's view: price each merchant to the same yield, instead of the same flat fee.
    """
    def meets(fee: float) -> bool:
        return outlook(Advance(amount, fee, split), futures).rate(q) >= target

    return _bisect(meets, 0.0, amount, tol=1.0)


def split_for_days(amount: float, fee: float, futures: np.ndarray, days: int,
                   confidence: float = 0.9) -> float:
    """The smallest share of settlements that repays within `days` in `confidence` of futures."""
    def meets(split: float) -> bool:
        o = outlook(Advance(amount, fee, split), futures[:, :days])
        return 1.0 - o.unpaid_share >= confidence

    return _bisect(meets, 0.001, 1.0, tol=1e-4)
