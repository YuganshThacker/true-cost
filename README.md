# TrueCost

**One honest yearly rate for any loan, EMI, credit card or cash advance offer.**

Credit is sold as a flat rate, a fee, a discount or "no cost". Those words hide the one
number that matters: what the money costs per year. TrueCost turns every offer into that
number.

**Try it: [yuganshthacker.github.io/true-cost](https://yuganshthacker.github.io/true-cost/)**,
or use the Python engine and command line below. No AI anywhere: just cash flows and maths.

## What it finds

| Offer | Sounds like | Really costs |
|---|---|---|
| Rs 1 lakh loan at "10% flat", 3 years | 10% | **17.9% a year** as banks quote it (19.5% with compounding) |
| Rs 5 lakh at 14% with a "small" 2% processing fee | 14% | **15.7%** |
| "No Cost" EMI, Rs 60,000 phone, 12 months | free | Customer still pays **Rs 1,080** (GST on interest + fee). The merchant gives up **10.2% of the sale**, 5.1x a plain card payment |
| Rs 10 lakh cash advance, "6% flat fee", repaid from 15% of daily sales | 6% | **29% to 320% a year**, depending on how fast the merchant sells |
| Rs 1 lakh credit card balance, paying only the 5% minimum | 3.75% a month | **68.1% a year**; **37.7 years** to clear, Rs 6.39 lakh paid |

The cash-advance row is the surprise. The same flat fee costs a fast-selling merchant ten
times more per year than a slow one, because the fast seller repays sooner. A lender who
prices by flat fee charges its best merchants the most.

| Merchant (simulated) | Avg daily sales | Repaid in | True yearly cost (90% range) | Fee for a fair 24% a year |
|---|---|---|---|---|
| Cloud kitchen | Rs 42,600 | 167 days | 29% (28% to 30%) | Rs 49,700 (5.0%) |
| Electronics store | Rs 1,01,600 | 70 days | 83% (78% to 89%) | Rs 20,300 (2.0%) |
| D2C brand, growing 40% a year | Rs 2,43,600 | 29 days | 320% (281% to 366%) | Rs 8,400 (0.8%) |

All figures are produced by `python -m truecost examples`, so they can't drift from the code.

## The maths

**One question behind every offer.** List the cash flows: money you get is positive, money you
pay is negative. The true cost is the rate *r* at which they net to zero:

$$\sum_i \frac{v_i}{(1+r)^{t_i}} = 0 \qquad t_i = \frac{\text{days since the first flow}}{365}$$

That is XIRR, the same as the spreadsheet function. It is solved by Newton's method, with
bisection as a safety net that cannot jump past the root (`rates.py`).

**Flat rate.** Interest is charged on the full amount for the whole term, even as you repay
it: $\text{EMI} = P\,(1 + f\,n/12)/n$. Solving for the monthly rate those payments imply gives
about 1.8 times the flat rate.

**No Cost EMI** (how [Razorpay documents it](https://razorpay.com/docs/payments/offers/no-cost-emi/)).
The bank still lends at its rate *r* a month. The merchant discounts the price so the customer's
*n* EMIs add up to the sticker price *P*:

$$E = \frac{P}{n} \qquad L = \sum_{t=1}^{n} \frac{E}{(1+r)^t} \qquad \text{merchant's discount } D = P - L$$

The bank still charges 18% GST on the interest each month, and that is the customer's cost.
Razorpay's worked example (Rs 15,000, 3 months, 15%) gives D = Rs 367.33 and GST = Rs 66.12;
the tests pin both, to the paisa.

**Cash advance repaid from sales.** On day *d* the merchant pays a share *s* of that day's
settlements, until the amount plus fee is repaid:

$$p_d = \min\big(s \cdot \text{sales}_d,\ \text{still owed}\big) \qquad A - \sum_d \frac{p_d}{(1+r)^{d/365}} = 0$$

Sales are uncertain, so the engine repays the advance against 2,000 possible futures. Each
future is built from whole weeks of the merchant's own history, drawn at random, so the
weekday pattern survives (a block bootstrap). It reports the median and the 90% range.

**Two reverse questions, solved by bisection** (both answers are monotone, so bisection is exact):
- *Lender:* what fee earns a target yearly rate on this merchant? (`fee_for_rate`)
- *Merchant:* what share of sales repays within 90 days, nine times out of ten? (`split_for_days`)

## How it's checked

- **Spreadsheet XIRR:** Microsoft's published example (answer 0.373362535) is matched to 1e-8.
- **Razorpay:** its No Cost EMI worked example is matched to the paisa.
- **EMI formula:** the textbook value (Rs 1 lakh, 10%, 12 months: Rs 8,791.59) is matched.
- **Identities:**
  - 200 random loans are tested, and the solved rate must make NPV zero.
  - EMI schedules must close at zero.
  - A flat-rate loan must have the same EMI as a reducing loan at the rate TrueCost reports.
  - The advance's yearly rate must equal its daily IRR compounded.
  - The simulated weeks must keep the weekday pattern.
  - Each solver must hit its target, and fall just short one step below it.
- **The web page:** its JavaScript is a line-for-line port, and CI checks it gives the same
  answers as Python (`tests/golden.json`).

## Run it

```bash
python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"

python -m truecost flat --amount 100000 --rate 10 --months 36
python -m truecost loan --amount 500000 --rate 14 --months 36 --fee 2
python -m truecost emi --price 60000 --rate 16 --months 12 --fee 199
python -m truecost card --balance 100000 --monthly 3.75
python -m truecost advance --amount 1000000 --fee 60000 --split 15 --target 24
python -m truecost advance ... --history my_settlements.csv     # your own daily sales
python -m truecost flows cashflows.csv                          # any "date,amount" list -> XIRR
pytest -q && node --test tests/js/golden.test.mjs
```

## Assumptions

- **GST:** 18% on interest and on processing fees.
- **Credit card:** the minimum due is 5% of the statement balance (at least Rs 200), with no
  new spending. Banks' exact rules vary; change `--min` to match a card.
- **Example merchants:** the three merchants are simulated. With a real merchant, pass their
  settlement history and the same code runs on it.
- **Cash advance on the page:** the web page assumes steady sales; the Python engine simulates
  real ones.
- **Not modelled:** prepayment, late fees, and taxes beyond GST.

Built by [Yugansh Thacker](https://github.com/YuganshThacker).
