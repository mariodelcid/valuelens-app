"""Catch statement units that are thousands or millions instead of ones."""

from __future__ import annotations

MONETARY_FIELDS = (
    "revenue",
    "gross_profit",
    "ebit",
    "sga",
    "rnd",
    "depreciation",
    "net_income",
    "cash",
    "current_assets",
    "total_assets",
    "current_liabilities",
    "total_liabilities",
    "short_debt",
    "long_debt",
    "total_debt",
    "equity",
    "retained_earnings",
    "ppe",
    "invested_capital",
    "operating_cf",
    "capex",
    "fcf",
    "dividends",
    "buybacks",
)


def detect_scale(net_income: float | None, eps: float | None, shares: float | None) -> float:
    """Return the divisor that puts statement totals on the same scale as EPS × shares.

    A result of 1000 means the statements are in thousands. 1 means they already match.
    """
    if not net_income or not eps or not shares:
        return 1.0
    implied = abs(eps * shares)
    if implied == 0:
        return 1.0
    ratio = abs(net_income) / implied
    for factor in (1e3, 1e6, 1e9, 1e12):
        if abs(ratio - factor) / factor < 0.2:
            return factor
        if abs(ratio * factor - 1) < 0.2:
            return 1.0 / factor
    return 1.0


def apply_scale(rows: list[object], divisor: float) -> None:
    if divisor == 1 or abs(divisor - 1) < 0.01:
        return
    for row in rows:
        for field in MONETARY_FIELDS:
            value = getattr(row, field, None)
            if value is not None:
                setattr(row, field, value / divisor)
