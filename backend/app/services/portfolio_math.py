"""Position accounting. Prices stay in the trading currency until a caller converts them."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Position:
    shares: float
    cost: float
    realized: float
    invested: float


def replay(transactions: list) -> Position:
    """Average-cost replay. `transactions` need trade_date, type, shares, price, fees, and id."""
    ordered = sorted(transactions, key=lambda tx: (tx.trade_date, getattr(tx, "id", 0) or 0))
    shares = 0.0
    cost = 0.0
    realized = 0.0
    invested = 0.0
    for tx in ordered:
        fees = float(tx.fees or 0)
        kind = tx.type
        qty = float(tx.shares or 0)
        price = float(tx.price or 0)
        if kind == "buy" and qty > 0:
            cash = qty * price + fees
            cost += cash
            invested += cash
            shares += qty
        elif kind == "sell" and qty > 0 and shares > 0:
            sold = min(qty, shares)
            average = cost / shares
            cost -= average * sold
            shares -= sold
            realized += sold * price - fees - average * sold
        elif kind == "dividend":
            realized += qty * price - fees
    return Position(shares=shares, cost=cost, realized=realized, invested=invested)


def total_pnl(position: Position, price: float | None) -> float | None:
    if price is None:
        return None
    return position.shares * price - position.cost + position.realized


def total_return_pct(position: Position, price: float | None) -> float | None:
    pnl = total_pnl(position, price)
    if pnl is None or position.invested <= 0:
        return None
    return pnl / position.invested * 100
