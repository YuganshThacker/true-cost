"""Write tests/golden.json: values from the Python engine that the web page must match."""

import json
from pathlib import Path

import numpy as np

from truecost.advance import Advance, annual_rate, repayments
from truecost.emi import no_cost_emi
from truecost.offers import card_minimum_due, emi, flat_rate_loan, loan_with_fee

cases = {
    "emi": [[p, r, n, emi(p, r, n)] for p, r, n in [(100_000, 0.10, 12), (500_000, 0.14, 36)]],
    "flat": [[p, f, n, flat_rate_loan(p, f, n).quoted_rate]
             for p, f, n in [(100_000, 0.10, 12), (100_000, 0.10, 36), (250_000, 0.08, 60)]],
    "fee": [[p, r, n, s, loan_with_fee(p, r, n, s).quoted_rate]
            for p, r, n, s in [(500_000, 0.14, 36, 0.02), (300_000, 0.11, 24, 0.03)]],
    "card": [[b, m, s, card_minimum_due(b, m, s).months, card_minimum_due(b, m, s).paid]
             for b, m, s in [(100_000, 0.0375, 0.05), (50_000, 0.035, 0.10)]],
    "emi_offer": [],
    "advance": [],
}
EMI_CASES = [(15_000, 0.15, 3, 0), (60_000, 0.16, 12, 199), (90_000, 0.18, 9, 0)]
ADVANCE_CASES = [(1_000_000, 60_000, 0.15, 100_000), (500_000, 40_000, 0.10, 45_000)]
for price, rate, months, fee in EMI_CASES:
    o = no_cost_emi(price, rate, months, processing_fee=fee)
    cases["emi_offer"].append([price, rate, months, fee, o.discount, o.gst,
                               o.customer_annual_rate])
for amount, fee, split, daily in ADVANCE_CASES:
    adv = Advance(amount, fee, split)
    flat = np.full(800, float(daily))
    cases["advance"].append([amount, fee, split, daily, repayments(adv, flat)[1],
                             annual_rate(adv, flat)])

def stable(x):
    """12 significant digits: identical on every platform (float noise lives near the 16th)."""
    if isinstance(x, list):
        return [stable(v) for v in x]
    if isinstance(x, float):
        return float(f"{x:.12g}")
    return int(x) if isinstance(x, (int, np.integer)) else x


Path(__file__).with_name("golden.json").write_text(
    json.dumps({k: stable(v) for k, v in cases.items()}, indent=1) + "\n")
