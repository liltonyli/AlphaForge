"""Long-only USD ledger retaining sub-cent cash and residual-conserving pooled cost."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from alphaforge.backtesting.actions import ActionRecord, CashDividend, Receivable, Split
from alphaforge.backtesting.models import (
    COST_TICK,
    ZERO,
    BacktestError,
    Fill,
    Order,
    OrderStatus,
    Position,
    PositionValue,
    Side,
    Snapshot,
    Trade,
    check_quantity,
    decimal_math,
    money,
    number,
    price,
)


class Portfolio:
    """Single-run ledger; fills and corporate actions validate before mutation."""

    def __init__(self, starting_cash: Decimal = Decimal("2000")) -> None:
        self._starting_cash = money(starting_cash)
        if self._starting_cash <= 0:
            raise BacktestError("starting cash must be positive")
        self._cash = self._starting_cash
        self._positions: dict[str, Position] = {}
        # Reset on buys and splits. Partial-sale allocations use this fixed pool rather
        # than repeatedly dividing an already rounded remaining cost.
        self._cost_pools: dict[str, tuple[Decimal, int]] = {}
        self._realized = ZERO
        self._fees = ZERO
        self._orders: dict[str, Order] = {}
        self._order_states: dict[str, OrderStatus] = {}
        self._last_fill: date | None = None
        self._action_ids: set[str] = set()
        self._action_keys: set[tuple[str, str, date]] = set()
        self._receivables: dict[str, Receivable] = {}
        self._paid_dividends: set[str] = set()
        self._dividend_income = ZERO

    @property
    def cash(self) -> Decimal:
        return self._cash

    @property
    def starting_cash(self) -> Decimal:
        return self._starting_cash

    @property
    def positions(self) -> Mapping[str, Position]:
        return MappingProxyType(self._positions.copy())

    @property
    def receivables(self) -> Mapping[str, Receivable]:
        return MappingProxyType(self._receivables.copy())

    def _prepare_action(self, identifier: str, session: date, kind: str, symbol: str) -> None:
        if identifier in self._action_ids or (kind, symbol, session) in self._action_keys:
            raise BacktestError("corporate action already applied")
        if self._last_fill is not None and session < self._last_fill:
            raise BacktestError("corporate action violates chronological ledger order")

    @decimal_math
    def apply_split(self, event: Split) -> ActionRecord:
        self._prepare_action(event.event_id, event.session, "split", event.symbol)
        old = self._positions.get(event.symbol, Position(event.symbol, 0, ZERO))
        product = old.quantity * event.numerator
        if product % event.denominator:
            raise BacktestError(
                "fractional split entitlement unsupported; no ownership rounded away"
            )
        quantity = product // event.denominator
        if quantity > 10**9:
            raise BacktestError("post-split quantity exceeds supported bounds")
        if quantity:
            self._positions[event.symbol] = Position(event.symbol, quantity, old.total_cost)
            # Re-anchor remaining booked cost in the new share units. No cost,
            # realized P&L, cash or allocation residual is discarded.
            self._cost_pools[event.symbol] = (old.total_cost, quantity)
        self._action_ids.add(event.event_id)
        self._action_keys.add(("split", event.symbol, event.session))
        self._last_fill = event.session
        return ActionRecord(
            event.event_id,
            event.symbol,
            event.session,
            "split",
            old.quantity,
            quantity,
            old.total_cost,
            old.total_cost,
        )

    @decimal_math
    def accrue_dividend(self, event: CashDividend) -> ActionRecord:
        self._prepare_action(event.event_id, event.session, "dividend", event.symbol)
        position = self._positions.get(event.symbol, Position(event.symbol, 0, ZERO))
        amount = number(event.amount_per_share * position.quantity)
        self._receivables[event.event_id] = Receivable(event, position.quantity, amount)
        self._dividend_income += amount
        self._action_ids.add(event.event_id)
        self._action_keys.add(("dividend", event.symbol, event.session))
        self._last_fill = event.session
        return ActionRecord(
            event.event_id,
            event.symbol,
            event.session,
            "dividend_entitlement",
            position.quantity,
            position.quantity,
            position.total_cost,
            position.total_cost,
            receivable_change=amount,
            dividend_income=amount,
        )

    @decimal_math
    def pay_dividend(self, event_id: str, session: date) -> ActionRecord:
        if event_id in self._paid_dividends or event_id not in self._receivables:
            raise BacktestError("dividend payment is duplicate or has no entitlement event")
        receivable = self._receivables[event_id]
        if session != receivable.dividend.payment_date or (
            self._last_fill is not None and session < self._last_fill
        ):
            raise BacktestError(
                "dividend must be paid on its explicit payment date in ledger order"
            )
        self._cash += receivable.amount
        self._receivables.pop(event_id)
        self._paid_dividends.add(event_id)
        self._last_fill = session
        position = self._positions.get(
            receivable.dividend.symbol, Position(receivable.dividend.symbol, 0, ZERO)
        )
        return ActionRecord(
            event_id,
            receivable.dividend.symbol,
            session,
            "dividend_payment",
            position.quantity,
            position.quantity,
            position.total_cost,
            position.total_cost,
            cash_change=receivable.amount,
            receivable_change=-receivable.amount,
        )

    def has_filled(self, order_id: str) -> bool:
        return self.order_status(order_id) == OrderStatus.FILLED

    def order_status(self, order_id: str) -> OrderStatus | None:
        return self._order_states.get(order_id)

    def register_order(self, order: Order) -> None:
        if not isinstance(order.order_id, str) or not order.order_id:
            raise BacktestError("order ID must be a nonempty string")
        if order.order_id in self._orders:
            raise BacktestError("order ID is already registered")
        self._orders[order.order_id] = order
        self._order_states[order.order_id] = OrderStatus.PENDING

    def prepare_order(self, order: Order) -> None:
        """Auto-register direct calls; never reopen a terminal identity."""
        if not isinstance(order.order_id, str) or not order.order_id:
            raise BacktestError("order ID must be a nonempty string")
        if order.order_id not in self._orders:
            self.register_order(order)
        status = self._order_states[order.order_id]
        if status != OrderStatus.PENDING:
            raise BacktestError(f"order already {status.value} (terminal)")
        if self._orders[order.order_id] != order:
            raise BacktestError("order ID reused with different details")

    def finish_order(self, order_id: str, status: OrderStatus) -> None:
        """Resolve without a fill; successful fills are committed by apply_fill."""
        if status not in (OrderStatus.REJECTED, OrderStatus.EXPIRED):
            raise BacktestError("only rejection or expiry can resolve an unfilled order")
        if self.order_status(order_id) != OrderStatus.PENDING:
            raise BacktestError("order is unregistered or terminal")
        self._order_states[order_id] = status

    @decimal_math
    def apply_fill(self, fill: Fill) -> Trade:
        self.prepare_order(fill.order)
        try:
            return self._apply_fill(fill)
        except BacktestError:
            self.finish_order(fill.order.order_id, OrderStatus.REJECTED)
            raise

    def _apply_fill(self, fill: Fill) -> Trade:
        order, request = fill.order, fill.order.request
        check_quantity(request.quantity)
        if (
            order.eligible_on is None
            or fill.session != order.eligible_on
            or fill.session <= order.created_on
            or (self._last_fill is not None and fill.session < self._last_fill)
        ):
            raise BacktestError("fill violates chronological next-session eligibility")
        execution_price = price(fill.execution_price)
        price(fill.reference_price)
        fee = money(fill.fee)
        if number(fill.fee) < 0 or fee != fill.fee:
            raise BacktestError("fill fee must be nonnegative and cent-exact")
        if execution_price != fill.execution_price:
            raise BacktestError("fill price must be six-decimal exact")
        notional = number(execution_price * request.quantity)
        old = self._positions.get(request.symbol, Position(request.symbol, 0, ZERO))
        realized = ZERO
        if request.side == Side.BUY:
            cash = self._cash - notional - fee
            updated = Position(
                request.symbol, old.quantity + request.quantity, old.total_cost + notional + fee
            )
        elif request.side == Side.SELL:
            if request.quantity > old.quantity:
                raise BacktestError("sell exceeds held shares")
            remaining_quantity = old.quantity - request.quantity
            pool_cost, pool_quantity = self._cost_pools[request.symbol]
            remaining_cost = (
                (pool_cost * remaining_quantity / pool_quantity).quantize(COST_TICK)
                if remaining_quantity
                else ZERO
            )
            # Full liquidation releases the exact remaining balance, including
            # allocation residuals; selling the same total in parts gives the
            # same remaining cost against this fixed purchase pool.
            released = old.total_cost - remaining_cost
            realized = notional - fee - released
            cash = self._cash + notional - fee
            updated = Position(request.symbol, remaining_quantity, remaining_cost)
        else:
            raise BacktestError("unsupported order side")
        if cash < 0:
            raise BacktestError("insufficient cash including fees")
        # Commit only after every check succeeds.
        self._cash = cash
        if updated.quantity:
            self._positions[request.symbol] = updated
            if request.side == Side.BUY:
                self._cost_pools[request.symbol] = (updated.total_cost, updated.quantity)
        else:
            self._positions.pop(request.symbol, None)
            self._cost_pools.pop(request.symbol, None)
        self._realized += realized
        self._fees += fee
        self._order_states[order.order_id] = OrderStatus.FILLED
        self._last_fill = fill.session
        return Trade(fill, notional, realized, self._cash)

    @decimal_math
    def snapshot(self, session: date, marks: Mapping[str, Decimal]) -> Snapshot:
        if self._last_fill is not None and session < self._last_fill:
            raise BacktestError("cannot mark current holdings before their last fill")
        values = []
        for symbol, position in sorted(self._positions.items()):
            if symbol not in marks:
                raise BacktestError(f"missing valuation mark for {symbol}; no stale-price filling")
            mark = price(marks[symbol])
            value = number(mark * position.quantity)
            values.append(PositionValue(position, mark, value, value - position.total_cost))
        holdings = sum((value.market_value for value in values), ZERO)
        unrealized = sum((value.unrealized_pnl for value in values), ZERO)
        receivables = sum((value.amount for value in self._receivables.values()), ZERO)
        equity = self._cash + holdings + receivables
        if equity != self._starting_cash + self._realized + unrealized + self._dividend_income:
            raise BacktestError("ledger reconciliation failed")
        return Snapshot(
            session,
            self._cash,
            holdings,
            equity,
            self._realized,
            unrealized,
            self._fees,
            tuple(values),
            receivables,
            self._dividend_income,
        )
