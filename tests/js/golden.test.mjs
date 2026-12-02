// The web page's maths must give the same answers as the tested Python engine.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  advanceSteady, cardMinimumDue, emi, flatRateLoan, loanWithFee, noCostEmi, xirr,
} from "../../docs/truecost.js";

const golden = JSON.parse(readFileSync(new URL("../golden.json", import.meta.url)));
const close = (a, b, tol, what) =>
  assert.ok(Math.abs(a - b) <= tol, `${what}: ${a} vs ${b}`);

test("XIRR matches Microsoft's published example", () => {
  const r = xirr([-10000, 2750, 4250, 3250, 2750],
    ["2008-01-01", "2008-03-01", "2008-10-30", "2009-02-15", "2009-04-01"]);
  close(r, 0.373362535, 1e-8, "xirr");
});

test("EMI", () => golden.emi.forEach(([p, r, n, want]) => close(emi(p, r, n), want, 1e-6, "emi")));

test("flat-rate loans", () => golden.flat.forEach(([p, f, n, want]) =>
  close(flatRateLoan(p, f, n).quoted, want, 1e-7, "flat")));

test("loans with a fee", () => golden.fee.forEach(([p, r, n, s, want]) =>
  close(loanWithFee(p, r, n, s).quoted, want, 1e-7, "fee")));

test("card minimum due", () => golden.card.forEach(([b, m, s, months, paid]) => {
  const got = cardMinimumDue(b, m, s);
  assert.equal(got.months, months);
  close(got.paid, paid, 1e-4, "card paid");
}));

test("No Cost EMI, including Razorpay's worked example", () => {
  const ex = noCostEmi(15000, 0.15, 3);
  assert.equal(ex.discount.toFixed(2), "367.33");
  assert.equal(ex.gst.toFixed(2), "66.12");
  golden.emi_offer.forEach(([price, rate, months, fee, discount, gst, customerRate]) => {
    const got = noCostEmi(price, rate, months, 0.18, fee);
    close(got.discount, discount, 1e-6, "discount");
    close(got.gst, gst, 1e-6, "gst");
    close(got.customerRate, customerRate, 1e-7, "customer rate");
  });
});

test("cash advance on steady sales", () => golden.advance.forEach(
  ([amount, fee, split, daily, days, rate]) => {
    const got = advanceSteady(amount, fee, split, daily);
    assert.equal(got.days, days);
    close(got.rate, rate, 1e-6, "advance rate");
  }));
