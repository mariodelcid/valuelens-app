"""Write snapshots and seed rows into the database."""

from __future__ import annotations

import logging
from datetime import date

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.data.provider import PriceBar, Snapshot
from app.data.symbols import classify_listing
from app.models import (
    AnnualStatement,
    Company,
    FxRate,
    NewsItem,
    PriceDaily,
    Quote,
    Transaction,
    User,
    Valuation,
    utcnow,
)
from app.seed.universe import BENCHMARKS, load_seed
from app.services.analysis import build_analysis, looks_financial

log = logging.getLogger("valuelens.store")

ANNUAL_FIELDS = (
    "fiscal_year",
    "period_end",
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
    "shares",
    "price_year_end",
)

_VALUATION_COLUMNS = {column.name for column in Valuation.__table__.columns}


def find_company(db: Session, symbol: str) -> Company | None:
    from app.data.symbols import symbol_variants

    for variant in symbol_variants(symbol):
        row = db.query(Company).filter(Company.symbol == variant).one_or_none()
        if row is not None:
            return row
    return None


def ensure_universe(db: Session) -> int:
    existing = {symbol for (symbol,) in db.query(Company.symbol).all()}
    added = 0
    for item in load_seed():
        if item["symbol"] in existing:
            continue
        db.add(
            Company(
                symbol=item["symbol"],
                name=item["name"],
                exchange=item["exchange"],
                region=item["region"],
                sector=item["sector"],
                is_benchmark=item["benchmark"],
                currency="USD",
                financial_currency="USD",
            )
        )
        added += 1
    return added


def ensure_demo_user(db: Session, email: str, password_hash: str) -> User:
    user = db.query(User).filter(User.email == email.lower()).one_or_none()
    if user is not None:
        return user
    user = User(email=email.lower(), password_hash=password_hash)
    db.add(user)
    db.flush()
    return user


DEMO_TRADES = (
    ("AAPL", date(2024, 6, 3), 10, 190.0),
    ("NESN.SW", date(2024, 6, 3), 15, 95.0),
    ("7203.T", date(2024, 6, 3), 100, 3000.0),
    ("RELIANCE.NS", date(2024, 6, 3), 20, 1400.0),
)


def ensure_demo_portfolio(db: Session, email: str) -> None:
    user = db.query(User).filter(User.email == email.lower()).one_or_none()
    if user is None:
        return
    already = db.query(Transaction).filter(Transaction.user_id == user.id).count()
    if already:
        return
    from app.models import Holding

    for symbol, trade_date, shares, price in DEMO_TRADES:
        company = db.query(Company).filter(Company.symbol == symbol).one_or_none()
        if company is None or company.valuation is None:
            continue
        db.add(Holding(user_id=user.id, company_id=company.id))
        db.add(
            Transaction(
                user_id=user.id,
                company_id=company.id,
                trade_date=trade_date,
                type="buy",
                shares=shares,
                price=price,
                fees=0,
            )
        )


def save_fx(db: Session, rates: dict[str, float]) -> None:
    now = utcnow()
    for currency, rate in {**rates, "USD": 1.0}.items():
        row = db.get(FxRate, currency)
        if row is None:
            db.add(FxRate(currency=currency, usd_per_unit=rate, as_of=now))
        else:
            row.usd_per_unit = rate
            row.as_of = now


def fx_table(db: Session) -> dict[str, float]:
    rates = {row.currency: row.usd_per_unit for row in db.query(FxRate).all()}
    rates["USD"] = 1.0
    return rates


def currency_rate(financial: str | None, trading: str | None, rates: dict[str, float]) -> float:
    if not financial or not trading or financial == trading:
        return 1.0
    src = rates.get(financial)
    dst = rates.get(trading)
    if not src or not dst:
        return 1.0
    return src / dst


def attach_year_end_prices(annuals: list, bars: list[PriceBar]) -> None:
    """Unadjusted closes, so historical share counts stay consistent with the price."""
    if not annuals or not bars:
        return
    ordered = sorted(bars, key=lambda bar: bar.trade_date)
    cursor = 0
    last: PriceBar | None = None
    for annual in sorted(annuals, key=lambda row: row.period_end):
        while cursor < len(ordered) and ordered[cursor].trade_date <= annual.period_end:
            last = ordered[cursor]
            cursor += 1
        if last is not None and 0 <= (annual.period_end - last.trade_date).days <= 15:
            annual.price_year_end = last.close


def write_valuation(db: Session, company: Company, analysis: dict) -> None:
    row = company.valuation
    if row is None:
        row = Valuation(company_id=company.id)
        db.add(row)
        company.valuation = row
    for key, value in analysis["valuation"].items():
        if key in _VALUATION_COLUMNS and key != "company_id":
            setattr(row, key, value)
    row.as_of = utcnow()


