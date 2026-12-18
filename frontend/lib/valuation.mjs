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

const GROWTH_CLAMP = 0.2;

function asUtcDay(value) {
  if (value == null || value === "") return null;
  if (value instanceof Date && !Number.isNaN(value.getTime())) {
    return Date.UTC(value.getUTCFullYear(), value.getUTCMonth(), value.getUTCDate());
  }
  const text = String(value).slice(0, 10);
  const [year, month, day] = text.split("-").map(Number);
  if (!year || !month || !day) return null;
  return Date.UTC(year, month - 1, day);
}

function elapsedYears(start, end) {
  if (start == null || end == null) return null;
  const days = (end - start) / 86400000;
  if (days <= 0) return null;
  return days / 365.25;
}

function compoundRate(start, end, years) {
  if (!(start > 0) || !(end > 0) || !(years > 0)) return null;
  const rate = (end / start) ** (1 / years) - 1;
  return Number.isFinite(rate) ? rate : null;
}

/** Same median as backend default_growth_rate. Dates annualize gaps; omitted dates keep one-year steps. */
export function defaultGrowthRate(fcfs, periods = null) {
  const points = [];
  fcfs.forEach((value, index) => {
    const number = Number(value);
    if (value == null || !Number.isFinite(number)) return;
    const period = periods && index < periods.length ? asUtcDay(periods[index]) : null;
    points.push([number, period]);
  });
  const useDates = points.some((point) => point[1] != null);
  const yearsBetween = (left, right, fallback) => {
    if (!useDates) return fallback;
    return elapsedYears(points[left][1], points[right][1]);
  };
  const rates = [];
  for (let index = 1; index < points.length; index += 1) {
    const years = yearsBetween(index - 1, index, 1);
    const rate = years == null ? null : compoundRate(points[index - 1][0], points[index][0], years);
    if (rate != null) rates.push(rate);
  }
  [3, 5, 7, 10].forEach((span) => {
    if (points.length < span) return;
    for (let index = 0; index <= points.length - span; index += 1) {
      const years = yearsBetween(index, index + span - 1, span - 1);
      const rate = years == null ? null : compoundRate(points[index][0], points[index + span - 1][0], years);
      if (rate != null) rates.push(rate);
    }
  });
  const kept = rates.filter((rate) => rate >= -0.8 && rate <= 1.5);
  if (!kept.length) return null;
  const ordered = [...kept].sort((a, b) => a - b);
  const mid = Math.floor(ordered.length / 2);
  const median = ordered.length % 2 ? ordered[mid] : (ordered[mid - 1] + ordered[mid]) / 2;
  return Math.max(-GROWTH_CLAMP, Math.min(GROWTH_CLAMP, median));
}

/** Banner price. Growth is withheld when equity was never reported. Mirrors select_headline. */
export function selectHeadline({ isFinancial, growthPrice: growth, stabilityPrice: stability, bookPrice: book, equityKnown }) {
  const usableGrowth = equityKnown ? growth : null;
  if (isFinancial && book > 0) return { primary: book, method: "book" };
  if (usableGrowth > 0) return { primary: usableGrowth, method: "growth" };
  if (stability > 0) return { primary: stability, method: "stability" };
  if (book > 0) return { primary: book, method: "book" };
  if (usableGrowth != null) return { primary: usableGrowth, method: "growth" };
  if (stability != null) return { primary: stability, method: "stability" };
  if (book != null) return { primary: book, method: "book" };
  return { primary: null, method: null };
}
