"""API flow with cached statements. No network."""

from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

_db_path = Path(tempfile.mkdtemp()) / "valuelens-test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ["REFRESH_ON_STARTUP"] = "0"
os.environ["ON_DEMAND_FETCH"] = "0"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["DEMO_PASSWORD"] = "demo1234"

from fastapi.testclient import TestClient

from app.database import init_db, session_scope
from app.main import app

init_db()
from app.models import AnnualStatement, Company, Quote
from app.services.analysis import build_analysis
from app.services.store import write_valuation


def _add(symbol: str, price: float, fcf: float, name: str) -> None:
    with session_scope() as db:
        company = Company(
            symbol=symbol,
            name=name,
            exchange="NASDAQ",
            region="United States",
            sector="Technology",
            currency="USD",
            financial_currency="USD",
            shares=1_000_000,
            is_financial=False,
        )
        db.add(company)
        db.flush()
        for offset, year in enumerate(range(2021, 2025)):
            db.add(
                AnnualStatement(
                    company_id=company.id,
                    fiscal_year=year,
                    period_end=date(year, 12, 31),
                    revenue=1_000_000_000,
                    gross_profit=400_000_000,
                    ebit=200_000_000,
                    sga=80_000_000,
                    rnd=40_000_000,
                    depreciation=30_000_000,
                    net_income=150_000_000,
                    eps=150,
                    cash=80_000_000,
                    current_assets=300_000_000,
                    total_assets=800_000_000,
                    current_liabilities=120_000_000,
                    total_liabilities=350_000_000,
                    total_debt=80_000_000,
                    equity=450_000_000,
                    retained_earnings=200_000_000 * (1.08**offset),
                    ppe=250_000_000,
                    invested_capital=450_000_000,
                    operating_cf=fcf + 20_000_000,
                    capex=20_000_000,
                    fcf=fcf,
                    dividends=15_000_000,
                    buybacks=5_000_000,
                    shares=1_000_000,
                    price_year_end=price,
                )
            )
        db.add(
            Quote(
                company_id=company.id,
                price=price,
                prev_close=price * 0.99,
                change=price * 0.01,
                change_pct=1.0,
                market_cap=price * 1_000_000,
                market_cap_usd=price * 1_000_000,
                avg_volume=1_000_000,
                as_of=datetime.now(timezone.utc),
            )
        )
        db.flush()
        annuals = db.query(AnnualStatement).filter(AnnualStatement.company_id == company.id).all()
        analysis = build_analysis(
            symbol=company.symbol,
            name=company.name,
            annuals=annuals,
            price=price,
            shares=company.shares,
            is_financial=False,
            currency="USD",
            market_cap=price * 1_000_000,
            market_cap_usd=price * 1_000_000,
        )
        write_valuation(db, company, analysis)


def test_reports_screener_and_accounts():
    _add("CHEAP", 20, 200_000_000, "Cheap Example")
    _add("RICH", 2000, 5_000_000, "Rich Example")
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["valuations"] >= 2

        pending = client.get("/api/stocks/NESN.SW")
        assert pending.status_code == 200
        assert pending.json()["pending"] is True

        cheap = client.get("/api/stocks/CHEAP").json()
        rich = client.get("/api/stocks/RICH").json()
        assert cheap["pending"] is False
        assert cheap["valuation"]["verdict"] in {"undervalued", "slightly_undervalued"}
        assert cheap["valuation"]["color"] == "green"
        assert rich["valuation"]["verdict"] == "overvalued"
        assert rich["valuation"]["color"] == "red"
        assert cheap["valuation"]["diff_pct"] > 0
        assert rich["valuation"]["diff_pct"] < 0
        assert cheap["blocks"]["management"]
        assert cheap["valuation"]["norm_fcf"]

        home = client.get("/api/home").json()
        assert home["undervalued"][0]["symbol"] == "CHEAP"
        assert home["overvalued"][0]["symbol"] == "RICH"
        assert any(item["symbol"] == "CHEAP" and item["color"] == "green" for item in home["undervalued"])

        assert client.get("/api/screener").status_code == 401
        signup = client.post("/api/auth/signup", json={"email": "investor@example.com", "password": "secret12"})
        assert signup.status_code == 200
        token = signup.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        screened = client.get("/api/screener", headers=headers, params={"growth_margin_min": 150, "sort": "margin"})
        assert screened.status_code == 200
        body = screened.json()
        assert body["total"] >= 1
        assert body["results"][0]["symbol"] == "CHEAP"
        assert body["results"][0]["verdict_label"]

        saved = client.put("/api/me/screener", headers=headers, json={"criteria": {"grade_min": 40}})
        assert saved.status_code == 200
        assert client.get("/api/me/screener", headers=headers).json()["criteria"]["grade_min"] == 40

        assert client.post("/api/watchlist", headers=headers, json={"symbol": "CHEAP"}).status_code == 200
        watch = client.get("/api/watchlist", headers=headers).json()
        assert watch["items"][0]["symbol"] == "CHEAP"
        assert watch["items"][0]["fair_value"] > watch["items"][0]["price"]

        trade = client.post(
            "/api/portfolio/transactions",
            headers=headers,
            json={"symbol": "CHEAP", "trade_date": "2024-06-03", "type": "buy", "shares": 8, "price": 18, "fees": 1},
        )
        assert trade.status_code == 200
        portfolio = client.get("/api/portfolio", headers=headers).json()
        assert portfolio["holdings"][0]["shares_held"] == 8
        assert portfolio["grade"] is not None
        assert portfolio["total_return_pct"] is not None

        exported = client.get("/api/stocks/CHEAP/export", params={"statement": "cashflow"})
        assert exported.status_code == 200
        assert "Free cash flow" in exported.text
