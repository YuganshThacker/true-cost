"""Every formula pinned to a published reference value or an independent identity."""

from datetime import date, timedelta

import numpy as np
import pytest

from truecost.advance import (
    Advance,
    annual_rate,
    fee_for_rate,
    futures_from_history,
    outlook,
    repayments,
    split_for_days,
)
from truecost.emi import max_tenure, merchant_cost, no_cost_emi
from truecost.invest import (
    LTCG_EXEMPT,
    add_months,
    after_fees,
    fee_drag,
    monthly_rate,
    sip_plan,
    sip_return,
)
from truecost.merchants import MERCHANTS, sales_history
from truecost.offers import card_minimum_due, emi, flat_rate_loan, loan_with_fee
from truecost.rates import NoSolution, annualise, irr, xirr, xnpv

# --- rates -------------------------------------------------------------------


def test_xirr_matches_microsofts_published_example():
    # Microsoft's XIRR documentation example; the published answer is 0.373362535.
    values = [-10_000, 2_750, 4_250, 3_250, 2_750]
    dates = [date(2008, 1, 1), date(2008, 3, 1), date(2008, 10, 30), date(2009, 2, 15),
             date(2009, 4, 1)]
    assert xirr(values, dates) == pytest.approx(0.373362535, abs=1e-8)


def test_xirr_zeroes_npv_on_random_loans():
    rng = np.random.default_rng(0)
    for _ in range(200):
        n = int(rng.integers(2, 40))
        start = date(2026, 1, 1)
        later = sorted(start + timedelta(days=int(d)) for d in rng.integers(1, 1_500, size=n))
        dates = [start, *later]
        values = [float(rng.uniform(1e3, 1e6))] + [-float(x) for x in rng.uniform(1, 5e4, n)]
        try:
            r = xirr(values, dates)
        except NoSolution:
            continue
        assert abs(xnpv(r, values, dates)) < 1e-6 * values[0]


def test_irr_and_annualise():
    assert irr([-100, 110]) == pytest.approx(0.10)
    assert annualise(0.01, 12) == pytest.approx(0.126825, abs=1e-6)


def test_no_rate_without_inflow_and_outflow():
    with pytest.raises(NoSolution):
        xirr([100, 100], [date(2026, 1, 1), date(2026, 2, 1)])


# --- No Cost EMI ----------------------------------------------------------------


def test_matches_razorpays_worked_example():
    # Razorpay docs, "About No Cost EMI Offers": Rs 15,000 phone, 3 months at 15% a year:
    # interest Rs 367.33 (borne by the merchant, 2.45% of the price), GST Rs 66.12.
    offer = no_cost_emi(15_000, 0.15, 3)
    assert round(offer.discount, 2) == 367.33
    assert round(offer.gst, 2) == 66.12
    assert round(100 * offer.merchant_share, 2) == 2.45
    assert round(offer.loan, 2) == 14_632.67


def test_emi_schedule_closes_and_adds_up():
    offer = no_cost_emi(60_000, 0.16, 12)
    assert offer.schedule[-1].closing == pytest.approx(0, abs=1e-6)
    assert sum(m.principal for m in offer.schedule) == pytest.approx(offer.loan)
    assert offer.instalment * 12 == pytest.approx(60_000)
    assert offer.interest == pytest.approx(offer.discount)


def test_no_cost_is_free_only_without_gst_and_fees():
    assert no_cost_emi(60_000, 0.16, 12, gst_rate=0).customer_annual_rate == pytest.approx(
        0, abs=1e-9)
    assert no_cost_emi(60_000, 0.16, 12).customer_annual_rate > 0.02


def test_merchant_cost_and_tenure_budget():
    offer = no_cost_emi(60_000, 0.16, 12)
    assert merchant_cost(offer, 0.02) == pytest.approx(offer.merchant_share + 0.02)
    assert max_tenure(60_000, 0.16, 0.05) == 6  # 6 months costs 4.5%, 9 months 6.4%
    assert max_tenure(60_000, 0.16, 0.01) is None


# --- everyday offers --------------------------------------------------------------


def test_emi_formula_known_value():
    assert round(emi(100_000, 0.10, 12), 2) == 8_791.59  # textbook value


def test_flat_rate_is_almost_double():
    o = flat_rate_loan(100_000, 0.10, 36)
    assert o.cost == pytest.approx(30_000)
    assert o.quoted_rate == pytest.approx(0.1792, abs=5e-4)
    # And the reverse: a reducing loan at the quoted rate has the same EMI.
    assert emi(100_000, o.quoted_rate, 36) == pytest.approx(o.you_pay / 36, rel=1e-6)


def test_processing_fee_raises_the_real_rate():
    o = loan_with_fee(500_000, 0.14, 36, 0.02)
    assert o.you_get == pytest.approx(500_000 - 10_000 * 1.18)
    assert 0.14 < o.quoted_rate < 0.16


