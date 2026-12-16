/** Client copy of the valuation engine. Keep in lockstep with backend/app/valuation/engine.py. */

export const DEFAULT_DISCOUNT = 0.15;
export const TERMINAL_GROWTH = 0.03;

export function projectFcfs(normFcf, growth) {
  const out = [];
  let current = normFcf;
  for (let year = 1; year <= 20; year += 1) {
    let factor = 1 + TERMINAL_GROWTH;
    if (year <= 3) factor = 1 + 0.75 * growth;
    else if (year <= 6) factor = 1 + 0.675 * growth;
    else if (year <= 10) factor = 1 + 0.6075 * growth;
    if (factor <= 0) factor = 0.01;
    current *= factor;
    out.push(current);
  }
  return out;
}

export function growthPrice({ normFcf, growth, discount, equity = 0, shares, currencyRate = 1 }) {
  if (normFcf == null || !shares || discount == null || discount <= -1) return null;
  const fcfs = projectFcfs(normFcf, growth);
  let npv = 0;
  fcfs.forEach((fcf, index) => {
    npv += fcf / (1 + discount) ** (index + 1);
  });
  return ((npv + (equity || 0)) * (currencyRate || 1)) / shares;
}

export function reverseDcfGrowth({ normFcf, price, discount, equity = 0, shares, currencyRate = 1 }) {
  if (normFcf == null || !price || !shares || discount == null) return { growth: null, inside: false };
  const target = (price * shares) / (currencyRate || 1) - (equity || 0);
  const low = -0.9;
  const high = 1.5;
  const npvAt = (growth) => projectFcfs(normFcf, growth).reduce((sum, fcf, index) => sum + fcf / (1 + discount) ** (index + 1), 0);
  const atLow = npvAt(low);
  const atHigh = npvAt(high);
  if (target <= atLow) return { growth: low, inside: false };
  if (target >= atHigh) return { growth: high, inside: false };
  let lo = low;
  let hi = high;
  for (let i = 0; i < 60; i += 1) {
    const mid = (lo + hi) / 2;
    if (npvAt(mid) < target) lo = mid;
    else hi = mid;
  }
  return { growth: (lo + hi) / 2, inside: true };
}

export function stabilityPrice({ earnings, discount, debt = 0, excessCash = 0, shares, currencyRate = 1 }) {
  if (earnings == null || !shares || discount == null || discount <= 0) return null;
  return (((earnings / discount) - (debt || 0) + (excessCash || 0)) * (currencyRate || 1)) / shares;
}

export function verdictFor(fair, price) {
  if (fair == null || !price) return { key: "unknown", label: "Not rated", color: "neutral", diffPct: null, margin: null };
  const margin = (fair / price) * 100;
  const diffPct = ((fair - price) / price) * 100;
  if (margin > 130) return { key: "undervalued", label: `Undervalued by ${diffPct.toFixed(2)}%`, color: "green", diffPct, margin };
  if (margin > 105) return { key: "slightly_undervalued", label: `Slightly undervalued by ${diffPct.toFixed(2)}%`, color: "green", diffPct, margin };
  if (margin > 95) return { key: "fair", label: "Fairly valued", color: "orange", diffPct, margin };
  return { key: "overvalued", label: `Overvalued by ${(100 - margin).toFixed(2)}%`, color: "red", diffPct, margin };
}
