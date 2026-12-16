"""Yahoo Finance via yfinance.

Personal-research adapter. Unofficial, rate-limited, and not licensed for a
public commercial product. Swap this class without touching the report math.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime

from app.data.provider import AnnualRaw, NewsRaw, PriceBar, SearchHit, Snapshot
from app.data.scale import apply_scale, detect_scale
from app.data.symbols import classify_listing

log = logging.getLogger("valuelens.yahoo")

# Ticker, and whether the quote is "foreign currency per 1 USD" (needs inversion).
FX_TICKERS: dict[str, tuple[str, bool]] = {
    "EUR": ("EURUSD=X", False),
    "GBP": ("GBPUSD=X", False),
    "AUD": ("AUDUSD=X", False),
    "NZD": ("NZDUSD=X", False),
    "JPY": ("JPY=X", True),
    "INR": ("INR=X", True),
    "CHF": ("CHF=X", True),
    "HKD": ("HKD=X", True),
    "CAD": ("CAD=X", True),
    "BRL": ("BRL=X", True),
    "MXN": ("MXN=X", True),
    "SEK": ("SEK=X", True),
    "DKK": ("DKK=X", True),
    "NOK": ("NOK=X", True),
    "KRW": ("KRW=X", True),
    "TWD": ("TWD=X", True),
    "SGD": ("SGD=X", True),
    "ZAR": ("ZAR=X", True),
    "CNY": ("CNY=X", True),
    "ARS": ("ARS=X", True),
    "COP": ("COP=X", True),
    "PEN": ("PEN=X", True),
    "CLP": ("CLP=X", True),
    "PHP": ("PHP=X", True),
    "IDR": ("IDR=X", True),
    "THB": ("THB=X", True),
    "MYR": ("MYR=X", True),
    "TRY": ("TRY=X", True),
    "PLN": ("PLN=X", True),
    "ILS": ("ILS=X", True),
    "CZK": ("CZK=X", True),
    "HUF": ("HUF=X", True),
}

INCOME = {
    "revenue": ("Total Revenue", "Operating Revenue", "Operating Revenues"),
    "gross_profit": ("Gross Profit",),
    "ebit": ("EBIT", "Operating Income"),
    "sga": ("Selling General And Administration",),
    "rnd": ("Research And Development",),
    "net_income": ("Net Income",),
    "eps": ("Diluted EPS", "Basic EPS"),
}
BALANCE = {
    "cash": ("Cash And Cash Equivalents",),
    "current_assets": ("Current Assets",),
    "total_assets": ("Total Assets",),
    "current_liabilities": ("Current Liabilities",),
    "total_liabilities": ("Total Liabilities Net Minority Interest", "Total Liabilities"),
    "short_debt": ("Current Debt",),
    "long_debt": ("Long Term Debt",),
    "total_debt": ("Total Debt",),
    "equity": ("Stockholders Equity",),
    "retained_earnings": ("Retained Earnings",),
    "ppe": ("Net PPE",),
    "invested_capital": ("Invested Capital",),
    "shares": ("Ordinary Shares Number",),
}
CASHFLOW = {
    "operating_cf": ("Operating Cash Flow",),
    "capex": ("Capital Expenditure", "Purchase Of PPE"),
    "fcf": ("Free Cash Flow",),
    "dividends": ("Cash Dividends Paid", "Common Stock Dividend Paid"),
    "buybacks": ("Repurchase Of Capital Stock", "Common Stock Payments"),
    "depreciation": ("Depreciation And Amortization", "Depreciation Amortization Depletion"),
}
ABS_FIELDS = {"capex", "dividends", "buybacks", "depreciation", "sga", "rnd"}


def _num(value) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _cell(frame, names: tuple[str, ...], column) -> float | None:
    if frame is None or getattr(frame, "empty", True):
        return None
    index = {str(label) for label in frame.index}
    for name in names:
        if name not in index:
            continue
        value = frame.loc[name, column]
        if hasattr(value, "iloc"):
            value = value.iloc[0]
        return _num(value)
    return None


def _parse_news(items) -> list[NewsRaw]:
    parsed: list[NewsRaw] = []
    for item in items or []:
        content = item.get("content") if isinstance(item, dict) else None
        content = content or item
        if not isinstance(content, dict):
            continue
        title = (content.get("title") or "").strip()
        if not title:
            continue
        url = ""
        for key in ("canonicalUrl", "clickThroughUrl", "previewUrl"):
            raw = content.get(key)
            if isinstance(raw, dict) and raw.get("url"):
                url = raw["url"]
                break
            if isinstance(raw, str) and raw.startswith("http"):
                url = raw
                break
        provider = content.get("provider") or {}
        source = provider.get("displayName", "") if isinstance(provider, dict) else ""
        published = _parse_time(content.get("pubDate") or content.get("displayTime"))
        parsed.append(NewsRaw(title=title[:400], url=url, source=str(source)[:160], published_at=published))
        if len(parsed) >= 8:
            break
    return parsed


def _parse_time(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _statements(income, balance, cashflow) -> list[AnnualRaw]:
    if income is None or getattr(income, "empty", True):
        return []
    by_year: dict[int, tuple[object, AnnualRaw]] = {}
    for column in income.columns:
        import pandas as pd

        end = pd.Timestamp(column).date()
        row = AnnualRaw(fiscal_year=end.year, period_end=end)
        for field, names in INCOME.items():
            setattr(row, field, _cell(income, names, column))
        by_year[end.year] = (column, row)

    def align(frame, mapping: dict[str, tuple[str, ...]], absolute: set[str]) -> None:
        if frame is None or getattr(frame, "empty", True):
            return
        import pandas as pd

        for column in frame.columns:
            end = pd.Timestamp(column).date()
            found = by_year.get(end.year)
            if found is None:
                continue
            row = found[1]
            for field, names in mapping.items():
                value = _cell(frame, names, column)
                if value is None:
                    continue
                if field in absolute:
                    value = abs(value)
                current = getattr(row, field)
                if current is None:
                    setattr(row, field, value)

    align(balance, BALANCE, set())
    align(cashflow, CASHFLOW, ABS_FIELDS)
    # Income-statement depreciation is a fallback when the cash-flow line is missing.
    for column, row in by_year.values():
        if row.depreciation is None:
            value = _cell(income, ("Reconciled Depreciation",), column)
            if value is not None:
                row.depreciation = abs(value)
        if row.fcf is None and row.operating_cf is not None:
            row.fcf = row.operating_cf - (row.capex or 0.0)
    rows = [pair[1] for pair in sorted(by_year.values(), key=lambda pair: pair[1].period_end)]
    latest = rows[-1]
    scale = detect_scale(latest.net_income, latest.eps, latest.shares)
    apply_scale(rows, scale)
    return rows[-10:]


def _frame_for(df, symbol: str):
    import pandas as pd

    if df is None or getattr(df, "empty", True):
        return None
    frame = df
    if isinstance(df.columns, pd.MultiIndex):
        level0 = set(map(str, df.columns.get_level_values(0)))
        level1 = set(map(str, df.columns.get_level_values(1)))
        if symbol in level0:
            frame = df[symbol]
        elif symbol in level1:
            frame = df.xs(symbol, axis=1, level=1)
        else:
            return None
    if "Close" not in getattr(frame, "columns", []):
        return None
    return frame


def _bars_from_frame(frame) -> list[PriceBar]:
    by_date: dict[date, PriceBar] = {}
    import pandas as pd

    for ts, row in frame.iterrows():
        close = _num(row["Close"]) if "Close" in frame.columns else None
        if close is None:
            continue
        adj = _num(row["Adj Close"]) if "Adj Close" in frame.columns else None
        volume = _num(row["Volume"]) if "Volume" in frame.columns else None
        by_date[pd.Timestamp(ts).date()] = PriceBar(
            trade_date=pd.Timestamp(ts).date(),
            close=close,
            adj_close=adj if adj is not None else close,
            volume=volume,
        )
    return [by_date[day] for day in sorted(by_date)]


class YFinanceProvider:
    name = "yfinance"

    def fetch_fundamentals(self, symbol: str) -> Snapshot:
        snapshot = self.fetch_quote(symbol)
        if snapshot.error and snapshot.price is None:
            return snapshot
        try:
            import yfinance as yf

            ticker = yf.Ticker(symbol)
            snapshot.annuals = _statements(
                _safe_attr(ticker, "income_stmt"),
                _safe_attr(ticker, "balance_sheet"),
                _safe_attr(ticker, "cashflow"),
            )
            snapshot.news = _parse_news(_safe_attr(ticker, "news") or [])
            info = _safe_attr(ticker, "info") or {}
            if isinstance(info, dict):
                snapshot.description = snapshot.description or info.get("longBusinessSummary") or ""
                snapshot.cik = _cik(info.get("cik"))
        except Exception as exc:
            snapshot.error = f"{type(exc).__name__}: {exc}"
            log.warning("fundamentals failed for %s: %s", symbol, snapshot.error)
        return snapshot

    def fetch_quote(self, symbol: str) -> Snapshot:
        snapshot = Snapshot(symbol=symbol.upper())
        try:
            import yfinance as yf

            ticker = yf.Ticker(symbol)
            fast = _mapping(_safe_attr(ticker, "fast_info"))
            info = _safe_attr(ticker, "info") or {}
            if not isinstance(info, dict):
                info = {}
            snapshot.name = info.get("longName") or info.get("shortName") or fast.get("shortName")
            snapshot.exchange_code = str(fast.get("exchange") or info.get("exchange") or "")
            snapshot.currency = str(fast.get("currency") or info.get("currency") or "USD")
            snapshot.financial_currency = str(info.get("financialCurrency") or snapshot.currency)
            snapshot.sector = info.get("sector") or ""
            snapshot.industry = info.get("industry") or ""
            snapshot.country = info.get("country") or ""
            snapshot.description = info.get("longBusinessSummary") or ""
            snapshot.shares = _num(fast.get("shares") or info.get("sharesOutstanding"))
            snapshot.price = _num(fast.get("lastPrice") or info.get("currentPrice") or info.get("regularMarketPrice"))
            snapshot.prev_close = _num(
                fast.get("regularMarketPreviousClose")
                or fast.get("previousClose")
                or info.get("regularMarketPreviousClose")
            )
            snapshot.market_cap = _num(fast.get("marketCap") or info.get("marketCap"))
            snapshot.avg_volume = _num(
                fast.get("threeMonthAverageVolume") or info.get("averageVolume") or info.get("averageDailyVolume3Month")
            )
            snapshot.dividend_rate = _positive_rate(info.get("dividendRate") or info.get("trailingAnnualDividendRate"))
            trailing = _num(info.get("trailingPE"))
            if trailing is not None and 0 < abs(trailing) < 500:
                snapshot.trailing_pe = trailing
            snapshot.week52_high = _num(fast.get("yearHigh") or info.get("fiftyTwoWeekHigh"))
            snapshot.week52_low = _num(fast.get("yearLow") or info.get("fiftyTwoWeekLow"))
            snapshot.cik = _cik(info.get("cik"))
            if snapshot.price is None and not snapshot.name:
                snapshot.error = "Yahoo returned no quote"
        except Exception as exc:
            snapshot.error = f"{type(exc).__name__}: {exc}"
            log.warning("quote failed for %s: %s", symbol, snapshot.error)
        return snapshot

    def fetch_prices_batch(self, symbols: list[str], period: str = "10y") -> dict[str, list[PriceBar]]:
        cleaned = [symbol for symbol in symbols if symbol]
        if not cleaned:
            return {}
        import yfinance as yf

        found: dict[str, list[PriceBar]] = {}
        for start in range(0, len(cleaned), 25):
            chunk = cleaned[start : start + 25]
            try:
                frame = yf.download(
                    chunk if len(chunk) > 1 else chunk[0],
                    period=period,
                    auto_adjust=False,
                    group_by="ticker",
                    progress=False,
                    threads=True,
                )
            except Exception:
                log.exception("price download failed for %s", chunk[:3])
                continue
            for symbol in chunk:
                piece = _frame_for(frame, symbol)
                if piece is None:
                    continue
                bars = _bars_from_frame(piece)
                if bars:
                    found[symbol] = bars
        return found

    def fetch_fx_to_usd(self) -> dict[str, float]:
        import yfinance as yf

        tickers = [spec[0] for spec in FX_TICKERS.values()]
        rates = {"USD": 1.0}
        try:
            frame = yf.download(
                tickers,
                period="5d",
                auto_adjust=False,
                group_by="ticker",
                progress=False,
                threads=True,
            )
        except Exception:
            log.exception("FX download failed")
            return rates
        for currency, (ticker, invert) in FX_TICKERS.items():
            piece = _frame_for(frame, ticker)
            if piece is None or piece.empty:
                continue
            close = _num(piece["Close"].dropna().iloc[-1]) if "Close" in piece.columns else None
            if close is None or close <= 0:
                continue
            rates[currency] = (1.0 / close) if invert else close
        # London quotes are often in pence. One pound is 100 pence.
        if rates.get("GBP"):
            rates["GBp"] = rates["GBP"] / 100.0
            rates["GBX"] = rates["GBp"]
        return rates

    def search(self, query: str, limit: int = 8) -> list[SearchHit]:
        import yfinance as yf

        result = yf.Search(query, max_results=max(limit * 2, 8))
        quotes = getattr(result, "quotes", None) or []
        hits: list[SearchHit] = []
        for quote in quotes:
            if not isinstance(quote, dict):
                continue
            if quote.get("quoteType") not in {None, "EQUITY"}:
                continue
            symbol = str(quote.get("symbol") or "").upper()
            if not symbol or "=" in symbol or symbol.startswith("^"):
                continue
            exchange, region = classify_listing(symbol, quote.get("exchange"))
            display = quote.get("exchDisp")
            hits.append(
                SearchHit(
                    symbol=symbol,
                    name=quote.get("longname") or quote.get("shortname") or symbol,
                    exchange=str(display or exchange),
                    region=region,
                    sector=quote.get("sectorDisp") or quote.get("sector") or "",
                    industry=quote.get("industryDisp") or quote.get("industry") or "",
                )
            )
            if len(hits) >= limit:
                break
        return hits


def _safe_attr(ticker, name: str):
    try:
        return getattr(ticker, name)
    except Exception:
        log.info("missing %s", name, exc_info=True)
        return None


def _mapping(value) -> dict:
    if value is None:
        return {}
    try:
        return dict(value)
    except Exception:
        return {}


def _cik(value) -> str | None:
    if value is None or value == "":
        return None
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    return digits.zfill(10) if digits else None


def _positive_rate(value) -> float | None:
    number = _num(value)
    if number is None or number <= 0 or number > 10_000:
        return None
    return number
