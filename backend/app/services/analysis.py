"""Turn stored statements into a stock report and screener fields.

No network calls. Page views only read what the nightly job has cached.
"""

from __future__ import annotations

import calendar
import math
from dataclasses import dataclass
from datetime import date, datetime

from app.valuation.engine import (
    DEFAULT_DISCOUNT,
    book_price,
    default_growth_rate,
    growth_price,
    mean_price_to_book,
    nca_price,
    normalized_fcf,
    reverse_dcf_growth,
    select_headline,
    stability_from_statements,
    stability_price,
)
from app.valuation.units import choose_currency_rate, share_class_scale
from app.valuation.metrics import (
    apply_consistency,
    balance_band,
    business_band,
    buyback_band,
    capex_band,
    cash_roic_band,
    dividend_band,
    margin_band,
    ratio_cell_color,
    retained_earnings_band,
    roe_band,
)
from app.valuation.notes import INTERPRETATIONS
from app.valuation.scores import MIN_YEARS, assemble_grade, color_for_score, verdict_for


LARGE_CAP_USD = 10_000_000_000

FINANCIAL_HINTS = (
    "bank",
    "insurance",
    "asset management",
    "capital markets",
    "credit",
    "financial",
)


def looks_financial(sector: str | None, industry: str | None) -> bool:
    text = f"{sector or ''} {industry or ''}".lower()
    if "real estate" in text and "financial" not in (sector or "").lower():
        return False
    return any(hint in text for hint in FINANCIAL_HINTS)


def cap_class(market_cap_usd: float | None) -> str | None:
    if market_cap_usd is None or not math.isfinite(market_cap_usd) or market_cap_usd <= 0:
        return None
    if market_cap_usd >= 200_000_000_000:
        return "Mega Cap"
    if market_cap_usd >= LARGE_CAP_USD:
        return "Large Cap"
    if market_cap_usd >= 2_000_000_000:
        return "Mid Cap"
    if market_cap_usd >= 300_000_000:
        return "Small Cap"
    return "Micro Cap"


def _num(value: object) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


@dataclass
class YearView:
    year: int
    period_end: date
    revenue: float | None = None
    gross_profit: float | None = None
    ebit: float | None = None
    sga: float | None = None
    rnd: float | None = None
    depreciation: float | None = None
    net_income: float | None = None
    eps: float | None = None
    cash: float | None = None
    current_assets: float | None = None
    total_assets: float | None = None
    current_liabilities: float | None = None
    total_liabilities: float | None = None
    total_debt: float | None = None
    equity: float | None = None
    retained_earnings: float | None = None
    ppe: float | None = None
    invested_capital: float | None = None
    operating_cf: float | None = None
    capex: float | None = None
    fcf: float | None = None
    dividends: float | None = None
    buybacks: float | None = None
    shares: float | None = None
    price_year_end: float | None = None
    cash_roic: float | None = None
    roe: float | None = None
    net_margin: float | None = None
    gross_margin: float | None = None
    capex_ratio: float | None = None
    current_ratio: float | None = None
    tl_to_assets: float | None = None
    re_growth: float | None = None
    dps: float | None = None
    dividend_yield: float | None = None
    buyback_pct: float | None = None


# A dated row still is not a year of history when these are all empty.
# Price, share count, and a lone buyback line are not a set of accounts.
# CK Hutchison's 2021 column is that kind of blank row.
_YEAR_DATA_FIELDS = (
    "revenue",
    "gross_profit",
    "ebit",
    "net_income",
    "eps",
    "cash",
    "current_assets",
    "total_assets",
    "current_liabilities",
    "total_liabilities",
    "total_debt",
    "equity",
    "retained_earnings",
    "ppe",
    "operating_cf",
    "fcf",
)


def _year_has_data(view: YearView) -> bool:
    return any(getattr(view, field) is not None for field in _YEAR_DATA_FIELDS)


def _latest_present(views: list[YearView], name: str) -> float | None:
    """Most recent year that actually reports this figure.

    The newest row is sometimes a stub (Nestlé India's 2026 column has almost
    no balance sheet). Equity and the other totals then come from the prior year.
    """
    for view in reversed(views):
        value = getattr(view, name)
        if value is not None and math.isfinite(value):
            return value
    return None


