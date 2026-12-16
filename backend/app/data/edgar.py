"""Optional deeper US history from SEC companyfacts.

Off unless USE_EDGAR=1 or the refresh command is passed --edgar.
EDGAR covers SEC filers only. It does not replace prices.
"""

from __future__ import annotations

import logging
from datetime import date

import httpx

from app.data.provider import AnnualRaw

log = logging.getLogger("valuelens.edgar")

# Monetary concepts, in preference order. The first concept that has a FY value wins.
MONETARY = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ),
    "gross_profit": ("GrossProfit",),
    "ebit": ("OperatingIncomeLoss",),
    "sga": ("SellingGeneralAndAdministrativeExpense",),
    "rnd": ("ResearchAndDevelopmentExpense",),
    "depreciation": ("DepreciationAndAmortization", "DepreciationDepletionAndAmortization"),
    "net_income": ("NetIncomeLoss",),
    "eps": ("EarningsPerShareDiluted", "EarningsPerShareBasic"),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
    "current_assets": ("AssetsCurrent",),
    "total_assets": ("Assets",),
    "current_liabilities": ("LiabilitiesCurrent",),
    "total_liabilities": ("Liabilities",),
    "short_debt": ("DebtCurrent", "LongTermDebtCurrent"),
    "long_debt": ("LongTermDebtNoncurrent", "LongTermDebt"),
    "equity": ("StockholdersEquity",),
    "retained_earnings": ("RetainedEarningsAccumulatedDeficit",),
    "ppe": ("PropertyPlantAndEquipmentNet",),
    "operating_cf": ("NetCashProvidedByUsedInOperatingActivities",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "dividends": ("PaymentsOfDividendsCommonStock", "PaymentsOfDividends"),
    "buybacks": ("PaymentsForRepurchaseOfCommonStock",),
}

FORMS = {"10-K", "20-F", "40-F"}
_CIK_MAP: dict[str, str] | None = None


def parse_companyfacts(payload: dict) -> list[AnnualRaw]:
    """Keep one annual value per concept per fiscal year. Quarterly facts are ignored."""
    facts = (payload or {}).get("facts", {}).get("us-gaap", {})
    chosen: dict[tuple[int, str], tuple[str, float, str]] = {}

    def consider(field: str, concept: str, unit_keys: tuple[str, ...], *, fallback: bool) -> None:
        node = facts.get(concept) or {}
        units = node.get("units") or {}
        rows: list[dict] = []
        for key in unit_keys:
            rows.extend(units.get(key) or [])
        for row in rows:
            if row.get("fp") != "FY" or row.get("form") not in FORMS:
                continue
            end = row.get("end")
            raw = row.get("val")
            if not end or raw is None:
                continue
            fy = int(row.get("fy") or end[:4])
            filed = str(row.get("filed") or "")
            slot = (fy, field)
            current = chosen.get(slot)
            if current is not None and fallback:
                continue
            if current is None or filed >= current[0]:
                chosen[slot] = (filed, float(raw), end)

    for field, concepts in MONETARY.items():
        unit = ("USD/shares",) if field == "eps" else ("USD",)
        for index, concept in enumerate(concepts):
            consider(field, concept, unit, fallback=index > 0)
    for index, concept in enumerate(
        ("CommonStockSharesOutstanding", "WeightedAverageNumberOfDilutedSharesOutstanding")
    ):
        consider("shares", concept, ("shares",), fallback=index > 0)

    years: dict[int, AnnualRaw] = {}
    for (fy, field), (_filed, value, end) in chosen.items():
        row = years.get(fy)
        if row is None:
            row = AnnualRaw(fiscal_year=fy, period_end=date.fromisoformat(end))
            years[fy] = row
        elif date.fromisoformat(end) > row.period_end:
            row.period_end = date.fromisoformat(end)
        if field == "capex":
            value = abs(value)
        if field in {"dividends", "buybacks"}:
            value = abs(value)
        setattr(row, field, value)

    kept = [row for row in years.values() if row.revenue is not None or row.net_income is not None]
    kept.sort(key=lambda row: row.period_end)
    return kept[-12:]


def fetch_cik_map(user_agent: str) -> dict[str, str]:
    global _CIK_MAP
    if _CIK_MAP is not None:
        return _CIK_MAP
    response = httpx.get(
        "https://www.sec.gov/files/company_tickers.json",
        headers={"User-Agent": user_agent, "Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()
    mapping: dict[str, str] = {}
    for row in response.json().values():
        ticker = str(row.get("ticker") or "").upper()
        cik = row.get("cik_str")
        if ticker and cik is not None:
            mapping[ticker] = str(cik).zfill(10)
    _CIK_MAP = mapping
    return mapping


def fetch_annuals(symbol: str, user_agent: str, cik: str | None = None) -> list[AnnualRaw]:
    try:
        padded = cik
        if not padded:
            padded = fetch_cik_map(user_agent).get(symbol.upper().split(".")[0])
        if not padded:
            return []
        padded = str(padded).zfill(10)
        response = httpx.get(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json",
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=40,
        )
        if response.status_code != 200:
            log.warning("EDGAR %s returned %s", symbol, response.status_code)
            return []
        return parse_companyfacts(response.json())
    except Exception:
        log.exception("EDGAR fetch failed for %s", symbol)
        return []


def merge_annuals(primary: list[AnnualRaw], extra: list[AnnualRaw]) -> list[AnnualRaw]:
    """Keep the primary source where both have a year. Extra years fill the gaps."""
    by_year = {row.fiscal_year: row for row in primary}
    for row in extra:
        by_year.setdefault(row.fiscal_year, row)
    merged = [by_year[year] for year in sorted(by_year)]
    return merged[-10:]
