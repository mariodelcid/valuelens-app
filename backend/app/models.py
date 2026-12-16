"""Persisted companies, statements, valuations, and accounts."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(300), default="")
    exchange: Mapped[str] = mapped_column(String(80), default="", index=True)
    region: Mapped[str] = mapped_column(String(80), default="", index=True)
    sector: Mapped[str] = mapped_column(String(120), default="", index=True)
    industry: Mapped[str] = mapped_column(String(160), default="")
    currency: Mapped[str] = mapped_column(String(12), default="USD")
    financial_currency: Mapped[str] = mapped_column(String(12), default="USD")
    country: Mapped[str] = mapped_column(String(80), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    fiscal_year_end_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_financial: Mapped[bool] = mapped_column(Boolean, default=False)
    is_benchmark: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    cik: Mapped[str | None] = mapped_column(String(20), nullable=True)
    shares: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    quote: Mapped["Quote | None"] = relationship(back_populates="company", uselist=False)
    valuation: Mapped["Valuation | None"] = relationship(back_populates="company", uselist=False)
    annuals: Mapped[list["AnnualStatement"]] = relationship(
        back_populates="company",
        order_by="AnnualStatement.period_end",
        cascade="all, delete-orphan",
    )
    news_items: Mapped[list["NewsItem"]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
    )


class Quote(Base):
    __tablename__ = "quotes"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    prev_close: Mapped[float | None] = mapped_column(Float, nullable=True)
    change: Mapped[float | None] = mapped_column(Float, nullable=True)
    change_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    market_cap: Mapped[float | None] = mapped_column(Float, nullable=True)
    market_cap_usd: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    avg_volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    dividend_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    dividend_yield: Mapped[float | None] = mapped_column(Float, nullable=True)
    trailing_pe: Mapped[float | None] = mapped_column(Float, nullable=True)
    week52_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    week52_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    as_of: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company: Mapped[Company] = relationship(back_populates="quote")


class PriceDaily(Base):
    __tablename__ = "prices_daily"
    __table_args__ = (UniqueConstraint("company_id", "trade_date", name="uq_price_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    trade_date: Mapped[date] = mapped_column(Date, index=True)
    close: Mapped[float] = mapped_column(Float)
    adj_close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)


class AnnualStatement(Base):
    __tablename__ = "annual_statements"
    __table_args__ = (UniqueConstraint("company_id", "fiscal_year", name="uq_annual_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True)
    period_end: Mapped[date] = mapped_column(Date)
    revenue: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    ebit: Mapped[float | None] = mapped_column(Float, nullable=True)
    sga: Mapped[float | None] = mapped_column(Float, nullable=True)
    rnd: Mapped[float | None] = mapped_column(Float, nullable=True)
    depreciation: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_income: Mapped[float | None] = mapped_column(Float, nullable=True)
    eps: Mapped[float | None] = mapped_column(Float, nullable=True)
    cash: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_assets: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_assets: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_liabilities: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_liabilities: Mapped[float | None] = mapped_column(Float, nullable=True)
    short_debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    long_debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    equity: Mapped[float | None] = mapped_column(Float, nullable=True)
    retained_earnings: Mapped[float | None] = mapped_column(Float, nullable=True)
    ppe: Mapped[float | None] = mapped_column(Float, nullable=True)
    invested_capital: Mapped[float | None] = mapped_column(Float, nullable=True)
    operating_cf: Mapped[float | None] = mapped_column(Float, nullable=True)
    capex: Mapped[float | None] = mapped_column(Float, nullable=True)
    fcf: Mapped[float | None] = mapped_column(Float, nullable=True)
    dividends: Mapped[float | None] = mapped_column(Float, nullable=True)
    buybacks: Mapped[float | None] = mapped_column(Float, nullable=True)
    shares: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_year_end: Mapped[float | None] = mapped_column(Float, nullable=True)

    company: Mapped[Company] = relationship(back_populates="annuals")


class Valuation(Base):
    __tablename__ = "valuations"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    grade: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    limited_history: Mapped[bool] = mapped_column(Boolean, default=False)
    years: Mapped[int] = mapped_column(Integer, default=0)
    not_rated_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    growth_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    growth_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    discount_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    reverse_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    stability_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    nca_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    book_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    primary_fair_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    primary_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    verdict_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    color: Mapped[str | None] = mapped_column(String(16), nullable=True)
    primary_margin: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    diff_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    growth_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    stability_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    norm_fcf: Mapped[float | None] = mapped_column(Float, nullable=True)
    normalized_earnings: Mapped[float | None] = mapped_column(Float, nullable=True)
    debt: Mapped[float | None] = mapped_column(Float, nullable=True)
    excess_cash: Mapped[float | None] = mapped_column(Float, nullable=True)
    equity: Mapped[float | None] = mapped_column(Float, nullable=True)
    shares: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    management_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    financial_strength_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    moat_score: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    shareholder_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    cash_roic: Mapped[float | None] = mapped_column(Float, nullable=True)
    roe: Mapped[float | None] = mapped_column(Float, nullable=True)
    business_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    business_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    balance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    re_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_margin: Mapped[float | None] = mapped_column(Float, nullable=True)
    capex_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    dividend_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dividend_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    buyback_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    tl_to_assets: Mapped[float | None] = mapped_column(Float, nullable=True)
    pe: Mapped[float | None] = mapped_column(Float, nullable=True)
    ps: Mapped[float | None] = mapped_column(Float, nullable=True)
    pb: Mapped[float | None] = mapped_column(Float, nullable=True)
    eps: Mapped[float | None] = mapped_column(Float, nullable=True)

    company: Mapped[Company] = relationship(back_populates="valuation")


class NewsItem(Base):
    __tablename__ = "news"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(400))
    url: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(160), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company: Mapped[Company] = relationship(back_populates="news_items")


class FxRate(Base):
    __tablename__ = "fx_rates"

    currency: Mapped[str] = mapped_column(String(12), primary_key=True)
    usd_per_unit: Mapped[float] = mapped_column(Float)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_watch"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Holding(Base):
    __tablename__ = "holdings"
    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_holding"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    trade_date: Mapped[date] = mapped_column(Date)
    type: Mapped[str] = mapped_column(String(16))
    shares: Mapped[float] = mapped_column(Float)
    price: Mapped[float] = mapped_column(Float)
    fees: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScreenerPreset(Base):
    __tablename__ = "screener_presets"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    criteria_json: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
