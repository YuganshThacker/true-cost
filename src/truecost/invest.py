"""SIPs and mutual funds: what you'll really have, what you really earned, what fees take.

Three honest corrections to the usual numbers:

1. "12% a year" is 0.949% a month, not 1%. One per cent a month compounds to
   12.68% a year, so calculators that divide by 12 overstate every SIP:

       i = (1 + r)^(1/12) - 1                     (the true monthly rate)
       value = sum_m  S_m (1 + i)^(N - m)         (SIP at the start of month m)

2. A fund app's "absolute return" (value / invested - 1) ignores when you put the
   money in. The real yearly return of a SIP is its XIRR.

3. A fund's expense ratio comes out of returns every year, so a 1% gap between a
   Regular plan (with distributor commission) and a Direct plan compounds:

       return after fees = (1 + r) (1 - expense ratio) - 1

Tax on redemption (equity funds, FY 2026-27): units held over 12 months are
long-term, 12.5% on gains above Rs 1.25 lakh; the rest are short-term, 20%.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

from .rates import xirr

LTCG_RATE = 0.125
LTCG_EXEMPT = 125_000.0
STCG_RATE = 0.20


def monthly_rate(annual: float) -> float:
    """The monthly rate that compounds to `annual` over 12 months."""
    return float((1.0 + annual) ** (1.0 / 12.0) - 1.0)


def add_months(d: date, months: int) -> date:
    """Same day of the month, `months` later (the 31st becomes the month's last day)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


@dataclass(frozen=True)
class SipPlan:
    invested: float
    value: float
    value_if_1pct_a_month: float  # what a divide-by-12 calculator would show
    today_value: float  # in today's rupees, after inflation
    tax: float
    long_term_gain: float
    short_term_gain: float

    @property
    def gains(self) -> float:
        return self.value - self.invested

    @property
    def after_tax(self) -> float:
        return self.value - self.tax

    @property
    def overstatement(self) -> float:
        return self.value_if_1pct_a_month - self.value


def _sip_values(monthly: float, months: int, i: float, step_up: float) -> list[tuple[float, float]]:
    """(amount, value at the end) for each instalment, paid at the start of each month."""
    out = []
    for m in range(months):
        amount = monthly * (1.0 + step_up) ** (m // 12)
        out.append((amount, amount * (1.0 + i) ** (months - m)))
    return out


def sip_plan(monthly: float, years: int, annual_return: float, step_up: float = 0.0,
             inflation: float = 0.06) -> SipPlan:
    months = years * 12
    true = _sip_values(monthly, months, monthly_rate(annual_return), step_up)
    naive = _sip_values(monthly, months, annual_return / 12.0, step_up)
    long_gain = sum(v - a for k, (a, v) in enumerate(true) if months - k > 12)
    short_gain = sum(v - a for k, (a, v) in enumerate(true) if months - k <= 12)
    tax = LTCG_RATE * max(0.0, long_gain - LTCG_EXEMPT) + STCG_RATE * max(0.0, short_gain)
    value = sum(v for _, v in true)
    return SipPlan(
        invested=sum(a for a, _ in true),
        value=value,
        value_if_1pct_a_month=sum(v for _, v in naive),
        today_value=value / (1.0 + inflation) ** years,
        tax=tax,
        long_term_gain=long_gain,
        short_term_gain=short_gain,
    )


@dataclass(frozen=True)
class SipReturn:
    invested: float
    value: float
    xirr: float

    @property
    def absolute(self) -> float:
        """What fund apps show: value / invested - 1, with no time in it."""
        return self.value / self.invested - 1.0


def sip_return(monthly: float, first: date, instalments: int, value: float,
               as_of: date) -> SipReturn:
    """The real yearly return (XIRR) of a monthly SIP, given what it is worth today."""
    dates = [add_months(first, k) for k in range(instalments)]
    if as_of < dates[-1]:
        raise ValueError("the valuation date is before the last instalment")
    rate = xirr([-monthly] * instalments + [value], [*dates, as_of])
    return SipReturn(monthly * instalments, value, rate)


@dataclass(frozen=True)
class FeeDrag:
    direct: float
    regular: float

    @property
    def lost(self) -> float:
        return self.direct - self.regular

    @property
    def share_lost(self) -> float:
        return self.lost / self.direct


def after_fees(annual_return: float, expense_ratio: float) -> float:
    return (1.0 + annual_return) * (1.0 - expense_ratio) - 1.0


def fee_drag(monthly: float, years: int, annual_return: float, direct_er: float,
             regular_er: float) -> FeeDrag:
    """The same SIP in a Direct plan and a Regular plan of the same fund."""
    def value(er: float) -> float:
        i = monthly_rate(after_fees(annual_return, er))
        return sum(v for _, v in _sip_values(monthly, years * 12, i, 0.0))

    return FeeDrag(value(direct_er), value(regular_er))
