"""Fetch, cache, and recompute. Safe to run from cron or a one-off command."""

from __future__ import annotations

import logging
import threading
import time

from app.config import settings
from app.data.edgar import fetch_annuals, merge_annuals
from app.data.symbols import classify_listing
from app.data.yfinance_provider import YFinanceProvider
from app.database import session_scope
from app.models import Company, Valuation
from app.seed.universe import BENCHMARKS, CORE_SYMBOLS
from app.services.store import (
    attach_year_end_prices,
    ensure_demo_portfolio,
    ensure_universe,
    fx_table,
    persist_snapshot,
    save_fx,
)

log = logging.getLogger("valuelens.refresh")
_locks: dict[str, threading.Lock] = {}
_lock_guard = threading.Lock()
_recent_failures: dict[str, float] = {}


def _symbol_lock(symbol: str) -> threading.Lock:
    with _lock_guard:
        return _locks.setdefault(symbol, threading.Lock())


def ensure_symbol(db, symbol: str):
    """Cache a symbol on first view. Later views read the database only."""
    from app.data.symbols import normalize_symbol, valid_symbol
    from app.services.store import find_company

    target = normalize_symbol(symbol)
    company = find_company(db, target)
    if not settings.on_demand or not valid_symbol(target):
        return company
    if company is not None and (company.valuation is not None or company.is_benchmark):
        return company
    failed_at = _recent_failures.get(target)
    if failed_at and time.time() - failed_at < 300:
        return company
    with _symbol_lock(target):
        db.rollback()
        company = find_company(db, target)
        if company is not None and company.valuation is not None:
            return company
        result = refresh_symbols([target])
        db.rollback()
        company = find_company(db, target)
        if target not in result["ok"] or company is None or company.valuation is None:
            _recent_failures[target] = time.time()
        return company


def _prepare() -> YFinanceProvider:
    from app.auth import hash_password

    with session_scope() as db:
        added = ensure_universe(db)
        ensure_demo_user_row(db, hash_password)
        log.info("universe ready, %s new companies", added)
    return YFinanceProvider()


def ensure_demo_user_row(db, hash_password) -> None:
    from app.services.store import ensure_demo_user

    ensure_demo_user(db, settings.demo_email, hash_password(settings.demo_password))


def refresh_symbols(
    symbols: list[str],
    *,
    period: str = "10y",
    use_edgar: bool = False,
    quotes_only: bool = False,
) -> dict:
    provider = _prepare()
    ordered = []
    seen = set()
    for symbol in symbols:
        cleaned = symbol.strip().upper()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    rates = provider.fetch_fx_to_usd()
    with session_scope() as db:
        save_fx(db, rates)
    log.info("FX rates stored for %s currencies", len(rates))
    prices: dict = {}
    if not quotes_only:
        prices = provider.fetch_prices_batch(ordered, period=period)
        log.info("price history for %s of %s symbols", len(prices), len(ordered))
    ok: list[str] = []
    failed: list[str] = []
    for index, symbol in enumerate(ordered, start=1):
        try:
            snap = provider.fetch_quote(symbol) if quotes_only else provider.fetch_fundamentals(symbol)
            if snap.error and snap.price is None and not snap.annuals:
                failed.append(symbol)
                log.warning("skip %s (%s/%s): %s", symbol, index, len(ordered), snap.error)
                continue
            if use_edgar and not quotes_only and _wants_edgar(symbol):
                extra = fetch_annuals(symbol, settings.edgar_user_agent, snap.cik)
                if extra:
                    snap.annuals = merge_annuals(snap.annuals, extra)
                    log.info("EDGAR added history for %s (%s years merged)", symbol, len(snap.annuals))
            bars = prices.get(symbol, [])
            attach_year_end_prices(snap.annuals, bars)
            with session_scope() as db:
                fresh_rates = fx_table(db)
                persist_snapshot(
                    db,
                    snap,
                    bars,
                    fresh_rates,
                    replace_statements=not quotes_only and bool(snap.annuals),
                )
            ok.append(symbol)
            log.info("refreshed %s (%s/%s)", symbol, index, len(ordered))
        except Exception:
            failed.append(symbol)
            log.exception("refresh failed for %s", symbol)
        time.sleep(0.15)
    with session_scope() as db:
        from app.auth import hash_password

        ensure_demo_user_row(db, hash_password)
        ensure_demo_portfolio(db, settings.demo_email)
    return {"ok": ok, "failed": failed, "prices": len(prices)}


def _wants_edgar(symbol: str) -> bool:
    _exchange, region = classify_listing(symbol)
    return region == "United States" and "." not in symbol


def refresh_core(*, use_edgar: bool = False, quotes_only: bool = False) -> dict:
    symbols = list(dict.fromkeys([*CORE_SYMBOLS, *BENCHMARKS]))
    return refresh_symbols(symbols, use_edgar=use_edgar, quotes_only=quotes_only)


def refresh_all(*, use_edgar: bool = False, quotes_only: bool = False) -> dict:
    _prepare()
    with session_scope() as db:
        symbols = [row.symbol for row in db.query(Company).order_by(Company.symbol).all()]
    return refresh_symbols(symbols, use_edgar=use_edgar, quotes_only=quotes_only)


def recompute_all() -> int:
    """Recompute grades from cached statements. Does not call the data provider."""
    from app.services.analysis import build_analysis
    from app.services.store import currency_rate, fx_table, write_valuation

    count = 0
    with session_scope() as db:
        rates = fx_table(db)
        companies = db.query(Company).filter(Company.is_benchmark.is_(False)).all()
        for company in companies:
            annuals = list(company.annuals)
            quote = company.quote
            if not annuals or quote is None or quote.price is None:
                continue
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
            write_valuation(db, company, analysis)
            count += 1
    log.info("recomputed %s valuations", count)
    return count


def valuations_exist() -> bool:
    with session_scope() as db:
        return db.query(Valuation).count() > 0
