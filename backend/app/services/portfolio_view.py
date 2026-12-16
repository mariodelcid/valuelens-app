"""Portfolio and watchlist payloads."""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import Company, Holding, PriceDaily, Transaction, User, WatchlistItem
from app.services.portfolio_math import replay, total_pnl, total_return_pct
from app.services.queries import card
from app.services.store import fx_table
from app.valuation.metrics import balance_label

BENCHMARKS = ("SPY", "DIA", "QQQ")


def _usd(amount: float | None, currency: str | None, rates: dict[str, float]) -> float | None:
    if amount is None:
        return None
    rate = rates.get(currency or "USD")
    if rate is None:
        return None
    return amount * rate


def watchlist_payload(db: Session, user: User) -> dict:
    rows = (
        db.query(WatchlistItem, Company)
        .join(Company, Company.id == WatchlistItem.company_id)
        .filter(WatchlistItem.user_id == user.id)
        .all()
    )
    items = []
    for _item, company in rows:
        items.append({**card(company, company.valuation, company.quote), "added_at": _item.added_at.isoformat()})
    items.sort(key=lambda row: row["symbol"])
    return {"items": items}


def portfolio_payload(db: Session, user: User) -> dict:
    holdings = db.query(Holding).filter(Holding.user_id == user.id).all()
    trades = db.query(Transaction).filter(Transaction.user_id == user.id).all()
    rates = fx_table(db)
    grouped: dict[int, list[Transaction]] = defaultdict(list)
    for trade in trades:
        grouped[trade.company_id].append(trade)
    ids = {row.company_id for row in holdings} | set(grouped)
    companies = (
        {row.id: row for row in db.query(Company).filter(Company.id.in_(ids)).all()} if ids else {}
    )
    pie = {"undervalued": 0, "slightly_undervalued": 0, "fair": 0, "overvalued": 0}
    weighted: list[tuple[float, float]] = []
    equal: list[float] = []
    market_usd = 0.0
    prev_usd = 0.0
    invested_usd = 0.0
    pnl_usd = 0.0
    rows = []
    for company_id, company in sorted(companies.items(), key=lambda pair: pair[1].symbol):
        position = replay(grouped.get(company_id, []))
        quote = company.quote
        valuation = company.valuation
        price = quote.price if quote else None
        prev = quote.prev_close if quote else None
        currency = company.currency or "USD"
        market_value = position.shares * price if price is not None else None
        day_pnl = position.shares * (price - prev) if price is not None and prev is not None else None
        pnl = total_pnl(position, price)
        ret = total_return_pct(position, price)
        value_usd = _usd(market_value, currency, rates)
        cost_usd = _usd(position.cost, currency, rates)
        invested = _usd(position.invested, currency, rates)
        pnl_converted = _usd(pnl, currency, rates)
        prev_value = position.shares * prev if prev is not None else None
        prev_converted = _usd(prev_value, currency, rates)
        if value_usd is not None and position.shares > 0:
            market_usd += value_usd
        if prev_converted is not None and position.shares > 0:
            prev_usd += prev_converted
        if invested is not None and position.shares >= 0:
            invested_usd += invested
        if pnl_converted is not None and position.invested > 0:
            pnl_usd += pnl_converted
        if valuation and valuation.grade is not None:
            if value_usd and position.shares > 0:
                weighted.append((valuation.grade, value_usd))
            else:
                equal.append(valuation.grade)
        if valuation and valuation.verdict in pie:
            pie[valuation.verdict] += 1
        base = card(company, valuation, quote)
        base.update(
            {
                "shares_held": position.shares,
                "average_cost": (position.cost / position.shares) if position.shares else None,
                "cost_basis": position.cost,
                "market_value": market_value,
                "market_value_usd": value_usd,
                "day_pnl": day_pnl,
                "total_pnl": pnl,
                "total_return_pct": ret,
                "balance_label": balance_label(valuation.balance_score) if valuation else "n/a",
                "management_score": valuation.management_score if valuation else None,
                "financial_strength_score": valuation.financial_strength_score if valuation else None,
                "moat_score": valuation.moat_score if valuation else None,
                "business_years": valuation.business_years if valuation else None,
                "cash_roic": valuation.cash_roic if valuation else None,
                "roe": valuation.roe if valuation else None,
                "net_margin": valuation.net_margin if valuation else None,
                "gross_margin": valuation.gross_margin if valuation else None,
                "capex_ratio": valuation.capex_ratio if valuation else None,
            }
        )
        rows.append(base)
    if weighted:
        weight = sum(item[1] for item in weighted)
        grade = sum(score * item_weight for score, item_weight in weighted) / weight if weight else None
    elif equal:
        grade = sum(equal) / len(equal)
    else:
        grade = None
    day_pnl_usd = market_usd - prev_usd if market_usd and prev_usd else None
    day_pct = day_pnl_usd / prev_usd * 100 if day_pnl_usd is not None and prev_usd else None
    total_pct = pnl_usd / invested_usd * 100 if invested_usd else None
    return {
        "grade": grade,
        "market_value_usd": market_usd or None,
        "cost_basis_usd": invested_usd or None,
        "day_pnl_usd": day_pnl_usd,
        "day_pct": day_pct,
        "total_pnl_usd": pnl_usd if invested_usd else None,
        "total_return_pct": total_pct,
        "currency_note": "Dollar totals use the latest stored exchange rates, not the rate on the trade date.",
        "pie": pie,
        "holdings": rows,
        "transactions": [
            {
                "id": trade.id,
                "symbol": companies[trade.company_id].symbol if trade.company_id in companies else "",
                "date": trade.trade_date.isoformat(),
                "type": trade.type,
                "shares": trade.shares,
                "price": trade.price,
                "fees": trade.fees,
                "currency": companies[trade.company_id].currency if trade.company_id in companies else "",
            }
            for trade in sorted(trades, key=lambda item: (item.trade_date, item.id), reverse=True)
        ],
        "performance": _performance(db, trades, companies, rates),
    }


