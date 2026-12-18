"""Growth Price, Stability Price, NCA Price, and Book Price.

Growth Price follows the archived client formula: fade the chosen growth rate
over ten years, grow at 3% for another ten, discount, add equity, divide by shares.

g and the discount rate are decimals. 0.15 means 15%. The archived script
used `dr = 1 + discountRate/100` when the slider was in percent; that is the
same discount factor.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import date, datetime


DEFAULT_DISCOUNT = 0.15
TERMINAL_GROWTH = 0.03
TAX_RATE = 0.38
GROWTH_CLAMP = 0.20
REVERSE_LOW = -0.90
REVERSE_HIGH = 1.50


def project_fcfs(norm_fcf: float, growth: float) -> list[float]:
    """Twenty projected free-cash-flow years, oldest step first (year 1)."""
    prev = norm_fcf
    out: list[float] = []
    for year in range(1, 21):
        if year <= 3:
            prev = prev * (1 + 0.75 * growth)
        elif year <= 6:
            prev = prev * (1 + 0.675 * growth)
        elif year <= 10:
            prev = prev * (1 + 0.6075 * growth)
        else:
            prev = prev * (1 + TERMINAL_GROWTH)
        out.append(prev)
    return out


def growth_price(
    norm_fcf: float | None,
    growth: float | None,
    discount_rate: float | None,
    equity: float | None,
    shares: float | None,
    currency_rate: float = 1.0,
) -> float | None:
    if (
        norm_fcf is None
        or growth is None
        or discount_rate is None
        or shares is None
        or shares <= 0
        or currency_rate is None
    ):
        return None
    dr = 1 + discount_rate
    if dr <= 0:
        return None
    npv = 0.0
    for index, fcf in enumerate(project_fcfs(norm_fcf, growth), start=1):
        npv += fcf / (dr**index)
    return currency_rate * (npv + (equity or 0.0)) / shares


def reverse_dcf_growth(
    norm_fcf: float | None,
    discount_rate: float | None,
    equity: float | None,
    shares: float | None,
    price: float | None,
    currency_rate: float = 1.0,
) -> tuple[float | None, bool]:
    """Bisect the growth rate until Growth Price matches the market price.

    Returns (growth, inside_range). inside_range is False when the price cannot
    be reached between -90% and +150%.
    """
    if price is None or price <= 0:
        return None, False
    low_price = growth_price(norm_fcf, REVERSE_LOW, discount_rate, equity, shares, currency_rate)
    high_price = growth_price(norm_fcf, REVERSE_HIGH, discount_rate, equity, shares, currency_rate)
    if low_price is None or high_price is None:
        return None, False
    if price <= low_price:
        return REVERSE_LOW, False
    if price >= high_price:
        return REVERSE_HIGH, False
    lo, hi = REVERSE_LOW, REVERSE_HIGH
    for _ in range(60):
        mid = (lo + hi) / 2
        mid_price = growth_price(norm_fcf, mid, discount_rate, equity, shares, currency_rate)
        if mid_price is None:
            return None, False
        if mid_price > price:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2, True


def normalized_fcf(fcfs: list[float | None]) -> float | None:
    """Latest free cash flow, or a recent average when the latest year is an outlier."""
    recent = [float(value) for value in fcfs[-5:] if value is not None and math.isfinite(value)]
    if not recent:
        return None
    positives = [value for value in recent if value > 0]
    latest = recent[-1]
    if not positives:
        return None
    if latest <= 0:
        return sum(positives) / len(positives)
    med = statistics.median(positives)
    if med > 0 and (latest > 1.5 * med or latest < 0.5 * med):
        return sum(positives) / len(positives)
    return latest


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _elapsed_years(start: date | None, end: date | None) -> float | None:
    """Calendar time between two period ends, in years."""
    if start is None or end is None:
        return None
    days = (end - start).days
    if days <= 0:
        return None
    return days / 365.25


def _compound_rate(start: float, end: float, years: float) -> float | None:
    if start <= 0 or end <= 0 or years <= 0:
        return None
    rate = (end / start) ** (1 / years) - 1
    if not math.isfinite(rate):
        return None
    return rate


def _finite_rates(fcfs: list[float | None], periods: list[object] | None = None) -> list[float]:
    """Year-over-year rates plus overlapping 3, 5, 7, and 10-observation compounds.

    Without dates, each step is one year, which is the historical series the
    original median used. With period ends, every rate is annualized by the
    time between those dates, so a missing year is not entered as a one-year drop.
    """
    points: list[tuple[float, date | None]] = []
    for index, value in enumerate(fcfs):
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(number):
            continue
        period = None
        if periods is not None and index < len(periods):
            period = _as_date(periods[index])
        points.append((number, period))
    use_dates = any(period is not None for _, period in points)

    def years_between(left: int, right: int, fallback: float) -> float | None:
        if not use_dates:
            return fallback
        return _elapsed_years(points[left][1], points[right][1])

    rates: list[float] = []
    for index in range(1, len(points)):
        years = years_between(index - 1, index, 1.0)
        if years is None:
            continue
        rate = _compound_rate(points[index - 1][0], points[index][0], years)
        if rate is not None:
            rates.append(rate)
    for span in (3, 5, 7, 10):
        if len(points) < span:
            continue
        for index in range(0, len(points) - span + 1):
            years = years_between(index, index + span - 1, float(span - 1))
            if years is None:
                continue
            rate = _compound_rate(points[index][0], points[index + span - 1][0], years)
            if rate is not None:
                rates.append(rate)
    return [rate for rate in rates if -0.80 <= rate <= 1.50]


def median_growth_rate(fcfs: list[float | None], periods: list[object] | None = None) -> float | None:
    rates = _finite_rates(fcfs, periods)
    if not rates:
        return None
    return float(statistics.median(rates))


def default_growth_rate(fcfs: list[float | None], periods: list[object] | None = None) -> float | None:
    raw = median_growth_rate(fcfs, periods)
    if raw is None:
        return None
    return max(-GROWTH_CLAMP, min(GROWTH_CLAMP, raw))


def select_headline(
    *,
    is_financial: bool,
    growth: float | None,
    stability: float | None,
    book: float | None,
    equity_known: bool,
) -> tuple[float | None, str | None]:
    """Pick the banner price.

    Growth Price adds equity. When no statement reports equity, that addition
    is zero and the banner would treat net worth as worthless. Stability Price
    or Book Price can still carry the verdict. If neither exists, the stock is
    not rated.
    """
    usable_growth = growth if equity_known else None
    if is_financial and book is not None and book > 0:
        return book, "book"
    if usable_growth is not None and usable_growth > 0:
        return usable_growth, "growth"
    if stability is not None and stability > 0:
        return stability, "stability"
    if book is not None and book > 0:
        return book, "book"
    if usable_growth is not None:
        return usable_growth, "growth"
    if stability is not None:
        return stability, "stability"
    if book is not None:
        return book, "book"
    return None, None


def adjusted_operating_cash_flow(
    normalized_ebit: float,
    depreciation: float | None,
    sga: float | None,
    rnd: float | None,
    tax_rate: float = TAX_RATE,
) -> float:
    nopat = normalized_ebit * (1 - tax_rate)
    return (
        nopat
        + 0.20 * abs(depreciation or 0.0)
        + 0.25 * abs(sga or 0.0)
        + 0.25 * abs(rnd or 0.0)
    )


def growth_capex_from_ppe(avg_ppe_to_sales: float | None, revenue_change: float | None) -> float:
    if not avg_ppe_to_sales or avg_ppe_to_sales <= 0 or not revenue_change or revenue_change <= 0:
        return 0.0
    return avg_ppe_to_sales * revenue_change


def maintenance_capex(growth_capex_value: float, latest_capex: float | None) -> float:
    """FAQ sign: growth capex − latest capex. See notes.INTERPRETATIONS."""
    return growth_capex_value - abs(latest_capex or 0.0)


def excess_cash(cash: float | None, revenue: float | None) -> float:
    return max(0.0, (cash or 0.0) - 0.01 * (revenue or 0.0))


def stability_price(
    normalized_earnings: float | None,
    debt: float | None,
    excess: float | None,
    discount_rate: float | None,
    shares: float | None,
    currency_rate: float = 1.0,
) -> float | None:
    if (
        normalized_earnings is None
        or discount_rate is None
        or discount_rate <= 0
        or shares is None
        or shares <= 0
    ):
        return None
    enterprise = normalized_earnings / discount_rate - (debt or 0.0) + (excess or 0.0)
    return currency_rate * enterprise / shares


@dataclass
class StabilityInputs:
    normalized_earnings: float
    debt: float
    excess_cash: float
    normalized_ebit: float
    adjusted_ocf: float
    growth_capex: float
    maintenance_capex: float
    avg_ebit_margin: float


def _attr(row: object, name: str) -> float | None:
    value = getattr(row, name, None)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def stability_from_statements(annuals: list[object]) -> StabilityInputs | None:
    """Build Greenwald inputs from annual statement rows (oldest first)."""
    if not annuals:
        return None
    window = annuals[-5:]
    latest = annuals[-1]
    revenue = _attr(latest, "revenue")
    if not revenue or revenue <= 0:
        return None
    margins: list[float] = []
    for row in window:
        row_revenue = _attr(row, "revenue")
        ebit = _attr(row, "ebit")
        if row_revenue and row_revenue > 0 and ebit is not None:
            margins.append(ebit / row_revenue)
    if not margins:
        return None
    avg_margin = sum(margins) / len(margins)
    normalized_ebit = avg_margin * revenue
    adjusted = adjusted_operating_cash_flow(
        normalized_ebit,
        _attr(latest, "depreciation"),
        _attr(latest, "sga"),
        _attr(latest, "rnd"),
    )
    ppe_ratios: list[float] = []
    for row in window:
        row_revenue = _attr(row, "revenue")
        ppe = _attr(row, "ppe")
        if row_revenue and row_revenue > 0 and ppe is not None and ppe > 0:
            ppe_ratios.append(ppe / row_revenue)
    avg_ppe = sum(ppe_ratios) / len(ppe_ratios) if ppe_ratios else None
    prior_revenue = _attr(annuals[-2], "revenue") if len(annuals) >= 2 else None
    revenue_change = revenue - prior_revenue if prior_revenue is not None else 0.0
    growth_capex_value = growth_capex_from_ppe(avg_ppe, revenue_change)
    maintenance = maintenance_capex(growth_capex_value, _attr(latest, "capex"))
    earnings = adjusted + maintenance
    total_debt = _attr(latest, "total_debt")
    if total_debt is None:
        short_debt = _attr(latest, "short_debt") or 0.0
        long_debt = _attr(latest, "long_debt") or 0.0
        total_debt = short_debt + long_debt
    return StabilityInputs(
        normalized_earnings=earnings,
        debt=total_debt,
        excess_cash=excess_cash(_attr(latest, "cash"), revenue),
        normalized_ebit=normalized_ebit,
        adjusted_ocf=adjusted,
        growth_capex=growth_capex_value,
        maintenance_capex=maintenance,
        avg_ebit_margin=avg_margin,
    )


def nca_price(
    current_assets: float | None,
    total_liabilities: float | None,
    shares: float | None,
    currency_rate: float = 1.0,
) -> float | None:
    if current_assets is None or total_liabilities is None or shares is None or shares <= 0:
        return None
    return currency_rate * (current_assets - total_liabilities) / shares


def mean_price_to_book(
    annuals: list[object],
    currency_rate: float = 1.0,
    share_scale: float = 1.0,
) -> float | None:
    """Average year-end price / book, with equity in the trading currency.

    share_scale converts a statement share count into the traded share class.
    """
    ratios: list[float] = []
    rate = currency_rate if currency_rate and currency_rate > 0 else 1.0
    scale = share_scale if share_scale and share_scale > 0 else 1.0
    for row in annuals[-10:]:
        price = _attr(row, "price_year_end")
        equity = _attr(row, "equity")
        shares = _attr(row, "shares")
        if price and equity and shares and price > 0 and equity > 0 and shares > 0:
            book = rate * equity / (shares * scale)
            if book > 0:
                ratios.append(price / book)
    if not ratios:
        return None
    return sum(ratios) / len(ratios)


def book_price(
    average_pb: float | None,
    equity: float | None,
    shares: float | None,
    currency_rate: float = 1.0,
) -> float | None:
    if (
        average_pb is None
        or equity is None
        or shares is None
        or equity <= 0
        or shares <= 0
    ):
        return None
    return currency_rate * average_pb * equity / shares
