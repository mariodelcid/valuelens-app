import assert from "node:assert/strict";
import test from "node:test";
import { defaultGrowthRate, growthPrice, projectFcfs, reverseDcfGrowth, selectHeadline, stabilityPrice, verdictFor } from "./valuation.mjs";

test("growth path matches the independent fade", () => {
  const fcfs = projectFcfs(100, 0.1);
  let current = 100;
  const expected = [];
  for (let year = 1; year <= 20; year += 1) {
    let factor = 1.03;
    if (year <= 3) factor = 1.075;
    else if (year <= 6) factor = 1.0675;
    else if (year <= 10) factor = 1.06075;
    current *= factor;
    expected.push(current);
  }
  assert.deepEqual(fcfs.map((v) => Math.round(v * 1e6)), expected.map((v) => Math.round(v * 1e6)));
  const price = growthPrice({ normFcf: 100, growth: 0.1, discount: 0.15, equity: 500, shares: 10, currencyRate: 1 });
  let npv = 0;
  expected.forEach((fcf, index) => {
    npv += fcf / 1.15 ** (index + 1);
  });
  assert.equal(Math.round(price * 1e8), Math.round(((npv + 500) / 10) * 1e8));
});

test("stability hand example is 89.333", () => {
  // Normalized earnings 137, debt 50, excess cash 30, 15% discount, 10 shares.
  // 137 / 0.15 − 50 + 30 = 893.333…, divided by 10.
  const price = stabilityPrice({ earnings: 137, discount: 0.15, debt: 50, excessCash: 30, shares: 10, currencyRate: 1 });
  assert.ok(Math.abs(price - 89.3333333333) < 1e-6);
});

test("reverse DCF recovers 12 percent", () => {
  const fair = growthPrice({ normFcf: 80, growth: 0.12, discount: 0.15, equity: 200, shares: 20 });
  const found = reverseDcfGrowth({ normFcf: 80, price: fair, discount: 0.15, equity: 200, shares: 20 });
  assert.ok(found.inside);
  assert.ok(Math.abs(found.growth - 0.12) < 1e-4);
});

test("verdict bands", () => {
  assert.equal(verdictFor(140, 100).key, "undervalued");
  assert.equal(verdictFor(110, 100).label, "Slightly undervalued by 10.00%");
  assert.equal(verdictFor(100, 100).key, "fair");
  assert.equal(verdictFor(90, 100).label, "Overvalued by 10.00%");
  assert.equal(verdictFor(null, 100).label, "Not rated");
});

test("a multi-year gap is annualized instead of treated as one year", () => {
  const fcfs = [15011600000, 21875100000, 9258900000];
  const periods = ["2021-12-31", "2022-12-31", "2025-03-31"];
  const dated = defaultGrowthRate(fcfs, periods);
  const undated = defaultGrowthRate(fcfs);
  assert.ok(dated > -0.2);
  assert.equal(undated, -0.2);
  const steady = [100, 110, 121, 133.1];
  const steadyDates = ["2018-12-31", "2019-12-31", "2020-12-31", "2021-12-31"];
  assert.ok(Math.abs(defaultGrowthRate(steady, steadyDates) - 0.1) < 1e-3);
});

test("headline withholds growth when equity was never reported", () => {
  const missing = selectHeadline({
    isFinancial: false,
    growthPrice: 15,
    stabilityPrice: null,
    bookPrice: null,
    equityKnown: false,
  });
  assert.equal(missing.primary, null);
  assert.equal(missing.method, null);
  const withEquity = selectHeadline({
    isFinancial: false,
    growthPrice: 36,
    stabilityPrice: null,
    bookPrice: null,
    equityKnown: true,
  });
  assert.equal(withEquity.method, "growth");
  assert.equal(withEquity.primary, 36);
  const financial = selectHeadline({
    isFinancial: true,
    growthPrice: 500,
    stabilityPrice: 300,
    bookPrice: 20,
    equityKnown: true,
  });
  assert.equal(financial.method, "book");
  assert.equal(financial.primary, 20);
  const stability = selectHeadline({
    isFinancial: false,
    growthPrice: 15,
    stabilityPrice: 40,
    bookPrice: null,
    equityKnown: false,
  });
  assert.equal(stability.method, "stability");
  assert.equal(stability.primary, 40);
});
