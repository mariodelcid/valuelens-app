"""Gaps in the statement history, equity from an earlier year, and blank rows."""

from __future__ import annotations

import statistics
from datetime import date
from types import SimpleNamespace

import pytest

from app.services.analysis import build_analysis, year_views
from app.valuation.engine import default_growth_rate, growth_price, median_growth_rate


def _ann(start: float, end: float, days: int) -> float:
    years = days / 365.25
    return (end / start) ** (1 / years) - 1


def test_missing_years_are_annualized_by_the_time_between_statements():
    # Nestlé India: December 2021 and 2022, then March 2025. Free cash flow
    # falls from 21.88B to 9.26B. That is not a one-year change of -57.7%.
    fcfs = [15_011_600_000.0, 21_875_100_000.0, 9_258_900_000.0]
    periods = [date(2021, 12, 31), date(2022, 12, 31), date(2025, 3, 31)]
    gap_days = (periods[2] - periods[1]).days
    span_days = (periods[2] - periods[0]).days
    step_days = (periods[1] - periods[0]).days
    raw_gap = fcfs[2] / fcfs[1] - 1
    assert raw_gap == pytest.approx(-0.5767, abs=1e-3)
    annualized_gap = _ann(fcfs[1], fcfs[2], gap_days)
    assert annualized_gap > -0.45
    assert annualized_gap < -0.25
    expected = statistics.median(
        [
            _ann(fcfs[0], fcfs[1], step_days),
            annualized_gap,
            _ann(fcfs[0], fcfs[2], span_days),
        ]
    )
    assert expected > -0.20
    assert median_growth_rate(fcfs, periods) == pytest.approx(expected)
    assert default_growth_rate(fcfs, periods) == pytest.approx(expected)
    # The undated series still treats each stored step as one year, then clamps.
    assert default_growth_rate(fcfs) == pytest.approx(-0.20)


def test_dated_annual_series_still_reads_as_ten_percent():
    values = [100 * (1.10**i) for i in range(4)]
    periods = [date(2018 + i, 12, 31) for i in range(4)]
    assert median_growth_rate(values, periods) == pytest.approx(0.10, abs=1e-3)
    assert default_growth_rate(values, periods) == pytest.approx(0.10, abs=1e-3)


def test_hot_growth_stays_clamped_when_dates_are_annual():
    values = [100 * (1.40**i) for i in range(6)]
    periods = [date(2016 + i, 12, 31) for i in range(6)]
    assert default_growth_rate(values, periods) == pytest.approx(0.20)


def _row(year: int, month: int = 12, day: int = 31, **fields):
    return SimpleNamespace(fiscal_year=year, period_end=date(year, month, day), **fields)


def test_equity_comes_from_the_latest_year_that_reports_it():
    # 2026 is a stub: profit lines, no equity and no revenue. 2025 has both.
    rows = [
        _row(
            2021,
            revenue=146e9,
            ebit=30e9,
            net_income=21e9,
            equity=19_463_800_000.0,
            fcf=15_011_600_000.0,
            operating_cf=22e9,
            shares=1_928_314_320.0,
            total_assets=82e9,
        ),
        _row(
            2022,
            revenue=168e9,
            ebit=34e9,
            net_income=24e9,
            equity=24_591_700_000.0,
            fcf=21_875_100_000.0,
            operating_cf=27e9,
            shares=1_928_314_320.0,
            total_assets=90e9,
        ),
        _row(
            2025,
            month=3,
            revenue=201e9,
            ebit=44e9,
            net_income=32e9,
            equity=40_102_100_000.0,
            fcf=9_258_900_000.0,
            operating_cf=29e9,
            shares=1_928_314_320.0,
            total_assets=122e9,
            current_assets=37e9,
            total_liabilities=82e9,
        ),
        _row(2026, month=3, ebit=47e9, gross_profit=125e9, cash=13e9, retained_earnings=50e9, ppe=68e9),
    ]
    shares = 1_928_314_320.0
    report = build_analysis(
        symbol="NESTLEIND.NS",
        name="Nestlé India",
        annuals=rows,
        price=1297.5,
        shares=shares,
        is_financial=False,
        currency="INR",
    )
    valuation = report["valuation"]
    assert valuation["years"] == 4
    assert valuation["equity"] == pytest.approx(40_102_100_000.0)
    assert valuation["growth_rate"] > -0.20
    assert valuation["growth_rate"] == pytest.approx(
        default_growth_rate(
            [15_011_600_000.0, 21_875_100_000.0, 9_258_900_000.0, None],
            [date(2021, 12, 31), date(2022, 12, 31), date(2025, 3, 31), date(2026, 3, 31)],
        )
    )
    priced = growth_price(valuation["norm_fcf"], valuation["growth_rate"], 0.15, valuation["equity"], shares)
    ignored = growth_price(valuation["norm_fcf"], valuation["growth_rate"], 0.15, 0, shares)
    assert valuation["growth_price"] == pytest.approx(priced)
    assert valuation["growth_price"] == pytest.approx(ignored + valuation["equity"] / shares)
    assert valuation["primary_method"] == "growth"
    assert valuation["verdict"] == "overvalued"
    assert valuation["equity"] is not None
    # The old banner used a 14.86 fair value and said overvalued by 98.85%.
    assert valuation["primary_fair_value"] > valuation["equity"] / shares
    assert valuation["diff_pct"] > -98.85


