"""Put statement totals into the same units as the traded price.

Yahoo sometimes reports London prices in pence (GBp) and dollar statements,
labels Indian figures as USD, or counts a different share class than the one
that trades (Berkshire Class A versus Class B, or an ADR bundle). The checks
here keep a labeled exchange rate when price-to-book looks like a real multiple,
and ignore it when the unconverted figures are the ones that match the price.
"""

from __future__ import annotations


def share_class_scale(statement_shares: float | None, traded_shares: float | None) -> float:
    """Multiply a year's statement share count to approximate the traded class.

    A ratio near 1 is buybacks and timing, not a different class. A ratio of
    20 or 1/20 is an ADR or a second share class, and historical book value
    has to use that same class as the price.
    """
    if statement_shares is None or traded_shares is None or statement_shares <= 0 or traded_shares <= 0:
        return 1.0
    ratio = traded_shares / statement_shares
    if 0.5 <= ratio <= 2.0:
        return 1.0
    return ratio


def _price_to_book(equity: float | None, shares: float | None, price: float | None, rate: float) -> float | None:
    if equity is None or shares is None or price is None:
        return None
    if equity <= 0 or shares <= 0 or price <= 0 or rate <= 0:
        return None
    book = equity * rate / shares
    if book <= 0:
        return None
    return price / book


def _price_to_sales(revenue: float | None, market_cap: float | None, rate: float) -> float | None:
    if revenue is None or market_cap is None or revenue <= 0 or market_cap <= 0 or rate <= 0:
        return None
    return market_cap / (revenue * rate)


def choose_currency_rate(
    *,
    equity: float | None,
    revenue: float | None,
    shares: float | None,
    price: float | None,
    market_cap: float | None,
    labeled_rate: float,
) -> float:
    """Return the statement-to-price multiplier that matches the quote."""
    labeled = labeled_rate if labeled_rate and labeled_rate > 0 else 1.0
    if abs(labeled - 1.0) < 1e-9:
        return 1.0
    converted = _price_to_book(equity, shares, price, labeled)
    raw = _price_to_book(equity, shares, price, 1.0)
    if converted is not None and 0.15 <= converted <= 50:
        return labeled
    if raw is not None and 0.4 <= raw <= 15 and (converted is None or converted < 0.15 or converted > 50):
        return 1.0
    converted_sales = _price_to_sales(revenue, market_cap, labeled)
    raw_sales = _price_to_sales(revenue, market_cap, 1.0)
    if converted_sales is not None and 0.05 <= converted_sales <= 40:
        return labeled
    if raw_sales is not None and 0.1 <= raw_sales <= 20 and (converted_sales is None or converted_sales < 0.05 or converted_sales > 40):
        return 1.0
    return labeled
