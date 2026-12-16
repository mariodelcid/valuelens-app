"""Qualitative bands for the fundamental tabs.

Cutoffs were not published on the original site. Each band below is part of
ValueLens's documented rubric, and the same cutoffs color the annual tables.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Band:
    score: float
    label: str
    color: str
    raw: float | None = None


def _color(score: float) -> str:
    if score >= 75:
        return "green"
    if score >= 50:
        return "orange"
    return "red"


def _band(score: float, label: str, raw: float | None = None) -> Band:
    return Band(score=score, label=label, color=_color(score), raw=raw)


def cash_roic_band(value: float | None) -> Band | None:
    if value is None or not math.isfinite(value):
        return None
    if value > 0.50:
        return _band(90, "Excellent", value)
    if value >= 0.25:
        return _band(96, "Excellent", value)
    if value >= 0.15:
        return _band(88, "Strong", value)
    if value >= 0.10:
        return _band(75, "Good", value)
    if value >= 0.05:
        return _band(58, "Satisfactory", value)
    if value >= 0:
        return _band(36, "Weak", value)
    return _band(15, "Poor", value)


def roe_band(value: float | None) -> Band | None:
    if value is None or not math.isfinite(value):
        return None
    if value >= 0.50:
        return _band(70, "Very high", value)
    if value >= 0.35:
        return _band(85, "Very high", value)
    if value >= 0.20:
        return _band(92, "Excellent", value)
    if value >= 0.12:
        return _band(78, "Strong", value)
    if value >= 0.08:
        return _band(58, "Satisfactory", value)
    if value >= 0:
        return _band(40, "Weak", value)
    return _band(15, "Poor", value)


def business_band(positive_years: int | None, window: int | None) -> Band | None:
    if positive_years is None or not window:
        return None
    score = positive_years / window * 100
    if positive_years >= window and window >= 8:
        label = "Excellent"
    elif score >= 80:
        label = "Strong"
    elif score >= 60:
        label = "Satisfactory"
    elif score >= 40:
        label = "Weak"
    else:
        label = "Poor"
    return _band(score, label, float(positive_years))


def balance_band(current_ratio: float | None, liabilities_to_assets: float | None) -> Band | None:
    if current_ratio is None or liabilities_to_assets is None:
        return None
    if not math.isfinite(current_ratio) or not math.isfinite(liabilities_to_assets):
        return None
    if current_ratio >= 2 and liabilities_to_assets <= 0.40:
        return _band(95, "Very Strong", current_ratio)
    if current_ratio >= 1.5 and liabilities_to_assets <= 0.50:
        return _band(82, "Strong", current_ratio)
    if current_ratio >= 1.2 and liabilities_to_assets <= 0.60:
        return _band(68, "Good", current_ratio)
    if current_ratio >= 1.0 and liabilities_to_assets <= 0.70:
        return _band(52, "Satisfactory", current_ratio)
    if current_ratio >= 0.8:
        return _band(35, "Weak", current_ratio)
    return _band(18, "Poor", current_ratio)


def balance_label(score: float | None) -> str:
    if score is None:
        return "n/a"
    if score >= 90:
        return "Very Strong"
    if score >= 78:
        return "Strong"
    if score >= 60:
        return "Good"
    if score >= 50:
        return "Satisfactory"
    if score >= 30:
        return "Weak"
    return "Poor"


def retained_earnings_band(cagr: float | None, latest: float | None) -> Band | None:
    if latest is not None and latest < 0:
        return _band(20, "Poor", cagr)
    if cagr is None or not math.isfinite(cagr):
        return None
    if cagr >= 0.15:
        return _band(92, "Excellent", cagr)
    if cagr >= 0.10:
        return _band(78, "Strong", cagr)
    if cagr >= 0.05:
        return _band(64, "Good", cagr)
    if cagr >= 0:
        return _band(48, "Satisfactory", cagr)
    if cagr >= -0.05:
        return _band(30, "Weak", cagr)
    return _band(15, "Poor", cagr)


def margin_band(value: float | None, *, kind: str) -> Band | None:
    """Net margin (advantage) or gross margin (pricing power)."""
    if value is None or not math.isfinite(value):
        return None
    if kind == "gross":
        cuts = (
            (0.60, 94, "Excellent"),
            (0.40, 80, "Strong"),
            (0.25, 66, "Good"),
            (0.15, 50, "Satisfactory"),
            (0.05, 35, "Weak"),
        )
        floor = (18, "Poor")
    else:
        cuts = (
            (0.20, 94, "Excellent"),
            (0.12, 80, "Strong"),
            (0.08, 66, "Good"),
            (0.03, 50, "Potential",),
            (0.00, 32, "Weak"),
        )
        floor = (15, "Poor")
    for threshold, score, label in cuts:
        if value >= threshold:
            return _band(score, label, value)
    return _band(floor[0], floor[1], value)


def apply_consistency(band: Band | None, values: list[float]) -> Band | None:
    if band is None or len(values) < 3:
        return band
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    stdev = math.sqrt(variance)
    score = band.score
    if stdev > 0.08:
        score -= 8
    elif stdev < 0.03 and all(value > 0 for value in values):
        score += 4
    score = max(0.0, min(100.0, score))
    return _band(score, band.label, band.raw)


def capex_band(ratio: float | None) -> Band | None:
    """Capex / net income. Lower is better. Score runs the other way."""
    if ratio is None or not math.isfinite(ratio):
        return None
    if ratio < 0:
        return _band(20, "Poor", ratio)
    if ratio <= 0.15:
        return _band(92, "Low", ratio)
    if ratio <= 0.30:
        return _band(74, "Medium", ratio)
    if ratio <= 0.50:
        return _band(55, "Medium", ratio)
    if ratio <= 1.0:
        return _band(35, "High", ratio)
    return _band(18, "High", ratio)


def dividend_band(years: int | None, window: int | None) -> Band | None:
    if years is None or not window:
        return None
    if years <= 0:
        return _band(20, "No Dividend History", 0)
    score = years / window * 100
    if years >= window and window >= 8:
        label = "Excellent"
    elif score >= 70:
        label = "Strong"
    elif score >= 40:
        label = "Satisfactory"
    else:
        label = "Weak"
    return _band(score, label, float(years))


def buyback_band(reduction: float | None) -> Band | None:
    """Share-count reduction over the window. Positive means fewer shares."""
    if reduction is None or not math.isfinite(reduction):
        return None
    if reduction >= 0.20:
        return _band(92, "Excellent", reduction)
    if reduction >= 0.10:
        return _band(78, "Strong", reduction)
    if reduction >= 0.03:
        return _band(62, "Good", reduction)
    if reduction >= 0:
        return _band(45, "Satisfactory", reduction)
    if reduction >= -0.05:
        return _band(30, "Weak", reduction)
    return _band(15, "Poor", reduction)


def ratio_cell_color(kind: str, value: float | None) -> str | None:
    if value is None or not math.isfinite(value):
        return None
    if kind == "cash_roic":
        band = cash_roic_band(value)
    elif kind == "roe":
        band = roe_band(value)
    elif kind == "net_margin":
        band = margin_band(value, kind="net")
    elif kind == "gross_margin":
        band = margin_band(value, kind="gross")
    elif kind == "capex":
        band = capex_band(value)
    elif kind == "re_growth":
        band = retained_earnings_band(value, latest=1)
    elif kind == "buyback":
        band = buyback_band(value)
    elif kind == "fcf_sign":
        return "green" if value > 0 else "red"
    elif kind == "dividend_paid":
        return "green" if value > 0 else "red"
    else:
        return None
    return band.color if band else None
