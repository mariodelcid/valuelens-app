"""Public reports, screener, and account routes."""

from __future__ import annotations

import json
import time
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import (
    check_email,
    check_password,
    hash_password,
    make_token,
    require_user,
    verify_password,
)
from app.config import settings
from app.database import get_db
from app.models import (
    Company,
    Holding,
    PriceDaily,
    ScreenerPreset,
    Transaction,
    User,
    Valuation,
    WatchlistItem,
    utcnow,
)
from app.services.portfolio_view import portfolio_payload, watchlist_payload
from app.services.queries import filters, home, screener, search_local, statement_csv, stock_document, trending
from app.services.refresh import ensure_symbol
from app.services.store import find_company, fx_table
from app.valuation.notes import INTERPRETATIONS

router = APIRouter()
_search_cache: dict[str, tuple[float, list]] = {}


class AuthBody(BaseModel):
    email: str
    password: str


class PasswordBody(BaseModel):
    current_password: str
    new_password: str


class SymbolBody(BaseModel):
    symbol: str


class TradeBody(BaseModel):
    symbol: str
    trade_date: date
    type: str
    shares: float
    price: float
    fees: float = 0


class CriteriaBody(BaseModel):
    criteria: dict = Field(default_factory=dict)


def _token_response(user: User) -> Response:
    token = make_token(user.id)
    response = Response(
        content=json.dumps({"token": token, "user": {"id": user.id, "email": user.email}}),
        media_type="application/json",
    )
    response.set_cookie(
        "vl_token",
        token,
        httponly=True,
        samesite="lax",
        max_age=settings.jwt_days * 86400,
        path="/",
    )
    return response


def _company_or_404(db: Session, symbol: str, fetch: bool) -> Company:
    company = ensure_symbol(db, symbol) if fetch else find_company(db, symbol)
    if company is None or company.is_benchmark:
        raise HTTPException(status_code=404, detail="No listing found for that symbol.")
    return company


@router.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    companies = db.query(Company).filter(Company.is_benchmark.is_(False)).count()
    valued = (
        db.query(Valuation)
        .join(Company, Company.id == Valuation.company_id)
        .filter(Company.is_benchmark.is_(False), Valuation.primary_fair_value.isnot(None))
        .count()
    )
    return {"ok": True, "service": "valuelens", "companies": companies, "valuations": valued}


@router.get("/api/methodology")
def methodology() -> dict:
    return {"notes": INTERPRETATIONS}


@router.get("/api/home")
def home_route(region: str | None = None, db: Session = Depends(get_db)) -> dict:
    payload = home(db, region)
    payload["trending"] = trending(db)["items"]
    return payload


@router.get("/api/trending")
def trending_route(db: Session = Depends(get_db)) -> dict:
    return trending(db)


@router.get("/api/filters")
def filters_route(db: Session = Depends(get_db)) -> dict:
    return filters(db)


@router.get("/api/search")
def search(q: str = "", db: Session = Depends(get_db)) -> dict:
    local = search_local(db, q, limit=8)
    if len(q.strip()) < 2 or len(local) >= 5:
        return {"results": local}
    key = q.strip().lower()
    cached = _search_cache.get(key)
    now = time.time()
    if cached and now - cached[0] < 600:
        remote = cached[1]
    else:
        try:
            from app.data.yfinance_provider import YFinanceProvider

            remote = [
                {
                    "symbol": hit.symbol,
                    "name": hit.name,
                    "exchange": hit.exchange,
                    "region": hit.region,
                    "sector": hit.sector,
                    "in_universe": False,
                }
                for hit in YFinanceProvider().search(q, limit=8)
            ]
        except Exception:
            remote = []
        _search_cache[key] = (now, remote)
        if len(_search_cache) > 200:
            _search_cache.clear()
    seen = {row["symbol"] for row in local}
    merged = list(local)
    for row in remote:
        if row["symbol"] in seen:
            continue
        merged.append(row)
        seen.add(row["symbol"])
        if len(merged) >= 8:
            break
    return {"results": merged}