def year_views(annuals: list[object]) -> list[YearView]:
    ordered = sorted(annuals, key=lambda row: (getattr(row, "period_end"), getattr(row, "fiscal_year", 0)))
    views: list[YearView] = []
    previous: YearView | None = None
    for row in ordered:
        period_end = getattr(row, "period_end")
        view = YearView(year=int(getattr(row, "fiscal_year")), period_end=period_end)
        for field in (
            "revenue",
            "gross_profit",
            "ebit",
            "sga",
            "rnd",
            "depreciation",
            "net_income",
            "eps",
            "cash",
            "current_assets",
            "total_assets",
            "current_liabilities",
            "total_liabilities",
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
            "shares",
            "price_year_end",
        ):
            setattr(view, field, _num(getattr(row, field, None)))
        if view.fcf is None and view.operating_cf is not None:
            view.fcf = view.operating_cf - (view.capex or 0.0)
        if view.total_debt is None and (getattr(row, "short_debt", None) is not None or getattr(row, "long_debt", None) is not None):
            view.total_debt = (_num(getattr(row, "short_debt", None)) or 0.0) + (
                _num(getattr(row, "long_debt", None)) or 0.0
            )
        if view.invested_capital is None and view.equity is not None:
            view.invested_capital = view.equity + (view.total_debt or 0.0) - (view.cash or 0.0)
        if view.fcf is not None and view.invested_capital and view.invested_capital > 0:
            view.cash_roic = view.fcf / view.invested_capital
        if view.net_income is not None and view.equity and view.equity > 0:
            view.roe = view.net_income / view.equity
        if view.net_income is not None and view.revenue and view.revenue > 0:
            view.net_margin = view.net_income / view.revenue
        if view.gross_profit is not None and view.revenue and view.revenue > 0:
            view.gross_margin = view.gross_profit / view.revenue
        if view.capex is not None and view.net_income and view.net_income > 0:
            view.capex_ratio = view.capex / view.net_income
        if view.current_assets is not None and view.current_liabilities and view.current_liabilities > 0:
            view.current_ratio = view.current_assets / view.current_liabilities
        if view.total_liabilities is not None and view.total_assets and view.total_assets > 0:
            view.tl_to_assets = view.total_liabilities / view.total_assets
        if view.dividends is not None and view.shares and view.shares > 0:
            view.dps = view.dividends / view.shares
        if view.dps is not None and view.price_year_end and view.price_year_end > 0:
            view.dividend_yield = view.dps / view.price_year_end
        if previous and previous.retained_earnings and previous.retained_earnings > 0 and view.retained_earnings is not None:
            view.re_growth = view.retained_earnings / previous.retained_earnings - 1
        if previous and previous.shares and previous.shares > 0 and view.shares:
            view.buyback_pct = (previous.shares - view.shares) / previous.shares
        if view.eps is None and view.net_income is not None and view.shares and view.shares > 0:
            view.eps = view.net_income / view.shares
        if not _year_has_data(view):
            continue
        views.append(view)
        previous = view
    return views[-10:]


def _mean(values: list[float | None]) -> float | None:
    kept = [value for value in values if value is not None and math.isfinite(value)]
    if not kept:
        return None
    return sum(kept) / len(kept)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _cagr(start: float | None, end: float | None, years: int) -> float | None:
    if start is None or end is None or years <= 0 or start <= 0 or end <= 0:
        return None
    return (end / start) ** (1 / years) - 1


def _fmt_pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.{digits}f}%"


def _chart(views: list[YearView], series: list[dict]) -> dict:
    return {"years": [view.year for view in views], "series": series}


def _values(views: list[YearView], name: str) -> list[float | None]:
    return [getattr(view, name) for view in views]


def _table(note: str, views: list[YearView], rows: list[dict]) -> dict:
    ordered = list(reversed(views))
    flipped = []
    for row in rows:
        flipped.append({**row, "values": list(reversed(row["values"])), "colors": list(reversed(row.get("colors") or [])) or None})
    return {"note": note, "years": [view.year for view in ordered], "rows": flipped}


def _colors(kind: str, values: list[float | None]) -> list[str | None]:
    return [ratio_cell_color(kind, value) for value in values]


def _block(
    *,
    ident: str,
    title: str,
    band_label: str,
    color: str,
    headline: str,
    explanation: str,
    figure: str,
    chart: dict | None,
    table: dict | None,
) -> dict:
    return {
        "id": ident,
        "title": title,
        "label": band_label,
        "color": color,
        "headline": headline,
        "explanation": explanation,
        "figure": figure,
        "chart": chart,
        "table": table,
    }


def _note_line(views: list[YearView], currency: str) -> str:
    month = "the fiscal year-end"
    if views:
        month = calendar.month_name[views[-1].period_end.month]
    return f"Figures in {currency or 'local currency'}. Fiscal year ends in {month}."


