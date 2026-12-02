// TrueCost maths for the web page. A line-for-line port of src/truecost/*.py;
// tests/js/golden.test.mjs checks every function against values computed in Python.

export function solveRate(f, guess = 0.01) {
  // Newton first; bracket and bisect if it strays (it cannot jump past the root).
  let r = guess;
  for (let i = 0; i < 50; i++) {
    const h = 1e-7;
    const y = f(r);
    const dy = (f(r + h) - f(r - h)) / (2 * h);
    if (!isFinite(y) || !isFinite(dy) || dy === 0) break;
    const next = r - y / dy;
    if (next <= -0.999999) break;
    if (Math.abs(next - r) < 1e-12) return next;
    r = next;
  }
  let lo = -0.999999, hi = 1;
  const fLo = f(lo);
  while (Math.sign(f(hi)) === Math.sign(fLo)) {
    hi *= 2;
    if (hi > 1e9) throw new Error("no rate of return");
  }
  for (let i = 0; i < 300; i++) {
    const mid = (lo + hi) / 2, fm = f(mid);
    if (Math.abs(fm) < 1e-12 || hi - lo < 1e-14) return mid;
    if (Math.sign(fm) === Math.sign(f(lo))) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}

export function irr(values, guess = 0.01) {
  return solveRate((r) => values.reduce((s, v, t) => s + v / (1 + r) ** t, 0), guess);
}

export function xirr(values, dates, guess = 0.1) {
  const d0 = Date.parse(dates[0]);
  const t = dates.map((d) => (Date.parse(d) - d0) / 86400000 / 365);
  return solveRate((r) => values.reduce((s, v, i) => s + v / (1 + r) ** t[i], 0), guess);
}

export const annualise = (r, periods) => (1 + r) ** periods - 1;

export function emi(principal, annual, months) {
  const r = annual / 12;
  if (r === 0) return principal / months;
  return (principal * r * (1 + r) ** months) / ((1 + r) ** months - 1);
}

function offer(youGet, instalment, months) {
  const monthly = irr([youGet, ...Array(months).fill(-instalment)]);
  return { youGet, youPay: instalment * months, monthly, quoted: monthly * 12,
           effective: annualise(monthly, 12) };
}

export function flatRateLoan(principal, flat, months) {
  return offer(principal, (principal * (1 + (flat * months) / 12)) / months, months);
}

export function loanWithFee(principal, annual, months, feeShare, gst = 0.18) {
  const received = principal - principal * feeShare * (1 + gst);
  return offer(received, emi(principal, annual, months), months);
}

export function cardMinimumDue(balance, monthly, minShare = 0.05, minFloor = 200, gst = 0.18) {
  let left = balance, paid = 0, months = 0;
  while (left > 0.005 && months < 1200) {
    left += left * monthly * (1 + gst);
    const pay = Math.min(left, Math.max(minShare * left, minFloor));
    left -= pay; paid += pay; months += 1;
  }
  return { months, paid, cost: paid - balance, effective: annualise(monthly * (1 + gst), 12) };
}

export function noCostEmi(price, annual, months, gst = 0.18, fee = 0) {
  const r = annual / 12, instalment = price / months;
  let loan = 0;
  for (let t = 1; t <= months; t++) loan += instalment / (1 + r) ** t;
  let balance = loan, interest = 0, gstTotal = 0;
  const flows = [price - fee];
  for (let t = 1; t <= months; t++) {
    const i = balance * r;
    interest += i; gstTotal += gst * i;
    balance -= instalment - i;
    flows.push(-(instalment + gst * i));
  }
  const customerRate = gst === 0 && fee === 0 ? 0 : annualise(irr(flows), 12);
  return { discount: price - loan, loan, instalment, interest, gst: gstTotal,
           customerExtra: gstTotal + fee, merchantShare: (price - loan) / price, customerRate };
}

export function advanceSteady(amount, fee, split, dailySales) {
  // Same daily settlement every day: the Python version simulates real sales paths.
  const daily = split * dailySales, owed = amount + fee;
  const days = Math.ceil(owed / daily - 1e-9);
  const flows = [amount];
  for (let d = 1; d <= days; d++) flows.push(-Math.min(daily, owed - daily * (d - 1)));
  return { days, rate: annualise(irr(flows, 0.001), 365), flat: fee / amount };
}

// --- SIPs and mutual funds (src/truecost/invest.py) ---------------------------------

export const LTCG_RATE = 0.125, LTCG_EXEMPT = 125000, STCG_RATE = 0.2;

export const monthlyRate = (annual) => (1 + annual) ** (1 / 12) - 1;

export function addMonths(iso, k) {
  const [y, m, d] = iso.split("-").map(Number);
  const total = m - 1 + k, year = y + Math.floor(total / 12), month = (total % 12 + 12) % 12;
  const last = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const day = Math.min(d, last);
  return `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function sipValues(monthly, months, i, stepUp) {
  const out = [];
  for (let m = 0; m < months; m++) {
    const amount = monthly * (1 + stepUp) ** Math.floor(m / 12);
    out.push([amount, amount * (1 + i) ** (months - m)]);
  }
  return out;
}

export function sipPlan(monthly, years, annual, stepUp = 0, inflation = 0.06) {
  const months = years * 12;
  const t = sipValues(monthly, months, monthlyRate(annual), stepUp);
  const naive = sipValues(monthly, months, annual / 12, stepUp);
  let longGain = 0, shortGain = 0, invested = 0, value = 0, naiveValue = 0;
  t.forEach(([a, v], k) => {
    invested += a; value += v;
    if (months - k > 12) longGain += v - a; else shortGain += v - a;
  });
  naive.forEach(([, v]) => { naiveValue += v; });
  const tax = LTCG_RATE * Math.max(0, longGain - LTCG_EXEMPT) + STCG_RATE * Math.max(0, shortGain);
  return { invested, value, valueIf1pct: naiveValue, overstatement: naiveValue - value,
           todayValue: value / (1 + inflation) ** years, tax, afterTax: value - tax,
           longGain, shortGain };
}

export function sipReturn(monthly, firstIso, count, value, asOfIso) {
  const dates = Array.from({ length: count }, (_, k) => addMonths(firstIso, k));
  const rate = xirr([...Array(count).fill(-monthly), value], [...dates, asOfIso]);
  const invested = monthly * count;
  return { invested, value, xirr: rate, absolute: value / invested - 1 };
}

export const afterFees = (r, er) => (1 + r) * (1 - er) - 1;

export function feeDrag(monthly, years, annual, directEr, regularEr) {
  const value = (er) => sipValues(monthly, years * 12, monthlyRate(afterFees(annual, er)), 0)
    .reduce((s, [, v]) => s + v, 0);
  const direct = value(directEr), regular = value(regularEr);
  return { direct, regular, lost: direct - regular, shareLost: (direct - regular) / direct };
}
