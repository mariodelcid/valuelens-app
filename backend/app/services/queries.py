"""Read models for the homepage, screener, and stock report."""

from __future__ import annotations

import csv
import io
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Company, NewsItem, Quote, Valuation
from app.services.analysis import LARGE_CAP_USD, build_analysis, cap_class
from app.services.store import currency_rate
from app.valuation.metrics import balance_label

REGION_ORDER = (
    "All",
    "United States",
    "Canada",
    "United Kingdom",
    "Europe",
    "Japan",
    "Hong Kong",
    "India",
    "Australia",
    "Latin America",
    "South Korea",
    "Singapore",
    "Taiwan",
    "Other",
)

SORTS = {
    "grade": Valuation.grade,
    "margin": Valuation.primary_margin,
    "diff": Valuation.diff_pct,
    "symbol": Company.symbol,
    "name": Company.name,
    "market_cap": Quote.market_cap_usd,
    "growth_margin": Valuation.growth_margin,
    "stability_margin": Valuation.stability_margin,
    "cash_roic": Valuation.cash_roic,
    "roe": Valuation.roe,
    "balance": Valuation.balance_score,
    "business_years": Valuation.business_years,
    "net_margin": Valuation.net_margin,
    "gross_margin": Valuation.gross_margin,
    "re_growth": Valuation.re_growth,
    "capex_ratio": Valuation.capex_ratio,
    "dividend_years": Valuation.dividend_years,
    "buyback": Valuation.buyback_pct,
    "moat": Valuation.moat_score,
}


def card(company: Company, valuation: Valuation | None, quote: Quote | None) -> dict:
    return {
        "symbol": company.symbol,
        "name": company.name,
        "exchange": company.exchange,
        "region": company.region,
        "sector": company.sector,
        "industry": company.industry,
        "currency": company.currency,
        "price": quote.price if quote else None,
        "change_pct": quote.change_pct if quote else None,
        "fair_value": valuation.primary_fair_value if valuation else None,
        "diff_pct": valuation.diff_pct if valuation else None,
        "verdict": valuation.verdict if valuation else None,
        "verdict_label": valuation.verdict_label if valuation else None,
        "color": valuation.color if valuation else None,
        "grade": valuation.grade if valuation else None,
        "primary_method": valuation.primary_method if valuation else None,
        "market_cap": quote.market_cap if quote else None,
        "market_cap_usd": quote.market_cap_usd if quote else None,
        "cap_class": cap_class(quote.market_cap_usd) if quote and quote.market_cap_usd else None,
        "growth_margin": valuation.growth_margin if valuation else None,
        "stability_margin": valuation.stability_margin if valuation else None,
        "stability_price": valuation.stability_price if valuation else None,
        "nca_price": valuation.nca_price if valuation else None,
        "book_price": valuation.book_price if valuation else None,
        "cash_roic": valuation.cash_roic if valuation else None,
        "roe": valuation.roe if valuation else None,
        "balance_score": valuation.balance_score if valuation else None,
        "balance_label": balance_label(valuation.balance_score) if valuation else "n/a",
        "dividend_years": valuation.dividend_years if valuation else None,
        "business_years": valuation.business_years if valuation else None,
        "gross_margin": valuation.gross_margin if valuation else None,
        "net_margin": valuation.net_margin if valuation else None,
        "re_growth": valuation.re_growth if valuation else None,
        "capex_ratio": valuation.capex_ratio if valuation else None,
        "buyback_pct": valuation.buyback_pct if valuation else None,
        "moat_score": valuation.moat_score if valuation else None,
        "limited_history": valuation.limited_history if valuation else True,
        "reverse_growth": valuation.reverse_growth if valuation else None,
    }


def _valued_query(db: Session):
    return (
        db.query(Company, Valuation, Quote)
        .join(Valuation, Valuation.company_id == Company.id)
        .join(Quote, Quote.company_id == Company.id)
        .filter(Company.is_benchmark.is_(False))
        .filter(Valuation.primary_fair_value.isnot(None))
        .filter(Quote.price.isnot(None))
    )