def build_analysis(
    *,
    symbol: str,
    name: str,
    annuals: list[object],
    price: float | None,
    shares: float | None,
    is_financial: bool,
    currency: str,
    currency_rate: float = 1.0,
    market_cap: float | None = None,
    market_cap_usd: float | None = None,
    avg_volume: float | None = None,
    dividend_rate: float | None = None,
    trailing_pe: float | None = None,
) -> dict:
    views = year_views(annuals)
    latest = views[-1] if views else None
    last5 = views[-5:]
    name = name or symbol
    current_shares = shares if shares and shares > 0 else _latest_present(views, "shares")
    if (not current_shares or current_shares <= 0) and market_cap and price and price > 0:
        current_shares = market_cap / price
    equity = _latest_present(views, "equity")
    scale = share_class_scale(_latest_present(views, "shares"), current_shares)
    rate = choose_currency_rate(
        equity=equity,
        revenue=_latest_present(views, "revenue"),
        shares=current_shares,
        price=price,
        market_cap=market_cap,
        labeled_rate=currency_rate or 1.0,
    )

    fcfs = [view.fcf for view in views]
    periods = [view.period_end for view in views]
    norm_fcf = normalized_fcf(fcfs)
    growth = default_growth_rate(fcfs, periods)
    growth_px = growth_price(norm_fcf, growth if growth is not None else 0.0, DEFAULT_DISCOUNT, equity, current_shares, rate) if norm_fcf is not None else None
    if growth is None and norm_fcf is not None:
        growth = 0.0
        growth_px = growth_price(norm_fcf, 0.0, DEFAULT_DISCOUNT, equity, current_shares, rate)
    implied, implied_inside = reverse_dcf_growth(norm_fcf, DEFAULT_DISCOUNT, equity, current_shares, price, rate)
    if equity is None:
        # The reverse search subtracts equity. Unknown equity is not zero.
        implied, implied_inside = None, False

    stability = stability_from_statements(views)
    stability_px = None
    if stability is not None:
        stability_px = stability_price(
            stability.normalized_earnings,
            stability.debt,
            stability.excess_cash,
            DEFAULT_DISCOUNT,
            current_shares,
            rate,
        )
    nca = None
    if latest is not None:
        nca = nca_price(latest.current_assets, latest.total_liabilities, current_shares, rate)
    book = book_price(mean_price_to_book(views, rate, scale), equity, current_shares, rate)
    equity_known = equity is not None
    # Growth Price with unknown equity adds zero and reads as a verdict.
    # Keep that number out of the grade and the banner.
    graded_growth = growth_px if equity_known else None

    # A negative no-growth value is a real model output, but it is a poor
    # headline when equity per share is positive. Book Price is the fallback
    # so one loss-making year does not print a four-digit "overvalued" percent.
    primary, method = select_headline(
        is_financial=is_financial,
        growth=growth_px,
        stability=stability_px,
        book=book,
        equity_known=equity_known,
    )
    verdict = verdict_for(primary, price)

    cash_values = [view.cash_roic for view in last5 if view.cash_roic is not None]
    roe_values = [view.roe for view in last5 if view.roe is not None]
    net_values = [view.net_margin for view in views if view.net_margin is not None]
    gross_values = [view.gross_margin for view in views if view.gross_margin is not None]
    capex_values = [view.capex_ratio for view in views if view.capex_ratio is not None]
    cash_stat = _mean(cash_values)
    roe_stat = _mean(roe_values)
    net_stat = _mean(net_values)
    gross_stat = _mean(gross_values)
    capex_stat = _median(capex_values)
    positive_fcf = sum(1 for view in views if view.fcf is not None and view.fcf > 0)
    window = len(views)
    dividend_years = sum(1 for view in views if view.dividends is not None and view.dividends > 0)
    re_cagr = None
    if len(views) >= 2:
        re_cagr = _cagr(views[0].retained_earnings, views[-1].retained_earnings, len(views) - 1)
    share_reduction = None
    if len(views) >= 2 and views[0].shares and views[-1].shares and views[0].shares > 0:
        share_reduction = (views[0].shares - views[-1].shares) / views[0].shares

    cash_b = None if is_financial else cash_roic_band(cash_stat)
    roe_b = roe_band(roe_stat)
    business_b = None if is_financial else business_band(positive_fcf, window)
    balance_b = None
    if latest and not is_financial:
        balance_b = balance_band(latest.current_ratio, latest.tl_to_assets)
    re_b = retained_earnings_band(re_cagr, latest.retained_earnings if latest else None)
    advantage_b = apply_consistency(margin_band(net_stat, kind="net"), net_values)
    pricing_b = None if is_financial else apply_consistency(margin_band(gross_stat, kind="gross"), gross_values)
    capex_b = None if is_financial else capex_band(capex_stat)
    dividend_b = dividend_band(dividend_years, window)
    buyback_b = buyback_band(share_reduction)

    graded = assemble_grade(
        years=window,
        is_financial=is_financial,
        price=price,
        growth_price=graded_growth,
        stability_price=stability_px,
        book_price=book,
        cash_roic_score=cash_b.score if cash_b else None,
        roe_score=roe_b.score if roe_b else None,
        business_score=business_b.score if business_b else None,
        balance_score=balance_b.score if balance_b else None,
        re_score=re_b.score if re_b else None,
        advantage_score=advantage_b.score if advantage_b else None,
        pricing_score=pricing_b.score if pricing_b else None,
        capex_score=capex_b.score if capex_b else None,
        dividend_score=dividend_b.score if dividend_b else None,
        buyback_score=buyback_b.score if buyback_b else None,
    )
    if (
        verdict is None
        and not equity_known
        and stability_px is None
        and book is None
        and price is not None
        and price > 0
        and (
            graded.not_rated_reason is None
            or graded.not_rated_reason.startswith("A quality score")
        )
    ):
        graded.not_rated_reason = (
            "Equity is missing from the stored years, and neither Stability Price nor Book Price "
            "can be calculated, so this stock is not rated."
        )

    note = _note_line(views, currency)
    blocks = {
        "management": _management_blocks(name, views, last5, is_financial, cash_b, roe_b, business_b, positive_fcf, window, note),
        "financialStrength": _strength_blocks(name, views, is_financial, balance_b, re_b, re_cagr, note),
        "economicMoat": _moat_blocks(name, views, is_financial, advantage_b, pricing_b, capex_b, note),
        "dividendsBuybacks": _shareholder_blocks(name, views, dividend_b, buyback_b, dividend_years, window, share_reduction, note),
    }

    eps = latest.eps if latest else None
    pe = price / eps if price and eps and eps > 0 else None
    if pe is None and trailing_pe and 0 < trailing_pe < 500:
        pe = trailing_pe
    sales_per_share = (latest.revenue / current_shares) if latest and latest.revenue and current_shares else None
    ps = price / sales_per_share if price and sales_per_share and sales_per_share > 0 else None
    book_value = (equity / current_shares) if equity and current_shares and equity > 0 else None
    pb = price / book_value if price and book_value and book_value > 0 else None
    dps = dividend_rate if dividend_rate and dividend_rate > 0 else (latest.dps if latest else None)
    dividend_yield = dps / price if dps and price and price > 0 else None
    cash_ratio = None
    if latest and latest.cash is not None and latest.current_liabilities and latest.current_liabilities > 0:
        cash_ratio = latest.cash / latest.current_liabilities

    def _margin(fair: float | None) -> float | None:
        if fair is None or not price or price <= 0:
            return None
        return fair / price * 100

    payload = {
        "symbol": symbol,
        "name": name,
        "currency": currency or "USD",
        "is_financial": is_financial,
        "cap_class": cap_class(market_cap_usd),
        "market_cap": market_cap,
        "market_cap_usd": market_cap_usd,
        "avg_volume": avg_volume,
        "shares": current_shares,
        "valuation": {
            "grade": graded.grade,
            "limited_history": graded.limited_history,
            "years": window,
            "not_rated_reason": graded.not_rated_reason,
            "growth_price": graded_growth,
            "growth_rate": growth,
            "discount_rate": DEFAULT_DISCOUNT,
            "reverse_growth": implied,
            "reverse_growth_inside": implied_inside,
            "stability_price": stability_px,
            "nca_price": nca,
            "book_price": book,
            "primary_fair_value": primary,
            "primary_method": method,
            "verdict": verdict.key if verdict else None,
            "verdict_label": verdict.label if verdict else None,
            "color": verdict.color if verdict else None,
            "primary_margin": verdict.margin_pct if verdict else None,
            "diff_pct": verdict.diff_pct if verdict else None,
            "growth_margin": _margin(graded_growth),
            "stability_margin": _margin(stability_px),
            "norm_fcf": norm_fcf,
            "normalized_earnings": stability.normalized_earnings if stability else None,
            "debt": stability.debt if stability else (latest.total_debt if latest else None),
            "excess_cash": stability.excess_cash if stability else None,
            "equity": equity,
            "shares": current_shares,
            "currency_rate": rate,
            "management_score": graded.management,
            "financial_strength_score": graded.financial_strength,
            "moat_score": graded.moat,
            "shareholder_score": graded.shareholder,
            "cash_roic": cash_stat,
            "roe": roe_stat,
            "business_years": positive_fcf,
            "business_window": window,
            "balance_score": balance_b.score if balance_b else None,
            "re_growth": re_cagr,
            "net_margin": net_stat,
            "gross_margin": gross_stat,
            "capex_ratio": capex_stat,
            "dividend_years": dividend_years,
            "dividend_window": window,
            "buyback_pct": share_reduction,
            "current_ratio": latest.current_ratio if latest else None,
            "tl_to_assets": latest.tl_to_assets if latest else None,
            "pe": pe,
            "ps": ps,
            "pb": pb,
            "eps": eps,
            "dividend_rate": dps,
            "dividend_yield": dividend_yield,
            "cash_ratio": cash_ratio,
        },
        "categories": {
            "management": _cat(graded.management),
            "financial_strength": _cat(graded.financial_strength),
            "economic_moat": _cat(graded.moat),
            "dividends_buybacks": _cat(graded.shareholder),
        },
        "ratios": _ratio_cards(
            pe, ps, pb, eps, cash_stat, cash_ratio, dps, dividend_yield, avg_volume, current_shares, market_cap, currency or "USD"
        ),
        "blocks": blocks,
        "statements": _statements(views, note),
        "history_fcf": [{"year": view.year, "fcf": view.fcf} for view in views],
        "methodology": INTERPRETATIONS,
        "history_note": (
            f"{window} annual year{'s' if window != 1 else ''} on file. "
            + (
                "Limited history: fewer than 5 years, so treat the grade as provisional."
                if window < 5
                else "Enough history for a full grade."
                if window >= MIN_YEARS
                else "Not enough history for a grade."
            )
        ),
    }
    return payload