@router.get("/api/stocks/{symbol}/prices")
def prices(symbol: str, db: Session = Depends(get_db)) -> dict:
    company = find_company(db, symbol)
    if company is None:
        raise HTTPException(status_code=404, detail="No listing found for that symbol.")
    rows = (
        db.query(PriceDaily)
        .filter(PriceDaily.company_id == company.id)
        .order_by(PriceDaily.trade_date)
        .all()
    )
    return {
        "symbol": company.symbol,
        "currency": company.currency,
        "prices": [
            {
                "date": row.trade_date.isoformat(),
                "close": row.adj_close,
                "volume": row.volume,
            }
            for row in rows
        ],
    }


@router.get("/api/stocks/{symbol}/export")
def export_statement(symbol: str, statement: str = "income", db: Session = Depends(get_db)) -> Response:
    kinds = {"income": "income", "is": "income", "balance": "balance", "bs": "balance", "cashflow": "cashflow", "cf": "cashflow"}
    kind = kinds.get(statement)
    if kind is None:
        raise HTTPException(status_code=400, detail="statement must be income, balance, or cashflow.")
    company = find_company(db, symbol)
    if company is None:
        raise HTTPException(status_code=404, detail="No listing found for that symbol.")
    document = stock_document(db, company, fx_table(db))
    if document.get("pending"):
        raise HTTPException(status_code=404, detail=document["message"])
    content = statement_csv(document, kind)
    filename = f"{company.symbol}-{kind}.csv"
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/stocks/{symbol}")
def stock(symbol: str, db: Session = Depends(get_db)) -> dict:
    company = _company_or_404(db, symbol, fetch=True)
    return stock_document(db, company, fx_table(db))


@router.get("/api/screener")
def screener_route(
    region: str | None = None,
    exchange: str | None = None,
    sector: str | None = None,
    grade_min: float | None = None,
    growth_margin_min: float | None = None,
    stability_margin_min: float | None = None,
    cash_roic_min: float | None = None,
    roe_min: float | None = None,
    balance_min: float | None = None,
    dividend_years_min: int | None = None,
    business_years_min: int | None = None,
    gross_margin_min: float | None = None,
    net_margin_min: float | None = None,
    re_growth_min: float | None = None,
    capex_ratio_max: float | None = None,
    buyback_min: float | None = None,
    market_cap_min: float | None = None,
    sort: str = "grade",
    direction: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    _user: User = Depends(require_user),
    db: Session = Depends(get_db),
) -> dict:
    return screener(
        db,
        {
            "region": region,
            "exchange": exchange,
            "sector": sector,
            "grade_min": grade_min,
            "growth_margin_min": growth_margin_min,
            "stability_margin_min": stability_margin_min,
            "cash_roic_min": cash_roic_min,
            "roe_min": roe_min,
            "balance_min": balance_min,
            "dividend_years_min": dividend_years_min,
            "business_years_min": business_years_min,
            "gross_margin_min": gross_margin_min,
            "net_margin_min": net_margin_min,
            "re_growth_min": re_growth_min,
            "capex_ratio_max": capex_ratio_max,
            "buyback_min": buyback_min,
            "market_cap_min": market_cap_min,
            "sort": sort,
            "direction": direction,
            "page": page,
            "page_size": page_size,
        },
    )


@router.post("/api/auth/signup")
def signup(body: AuthBody, db: Session = Depends(get_db)) -> Response:
    email = check_email(body.email)
    check_password(body.password)
    if db.query(User).filter(User.email == email).one_or_none():
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token_response(user)


@router.post("/api/auth/login")
def login(body: AuthBody, db: Session = Depends(get_db)) -> Response:
    email = check_email(body.email)
    user = db.query(User).filter(User.email == email).one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return _token_response(user)


@router.post("/api/auth/logout")
def logout() -> Response:
    response = Response(content=json.dumps({"ok": True}), media_type="application/json")
    response.delete_cookie("vl_token", path="/")
    return response


@router.get("/api/auth/me")
def me(user: User = Depends(require_user)) -> dict:
    return {"id": user.id, "email": user.email}