def test_growth_without_any_equity_is_not_rated():
    rows = [
        _row(2022, fcf=100.0, operating_cf=120.0),
        _row(2023, fcf=110.0, operating_cf=130.0),
        _row(2024, fcf=120.0, operating_cf=140.0),
    ]
    report = build_analysis(
        symbol="THIN",
        name="Thin Accounts",
        annuals=rows,
        price=50,
        shares=10,
        is_financial=False,
        currency="USD",
    )
    valuation = report["valuation"]
    would_have = growth_price(valuation["norm_fcf"], valuation["growth_rate"] or 0, 0.15, 0, 10)
    assert would_have is not None and would_have > 0
    assert valuation["equity"] is None
    assert valuation["stability_price"] is None
    assert valuation["book_price"] is None
    assert valuation["growth_price"] is None
    assert valuation["primary_method"] is None
    assert valuation["primary_fair_value"] is None
    assert valuation["verdict"] is None
    assert valuation["verdict_label"] is None
    assert "not rated" in (valuation["not_rated_reason"] or "").lower()


def test_stability_carries_the_banner_when_equity_is_missing():
    rows = []
    for year, revenue in ((2021, 800), (2022, 850), (2023, 900), (2024, 1000)):
        rows.append(
            _row(
                year,
                revenue=revenue,
                ebit=0.2 * revenue,
                depreciation=30,
                sga=70,
                rnd=20,
                ppe=0.05 * revenue,
                capex=20,
                cash=20,
                total_debt=40,
                fcf=50,
                operating_cf=70,
            )
        )
    report = build_analysis(
        symbol="STABLE",
        name="Stable Co",
        annuals=rows,
        price=40,
        shares=10,
        is_financial=False,
        currency="USD",
    )
    valuation = report["valuation"]
    assert valuation["equity"] is None
    assert valuation["stability_price"] is not None and valuation["stability_price"] > 0
    assert valuation["primary_method"] == "stability"
    assert valuation["verdict"] is not None


def test_financial_uses_book_once_an_earlier_year_has_equity():
    rows = [
        _row(2024, revenue=1000, net_income=100, equity=100, shares=10, price_year_end=20, total_assets=400, fcf=30, operating_cf=40),
        _row(2025, revenue=1100, net_income=90, fcf=20, operating_cf=30, total_assets=420),
    ]
    report = build_analysis(
        symbol="MUV2.DE",
        name="Munich Re",
        annuals=rows,
        price=20,
        shares=10,
        is_financial=True,
        currency="EUR",
    )
    valuation = report["valuation"]
    assert valuation["equity"] == pytest.approx(100)
    assert valuation["book_price"] == pytest.approx(20)
    assert valuation["primary_method"] == "book"
    assert valuation["verdict"] == "fair"


def test_blank_annual_row_is_not_a_year_on_file():
    # CK Hutchison: 2021 has a buyback figure and nothing else.
    filled = dict(
        revenue=280e9,
        ebit=40e9,
        net_income=12e9,
        equity=560e9,
        total_assets=1.1e12,
        operating_cf=60e9,
        fcf=40e9,
        dividends=9e9,
        shares=3.8e9,
    )
    rows = [_row(2021, buybacks=1.239e9, price_year_end=50.3)]
    rows.extend(_row(year, **filled) for year in (2022, 2023, 2024, 2025))
    views = year_views(rows)
    assert [view.year for view in views] == [2022, 2023, 2024, 2025]
    report = build_analysis(
        symbol="0001.HK",
        name="CK Hutchison",
        annuals=rows,
        price=61.6,
        shares=3_830_044_500.0,
        is_financial=False,
        currency="HKD",
    )
    valuation = report["valuation"]
    assert valuation["years"] == 4
    assert valuation["business_window"] == 4
    assert valuation["business_years"] == 4
    assert valuation["dividend_window"] == 4
    assert valuation["dividend_years"] == 4
    assert report["history_note"].startswith("4 annual years on file")
    business = next(block for block in report["blocks"]["management"] if block["id"] == "business")
    assert business["headline"] == "Positive free cash flow in 4 of the last 4 years"
    dividends = next(block for block in report["blocks"]["dividendsBuybacks"] if block["id"] == "dividends")
    assert "4 of the last 4 years" in dividends["headline"]