def _cat(score: float | None) -> dict:
    return {"score": score, "color": color_for_score(score)}


def _tone_phrase(band_label: str) -> str:
    return band_label[:1].lower() + band_label[1:] if band_label else "unknown"


def _management_blocks(name, views, last5, is_financial, cash_b, roe_b, business_b, positive_fcf, window, note):
    blocks = []
    if is_financial:
        blocks.append(
            _block(
                ident="financial-note",
                title="Financial company",
                band_label="Partial",
                color="orange",
                headline="Cash-flow scores are not applied to financial companies.",
                explanation=(
                    f"{name} is treated as a financial company. The primary fair value is Book Price. "
                    "Management is read from return on equity. Balance-sheet leverage and free cash flow "
                    "are a poor fit for banks and insurers, so those blocks are left out."
                ),
                figure="",
                chart=None,
                table=None,
            )
        )
    if cash_b is not None:
        per_hundred = cash_b.raw * 100 if cash_b.raw is not None else None
        blocks.append(
            _block(
                ident="cash_roic",
                title="Cash return on invested capital",
                band_label=cash_b.label,
                color=cash_b.color,
                headline=f"{cash_b.label} cash return on invested capital over the past 5 years",
                explanation=(
                    "Cash return on invested capital is free cash flow divided by invested capital "
                    "(equity plus interest-bearing debt, minus cash, when the statement does not already "
                    "report invested capital). A high number means the business turns the capital it uses "
                    "into cash, not just accounting profit. Five years are averaged so one windfall does not "
                    "decide the verdict. Above 50% is still called excellent, with a lower score, because "
                    "that kind of return is often a small equity base after buybacks rather than a rate the "
                    "business can reinvest forever."
                ),
                figure=(
                    f"{name} created {per_hundred:.2f} of cash for every 100 of capital invested."
                    if per_hundred is not None and per_hundred >= 0
                    else f"{name} consumed cash relative to the capital invested."
                ),
                chart=_chart(
                    last5,
                    [
                        {"name": "Free cash flow", "type": "bar", "format": "figure", "values": _values(last5, "fcf")},
                        {"name": "Cash ROIC", "type": "line", "format": "percent", "values": _values(last5, "cash_roic")},
                    ],
                ),
                table=_table(
                    note,
                    last5,
                    [
                        {"label": "Free cash flow", "format": "figure", "values": _values(last5, "fcf"), "colors": []},
                        {"label": "Invested capital", "format": "figure", "values": _values(last5, "invested_capital"), "colors": []},
                        {"label": "Cash ROIC", "format": "percent", "values": _values(last5, "cash_roic"), "colors": _colors("cash_roic", _values(last5, "cash_roic"))},
                    ],
                ),
            )
        )
    if roe_b is not None:
        per_hundred = roe_b.raw * 100 if roe_b.raw is not None else None
        extra = ""
        if roe_b.raw is not None and roe_b.raw > 0.50:
            extra = " A return above 50% often means the equity base is thin, so the figure can fall quickly."
        blocks.append(
            _block(
                ident="roe",
                title="Return on equity",
                band_label=roe_b.label,
                color=roe_b.color,
                headline=f"{roe_b.label} return on equity over the past 5 years",
                explanation=(
                    "Return on equity is net income divided by stockholders' equity. It shows how much profit "
                    "the company records for the capital shareholders have left in the business. The score uses "
                    "a five-year average."
                    + extra
                ),
                figure=(
                    f"{name} earned {per_hundred:.2f} of profit for every 100 of equity."
                    if per_hundred is not None
                    else ""
                ),
                chart=_chart(
                    last5,
                    [
                        {"name": "Net income", "type": "bar", "format": "figure", "values": _values(last5, "net_income")},
                        {"name": "Return on equity", "type": "line", "format": "percent", "values": _values(last5, "roe")},
                    ],
                ),
                table=_table(
                    note,
                    last5,
                    [
                        {"label": "Net income", "format": "figure", "values": _values(last5, "net_income"), "colors": []},
                        {"label": "Equity", "format": "figure", "values": _values(last5, "equity"), "colors": []},
                        {"label": "Return on equity", "format": "percent", "values": _values(last5, "roe"), "colors": _colors("roe", _values(last5, "roe"))},
                    ],
                ),
            )
        )
    if business_b is not None:
        blocks.append(
            _block(
                ident="business",
                title="Business performance",
                band_label=business_b.label,
                color=business_b.color,
                headline=f"Positive free cash flow in {positive_fcf} of the last {window} years",
                explanation=(
                    "A business that funds itself produces cash after the spending required to maintain its assets. "
                    "This block simply counts how many of the stored years had positive free cash flow. It does not "
                    "reward a single enormous year over a steady one."
                ),
                figure=f"{name} generated positive free cash flow in {positive_fcf} of {window} years.",
                chart=_chart(
                    views,
                    [{"name": "Free cash flow", "type": "bar", "format": "figure", "values": _values(views, "fcf")}],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Free cash flow", "format": "figure", "values": _values(views, "fcf"), "colors": _colors("fcf_sign", _values(views, "fcf"))},
                    ],
                ),
            )
        )
    return blocks


