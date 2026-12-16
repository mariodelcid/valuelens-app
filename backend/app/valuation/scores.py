"""Transparent 0–100 grade and the undervalued / overvalued verdict.

The original grade weights were never published. The formula below is the
one documented in the product help and the README.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


MIN_YEARS = 3
FULL_YEARS = 5


@dataclass(frozen=True)
class Verdict:
    key: str
    color: str
    label: str
    margin_pct: float
    diff_pct: float


def verdict_for(fair: float | None, price: float | None) -> Verdict | None:
    if fair is None or price is None or price <= 0 or not math.isfinite(fair) or not math.isfinite(price):
        return None
    margin = fair / price * 100
    diff = margin - 100
    if margin > 130:
        label = f"Undervalued by {diff:.2f}%"
        return Verdict("undervalued", "green", label, margin, diff)
    if margin > 105:
        label = f"Slightly undervalued by {diff:.2f}%"
        return Verdict("slightly_undervalued", "green", label, margin, diff)
    if margin > 95:
        return Verdict("fair", "orange", "Fairly valued", margin, diff)
    over = 100 - margin
    return Verdict("overvalued", "red", f"Overvalued by {over:.2f}%", margin, diff)


def valuation_score(ratio: float | None) -> float | None:
    """Map fair/price onto 0–100. Anchors: 0.70 → 0, 1.00 → 40, 1.50 → 100."""
    if ratio is None or not math.isfinite(ratio):
        return None
    if ratio <= 0.70:
        return 0.0
    if ratio <= 1.0:
        return (ratio - 0.70) / 0.30 * 40
    if ratio <= 1.50:
        return 40 + (ratio - 1.0) / 0.50 * 60
    return 100.0


def color_for_score(score: float | None) -> str:
    if score is None:
        return "neutral"
    if score >= 75:
        return "green"
    if score >= 50:
        return "orange"
    return "red"


def _avg(values: list[float | None]) -> float | None:
    kept = [value for value in values if value is not None]
    if not kept:
        return None
    return sum(kept) / len(kept)


def blend_valuation_score(
    growth_ratio: float | None,
    stability_ratio: float | None,
    book_ratio: float | None,
    is_financial: bool,
) -> float | None:
    if is_financial:
        scored = valuation_score(book_ratio)
        if scored is not None:
            return scored
    growth = valuation_score(growth_ratio)
    stability = valuation_score(stability_ratio)
    if growth is not None and stability is not None and not is_financial:
        return 0.70 * growth + 0.30 * stability
    if growth is not None:
        return growth
    if stability is not None:
        return stability
    return valuation_score(book_ratio)


def composite_grade(quality: float | None, valuation: float | None) -> float | None:
    if quality is None or valuation is None:
        return None
    return 0.60 * quality + 0.40 * valuation


@dataclass
class GradeResult:
    grade: float | None
    limited_history: bool
    not_rated_reason: str | None
    quality: float | None
    valuation: float | None
    management: float | None
    financial_strength: float | None
    moat: float | None
    shareholder: float | None


def assemble_grade(
    *,
    years: int,
    is_financial: bool,
    price: float | None,
    growth_price: float | None,
    stability_price: float | None,
    book_price: float | None,
    cash_roic_score: float | None,
    roe_score: float | None,
    business_score: float | None,
    balance_score: float | None,
    re_score: float | None,
    advantage_score: float | None,
    pricing_score: float | None,
    capex_score: float | None,
    dividend_score: float | None,
    buyback_score: float | None,
) -> GradeResult:
    empty = GradeResult(None, years < FULL_YEARS, None, None, None, None, None, None, None)
    if years < MIN_YEARS:
        empty.not_rated_reason = (
            f"Fewer than {MIN_YEARS} annual years are available, so this stock is not rated."
        )
        empty.limited_history = True
        return empty
    if price is None or price <= 0:
        empty.not_rated_reason = "No current price is stored, so fair value cannot be compared."
        return empty

    if is_financial:
        management = _avg([roe_score])
        financial_strength = _avg([re_score])
        moat = _avg([advantage_score])
    else:
        management = _avg([cash_roic_score, roe_score, business_score])
        financial_strength = _avg([balance_score, re_score])
        moat = _avg([advantage_score, pricing_score, capex_score])
    shareholder = _avg([dividend_score, buyback_score])
    quality = _avg([management, financial_strength, moat, shareholder])

    def _ratio(fair: float | None) -> float | None:
        if fair is None or price <= 0:
            return None
        return fair / price

    valuation = blend_valuation_score(
        _ratio(growth_price),
        _ratio(stability_price),
        _ratio(book_price),
        is_financial,
    )
    grade = composite_grade(quality, valuation)
    reason = None
    if grade is None:
        reason = "A quality score and a fair value are both required before a grade is shown."
    return GradeResult(
        grade=grade,
        limited_history=years < FULL_YEARS,
        not_rated_reason=reason,
        quality=quality,
        valuation=valuation,
        management=management,
        financial_strength=financial_strength,
        moat=moat,
        shareholder=shareholder,
    )