def persist_snapshot(
    db: Session,
    snap: Snapshot,
    bars: list[PriceBar],
    rates: dict[str, float],
    *,
    replace_statements: bool,
) -> Company:
    company = find_company(db, snap.symbol)
    exchange, region = classify_listing(snap.symbol, snap.exchange_code)
    if company is None:
        company = Company(
            symbol=snap.symbol.upper(),
            name=snap.name or snap.symbol.upper(),
            exchange=exchange,
            region=region,
        )
        db.add(company)
        db.flush()
    if snap.name:
        company.name = snap.name
    if snap.sector:
        company.sector = snap.sector
    if snap.industry:
        company.industry = snap.industry
    if snap.country:
        company.country = snap.country
    if snap.description:
        company.description = snap.description
    if snap.currency:
        company.currency = snap.currency
    if snap.financial_currency:
        company.financial_currency = snap.financial_currency
    if snap.shares:
        company.shares = snap.shares
    if snap.cik:
        company.cik = snap.cik
    if not company.exchange:
        company.exchange = exchange
    if not company.region:
        company.region = region
    if company.symbol in BENCHMARKS:
        company.is_benchmark = True
    company.is_financial = looks_financial(company.sector, company.industry)
    company.updated_at = utcnow()
    db.flush()

    quote = company.quote
    if quote is None:
        quote = Quote(company_id=company.id)
        db.add(quote)
        company.quote = quote
    if snap.price is not None:
        quote.price = snap.price
    if snap.prev_close is not None:
        quote.prev_close = snap.prev_close
    if quote.price is not None and quote.prev_close:
        quote.change = quote.price - quote.prev_close
        quote.change_pct = quote.change / quote.prev_close * 100 if quote.prev_close else None
    if snap.market_cap is not None:
        quote.market_cap = snap.market_cap
        per_usd = rates.get(company.currency or "USD")
        quote.market_cap_usd = snap.market_cap * per_usd if per_usd else None
    if snap.avg_volume is not None:
        quote.avg_volume = snap.avg_volume
    if snap.dividend_rate is not None:
        quote.dividend_rate = snap.dividend_rate
    if snap.trailing_pe is not None:
        quote.trailing_pe = snap.trailing_pe
    if snap.week52_high is not None:
        quote.week52_high = snap.week52_high
    if snap.week52_low is not None:
        quote.week52_low = snap.week52_low
    quote.as_of = utcnow()

    if bars:
        db.query(PriceDaily).filter(PriceDaily.company_id == company.id).delete()
        db.flush()
        payload = [
            {
                "company_id": company.id,
                "trade_date": bar.trade_date,
                "close": bar.close,
                "adj_close": bar.adj_close,
                "volume": bar.volume,
            }
            for bar in bars
        ]
        for start in range(0, len(payload), 400):
            db.execute(insert(PriceDaily), payload[start : start + 400])

    annual_rows: list = list(snap.annuals)
    if replace_statements and snap.annuals:
        if snap.annuals:
            company.fiscal_year_end_month = snap.annuals[-1].period_end.month
        db.query(AnnualStatement).filter(AnnualStatement.company_id == company.id).delete()
        db.flush()
        for raw in snap.annuals:
            values = {field: getattr(raw, field) for field in ANNUAL_FIELDS}
            values["company_id"] = company.id
            db.add(AnnualStatement(**values))
    elif not annual_rows:
        annual_rows = (
            db.query(AnnualStatement)
            .filter(AnnualStatement.company_id == company.id)
            .order_by(AnnualStatement.period_end)
            .all()
        )

    if snap.news:
        db.query(NewsItem).filter(NewsItem.company_id == company.id).delete()
        for item in snap.news:
            db.add(
                NewsItem(
                    company_id=company.id,
                    title=item.title,
                    url=item.url,
                    source=item.source,
                    published_at=item.published_at,
                )
            )

    if company.is_benchmark or not annual_rows:
        return company

    rate = currency_rate(company.financial_currency, company.currency, rates)
    analysis = build_analysis(
        symbol=company.symbol,
        name=company.name,
        annuals=annual_rows,
        price=quote.price,
        shares=company.shares,
        is_financial=company.is_financial,
        currency=company.currency or "USD",
        currency_rate=rate,
        market_cap=quote.market_cap,
        market_cap_usd=quote.market_cap_usd,
        avg_volume=quote.avg_volume,
        dividend_rate=quote.dividend_rate,
        trailing_pe=quote.trailing_pe,
    )
    write_valuation(db, company, analysis)
    return company
