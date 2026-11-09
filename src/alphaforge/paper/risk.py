"""Shared pure exposure arithmetic for already validated, explicitly scoped inputs."""

from decimal import Decimal

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.models import (
    ZERO,
    Code,
    Holding,
    OrderIntent,
    OrderRecord,
    PaperLimits,
    Quote,
    require,
)


@decimal_math
def check_projection(
    intent: OrderIntent,
    limits: PaperLimits,
    *,
    positions: tuple[Holding, ...],
    quotations: tuple[Quote, ...],
    pending: tuple[OrderRecord, ...],
    buying_power: Decimal,
    equity: Decimal,
) -> None:
    """No state changes or evidence acquisition; callers validate inputs/freshness.

    buying_power must have declared reservation semantics. This function does not
    infer how a broker balance overlaps local reservations or authenticate inputs.
    """
    request = intent.request
    quotes = {q.symbol: q for q in quotations}
    reference = quotes[request.symbol].price
    require(
        request.quantity * max(reference, intent.limit_price) <= limits.max_order_notional,
        Code.ORDER_LIMIT,
    )
    holdings = {h.symbol: h.quantity for h in positions}
    exposures = {s: q * quotes[s].price for s, q in holdings.items()}
    projected_shares = holdings.copy()
    cash_reserved, fees_reserved, premiums = ZERO, ZERO, ZERO
    sales: dict[str, int] = {}
    remaining = [(o.intent, o.intent.request.quantity - o.filled_quantity, o.fees) for o in pending]
    remaining.append((intent, request.quantity, ZERO))
    for proposed, shares, paid_fees in remaining:
        symbol = proposed.request.symbol
        fees_reserved += proposed.fee_budget - paid_fees
        if proposed.request.side == Side.BUY:
            projected_shares[symbol] = projected_shares.get(symbol, 0) + shares
            cash_reserved += shares * proposed.limit_price
            exposures[symbol] = exposures.get(symbol, ZERO) + shares * max(
                proposed.limit_price, quotes[symbol].price
            )
            premiums += shares * max(proposed.limit_price - quotes[symbol].price, ZERO)
        else:
            sales[symbol] = sales.get(symbol, 0) + shares
    require(all(shares <= holdings.get(s, 0) for s, shares in sales.items()), Code.OVERSELL)
    require(cash_reserved + fees_reserved <= buying_power, Code.BUYING_POWER)
    # Sales never lend future proceeds or exposure capacity to another order.
    # A sale can reduce a passive absolute-cap breach; it cannot add long exposure.
    if request.side == Side.BUY:
        require(all(shares <= 10**9 for shares in projected_shares.values()), Code.POSITION_LIMIT)
        equity_floor = equity - fees_reserved - premiums
        gross = sum(exposures.values(), ZERO)
        require(
            gross <= limits.max_gross_exposure and gross <= equity_floor,
            Code.GROSS_LIMIT,
        )
        require(
            all(value <= limits.max_position_exposure for value in exposures.values()),
            Code.POSITION_LIMIT,
        )
