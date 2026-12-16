"""Listing regions and symbol cleanup.

The suffix map is how a Yahoo symbol such as 7203.T or RELIANCE.NS becomes
a region. Seeded companies keep the region from the universe file.
"""

from __future__ import annotations

import re

# Longer suffixes first so .TO is not read as .T and .SW is not a problem.
SUFFIXES: tuple[tuple[str, str, str], ...] = (
    (".TO", "TSX", "Canada"),
    (".V", "TSX Venture", "Canada"),
    (".L", "LSE", "United Kingdom"),
    (".SW", "SIX", "Europe"),
    (".DE", "XETRA", "Europe"),
    (".PA", "Euronext Paris", "Europe"),
    (".AS", "Euronext Amsterdam", "Europe"),
    (".BR", "Euronext Brussels", "Europe"),
    (".MI", "Borsa Italiana", "Europe"),
    (".MC", "BME", "Europe"),
    (".CO", "Nasdaq Copenhagen", "Europe"),
    (".ST", "Nasdaq Stockholm", "Europe"),
    (".HE", "Nasdaq Helsinki", "Europe"),
    (".OL", "Oslo", "Europe"),
    (".HK", "HKEX", "Hong Kong"),
    (".NS", "NSE", "India"),
    (".BO", "BSE", "India"),
    (".AX", "ASX", "Australia"),
    (".SA", "B3", "Latin America"),
    (".MX", "BMV", "Latin America"),
    (".SN", "Santiago", "Latin America"),
    (".BA", "BYMA", "Latin America"),
    (".KS", "KRX", "South Korea"),
    (".KQ", "KOSDAQ", "South Korea"),
    (".TW", "TWSE", "Taiwan"),
    (".SI", "SGX", "Singapore"),
    (".JO", "JSE", "Other"),
    (".T", "TSE", "Japan"),
)

EXCHANGE_CODES = {
    "NMS": ("NASDAQ", "United States"),
    "NGM": ("NASDAQ", "United States"),
    "NCM": ("NASDAQ", "United States"),
    "NYQ": ("NYSE", "United States"),
    "PCX": ("NYSE Arca", "United States"),
    "ASE": ("NYSE American", "United States"),
    "TOR": ("TSX", "Canada"),
    "JPX": ("TSE", "Japan"),
    "EBS": ("SIX", "Europe"),
    "NSI": ("NSE", "India"),
    "HKG": ("HKEX", "Hong Kong"),
    "ASX": ("ASX", "Australia"),
    "LSE": ("LSE", "United Kingdom"),
    "SAO": ("B3", "Latin America"),
    "MEX": ("BMV", "Latin America"),
}

SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,23}$")


def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper().replace(" ", "")


def symbol_variants(symbol: str) -> list[str]:
    """BRK.B is the same listing as Yahoo's BRK-B. NESN.SW is not rewritten."""
    cleaned = normalize_symbol(symbol)
    options = [cleaned]
    if "." in cleaned:
        base, suffix = cleaned.rsplit(".", 1)
        if len(suffix) == 1 and base and not base.isdigit():
            options.append(f"{base}-{suffix}")
    seen: list[str] = []
    for item in options:
        if item and item not in seen:
            seen.append(item)
    return seen


def valid_symbol(symbol: str) -> bool:
    return bool(SYMBOL_RE.fullmatch(normalize_symbol(symbol)))


def classify_listing(symbol: str, exchange_code: str | None = None) -> tuple[str, str]:
    upper = normalize_symbol(symbol)
    for suffix, exchange, region in SUFFIXES:
        if upper.endswith(suffix):
            return exchange, region
    code = (exchange_code or "").upper()
    if code in EXCHANGE_CODES:
        return EXCHANGE_CODES[code]
    if code:
        return code, "Other"
    return "US", "United States"
