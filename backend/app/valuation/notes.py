"""Decisions where the archived methodology was ambiguous.

These strings are shown on the valuation tab and covered by the README.
"""

INTERPRETATIONS: list[dict[str, str]] = [
    {
        "id": "stability-sign",
        "title": "Stability Price maintenance capex",
        "text": (
            "The archived FAQ defines maintenance capex as growth capex minus latest capex, "
            "then adds that figure to adjusted operating cash flow. The sign looks backwards "
            "next to the usual phrase \"maintenance capex = total capex − growth capex\", but "
            "the two readings are the same equation: adding (growth capex − latest capex) "
            "deducts standard maintenance capex. ValueLens implements that identity. Capex is "
            "stored as a positive cash outlay because Yahoo reports it as a negative flow. "
            "Growth capex is zero when revenue does not rise, so a shrinking business treats "
            "all capex as maintenance."
        ),
    },
    {
        "id": "ppe-ratio",
        "title": "What \"investment in PPE / revenue\" means",
        "text": (
            "The FAQ's growth-capex step multiplies an average \"investment in PPE / revenue\" "
            "by the change in revenue. That phrase can mean capex intensity or the balance-sheet "
            "PPE-to-sales ratio. ValueLens uses Greenwald's PPE-to-sales ratio (net PPE / revenue), "
            "which estimates the capital required to support an extra dollar of sales. When PPE "
            "is missing, growth capex is zero and the entire latest capex is treated as maintenance."
        ),
    },
    {
        "id": "reverse-range",
        "title": "Implied growth search range",
        "text": (
            "The archived script searched the growth input g over [-5, 5]. In the discounted-cash-flow "
            "code, g is a decimal (0.15 means 15%), because a slider value of 15% enters the factor "
            "1 + 0.75 × g. Searching down to -5 makes those factors negative and the price meaningless. "
            "ValueLens bisects g over [-0.90, 1.50]. If today's price sits outside that range, the "
            "bound is reported and marked as outside the search."
        ),
    },
    {
        "id": "growth-clamp",
        "title": "Default growth versus the slider",
        "text": (
            "Historical growth is the median of year-over-year rates and overlapping 3, 5, 7, and "
            "10-year compound rates, using only spans whose endpoints are positive. Each rate is "
            "annualized by the time between the two period-end dates, so a gap of several years "
            "is not entered as a one-year change. Rates outside "
            "[-80%, +150%] are dropped before the median so one blowout year does not dominate. "
            "The FAQ capped the starting assumption at 20% even though the slider runs from -25% "
            "to +25%. The stored default is clamped to ±20%. The slider can still move to ±25%."
        ),
    },
    {
        "id": "norm-fcf",
        "title": "Normalized free cash flow",
        "text": (
            "The starting free cash flow is the latest year when it is positive and within 50% of "
            "the median of recent positive years. Otherwise it is the average of the positive free "
            "cash flows in the last five years. A string of negative free cash flow leaves the "
            "Growth Price blank."
        ),
    },
    {
        "id": "grade",
        "title": "ValueLens Grade",
        "text": (
            "The original 0–100 grade was never published. ValueLens uses a documented substitute: "
            "60% quality and 40% valuation. Quality is the average of Management, Financial Strength, "
            "Economic Moat, and Dividends & Buybacks. The valuation slice maps fair-value / price "
            "from 0.70 → 0, 1.00 → 40, and 1.50 → 100, linearly. For operating companies that slice "
            "is 70% Growth Price and 30% Stability Price. Financial companies use Book Price only. "
            "The badge itself follows the primary fair value (Growth Price, or Book Price for "
            "financials), so the headline verdict matches the price shown in the banner."
        ),
    },
    {
        "id": "history",
        "title": "Years of history",
        "text": (
            "The original site skipped companies with fewer than five annual years. Yahoo Finance "
            "often returns four or five. ValueLens rates a company once three annual years are "
            "stored. A row with a date but no reported figures is not counted. The grade is "
            "flagged as limited history until five years with figures are present. "
            "SEC EDGAR can extend US filers when USE_EDGAR=1."
        ),
    },
    {
        "id": "badge-color",
        "title": "Undervalued and overvalued colors",
        "text": (
            "Margin = fair value / price × 100. Above 130 the original site used green, from 105 to "
            "130 orange (\"slightly undervalued\"), from 95 to 105 orange (\"fairly valued\"), and "
            "at or below 95 red. ValueLens keeps those cutoffs and the word \"slightly\", but paints "
            "every undervalued result green and every overvalued result red so lists scan the way "
            "the verdict is meant to be read. Fairly valued stays amber."
        ),
    },
    {
        "id": "tax-and-addbacks",
        "title": "Tax and add-backs",
        "text": (
            "Normalized EBIT is the five-year average EBIT margin times latest revenue, taxed at the "
            "FAQ's 38% rate (not today's statutory rate). Adjusted operating cash flow then adds back "
            "20% of depreciation and amortization, 25% of SG&A, and 25% of R&D. Excess cash is "
            "cash above 1% of revenue, floored at zero. Debt is interest-bearing total debt. "
            "Net-current-asset value still subtracts all liabilities, which is Graham's definition "
            "and is not the same debt figure."
        ),
    },
    {
        "id": "currency",
        "title": "Currency",
        "text": (
            "Fair values are expressed in the trading currency. When the statements use a different "
            "currency, a currency rate converts them before dividing by shares. London listings quoted "
            "in pence (GBp) are converted at 100 pence per pound. If the labeled currency makes "
            "price-to-book absurd and the unconverted figures look normal, the label is ignored. "
            "A share count that differs from the traded class by more than double — a second class "
            "or an ADR bundle — is scaled so book value matches the quoted shares. Market-cap bands "
            "use US dollars so a yen quote is not treated as a mega cap. When free cash flow is "
            "negative and the no-growth value is below zero, the headline uses Book Price if equity "
            "per share is positive."
        ),
    },
]