def home(db: Session, region: str | None) -> dict:
    present = {
        name
        for (name,) in db.query(Company.region)
        .filter(Company.is_benchmark.is_(False), Company.region != "")
        .distinct()
    }
    regions = [name for name in REGION_ORDER if name == "All" or name in present]
    for name in sorted(present):
        if name not in regions:
            regions.append(name)
    query = _valued_query(db)
    if region and region != "All":
        query = query.filter(Company.region == region)
    rows = query.all()
    large = [row for row in rows if (row[2].market_cap_usd or 0) >= LARGE_CAP_USD]
    pool = large if len(large) >= 3 else rows

    def margin_key(row, reverse_missing: float) -> float:
        value = row[1].primary_margin
        return reverse_missing if value is None else value

    undervalued = sorted(pool, key=lambda row: margin_key(row, -1e9), reverse=True)[:8]
    overvalued = sorted(pool, key=lambda row: margin_key(row, 1e9))[:8]
    moat_rows = [row for row in rows if row[1].moat_score is not None]
    moat = sorted(moat_rows, key=lambda row: row[1].moat_score or 0, reverse=True)[:8]
    companies = db.query(Company).filter(Company.is_benchmark.is_(False)).count()
    valued = (
        db.query(Valuation)
        .join(Company, Company.id == Valuation.company_id)
        .filter(Company.is_benchmark.is_(False), Valuation.primary_fair_value.isnot(None))
        .count()
    )
    latest = db.query(Valuation.as_of).order_by(Valuation.as_of.desc()).first()
    return {
        "region": region or "All",
        "regions": regions,
        "counts": {"companies": companies, "valued": valued},
        "as_of": latest[0].isoformat() if latest and latest[0] else None,
        "undervalued": [card(*row) for row in undervalued],
        "overvalued": [card(*row) for row in overvalued],
        "moat": [card(*row) for row in moat],
        "large_cap_only": pool is large and bool(large),
    }


def trending(db: Session, limit: int = 10) -> dict:
    rows = (
        db.query(Company, Quote)
        .join(Quote, Quote.company_id == Company.id)
        .filter(Company.is_benchmark.is_(False), Quote.change_pct.isnot(None), Quote.price.isnot(None))
        .all()
    )
    rows.sort(key=lambda pair: abs(pair[1].change_pct or 0), reverse=True)
    items = [
        {
            "symbol": company.symbol,
            "name": company.name,
            "change_pct": quote.change_pct,
            "price": quote.price,
            "currency": company.currency,
        }
        for company, quote in rows[:limit]
    ]
    return {"items": items}


def filters(db: Session) -> dict:
    def distinct(column):
        values = [
            value
            for (value,) in db.query(column)
            .filter(Company.is_benchmark.is_(False), column.isnot(None), column != "")
            .distinct()
            .all()
        ]
        return sorted(values)

    return {
        "regions": distinct(Company.region),
        "exchanges": distinct(Company.exchange),
        "sectors": distinct(Company.sector),
    }


def screener(db: Session, params: dict) -> dict:
    query = _valued_query(db).filter(Valuation.grade.isnot(None))
    region = params.get("region")
    exchange = params.get("exchange")
    sector = params.get("sector")
    if region and region != "All":
        query = query.filter(Company.region == region)
    if exchange and exchange != "All":
        query = query.filter(Company.exchange == exchange)
    if sector and sector != "All":
        query = query.filter(Company.sector == sector)
    numeric = {
        "grade_min": (Valuation.grade, ">="),
        "growth_margin_min": (Valuation.growth_margin, ">="),
        "stability_margin_min": (Valuation.stability_margin, ">="),
        "cash_roic_min": (Valuation.cash_roic, ">="),
        "roe_min": (Valuation.roe, ">="),
        "balance_min": (Valuation.balance_score, ">="),
        "dividend_years_min": (Valuation.dividend_years, ">="),
        "business_years_min": (Valuation.business_years, ">="),
        "gross_margin_min": (Valuation.gross_margin, ">="),
        "net_margin_min": (Valuation.net_margin, ">="),
        "re_growth_min": (Valuation.re_growth, ">="),
        "capex_ratio_max": (Valuation.capex_ratio, "<="),
        "buyback_min": (Valuation.buyback_pct, ">="),
        "market_cap_min": (Quote.market_cap_usd, ">="),
    }
    for name, (column, op) in numeric.items():
        value = params.get(name)
        if value is None:
            continue
        query = query.filter(column >= value) if op == ">=" else query.filter(column <= value)
    sort_name = params.get("sort") or "grade"
    column = SORTS.get(sort_name, Valuation.grade)
    descending = (params.get("direction") or "desc").lower() != "asc"
    query = query.order_by(column.desc() if descending else column.asc(), Company.symbol.asc())
    total = query.count()
    page = max(1, int(params.get("page") or 1))
    page_size = min(100, max(1, int(params.get("page_size") or 50)))
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": [card(*row) for row in rows],
    }


