"""Locks the valuation formulas, including the ambiguous Stability Price sign."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from app.valuation.engine import (
    book_price,
    default_growth_rate,
    growth_price,
    maintenance_capex,
    mean_price_to_book,
    median_growth_rate,
    nca_price,
    normalized_fcf,
    project_fcfs,
    reverse_dcf_growth,
    stability_from_statements,
    stability_price,
)
from app.valuation.scores import assemble_grade, valuation_score, verdict_for


def _independent_growth_price(norm_fcf, growth, discount, equity, shares, currency_rate=1.0):
    """The archived fade schedule, written out separately from production code."""
    prev = norm_fcf
    npv = 0.0
    dr = 1 + discount
    for year in range(1, 21):
        if year <= 3:
            prev *= 1 + 0.75 * growth
        elif year <= 6:
            prev *= 1 + 0.675 * growth
        elif year <= 10:
            prev *= 1 + 0.6075 * growth
        else:
            prev *= 1.03
        npv += prev / (dr**year)
    return currency_rate * (npv + equity) / shares


def test_growth_path_matches_the_archived_fade():
    path = project_fcfs(100, 0.10)
    assert path[0] == pytest.approx(107.5)
    assert path[1] == pytest.approx(107.5 * 1.075)
    assert path[2] == pytest.approx(path[1] * 1.075)
    assert path[3] == pytest.approx(path[2] * (1 + 0.0675))
    assert path[6] == pytest.approx(path[5] * (1 + 0.06075))
    assert path[10] == pytest.approx(path[9] * 1.03)
    assert len(path) == 20


def test_growth_price_matches_independent_schedule():
    expected = _independent_growth_price(100, 0.10, 0.15, 500, 10)
    assert growth_price(100, 0.10, 0.15, 500, 10) == pytest.approx(expected)
    assert growth_price(100, 0.12, 0.15, 500, 10) > expected
    assert growth_price(100, 0.10, 0.18, 500, 10) < expected
    flat = growth_price(0, 0.10, 0.15, 500, 10)
    assert flat == pytest.approx(50)


def test_reverse_dcf_recovers_the_growth_rate():
    price = growth_price(100, 0.12, 0.15, 500, 10)
    found, inside = reverse_dcf_growth(100, 0.15, 500, 10, price)
    assert inside
    assert found == pytest.approx(0.12, abs=1e-4)


def test_reverse_dcf_flags_prices_outside_the_search():
    tiny = growth_price(100, -0.90, 0.15, 500, 10)
    found, inside = reverse_dcf_growth(100, 0.15, 500, 10, tiny / 2)
    assert found == pytest.approx(-0.90)
    assert inside is False


def test_normalized_fcf_averages_outliers_and_losses():
    assert normalized_fcf([80, 100, 90, 110, 105]) == pytest.approx(105)
    # Latest is more than 50% above the median of the positive years.
    assert normalized_fcf([80, 100, 90, 110, 400]) == pytest.approx((80 + 100 + 90 + 110 + 400) / 5)
    assert normalized_fcf([80, 100, 90, 110, -20]) == pytest.approx((80 + 100 + 90 + 110) / 4)
    assert normalized_fcf([-5, -2, -1]) is None


def test_default_growth_is_median_then_clamped_to_20_percent():
    steady = [100, 110, 121, 133.1]
    assert median_growth_rate(steady) == pytest.approx(0.10, abs=1e-3)
    assert default_growth_rate(steady) == pytest.approx(0.10, abs=1e-3)
    explosive = [100, 400, 1600]
    assert median_growth_rate(explosive) is None or median_growth_rate(explosive) > 0.20
    # 300% steps are outside the [-80%, +150%] sample window, so nothing remains.
    assert default_growth_rate(explosive) is None
    hot = [100 * (1.4**i) for i in range(6)]
    assert default_growth_rate(hot) == pytest.approx(0.20)


def test_maintenance_capex_sign_matches_standard_greenwald():
    """FAQ says maintenance = growth capex − latest capex, then adds it.

    Adding that (often negative) number deducts standard maintenance capex,
    which is latest capex − growth capex.
    """
    adjusted = 162
    growth = 5
    latest = 30
    maintenance = maintenance_capex(growth, latest)
    assert maintenance == pytest.approx(-25)
    normalized = adjusted + maintenance
    assert normalized == pytest.approx(adjusted - (latest - growth))


def _statement(**kwargs):
    base = dict(
        fiscal_year=2020,
        period_end=date(2020, 12, 31),
        revenue=None,
        ebit=None,
        depreciation=None,
        sga=None,
        rnd=None,
        ppe=None,
        capex=None,
        cash=None,
        total_debt=None,
        short_debt=None,
        long_debt=None,
        equity=None,
        shares=None,
        current_assets=None,
        total_liabilities=None,
    )
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_stability_price_hand_worked_example():
    # Five years at a 20% EBIT margin. Revenue steps from 800 to 1000,
    # so the latest change is +100. PPE is 5% of sales, so growth capex is 5.
    # Latest capex is 30. FAQ maintenance = 5 − 30 = −25.
    revenues = [800, 850, 900, 900, 1000]
    rows = []
    for index, revenue in enumerate(revenues):
        rows.append(
            _statement(
                fiscal_year=2018 + index,
                period_end=date(2018 + index, 12, 31),
                revenue=revenue,
                ebit=0.20 * revenue,
                depreciation=40 if index == 4 else 30,
                sga=80 if index == 4 else 70,
                rnd=40 if index == 4 else 20,
                ppe=0.05 * revenue,
                capex=30 if index == 4 else 20,
                cash=40 if index == 4 else 20,
                total_debt=50 if index == 4 else 40,
            )
        )
    inputs = stability_from_statements(rows)
    assert inputs is not None
    assert inputs.avg_ebit_margin == pytest.approx(0.20)
    assert inputs.normalized_ebit == pytest.approx(200)
    assert inputs.adjusted_ocf == pytest.approx(162)
    assert inputs.growth_capex == pytest.approx(5)
    assert inputs.maintenance_capex == pytest.approx(-25)
    assert inputs.normalized_earnings == pytest.approx(137)
    assert inputs.excess_cash == pytest.approx(30)
    assert inputs.debt == pytest.approx(50)
    price = stability_price(inputs.normalized_earnings, inputs.debt, inputs.excess_cash, 0.15, 10)
    # 137 / 0.15 − 50 + 30 = 893.333…, divided by 10 shares.
    assert price == pytest.approx(89.3333333333)


def test_stability_price_moves_with_the_discount_rate():
    low = stability_price(137, 50, 30, 0.10, 10)
    high = stability_price(137, 50, 30, 0.20, 10)
    assert low > high


def test_currency_choice_and_share_class():
    from app.valuation.units import choose_currency_rate, share_class_scale

    kept = choose_currency_rate(
        equity=81.4e12, revenue=120e12, shares=2.06e9, price=12, market_cap=25e9, labeled_rate=0.00025
    )
    assert kept == 0.00025
    dropped = choose_currency_rate(
        equity=751e9, revenue=1.3e12, shares=2.71e9, price=1462, market_cap=4e12, labeled_rate=92
    )
    assert dropped == 1.0
    assert share_class_scale(100, 110) == 1
    assert share_class_scale(1.44e6, 2.12e9) == pytest.approx(2.12e9 / 1.44e6)
    # Price in pence, equity in pounds. The multiple is 1, so book price is 1000 pence.
    rows = [_statement(price_year_end=1000, equity=10, shares=1)]
    assert mean_price_to_book(rows, currency_rate=100) == pytest.approx(1)
    assert book_price(1, 10, 1, 100) == pytest.approx(1000)


def test_nca_and_book_price():
    assert nca_price(200, 150, 10) == pytest.approx(5)
    assert nca_price(100, 180, 10) == pytest.approx(-8)
    rows = [
        _statement(price_year_end=20, equity=100, shares=10),
        _statement(price_year_end=30, equity=100, shares=10),
    ]
    # P/B of 2 and 3, average 2.5. Current equity 120, 10 shares → 30.
    assert mean_price_to_book(rows) == pytest.approx(2.5)
    assert book_price(2.5, 120, 10) == pytest.approx(30)


def test_verdict_bands():
    strong = verdict_for(140, 100)
    slight = verdict_for(110, 100)
    fair = verdict_for(100, 100)
    rich = verdict_for(80, 100)
    assert strong is not None and strong.color == "green" and strong.key == "undervalued"
    assert "Undervalued by 40.00%" in strong.label
    assert slight is not None and slight.color == "green" and slight.key == "slightly_undervalued"
    assert fair is not None and fair.color == "orange" and fair.key == "fair"
    assert rich is not None and rich.color == "red" and "Overvalued by 20.00%" in rich.label


def test_valuation_score_anchors():
    assert valuation_score(0.70) == pytest.approx(0)
    assert valuation_score(0.50) == pytest.approx(0)
    assert valuation_score(0.85) == pytest.approx(20)
    assert valuation_score(1.0) == pytest.approx(40)
    assert valuation_score(1.25) == pytest.approx(70)
    assert valuation_score(1.50) == pytest.approx(100)
    assert valuation_score(2.0) == pytest.approx(100)


def test_grade_is_sixty_percent_quality_and_forty_percent_valuation():
    # All component scores 80. Growth price equals the market, stability is blank.
    # Valuation score at ratio 1.0 is 40. Grade = 0.6*80 + 0.4*40 = 64.
    result = assemble_grade(
        years=6,
        is_financial=False,
        price=100,
        growth_price=100,
        stability_price=None,
        book_price=None,
        cash_roic_score=80,
        roe_score=80,
        business_score=80,
        balance_score=80,
        re_score=80,
        advantage_score=80,
        pricing_score=80,
        capex_score=80,
        dividend_score=80,
        buyback_score=80,
    )
    assert result.quality == pytest.approx(80)
    assert result.valuation == pytest.approx(40)
    assert result.grade == pytest.approx(64)
    assert result.limited_history is False


def test_financials_use_book_price_and_skip_thin_history():
    financial = assemble_grade(
        years=5,
        is_financial=True,
        price=50,
        growth_price=10,
        stability_price=10,
        book_price=100,
        cash_roic_score=10,
        roe_score=80,
        business_score=10,
        balance_score=10,
        re_score=80,
        advantage_score=80,
        pricing_score=10,
        capex_score=10,
        dividend_score=80,
        buyback_score=80,
    )
    # Book/price = 2 → valuation score 100. Quality ignores the cash-flow scores.
    assert financial.valuation == pytest.approx(100)
    assert financial.management == pytest.approx(80)
    assert financial.grade == pytest.approx(0.6 * financial.quality + 40)
    thin = assemble_grade(
        years=2,
        is_financial=False,
        price=10,
        growth_price=10,
        stability_price=10,
        book_price=10,
        cash_roic_score=80,
        roe_score=80,
        business_score=80,
        balance_score=80,
        re_score=80,
        advantage_score=80,
        pricing_score=80,
        capex_score=80,
        dividend_score=80,
        buyback_score=80,
    )
    assert thin.grade is None
    assert thin.not_rated_reason
