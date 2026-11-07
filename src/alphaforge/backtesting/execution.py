"""Deterministic all-or-none next-open fills and strategy-independent research limits."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from alphaforge.backtesting.models import (
    UNIVERSE,
    BacktestError,
    Fill,
    Order,
    OrderStatus,
    Side,
    Trade,
    check_quantity,
    decimal_math,
    money,
    number,
    price,
)
from alphaforge.backtesting.portfolio import Portfolio


@dataclass(frozen=True)
class RiskLimits:
    starting_cash: Decimal = Decimal("2000.00")
    max_gross_exposure: Decimal = Decimal("1")
    max_position_weight: Decimal = Decimal("1")
    max_order_shares: int = 1000
    max_order_notional: Decimal = Decimal("2000.00")

    def __post_init__(self) -> None:
        for field in ("starting_cash", "max_order_notional"):
            value = money(getattr(self, field))
            if value <= 0:
                raise BacktestError(f"{field} must be positive")
            object.__setattr__(self, field, value)
        for field in ("max_gross_exposure", "max_position_weight"):
            value = number(getattr(self, field))
            if not 0 < value <= 1:
                raise BacktestError(f"{field} must be in (0, 1]; leverage is unsupported")
            object.__setattr__(self, field, value)
        check_quantity(self.max_order_shares)


@dataclass(frozen=True)
class ExecutionCosts:
    flat_fee: Decimal = Decimal("0")
    per_share_fee: Decimal = Decimal("0")
    slippage_bps: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        for field in ("flat_fee", "per_share_fee", "slippage_bps"):
            value = number(getattr(self, field))
            if value < 0 or (field == "slippage_bps" and value >= 10000):
                raise BacktestError("costs must be nonnegative; slippage must be < 10000 bps")
            object.__setattr__(self, field, value)


class ExecutionSimulator:
    def __init__(self, limits: RiskLimits, costs: ExecutionCosts) -> None:
        self.limits, self.costs = limits, costs

    @decimal_math
    def execute(
        self,
        order: Order,
        portfolio: Portfolio,
        session: date,
        opens: Mapping[str, Decimal],
        volumes: Mapping[str, Decimal],
    ) -> Trade:
        portfolio.prepare_order(order)
        try:
            return self._execute(order, portfolio, session, opens, volumes)
        except BacktestError:
            if portfolio.order_status(order.order_id) == OrderStatus.PENDING:
                portfolio.finish_order(order.order_id, OrderStatus.REJECTED)
            raise

    def _execute(
        self,
        order: Order,
        portfolio: Portfolio,
        session: date,
        opens: Mapping[str, Decimal],
        volumes: Mapping[str, Decimal],
    ) -> Trade:
        request = order.request
        if session != order.eligible_on or session <= order.created_on:
            raise BacktestError("order is not eligible for this session")
        if request.symbol not in UNIVERSE:
            raise BacktestError("symbol outside initial US equity/ETF universe")
        check_quantity(request.quantity)
        if request.quantity > self.limits.max_order_shares:
            raise BacktestError("order share limit exceeded")
        if request.symbol not in opens or request.symbol not in volumes:
            raise BacktestError("missing open or volume; order is not carried forward")
        if number(volumes[request.symbol]) <= 0:
            raise BacktestError("zero-volume/unavailable session; order is not carried forward")
        reference = price(opens[request.symbol])
        direction = Decimal(1) if request.side == Side.BUY else Decimal(-1)
        execution_price = price(reference * (1 + direction * self.costs.slippage_bps / 10000))
        notional = number(execution_price * request.quantity)
        if notional > self.limits.max_order_notional:
            raise BacktestError("order notional limit exceeded")
        fee = money(self.costs.flat_fee + self.costs.per_share_fee * request.quantity)
        old = portfolio.positions.get(request.symbol)
        held = old.quantity if old else 0
        if request.side == Side.SELL and request.quantity > held:
            raise BacktestError("sell exceeds held shares")
        projected_cash = portfolio.cash - direction * notional - fee
        if projected_cash < 0:
            raise BacktestError("insufficient cash including fees")
        current = portfolio.snapshot(session, opens)
        previous_values = {value.position.symbol: value.market_value for value in current.positions}
        projected_values = previous_values.copy()
        projected_values[request.symbol] = (
            previous_values.get(request.symbol, Decimal(0))
            + direction * reference * request.quantity
        )
        gross = sum(projected_values.values(), Decimal(0))
        equity = projected_cash + gross + current.dividend_receivables
        # Buys must satisfy every limit. Sales can reduce a passive breach, but
        # cannot introduce or worsen one (including through fees on other holdings).
        buying = request.side == Side.BUY
        if gross > equity * self.limits.max_gross_exposure and (
            buying or gross * current.equity > current.holdings * equity
        ):
            raise BacktestError("maximum gross exposure exceeded")
        for symbol, value in projected_values.items():
            if value > equity * self.limits.max_position_weight and (
                buying or value * current.equity > previous_values.get(symbol, Decimal(0)) * equity
            ):
                raise BacktestError(f"maximum position weight exceeded: {symbol}")
        return portfolio.apply_fill(Fill(order, session, reference, execution_price, fee))