@router.post("/api/auth/password")
def change_password(body: PasswordBody, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    check_password(body.new_password)
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.get("/api/me/screener")
def get_screener(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    row = db.get(ScreenerPreset, user.id)
    if row is None:
        return {"criteria": None}
    try:
        return {"criteria": json.loads(row.criteria_json)}
    except json.JSONDecodeError:
        return {"criteria": None}


@router.put("/api/me/screener")
def put_screener(body: CriteriaBody, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    row = db.get(ScreenerPreset, user.id)
    payload = json.dumps(body.criteria)
    if row is None:
        db.add(ScreenerPreset(user_id=user.id, criteria_json=payload))
    else:
        row.criteria_json = payload
        row.updated_at = utcnow()
    db.commit()
    return {"ok": True}


@router.get("/api/watchlist")
def get_watchlist(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    return watchlist_payload(db, user)


@router.post("/api/watchlist")
def add_watch(body: SymbolBody, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    company = _company_or_404(db, body.symbol, fetch=True)
    exists = (
        db.query(WatchlistItem)
        .filter(WatchlistItem.user_id == user.id, WatchlistItem.company_id == company.id)
        .one_or_none()
    )
    if exists is None:
        db.add(WatchlistItem(user_id=user.id, company_id=company.id))
        db.commit()
    return {"ok": True, "symbol": company.symbol}


@router.delete("/api/watchlist/{symbol}")
def remove_watch(symbol: str, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    company = find_company(db, symbol)
    if company is None:
        raise HTTPException(status_code=404, detail="No listing found for that symbol.")
    db.query(WatchlistItem).filter(
        WatchlistItem.user_id == user.id, WatchlistItem.company_id == company.id
    ).delete()
    db.commit()
    return {"ok": True}


@router.get("/api/portfolio")
def get_portfolio(user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    return portfolio_payload(db, user)


@router.post("/api/portfolio/holdings")
def add_holding(body: SymbolBody, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    company = _company_or_404(db, body.symbol, fetch=True)
    exists = db.query(Holding).filter(Holding.user_id == user.id, Holding.company_id == company.id).one_or_none()
    if exists is None:
        db.add(Holding(user_id=user.id, company_id=company.id))
        db.commit()
    return {"ok": True, "symbol": company.symbol}


@router.delete("/api/portfolio/holdings/{symbol}")
def remove_holding(symbol: str, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    company = find_company(db, symbol)
    if company is None:
        raise HTTPException(status_code=404, detail="No listing found for that symbol.")
    db.query(Transaction).filter(Transaction.user_id == user.id, Transaction.company_id == company.id).delete()
    db.query(Holding).filter(Holding.user_id == user.id, Holding.company_id == company.id).delete()
    db.commit()
    return {"ok": True}


@router.post("/api/portfolio/transactions")
def add_trade(body: TradeBody, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    if body.type not in {"buy", "sell", "dividend"}:
        raise HTTPException(status_code=400, detail="Type must be buy, sell, or dividend.")
    if body.shares <= 0 or body.price < 0:
        raise HTTPException(status_code=400, detail="Shares must be positive and price cannot be negative.")
    company = _company_or_404(db, body.symbol, fetch=True)
    holding = db.query(Holding).filter(Holding.user_id == user.id, Holding.company_id == company.id).one_or_none()
    if holding is None:
        db.add(Holding(user_id=user.id, company_id=company.id))
    db.add(
        Transaction(
            user_id=user.id,
            company_id=company.id,
            trade_date=body.trade_date,
            type=body.type,
            shares=body.shares,
            price=body.price,
            fees=body.fees or 0,
        )
    )
    db.commit()
    return {"ok": True, "symbol": company.symbol}


@router.delete("/api/portfolio/transactions/{trade_id}")
def remove_trade(trade_id: int, user: User = Depends(require_user), db: Session = Depends(get_db)) -> dict:
    trade = db.get(Transaction, trade_id)
    if trade is None or trade.user_id != user.id:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    db.delete(trade)
    db.commit()
    return {"ok": True}
