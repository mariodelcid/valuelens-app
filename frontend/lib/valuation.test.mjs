import assert from "node:assert/strict";
import test from "node:test";
import { growthPrice, projectFcfs, reverseDcfGrowth, stabilityPrice, verdictFor } from "./valuation.mjs";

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
});
