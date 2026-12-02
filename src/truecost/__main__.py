"""Command line: what does this offer really cost?

    python -m truecost flat --amount 100000 --rate 10 --months 36
    python -m truecost loan --amount 500000 --rate 14 --months 36 --fee 2
    python -m truecost card --balance 100000 --monthly 3.75
    python -m truecost emi --price 60000 --rate 16 --months 12
    python -m truecost advance --amount 1000000 --fee 60000 --split 15 --history sales.csv
    python -m truecost sip --monthly 10000 --years 20 --return 12
    python -m truecost sip-return --monthly 10000 --first 2023-12-05 --count 36 --value 450000
    python -m truecost fees --monthly 10000 --years 20 --return 12 --direct 0.6 --regular 1.6
    python -m truecost flows cashflows.csv          # date,amount per line -> XIRR
    python -m truecost examples                     # the tables in README.md
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path

import numpy as np

from .advance import Advance, fee_for_rate, futures_from_history, outlook
from .emi import merchant_cost, no_cost_emi
from .invest import fee_drag, sip_plan, sip_return
from .merchants import MERCHANTS, sales_history
from .offers import card_minimum_due, flat_rate_loan, loan_with_fee
from .rates import xirr


def rs(n: float) -> str:
    """Indian grouping: 1234567 -> Rs 12,34,567."""
    s = f"{abs(round(n)):d}"
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(([head] if head else []) + parts) + "," + tail
    return ("-" if n < 0 else "") + "Rs " + s


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def cmd_flat(a: argparse.Namespace) -> None:
    o = flat_rate_loan(a.amount, a.rate / 100, a.months)
    print(f"You borrow {rs(o.you_get)} and repay {rs(o.you_pay)} over {o.months} months.")
    print(f"Sold as {a.rate:g}% flat. Really {pct(o.quoted_rate)} a year as banks quote rates "
          f"({pct(o.effective_rate)} with compounding).")


def cmd_loan(a: argparse.Namespace) -> None:
    o = loan_with_fee(a.amount, a.rate / 100, a.months, a.fee / 100)
    print(f"You sign for {rs(a.amount)} but receive {rs(o.you_get)} after the fee and GST.")
    print(f"Sold as {a.rate:g}%. Really {pct(o.quoted_rate)} a year "
          f"({pct(o.effective_rate)} with compounding).")


def cmd_card(a: argparse.Namespace) -> None:
    p = card_minimum_due(a.balance, a.monthly / 100, a.min / 100)
    print(f"Paying only the {a.min:g}% minimum due on {rs(a.balance)}: {p.months} months "
          f"({p.months / 12:.1f} years), {rs(p.paid)} paid in all, {rs(p.cost)} of it interest "
          f"and GST.")
    print(f"{a.monthly:g}% a month plus GST is {pct(p.effective_rate)} a year.")


def cmd_emi(a: argparse.Namespace) -> None:
    o = no_cost_emi(a.price, a.rate / 100, a.months, processing_fee=a.fee)
    print(f"Customer pays {a.months} x {rs(o.instalment)}, plus {rs(o.gst)} GST on interest"
          + (f" and a {rs(a.fee)} fee" if a.fee else "") + f": {rs(o.customer_extra)} more than "
          f"the price, {pct(o.customer_annual_rate)} a year.")
    print(f"Merchant gives up {rs(o.discount)} ({pct(o.merchant_share)} of the price); with a "
          f"{a.mdr:g}% payment fee that is {pct(merchant_cost(o, a.mdr / 100))} of the sale, "
          f"{merchant_cost(o, a.mdr / 100) / (a.mdr / 100):.1f}x a plain card payment.")


def read_column(path: Path) -> np.ndarray:
    with path.open(newline="") as fh:
        rows = [r for r in csv.reader(fh) if r]
    return np.array([float(r[-1]) for r in rows if r[-1].replace(".", "", 1).isdigit()])


def cmd_advance(a: argparse.Namespace) -> None:
    history = read_column(a.history) if a.history else sales_history(MERCHANTS[1])
    futures = futures_from_history(history, 730, a.paths, growth=a.growth / 100, seed=a.seed)
    adv = Advance(a.amount, a.fee, a.split / 100)
    o = outlook(adv, futures)
    print(f"{rs(a.amount)} now, {rs(adv.owed)} back from {a.split:g}% of each day's settlements "
          f"(sold as {pct(adv.flat_rate)} flat).")
    print(f"Repaid in {o.day():.0f} days (90% range {o.day(5):.0f}-{o.day(95):.0f}). True cost "
          f"{pct(o.rate())} a year (90% range {pct(o.rate(5))}-{pct(o.rate(95))}).")
    if a.target is not None:
        fee = fee_for_rate(a.amount, a.split / 100, futures, a.target / 100)
        print(f"Fee that earns {a.target:g}% a year on this merchant: {rs(fee)} "
              f"({pct(fee / a.amount)} flat).")


def cmd_sip(a: argparse.Namespace) -> None:
    p = sip_plan(a.monthly, a.years, a.ret / 100, a.step_up / 100, a.inflation / 100)
    print(f"You put in {rs(p.invested)}. At {a.ret:g}% a year it grows to {rs(p.value)}.")
    print(f"That is {rs(p.today_value)} in today's money ({a.inflation:g}% inflation), and "
          f"{rs(p.after_tax)} after capital-gains tax ({rs(p.tax)}).")
    print(f"A calculator that turns {a.ret:g}% a year into {a.ret / 12:g}% a month would show "
          f"{rs(p.value_if_1pct_a_month)}: {rs(p.overstatement)} too much.")


def cmd_sip_return(a: argparse.Namespace) -> None:
    as_of = date.fromisoformat(a.as_of) if a.as_of else date.today()
    r = sip_return(a.monthly, date.fromisoformat(a.first), a.count, a.value, as_of)
    print(f"{rs(r.invested)} in, worth {rs(r.value)}: the app says {pct(r.absolute)} return.")
    print(f"Your real return is {pct(r.xirr)} a year (XIRR), because most of the money was "
          f"invested for much less than the full period.")


def cmd_fees(a: argparse.Namespace) -> None:
    f = fee_drag(a.monthly, a.years, a.ret / 100, a.direct / 100, a.regular / 100)
    print(f"Direct plan ({a.direct:g}% a year): {rs(f.direct)}. Regular plan ({a.regular:g}%): "
          f"{rs(f.regular)}.")
    print(f"The {a.regular - a.direct:g}% difference costs {rs(f.lost)}, {pct(f.share_lost)} of "
          f"what you would have had.")


def cmd_flows(a: argparse.Namespace) -> None:
    with a.file.open(newline="") as fh:
        rows = [r for r in csv.reader(fh) if r and r[0][:1].isdigit()]
    dates = [date.fromisoformat(r[0]) for r in rows]
    values = [float(r[1]) for r in rows]
    print(f"XIRR: {pct(xirr(values, dates))} a year")


def examples() -> dict[str, list[dict[str, object]]]:
    """The figures quoted in README.md, computed here so they can't drift."""
    out: dict[str, list[dict[str, object]]] = {"loans": [], "emi": [], "advance": [],
                                               "card": []}
    for months in (12, 36):
        o = flat_rate_loan(100_000, 0.10, months)
        out["loans"].append({"offer": f"Rs 1 lakh at 10% flat, {months} months",
                             "quoted": o.quoted_rate, "effective": o.effective_rate})
    o = loan_with_fee(500_000, 0.14, 36, 0.02)
    out["loans"].append({"offer": "Rs 5 lakh at 14%, 2% processing fee + GST, 36 months",
                         "quoted": o.quoted_rate, "effective": o.effective_rate})
    for months in (3, 6, 12, 24):
        e = no_cost_emi(60_000, 0.16, months, processing_fee=199)
        out["emi"].append({"months": months, "merchant_gives": e.discount,
                           "merchant_share": e.merchant_share,
                           "merchant_total": merchant_cost(e, 0.02),
                           "customer_extra": e.customer_extra,
                           "customer_rate": e.customer_annual_rate})
    adv = Advance(1_000_000, 60_000, 0.15)
    for p in MERCHANTS:
        futures = futures_from_history(sales_history(p), 730, 2_000, growth=p.growth, seed=1)
        o = outlook(adv, futures)
        fee = fee_for_rate(1_000_000, 0.15, futures[:500], 0.24)
        out["advance"].append({"merchant": p.name, "avg_daily": float(sales_history(p).mean()),
                               "days": o.day(), "rate": o.rate(), "rate_p5": o.rate(5),
                               "rate_p95": o.rate(95), "fee_for_24pct": fee})
    c = card_minimum_due(100_000, 0.0375)
    out["card"].append({"months": c.months, "paid": c.paid, "effective": c.effective_rate})
    p = sip_plan(10_000, 20, 0.12)
    stepped = sip_plan(10_000, 20, 0.12, step_up=0.10)
    r = sip_return(10_000, date(2023, 12, 5), 36, 450_000, date(2026, 12, 2))
    f = fee_drag(10_000, 20, 0.12, 0.006, 0.016)
    out["invest"] = [{"sip_value": p.value, "sip_invested": p.invested,
                      "sip_if_1pct_a_month": p.value_if_1pct_a_month,
                      "overstatement": p.overstatement, "today_value": p.today_value,
                      "tax": p.tax, "after_tax": p.after_tax,
                      "stepped_value": stepped.value, "stepped_invested": stepped.invested,
                      "sip_absolute": r.absolute, "sip_xirr": r.xirr,
                      "direct": f.direct, "regular": f.regular, "fee_lost": f.lost,
                      "fee_share": f.share_lost}]
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="truecost", description="What an offer really costs.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("flat")
    s.add_argument("--amount", type=float, required=True)
    s.add_argument("--rate", type=float, required=True, help="flat %% a year")
    s.add_argument("--months", type=int, required=True)
    s = sub.add_parser("loan")
    s.add_argument("--amount", type=float, required=True)
    s.add_argument("--rate", type=float, required=True, help="%% a year, reducing balance")
    s.add_argument("--months", type=int, required=True)
    s.add_argument("--fee", type=float, required=True, help="processing fee, %% of amount")
    s = sub.add_parser("card")
    s.add_argument("--balance", type=float, required=True)
    s.add_argument("--monthly", type=float, required=True, help="interest %% a month")
    s.add_argument("--min", type=float, default=5.0, help="minimum due, %% of balance")
    s = sub.add_parser("emi")
    s.add_argument("--price", type=float, required=True)
    s.add_argument("--rate", type=float, required=True, help="bank's %% a year")
    s.add_argument("--months", type=int, required=True)
    s.add_argument("--fee", type=float, default=0.0, help="processing fee in rupees")
    s.add_argument("--mdr", type=float, default=2.0, help="merchant's payment fee, %%")
    s = sub.add_parser("advance")
    s.add_argument("--amount", type=float, required=True)
    s.add_argument("--fee", type=float, required=True, help="flat fee in rupees")
    s.add_argument("--split", type=float, required=True, help="%% of each day's settlements")
    s.add_argument("--history", type=Path, help="CSV whose last column is daily settlements")
    s.add_argument("--growth", type=float, default=0.0, help="expected growth, %% a year")
    s.add_argument("--target", type=float, help="also solve the fee for this %% a year")
    s.add_argument("--paths", type=int, default=2_000)
    s.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("sip", help="what a monthly SIP grows to, honestly")
    s.add_argument("--monthly", type=float, required=True)
    s.add_argument("--years", type=int, required=True)
    s.add_argument("--return", dest="ret", type=float, required=True, help="%% a year")
    s.add_argument("--step-up", type=float, default=0.0, help="raise the SIP by %% each year")
    s.add_argument("--inflation", type=float, default=6.0)
    s = sub.add_parser("sip-return", help="the real yearly return of your SIP (XIRR)")
    s.add_argument("--monthly", type=float, required=True)
    s.add_argument("--first", required=True, help="date of the first instalment, YYYY-MM-DD")
    s.add_argument("--count", type=int, required=True, help="instalments paid so far")
    s.add_argument("--value", type=float, required=True, help="what it is worth now")
    s.add_argument("--as-of", help="valuation date, YYYY-MM-DD (default today)")
    s = sub.add_parser("fees", help="what a Regular plan's extra expense ratio costs")
    s.add_argument("--monthly", type=float, required=True)
    s.add_argument("--years", type=int, required=True)
    s.add_argument("--return", dest="ret", type=float, required=True, help="%% a year before fees")
    s.add_argument("--direct", type=float, required=True, help="Direct plan expense ratio, %%")
    s.add_argument("--regular", type=float, required=True, help="Regular plan expense ratio, %%")
    s = sub.add_parser("flows")
    s.add_argument("file", type=Path)
    sub.add_parser("examples", help="print the figures quoted in README.md, as JSON")
    a = p.parse_args(argv)
    if a.cmd == "examples":
        data = examples()
        print(json.dumps(data, indent=1))
        return 0
    {"flat": cmd_flat, "loan": cmd_loan, "card": cmd_card, "emi": cmd_emi,
     "advance": cmd_advance, "sip": cmd_sip, "sip-return": cmd_sip_return, "fees": cmd_fees,
     "flows": cmd_flows}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