def test_card_minimum_due():
    payoff = card_minimum_due(100_000, 0.0375)
    assert payoff.effective_rate == pytest.approx((1 + 0.0375 * 1.18) ** 12 - 1)
    assert payoff.paid > 5 * payoff.balance
    faster = card_minimum_due(100_000, 0.0375, min_share=0.10)
    assert faster.months < payoff.months and faster.cost < payoff.cost


# --- cash advance ------------------------------------------------------------------


def test_repays_exactly_what_is_owed():
    adv = Advance(100_000, 6_000, 0.2)
    payments, days = repayments(adv, np.full(100, 10_000.0))
    assert days == 53 and payments.sum() == pytest.approx(106_000)
    assert repayments(adv, np.full(10, 10_000.0))[1] is None


def test_annual_rate_agrees_with_daily_irr():
    adv = Advance(100_000, 6_000, 0.2)
    payments, _ = repayments(adv, np.full(100, 10_000.0))
    daily = irr([100_000, *(-payments)])
    assert annual_rate(adv, np.full(100, 10_000.0)) == pytest.approx(annualise(daily, 365),
                                                                     rel=1e-9)


def test_same_flat_fee_costs_fast_sellers_more():
    adv = Advance(1_000_000, 60_000, 0.15)
    medians = []
    for p in MERCHANTS:
        futures = futures_from_history(sales_history(p), 730, 300, growth=p.growth, seed=1)
        medians.append(outlook(adv, futures).rate())
    assert medians == sorted(medians) and medians[-1] > 5 * medians[0]


def test_futures_keep_the_weekday_pattern():
    p = MERCHANTS[0]
    history = sales_history(p, weeks=26)
    futures = futures_from_history(history, 70, 500, seed=3)
    by_day_hist = history.reshape(-1, 7).mean(axis=0)
    by_day_future = futures.reshape(500, -1, 7).mean(axis=(0, 1))
    assert np.argmax(by_day_future) == np.argmax(by_day_hist)


def test_solvers_hit_their_targets():
    futures = futures_from_history(sales_history(MERCHANTS[1]), 730, 200, seed=2)
    fee = fee_for_rate(1_000_000, 0.15, futures, 0.24)
    assert outlook(Advance(1_000_000, fee, 0.15), futures).rate() >= 0.24
    assert outlook(Advance(1_000_000, fee - 5, 0.15), futures).rate() < 0.24
    split = split_for_days(1_000_000, 60_000, futures, 90, 0.9)
    within = outlook(Advance(1_000_000, 60_000, split), futures[:, :90])
    assert 1 - within.unpaid_share >= 0.9


# --- SIPs and mutual funds -----------------------------------------------------------



def test_sip_matches_growws_published_example():
    # Groww's SIP calculator page: Rs 1,000 a month for 12 months at 12% -> about Rs 12,766.
    assert round(sip_plan(1_000, 1, 0.12).value) == 12_766
    # Dividing 12% by 12 instead (1% a month) gives the higher figure some calculators show.
    assert round(sip_plan(1_000, 1, 0.12).value_if_1pct_a_month) == 12_809


def test_true_monthly_rate_compounds_back():
    assert (1 + monthly_rate(0.12)) ** 12 == pytest.approx(1.12)


def test_sip_with_no_growth_is_what_you_put_in():
    p = sip_plan(5_000, 3, 0.0, inflation=0.0)
    assert p.value == pytest.approx(180_000) and p.tax == 0 and p.today_value == p.value


def test_step_up_and_tax():
    flat, stepped = sip_plan(10_000, 20, 0.12), sip_plan(10_000, 20, 0.12, step_up=0.10)
    assert stepped.invested > flat.invested and stepped.value > flat.value
    # Long-term gains above Rs 1.25 lakh at 12.5%, short-term at 20%.
    assert flat.tax == pytest.approx(0.125 * (flat.long_term_gain - LTCG_EXEMPT)
                                     + 0.20 * flat.short_term_gain)
    assert flat.long_term_gain + flat.short_term_gain == pytest.approx(flat.gains)


def test_sip_return_is_xirr_not_absolute():
    r = sip_return(10_000, date(2023, 12, 5), 36, 450_000, date(2026, 12, 2))
    assert r.absolute == pytest.approx(0.25)
    assert 0.14 < r.xirr < 0.16  # the money was in for 1.5 years on average, not 3
    # Valued at exactly what a 12% SIP would be worth, the XIRR comes back as about 12%.
    p = sip_plan(10_000, 3, 0.12)
    first = date(2024, 1, 1)
    back = sip_return(10_000, first, 36, p.value, add_months(first, 36))
    assert back.xirr == pytest.approx(0.12, abs=0.002)


def test_add_months_handles_month_ends():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)


def test_fee_drag():
    assert after_fees(0.12, 0.01) == pytest.approx(0.1088)
    f = fee_drag(10_000, 20, 0.12, 0.006, 0.016)
    assert f.direct > f.regular and 0.10 < f.share_lost < 0.15
    same = fee_drag(10_000, 20, 0.12, 0.01, 0.01)
    assert same.lost == pytest.approx(0)
