const SYMBOLS = {
  USD: "$",
  CAD: "C$",
  GBP: "£",
  EUR: "€",
  CHF: "CHF ",
  JPY: "¥",
  HKD: "HK$",
  INR: "₹",
  AUD: "A$",
  BRL: "R$",
  MXN: "MX$",
  SEK: "kr ",
  DKK: "kr ",
  NOK: "kr ",
  KRW: "₩",
  SGD: "S$",
  TWD: "NT$",
  ZAR: "R",
};

export function money(value, currency = "USD", digits) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const n = Number(value);
  const pence = currency === "GBp" || currency === "GBX";
  const zero = pence || currency === "JPY" || currency === "KRW";
  const places = digits ?? (zero ? 0 : 2);
  const body = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: places, maximumFractionDigits: places });
  if (pence) return `${n < 0 ? "-" : ""}${body}p`;
  return `${n < 0 ? "-" : ""}${SYMBOLS[currency] || ""}${body}`;
}

export function compact(value, currency = "USD") {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const n = Number(value);
  const abs = Math.abs(n);
  const scaled = abs >= 1e12 ? `${(abs / 1e12).toFixed(2)}T` : abs >= 1e9 ? `${(abs / 1e9).toFixed(2)}B` : abs >= 1e6 ? `${(abs / 1e6).toFixed(2)}M` : abs >= 1e3 ? `${(abs / 1e3).toFixed(1)}K` : abs.toFixed(0);
  if (currency === "GBp" || currency === "GBX") return `${n < 0 ? "-" : ""}${scaled}p`;
  return `${n < 0 ? "-" : ""}${SYMBOLS[currency] || ""}${scaled}`;
}

export function compactUsd(value) {
  return compact(value, "USD");
}

export function pct(ratio, digits = 1) {
  if (ratio == null || Number.isNaN(Number(ratio))) return "—";
  return `${(Number(ratio) * 100).toFixed(digits)}%`;
}

export function points(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const n = Number(value);
  const body = `${Math.abs(n).toFixed(digits)}%`;
  if (n > 0) return `+${body}`;
  if (n < 0) return `-${body}`;
  return body;
}

export function cell(value, format, currency = "USD") {
  if (value == null || Number.isNaN(Number(value))) return "—";
  if (format === "percent") return pct(value, 1);
  if (format === "ratio") return Number(value).toFixed(2);
  if (format === "number") return Number(value).toLocaleString("en-US", { maximumFractionDigits: 0 });
  if (format === "money") return compact(value, currency);
  return String(value);
}

export function gradeTone(grade) {
  if (grade == null) return "neutral";
  if (grade >= 80) return "green";
  if (grade >= 60) return "orange";
  return "red";
}

export function classLabel(name) {
  return { mega: "Mega cap", large: "Large cap", mid: "Mid cap", small: "Small cap", micro: "Micro cap" }[name] || "";
}