def _strength_blocks(name, views, is_financial, balance_b, re_b, re_cagr, note):
    blocks = []
    latest = views[-1] if views else None
    if balance_b is not None and latest is not None:
        blocks.append(
            _block(
                ident="balance",
                title="Balance sheet",
                band_label=balance_b.label,
                color=balance_b.color,
                headline=f"{balance_b.label} balance sheet",
                explanation=(
                    "Two ratios are read together. The current ratio is current assets divided by current "
                    "liabilities. Liabilities-to-assets shows how much of the company is funded by creditors. "
                    "A strong score needs both a comfortable current ratio and modest leverage. The latest year "
                    "decides the verdict; the table shows the history."
                ),
                figure=(
                    f"Current ratio {latest.current_ratio:.2f}. "
                    f"Liabilities are {(latest.tl_to_assets or 0) * 100:.1f}% of assets."
                ),
                chart=_chart(
                    views,
                    [
                        {"name": "Current assets", "type": "bar", "format": "figure", "values": _values(views, "current_assets")},
                        {"name": "Current liabilities", "type": "bar", "format": "figure", "values": _values(views, "current_liabilities")},
                        {"name": "Current ratio", "type": "line", "format": "number", "values": _values(views, "current_ratio")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Cash", "format": "figure", "values": _values(views, "cash"), "colors": []},
                        {"label": "Current assets", "format": "figure", "values": _values(views, "current_assets"), "colors": []},
                        {"label": "Current liabilities", "format": "figure", "values": _values(views, "current_liabilities"), "colors": []},
                        {"label": "Total liabilities / assets", "format": "percent", "values": _values(views, "tl_to_assets"), "colors": []},
                    ],
                ),
            )
        )
    elif is_financial:
        blocks.append(
            _block(
                ident="balance-skip",
                title="Balance sheet",
                band_label="Not applied",
                color="neutral",
                headline="Leverage ratios are not scored for financial companies.",
                explanation=(
                    "Banks and insurers are leveraged by design. A current ratio that would look dangerous "
                    "for a manufacturer is normal in their accounts, so ValueLens does not paint it red."
                ),
                figure="",
                chart=None,
                table=None,
            )
        )
    if re_b is not None:
        blocks.append(
            _block(
                ident="retained",
                title="Retained earnings growth",
                band_label=re_b.label,
                color=re_b.color,
                headline=f"{re_b.label} retained earnings growth",
                explanation=(
                    "Retained earnings are profits that were not paid out. Growth here is the compound change "
                    "from the oldest stored year to the latest. It rises when the company earns more than it "
                    "distributes, and it falls when dividends and losses consume the surplus. Heavy buybacks "
                    "can also shrink the surplus even when the business is profitable, so read this next to "
                    "the buyback block."
                ),
                figure=(
                    f"Retained earnings compounded at {_fmt_pct(re_cagr)} a year."
                    if re_cagr is not None
                    else f"{name} does not have a usable retained-earnings growth rate."
                ),
                chart=_chart(
                    views,
                    [
                        {"name": "Retained earnings", "type": "bar", "format": "figure", "values": _values(views, "retained_earnings")},
                        {"name": "Growth", "type": "line", "format": "percent", "values": _values(views, "re_growth")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Retained earnings", "format": "figure", "values": _values(views, "retained_earnings"), "colors": []},
                        {"label": "Growth", "format": "percent", "values": _values(views, "re_growth"), "colors": _colors("re_growth", _values(views, "re_growth"))},
                    ],
                ),
            )
        )
    return blocks


def _moat_blocks(name, views, is_financial, advantage_b, pricing_b, capex_b, note):
    blocks = []
    if advantage_b is not None:
        blocks.append(
            _block(
                ident="advantage",
                title="Competitive advantage",
                band_label=advantage_b.label,
                color=advantage_b.color,
                headline=f"{advantage_b.label} competitive advantage, measured by net margin",
                explanation=(
                    "Net margin is net income divided by revenue, averaged over the stored years. A wide, "
                    "steady margin is treated as evidence that customers pay more than the full cost of the "
                    "product. The score is trimmed when the margin jumps around, and nudged up when it stays "
                    "tight and positive. For a financial company this is a profit margin, not a product moat "
                    "in the usual sense."
                ),
                figure=f"{name}'s average net margin is {_fmt_pct(advantage_b.raw)}.",
                chart=_chart(
                    views,
                    [
                        {"name": "Revenue", "type": "bar", "format": "figure", "values": _values(views, "revenue")},
                        {"name": "Net income", "type": "bar", "format": "figure", "values": _values(views, "net_income")},
                        {"name": "Net margin", "type": "line", "format": "percent", "values": _values(views, "net_margin")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Revenue", "format": "figure", "values": _values(views, "revenue"), "colors": []},
                        {"label": "Net income", "format": "figure", "values": _values(views, "net_income"), "colors": []},
                        {"label": "Net margin", "format": "percent", "values": _values(views, "net_margin"), "colors": _colors("net_margin", _values(views, "net_margin"))},
                    ],
                ),
            )
        )
    if pricing_b is not None:
        blocks.append(
            _block(
                ident="pricing",
                title="Pricing power",
                band_label=pricing_b.label,
                color=pricing_b.color,
                headline=f"{pricing_b.label} pricing power, measured by gross margin",
                explanation=(
                    "Gross margin is gross profit divided by revenue. It shows what is left after the direct "
                    "cost of the goods, before headquarters, research, and interest. A high and steady gross "
                    "margin is read as pricing power: the company is not forced to hand every cost increase "
                    "to the customer."
                ),
                figure=f"{name}'s average gross margin is {_fmt_pct(pricing_b.raw)}.",
                chart=_chart(
                    views,
                    [
                        {"name": "Revenue", "type": "bar", "format": "figure", "values": _values(views, "revenue")},
                        {"name": "Gross profit", "type": "bar", "format": "figure", "values": _values(views, "gross_profit")},
                        {"name": "Gross margin", "type": "line", "format": "percent", "values": _values(views, "gross_margin")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Revenue", "format": "figure", "values": _values(views, "revenue"), "colors": []},
                        {"label": "Gross profit", "format": "figure", "values": _values(views, "gross_profit"), "colors": []},
                        {"label": "Gross margin", "format": "percent", "values": _values(views, "gross_margin"), "colors": _colors("gross_margin", _values(views, "gross_margin"))},
                    ],
                ),
            )
        )
    if capex_b is not None:
        blocks.append(
            _block(
                ident="capex",
                title="Capital intensity",
                band_label=capex_b.label,
                color=capex_b.color,
                headline=f"{capex_b.label} capital intensity",
                explanation=(
                    "Capital intensity is capital spending divided by net income. Lower is better: the company "
                    "does not have to reinvest most of its profit just to stay in place. The score uses the "
                    "median of the years that had positive net income, so one loss-making year does not explode "
                    "the ratio. Spending above profit scores as high intensity."
                ),
                figure=f"Median capex was {_fmt_pct(capex_b.raw)} of net income.",
                chart=_chart(
                    views,
                    [
                        {"name": "Capex", "type": "bar", "format": "figure", "values": _values(views, "capex")},
                        {"name": "Net income", "type": "bar", "format": "figure", "values": _values(views, "net_income")},
                        {"name": "Capex / income", "type": "line", "format": "percent", "values": _values(views, "capex_ratio")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Capex", "format": "figure", "values": _values(views, "capex"), "colors": []},
                        {"label": "Net income", "format": "figure", "values": _values(views, "net_income"), "colors": []},
                        {"label": "Capex / net income", "format": "percent", "values": _values(views, "capex_ratio"), "colors": _colors("capex", _values(views, "capex_ratio"))},
                    ],
                ),
            )
        )
    return blocks


def _shareholder_blocks(name, views, dividend_b, buyback_b, dividend_years, window, share_reduction, note):
    blocks = []
    if dividend_b is not None:
        label = dividend_b.label
        headline = (
            "No dividend history in the stored years"
            if label == "No Dividend History"
            else f"Dividends paid in {dividend_years} of the last {window} years"
        )
        blocks.append(
            _block(
                ident="dividends",
                title="Dividend history",
                band_label=label,
                color=dividend_b.color,
                headline=headline,
                explanation=(
                    "The dividend block counts years with a cash dividend and shows the dividend per share "
                    "next to the year-end price. A long streak matters more than a single high yield. Yield "
                    "uses that year's dividend per share and that year's closing price, so it is not today's yield."
                ),
                figure=(
                    f"{name} paid a dividend in {dividend_years} of {window} years."
                    if dividend_years
                    else f"{name} has no dividend in the stored years."
                ),
                chart=_chart(
                    views,
                    [
                        {"name": "Dividend per share", "type": "bar", "format": "price", "values": _values(views, "dps")},
                        {"name": "Yield", "type": "line", "format": "percent", "values": _values(views, "dividend_yield")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Dividends paid", "format": "figure", "values": _values(views, "dividends"), "colors": _colors("dividend_paid", _values(views, "dividends"))},
                        {"label": "Dividend per share", "format": "price", "values": _values(views, "dps"), "colors": []},
                        {"label": "Year-end price", "format": "price", "values": _values(views, "price_year_end"), "colors": []},
                        {"label": "Yield", "format": "percent", "values": _values(views, "dividend_yield"), "colors": []},
                    ],
                ),
            )
        )
    if buyback_b is not None:
        blocks.append(
            _block(
                ident="buybacks",
                title="Stock buybacks",
                band_label=buyback_b.label,
                color=buyback_b.color,
                headline=_buyback_headline(share_reduction),
                explanation=(
                    "Buybacks are measured by the change in shares outstanding from the oldest stored year "
                    "to the latest, not by the cash line alone. A falling share count raises the claim of "
                    "each remaining share on the business. A rising count is dilution. Year-by-year changes "
                    "are in the table; the verdict uses the full span."
                ),
                figure=_buyback_figure(name, share_reduction),
                chart=_chart(
                    views,
                    [
                        {"name": "Shares", "type": "bar", "format": "shares", "values": _values(views, "shares")},
                        {"name": "Bought back", "type": "line", "format": "percent", "values": _values(views, "buyback_pct")},
                    ],
                ),
                table=_table(
                    note,
                    views,
                    [
                        {"label": "Shares outstanding", "format": "shares", "values": _values(views, "shares"), "colors": []},
                        {"label": "Change", "format": "percent", "values": _values(views, "buyback_pct"), "colors": _colors("buyback", _values(views, "buyback_pct"))},
                        {"label": "Cash spent on buybacks", "format": "figure", "values": _values(views, "buybacks"), "colors": []},
                    ],
                ),
            )
        )
    return blocks


def _buyback_headline(reduction: float | None) -> str:
    if reduction is None:
        return "Share count could not be compared"
    if reduction >= 0.03:
        return f"Share count fell by {reduction * 100:.1f}% over the stored years"
    if reduction >= 0:
        return "Share count was roughly flat"
    return f"Share count rose by {abs(reduction) * 100:.1f}% over the stored years"


def _buyback_figure(name: str, reduction: float | None) -> str:
    if reduction is None:
        return ""
    if reduction >= 0:
        return f"{name} reduced the share count by {reduction * 100:.1f}%."
    return f"{name} increased the share count by {abs(reduction) * 100:.1f}%."


def _ratio_cards(pe, ps, pb, eps, cash_roic, cash_ratio, dps, dividend_yield, avg_volume, shares, market_cap, currency="USD") -> list[dict]:
    def card(label, display, color, hint):
        return {"label": label, "display": display, "color": color, "hint": hint}

    def pe_color(value):
        if value is None:
            return "neutral"
        if value < 0:
            return "red"
        if value < 15:
            return "green"
        if value <= 25:
            return "orange"
        return "red"

    def ps_color(value):
        if value is None:
            return "neutral"
        if value < 2:
            return "green"
        if value <= 6:
            return "orange"
        return "red"

    def pb_color(value):
        if value is None:
            return "neutral"
        if value < 3:
            return "green"
        if value <= 8:
            return "orange"
        return "red"

    def num(value, digits=2):
        if value is None:
            return "—"
        return f"{value:,.{digits}f}"

    roic_band = cash_roic_band(cash_roic)
    cash_color = "neutral"
    if cash_ratio is not None:
        cash_color = "green" if cash_ratio >= 1 else "orange" if cash_ratio >= 0.5 else "red"
    yield_color = "neutral"
    if dividend_yield is not None:
        yield_color = "green" if dividend_yield >= 0.02 else "orange" if dividend_yield > 0 else "neutral"
    return [
        card("P/E", num(pe, 1), pe_color(pe), "Price divided by the latest fiscal year's earnings per share."),
        card("P/S", num(ps, 2), ps_color(ps), "Price divided by latest revenue per share."),
        card("P/B", num(pb, 2), pb_color(pb), "Price divided by latest equity per share."),
        card("EPS", num(eps, 2), "neutral", "Latest fiscal-year earnings per share."),
        card(
            "Cash ROIC",
            _fmt_pct(cash_roic) if cash_roic is not None else "—",
            roic_band.color if roic_band else "neutral",
            "Five-year average free cash flow / invested capital.",
        ),
        card(
            "Cash ratio",
            num(cash_ratio, 2),
            cash_color,
            "Cash divided by current liabilities.",
        ),
        card(
            "Dividend",
            "—" if dps is None else f"{dps:,.2f} / {_fmt_pct(dividend_yield)}",
            yield_color,
            "Annual dividend per share and yield at the current price.",
        ),
        card("Avg. volume", "—" if not avg_volume else _compact_shares(avg_volume), "neutral", "Average daily volume."),
        card("Shares", "—" if not shares else _compact_shares(shares), "neutral", "Shares used to turn totals into per-share values."),
        card("Market cap", "—" if not market_cap else _compact_money(market_cap, currency), "neutral", "Price times shares, in the trading currency."),
    ]


def _compact_shares(value: float) -> str:
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    if absolute >= 1e12:
        return f"{sign}{absolute / 1e12:.2f}T"
    if absolute >= 1e9:
        return f"{sign}{absolute / 1e9:.2f}B"
    if absolute >= 1e6:
        return f"{sign}{absolute / 1e6:.2f}M"
    return f"{sign}{absolute:,.0f}"


_MONEY_PREFIX = {
    "USD": "$",
    "CAD": "C$",
    "GBP": "£",
    "EUR": "€",
    "CHF": "CHF ",
    "JPY": "¥",
    "HKD": "HK$",
    "INR": "₹",
    "AUD": "A$",
    "BRL": "R$",
    "MXN": "MX$",
    "SEK": "kr ",
    "DKK": "kr ",
    "NOK": "kr ",
    "KRW": "₩",
    "SGD": "S$",
    "TWD": "NT$",
    "CNY": "CN¥",
}


def _compact_money(value: float, currency: str = "USD") -> str:
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    if absolute >= 1e12:
        body = f"{absolute / 1e12:.2f}T"
    elif absolute >= 1e9:
        body = f"{absolute / 1e9:.2f}B"
    elif absolute >= 1e6:
        body = f"{absolute / 1e6:.2f}M"
    else:
        body = f"{absolute:,.0f}"
    if currency in {"GBp", "GBX"}:
        return f"{sign}{body}p"
    return f"{sign}{_MONEY_PREFIX.get(currency, '')}{body}"


def _statements(views: list[YearView], note: str) -> dict:
    def pack(rows: list[tuple[str, str, str]]) -> dict:
        return _table(
            note,
            views,
            [{"label": label, "format": fmt, "values": _values(views, field), "colors": []} for label, field, fmt in rows],
        )

    return {
        "income": pack(
            [
                ("Revenue", "revenue", "figure"),
                ("Gross profit", "gross_profit", "figure"),
                ("EBIT", "ebit", "figure"),
                ("SG&A", "sga", "figure"),
                ("R&D", "rnd", "figure"),
                ("Net income", "net_income", "figure"),
                ("EPS", "eps", "price"),
            ]
        ),
        "balance": pack(
            [
                ("Cash", "cash", "figure"),
                ("Current assets", "current_assets", "figure"),
                ("Total assets", "total_assets", "figure"),
                ("Current liabilities", "current_liabilities", "figure"),
                ("Total liabilities", "total_liabilities", "figure"),
                ("Total debt", "total_debt", "figure"),
                ("Equity", "equity", "figure"),
                ("Retained earnings", "retained_earnings", "figure"),
                ("Net PPE", "ppe", "figure"),
            ]
        ),
        "cashflow": pack(
            [
                ("Operating cash flow", "operating_cf", "figure"),
                ("Capex", "capex", "figure"),
                ("Free cash flow", "fcf", "figure"),
                ("Dividends", "dividends", "figure"),
                ("Buybacks", "buybacks", "figure"),
            ]
        ),
    }


def iso(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()
