"""Scale detection, EDGAR parsing, symbol regions, and portfolio accounting."""

from app.data.edgar import merge_annuals, parse_companyfacts
from app.data.provider import AnnualRaw
from app.data.scale import detect_scale
from app.data.symbols import classify_listing, symbol_variants
from app.services.portfolio_math import replay, total_return_pct
from datetime import date
from types import SimpleNamespace


def test_scale_detects_thousands_and_a_match():
    assert detect_scale(1000, 10, 100) == 1
    assert detect_scale(1_000_000, 10, 100) == 1000


def test_symbol_regions_and_share_class():
    assert classify_listing("7203.T") == ("TSE", "Japan")
    assert classify_listing("RELIANCE.NS") == ("NSE", "India")
    assert classify_listing("NESN.SW") == ("SIX", "Europe")
    assert classify_listing("0700.HK") == ("HKEX", "Hong Kong")
    assert classify_listing("RY.TO") == ("TSX", "Canada")
    assert classify_listing("AAPL", "NMS") == ("NASDAQ", "United States")
    assert symbol_variants("brk.b") == ["BRK.B", "BRK-B"]
    assert symbol_variants("7203.T") == ["7203.T"]


def test_edgar_keeps_annual_facts_only():
    payload = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {"end": "2023-12-31", "val": 1000, "fy": 2023, "fp": "FY", "form": "10-K", "filed": "2024-02-01"},
                            {"end": "2023-09-30", "val": 50, "fy": 2023, "fp": "Q3", "form": "10-Q", "filed": "2023-11-01"},
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            {"end": "2023-12-31", "val": 100, "fy": 2023, "fp": "FY", "form": "10-K", "filed": "2024-02-01"}
                        ]
                    }
                },
                "CommonStockSharesOutstanding": {
                    "units": {
                        "shares": [
                            {"end": "2023-12-31", "val": 10, "fy": 2023, "fp": "FY", "form": "10-K", "filed": "2024-02-01"}
                        ]
                    }
                },
            }
        }
    }
    rows = parse_companyfacts(payload)
    assert len(rows) == 1
    assert rows[0].revenue == 1000
    assert rows[0].net_income == 100
    assert rows[0].shares == 10
    extra = [AnnualRaw(fiscal_year=2022, period_end=date(2022, 12, 31), revenue=800)]
    merged = merge_annuals(rows, extra)
    assert [row.fiscal_year for row in merged] == [2022, 2023]


def test_core_universe_covers_the_starter_set():
    from app.seed.universe import BENCHMARKS, CORE_SYMBOLS, load_seed

    symbols = {row["symbol"] for row in load_seed()}
    missing = [symbol for symbol in (*CORE_SYMBOLS, *BENCHMARKS) if symbol not in symbols]
    assert missing == []
    assert len(symbols) >= 250


def test_average_cost_replay():
    trades = [
        SimpleNamespace(id=1, trade_date=date(2024, 1, 1), type="buy", shares=10, price=100, fees=0),
        SimpleNamespace(id=2, trade_date=date(2024, 6, 1), type="buy", shares=10, price=120, fees=0),
        SimpleNamespace(id=3, trade_date=date(2024, 12, 1), type="sell", shares=5, price=150, fees=0),
        SimpleNamespace(id=4, trade_date=date(2024, 12, 2), type="dividend", shares=15, price=1, fees=0),
    ]
    position = replay(trades)
    assert position.shares == 15
    assert position.invested == 10 * 100 + 10 * 120
    assert position.cost == 2200 * 15 / 20
    # Sold 5 at 150 against an average cost of 110. Plus 15 of dividends.
    assert position.realized == 5 * (150 - 110) + 15
    assert total_return_pct(position, 130) is not None
