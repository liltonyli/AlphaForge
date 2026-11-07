"""Immutable backtest records and isolated, deterministic decimal arithmetic."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation, localcontext
from enum import StrEnum
from functools import wraps

UNIVERSE = ("SPY", "QQQ", "NVDA", "AMD", "MSFT")
CENT = Decimal("0.01")
PRICE_TICK = Decimal("0.000001")
COST_TICK = Decimal("0.000000000000000000000001")
ZERO = Decimal("0.00")


class BacktestError(ValueError):
    """Invalid historical input or simulated execution request."""


class UnsupportedDataError(BacktestError):
    """Price conventions or corporate actions are unsupported by version 1."""


def decimal_math[**P, T](function: Callable[P, T]) -> Callable[P, T]:
    """Do not inherit a caller's Decimal precision, rounding or traps."""

    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
        with localcontext(Context(prec=80, rounding=ROUND_HALF_UP)):
            return function(*args, **kwargs)

    return wrapped


def number(value: Decimal | str | int | float) -> Decimal:
    if isinstance(value, bool):
        raise BacktestError("boolean is not a financial number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise BacktestError("invalid financial number") from error
    if not result.is_finite() or result.copy_abs() > Decimal("1e18"):
        raise BacktestError("financial number must be finite and within supported bounds")
    return result


@decimal_math
def money(value: Decimal | str | int | float) -> Decimal:
    return number(value).quantize(CENT)


@decimal_math
def price(value: Decimal | str | int | float) -> Decimal:
    result = number(value).quantize(PRICE_TICK)
    if result <= 0:
        raise BacktestError("price must be positive at six-decimal precision")
    return result


def check_quantity(quantity: int) -> None:
    if type(quantity) is not int or not 0 < quantity <= 1_000_000_000:
        raise BacktestError("quantity must be a positive whole-share integer <= 1e9")


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderStatus(StrEnum):
    PENDING = "pending"
    FILLED = "filled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class PriceBasis(StrEnum):
    RAW = "raw_executable"
    SPLIT_ADJUSTED = "split_adjusted"
    TOTAL_RETURN = "total_return_adjusted"


@dataclass(frozen=True)
class DataSource:
    provider: str
    dataset_id: str
    price_basis: PriceBasis
    illustrative: bool = False

    def __post_init__(self) -> None:
        if any(
            not isinstance(value, str) or not value.strip()
            for value in (self.provider, self.dataset_id)
        ):
            raise BacktestError("provider and dataset version must be nonempty strings")
        if not isinstance(self.price_basis, PriceBasis):
            raise UnsupportedDataError("an explicit PriceBasis is required")
        if type(self.illustrative) is not bool:
            raise BacktestError("illustrative must be a boolean")
        if self.provider.lower() == "synthetic" and not self.illustrative:
            raise BacktestError("synthetic data must be labelled illustrative")


@dataclass(frozen=True)
class OrderRequest:
    symbol: str
    side: Side
    quantity: int

    def __post_init__(self) -> None:
        check_quantity(self.quantity)
        if not isinstance(self.symbol, str) or not self.symbol:
            raise BacktestError("symbol must be a nonempty string")
        if not isinstance(self.side, Side):
            raise BacktestError("side must be Side.BUY or Side.SELL")


@dataclass(frozen=True)
class Order:
    order_id: str
    request: OrderRequest
    created_on: date
    eligible_on: date | None


@dataclass(frozen=True)
class OrderRecord:
    order: Order
    status: OrderStatus
    reason: str
    resolved_on: date


@dataclass(frozen=True)
class Fill:
    order: Order
    session: date
    reference_price: Decimal
    execution_price: Decimal
    fee: Decimal


@dataclass(frozen=True)
class Trade:
    fill: Fill
    notional: Decimal
    realized_pnl: Decimal
    cash_after: Decimal


@dataclass(frozen=True)
class Position:
    symbol: str
    quantity: int
    total_cost: Decimal

    @property
    @decimal_math
    def average_cost(self) -> Decimal:
        return self.total_cost / self.quantity


@dataclass(frozen=True)
class PositionValue:
    position: Position
    mark: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal


@dataclass(frozen=True)
class Snapshot:
    session: date
    cash: Decimal
    holdings: Decimal
    equity: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    fees: Decimal
    positions: tuple[PositionValue, ...]
    dividend_receivables: Decimal = ZERO
    dividend_income: Decimal = ZERO


@dataclass(frozen=True)
class SplitNotice:
    symbol: str
    numerator: int
    denominator: int


@dataclass(frozen=True)
class Bar:
    session: date
    symbol: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass(frozen=True)
class CloseContext:
    session: date
    bars: Mapping[str, Bar]
    portfolio: Snapshot
    applied_splits: tuple[SplitNotice, ...] = ()
    indicator_bars: Mapping[str, Bar] | None = None


@dataclass(frozen=True)
class Event:
    session: date
    kind: str
    order_id: str | None = None
    action_id: str | None = None