def search_local(db: Session, text: str, limit: int = 8) -> list[dict]:
    term = text.strip()
    if not term:
        return []
    rows = (
        db.query(Company)
        .filter(Company.is_benchmark.is_(False))
        .filter(or_(Company.symbol.ilike(f"{term}%"), Company.name.ilike(f"%{term}%")))
        .limit(40)
        .all()
    )
    needle = term.lower()

    def rank(company: Company) -> tuple:
        symbol = company.symbol.lower()
        if symbol == needle:
            return (0, symbol)
        if symbol.startswith(needle):
            return (1, symbol)
        return (2, company.name.lower())

    rows.sort(key=rank)
    return [
        {
            "symbol": company.symbol,
            "name": company.name,
            "exchange": company.exchange,
            "region": company.region,
            "sector": company.sector,
            "in_universe": True,
        }
        for company in rows[:limit]
    ]


def stock_document(db: Session, company: Company, rates: dict[str, float]) -> dict:
    profile = {
        "symbol": company.symbol,
        "name": company.name,
        "exchange": company.exchange,
        "region": company.region,
        "sector": company.sector,
        "industry": company.industry,
        "currency": company.currency,
        "country": company.country,
        "description": company.description or "",
        "is_financial": company.is_financial,
        "fiscal_year_end_month": company.fiscal_year_end_month,
        "updated_at": company.updated_at.isoformat() if company.updated_at else None,
    }
    annuals = list(company.annuals)
    quote = company.quote
    if not annuals or quote is None or quote.price is None:
        return {
            "pending": True,
            "message": "This listing is in the directory, but its statements have not been cached yet.",
            "company": profile,
        }
    analysis = build_analysis(
        symbol=company.symbol,
        name=company.name,
        annuals=annuals,
        price=quote.price,
        shares=company.shares,
        is_financial=company.is_financial,
        currency=company.currency or "USD",
        currency_rate=currency_rate(company.financial_currency, company.currency, rates),
        market_cap=quote.market_cap,
        market_cap_usd=quote.market_cap_usd,
        avg_volume=quote.avg_volume,
        dividend_rate=quote.dividend_rate,
        trailing_pe=quote.trailing_pe,
    )
    news = (
        db.query(NewsItem)
        .filter(NewsItem.company_id == company.id)
        .order_by(NewsItem.published_at.desc())
        .limit(8)
        .all()
    )
    return {
        "pending": False,
        "company": {
            **profile,
            "shares": analysis["shares"],
            "market_cap": analysis["market_cap"],
            "market_cap_usd": analysis["market_cap_usd"],
            "cap_class": analysis["cap_class"],
        },
        "quote": {
            "price": quote.price,
            "prev_close": quote.prev_close,
            "change": quote.change,
            "change_pct": quote.change_pct,
            "avg_volume": quote.avg_volume,
            "week52_high": quote.week52_high,
            "week52_low": quote.week52_low,
            "as_of": quote.as_of.isoformat() if quote.as_of else None,
            "dividend_rate": analysis["valuation"]["dividend_rate"],
            "dividend_yield": analysis["valuation"]["dividend_yield"],
        },
        "valuation": analysis["valuation"],
        "categories": analysis["categories"],
        "ratios": analysis["ratios"],
        "blocks": analysis["blocks"],
        "statements": analysis["statements"],
        "history_fcf": analysis["history_fcf"],
        "methodology": [
            {"id": note["id"], "title": note["title"], "text": note["text"]}
            for note in analysis["methodology"]
        ],
        "history_note": analysis["history_note"],
        "news": [
            {
                "title": item.title,
                "url": item.url,
                "source": item.source,
                "published_at": item.published_at.isoformat() if isinstance(item.published_at, datetime) else None,
            }
            for item in news
        ],
    }


def statement_csv(document: dict, kind: str) -> str:
    table = document["statements"][kind]
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Line", *[str(year) for year in table["years"]]])
    for row in table["rows"]:
        writer.writerow([row["label"], *["" if value is None else value for value in row["values"]]])
    return buffer.getvalue()
