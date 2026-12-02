"""Everyday credit offers, each turned into the same two honest numbers.

    quoted rate     = monthly rate x 12   (how Indian lenders quote a reducing-balance rate)
    effective rate  = (1 + monthly)^12 - 1 (what a year of compounding actually costs)

Every offer is reduced to its cash flows (what you get, what you pay, when),
and the monthly rate is the IRR of those flows. That makes a flat-rate loan, a
loan with a processing fee and a credit card comparable on one scale.
"""

from __future__ import annotations

from dataclasses import dataclass

from .rates import annualise, irr


@dataclass(frozen=True)
class Offer:
    name: str
    you_get: float  # cash in hand at the start
    you_pay: float  # total of all payments
    months: int
    monthly_rate: float

    @property
    def quoted_rate(self) -> float:
        """The reducing-balance rate a bank would quote for the same payments."""
        return self.monthly_rate * 12

    @property
    def effective_rate(self) -> float:
        return annualise(self.monthly_rate, 12)

    @property
    def cost(self) -> float:
        return self.you_pay - self.you_get


def emi(principal: float, annual_rate: float, months: int) -> float:
    """Standard reducing-balance EMI: P r (1+r)^n / ((1+r)^n - 1), r = annual / 12."""
    r = annual_rate / 12
    if r == 0:
        return principal / months
    return principal * r * (1 + r) ** months / ((1 + r) ** months - 1)


def flat_rate_loan(principal: float, flat_annual: float, months: int) -> Offer:
    """A "flat" rate charges interest on the full amount for the whole term,
    even though you repay part of it every month. EMI = P (1 + f n / 12) / n."""
    instalment = principal * (1 + flat_annual * months / 12) / months
    monthly = irr([principal] + [-instalment] * months)
    return Offer(f"Flat {flat_annual:.0%} loan, {months} months", principal,
                 instalment * months, months, monthly)


def loan_with_fee(principal: float, annual_rate: float, months: int, fee_share: float,
                  gst_rate: float = 0.18) -> Offer:
    """A reducing-balance loan where the processing fee (plus GST on it) is deducted
    from the money you receive, but interest runs on the full amount."""
    instalment = emi(principal, annual_rate, months)
    received = principal - principal * fee_share * (1 + gst_rate)
    monthly = irr([received] + [-instalment] * months)
    return Offer(f"{annual_rate:.0%} loan with {fee_share:.0%} fee, {months} months", received,
                 instalment * months, months, monthly)


@dataclass(frozen=True)
class CardPayoff:
    balance: float
    months: int
    paid: float
    effective_rate: float

    @property
    def cost(self) -> float:
        return self.paid - self.balance


def card_minimum_due(balance: float, monthly_rate: float, min_share: float = 0.05,
                     min_floor: float = 200.0, gst_rate: float = 0.18,
                     max_months: int = 1200) -> CardPayoff:
    """Paying only the minimum due on a credit card, with no new spending.

    Each month: interest at monthly_rate plus GST on that interest is added; then
    the minimum due (min_share of the statement balance, at least min_floor) is
    paid. The effective rate is the monthly rate with GST, compounded.
    """
    left, paid, months = balance, 0.0, 0
    while left > 0.005 and months < max_months:
        left += left * monthly_rate * (1 + gst_rate)
        payment = min(left, max(min_share * left, min_floor))
        left -= payment
        paid += payment
        months += 1
    return CardPayoff(balance, months, paid, annualise(monthly_rate * (1 + gst_rate), 12))