def _performance(db: Session, trades: list[Transaction], companies: dict[int, Company], rates: dict[str, float]) -> dict:
    empty = {"benchmarks": list(BENCHMARKS), "series": []}
    if not trades:
        return empty
    symbols = {companies[trade.company_id].symbol for trade in trades if trade.company_id in companies}
    start = min(trade.trade_date for trade in trades)
    wanted = set(symbols) | set(BENCHMARKS)
    price_rows = (
        db.query(PriceDaily, Company.symbol, Company.currency)
        .join(Company, Company.id == PriceDaily.company_id)
        .filter(Company.symbol.in_(wanted), PriceDaily.trade_date >= start - timedelta(days=10))
        .all()
    )
    series: dict[str, dict] = defaultdict(dict)
    currencies = {company.symbol: company.currency or "USD" for company in companies.values()}
    for bar, symbol, currency in price_rows:
        series[symbol][bar.trade_date] = bar.adj_close
        currencies[symbol] = currency or currencies.get(symbol) or "USD"
    if not any(series.get(symbol) for symbol in symbols):
        return empty
    changes = []
    for trade in trades:
        company = companies.get(trade.company_id)
        if company is None:
            continue
        delta = trade.shares if trade.type == "buy" else -trade.shares if trade.type == "sell" else 0
        if delta:
            changes.append((trade.trade_date, company.symbol, delta))
    changes.sort()
    days = sorted({day for symbol in symbols for day in series.get(symbol, {}) if day >= start})
    if not days:
        return empty
    qty: dict[str, float] = defaultdict(float)
    last: dict[str, float] = {}
    pointer = 0
    emitted = []
    for index, day in enumerate(days):
        while pointer < len(changes) and changes[pointer][0] <= day:
            _, symbol, delta = changes[pointer]
            qty[symbol] += delta
            pointer += 1
        for symbol in wanted:
            price = series.get(symbol, {}).get(day)
            if price is not None:
                last[symbol] = price
        if index % 5 != 0 and index != len(days) - 1:
            continue
        total = 0.0
        held = False
        for symbol, shares in qty.items():
            if shares <= 0 or symbol not in last:
                continue
            rate = rates.get(currencies.get(symbol) or "USD")
            if not rate:
                continue
            total += shares * last[symbol] * rate
            held = True
        if held and total > 0:
            emitted.append((day, total, {name: last.get(name) for name in BENCHMARKS}))
    if not emitted:
        return empty
    bases = {name: None for name in BENCHMARKS}
    for _day, _total, marks in emitted:
        for name in BENCHMARKS:
            if bases[name] is None and marks.get(name):
                bases[name] = marks[name]
    base_total = emitted[0][1]
    points = []
    for day, total, marks in emitted:
        point = {"date": day.isoformat(), "portfolio": total / base_total * 100}
        for name in BENCHMARKS:
            mark = marks.get(name)
            base = bases.get(name)
            if mark and base:
                point[name] = mark / base * 100
        points.append(point)
    return {"benchmarks": list(BENCHMARKS), "series": points}
