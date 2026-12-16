"""The seam a licensed data vendor would replace.

YFinanceProvider is the personal-prototype implementation. A vendor adapter
only has to return Snapshot, PriceBar, and FX rates in these shapes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol


@dataclass
class AnnualRaw:
    fiscal_year: int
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
    short_debt: float | None = None
    long_debt: float | None = None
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


@dataclass
class NewsRaw:
    title: str
    url: str = ""
    source: str = ""
    published_at: datetime | None = None


@dataclass
class PriceBar:
    trade_date: date
    close: float
    adj_close: float
    volume: float | None = None


@dataclass
class SearchHit:
    symbol: str
    name: str
    exchange: str
    region: str
    sector: str = ""
    industry: str = ""


@dataclass
class Snapshot:
    symbol: str
    name: str | None = None
    exchange_code: str | None = None
    currency: str | None = None
    financial_currency: str | None = None
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    description: str | None = None
    shares: float | None = None
    price: float | None = None
    prev_close: float | None = None
    market_cap: float | None = None
    avg_volume: float | None = None
    dividend_rate: float | None = None
    trailing_pe: float | None = None
    week52_high: float | None = None
    week52_low: float | None = None
    cik: str | None = None
    annuals: list[AnnualRaw] = field(default_factory=list)
    news: list[NewsRaw] = field(default_factory=list)
    error: str | None = None


class MarketDataProvider(Protocol):
    name: str

    def fetch_fundamentals(self, symbol: str) -> Snapshot:
        """Quote, profile, and up to ten annual statements. No price history."""

    def fetch_quote(self, symbol: str) -> Snapshot:
        """A light quote used by the daily price refresh."""

    def fetch_prices_batch(self, symbols: list[str], period: str = "10y") -> dict[str, list[PriceBar]]:
        """Daily bars for many symbols. Close is unadjusted; adj_close is split-adjusted."""

    def fetch_fx_to_usd(self) -> dict[str, float]:
        """Map ISO currency → US dollars per one unit of that currency."""

    def search(self, query: str, limit: int = 8) -> list[SearchHit]:
        """Live symbol lookup. Results are not stored until a report is opened."""
