"""No Cost EMI: who really pays, and how much.

How it works (Razorpay docs, "About No Cost EMI Offers"): the bank still lends
at its normal rate. The merchant gives the customer an upfront discount equal to
the interest, so the customer's EMIs add up to the sticker price. The bank still
charges GST on the interest, and that GST is the customer's.

For a price P, n months, and the bank's monthly rate r = annual / 12:

    instalment  E = P / n                      (the EMIs add up to the price)
    loan        L = sum_{t=1..n} E / (1 + r)^t (what those EMIs are worth today)
    discount    D = P - L                      (the merchant pays this: the "interest")
    GST           = 18% x interest, charged month by month on the reducing balance

Razorpay's worked example (Rs 15,000 phone, 3 months, 15% a year) gives
interest Rs 367.33 and GST Rs 66.12; tests/test_emi.py pins both.
"""

from __future__ import annotations

from dataclasses import dataclass

from .rates import annualise, irr


@dataclass(frozen=True)
class Month:
    n: int
    opening: float
    interest: float
    principal: float
    gst: float
    closing: float

    @property
    def customer_pays(self) -> float:
        return self.interest + self.principal + self.gst


@dataclass(frozen=True)
class NoCostEMI:
    price: float
    annual_rate: float
    months: int
    gst_rate: float
    processing_fee: float
    discount: float  # borne by the merchant
    loan: float
    instalment: float
    schedule: tuple[Month, ...]

    @property
    def interest(self) -> float:
        return sum(m.interest for m in self.schedule)

    @property
    def gst(self) -> float:
        return sum(m.gst for m in self.schedule)

    @property
    def customer_extra(self) -> float:
        """What "no cost" costs the customer above the sticker price."""
        return self.gst + self.processing_fee

    @property
    def merchant_share(self) -> float:
        """The merchant's discount as a share of the price."""
        return self.discount / self.price

    @property
    def customer_annual_rate(self) -> float:
        """Effective annual rate the customer pays on "no cost" credit.

        The customer gets goods worth the price today (minus any processing fee
        paid upfront) and pays instalment + GST each month.
        """
        flows = [self.price - self.processing_fee] + [-m.customer_pays for m in self.schedule]
        return annualise(irr(flows), 12)


def no_cost_emi(price: float, annual_rate: float, months: int, gst_rate: float = 0.18,
                processing_fee: float = 0.0) -> NoCostEMI:
    if price <= 0 or months <= 0 or annual_rate < 0:
        raise ValueError("price and months must be positive; rate must not be negative")
    r = annual_rate / 12
    instalment = price / months
    loan = sum(instalment / (1 + r) ** t for t in range(1, months + 1))
    schedule, balance = [], loan
    for n in range(1, months + 1):
        interest = balance * r
        principal = instalment - interest
        closing = balance - principal
        schedule.append(Month(n, balance, interest, principal, gst_rate * interest, closing))
        balance = closing
    return NoCostEMI(price, annual_rate, months, gst_rate, processing_fee, price - loan, loan,
                     instalment, tuple(schedule))


def merchant_cost(offer: NoCostEMI, mdr: float) -> float:
    """Total cost to the merchant as a share of the price: the discount plus the
    payment fee (MDR) on the order. Compare it with mdr alone, a plain card sale."""
    return offer.merchant_share + mdr


def max_tenure(price: float, annual_rate: float, budget_share: float,
               tenures: tuple[int, ...] = (3, 6, 9, 12, 18, 24)) -> int | None:
    """Longest tenure whose discount fits in the share of price the merchant can give up."""
    affordable = [n for n in tenures
                  if no_cost_emi(price, annual_rate, n).merchant_share <= budget_share]
    return max(affordable) if affordable else None
