"""Offline order contracts; no brokerage credentials or financial settlement ledger."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from functools import wraps
from types import MappingProxyType
from typing import TYPE_CHECKING

from alphaforge.backtesting.models import (
    UNIVERSE,
    BacktestError,
    OrderRequest,
    Side,
    check_quantity,
    decimal_math,
    money,
    number,
    price,
)

if TYPE_CHECKING:
    from alphaforge.backtesting.portfolio import Portfolio

ZERO = Decimal("0")


def synchronized(function: Callable) -> Callable:
    """Serialize public operations in one process; never a durable transaction."""

    @wraps(function)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return function(self, *args, **kwargs)

    return wrapped


class Code(StrEnum):
    INVALID_INPUT = "invalid_input"
    CONFIGURED = "configured"
    ACCOUNT_UPDATED = "account_updated"
    CREATED = "created"
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    FILL = "fill"
    CANCELED = "canceled"
    BROKER_REJECTED = "broker_rejected"
    KILL_ON = "kill_on"
    KILL_OFF = "kill_off"
    ACCOUNT_UNKNOWN = "account_unknown"
    STALE_STATE = "stale_state"
    SYMBOL = "symbol_not_allowed"
    ORDER_LIMIT = "order_notional_limit"
    POSITION_LIMIT = "position_exposure_limit"
    GROSS_LIMIT = "gross_exposure_limit"
    BUYING_POWER = "insufficient_buying_power"
    OVERSELL = "oversell"
    KEY_CONFLICT = "idempotency_key_conflict"
    REPLAY = "duplicate_event"
    REQUEST_REPLAY = "duplicate_request"
    INVALID_EVENT = "invalid_event"
    BROKER_UNCERTAIN = "broker_outcome_unknown"
    RECOVERY_REQUIRED = "recovery_required"
    STORAGE_FAILURE = "storage_failure"
    RECOVERED = "recovered_offline"


class PaperError(ValueError):
    """Fixed diagnostics only: provider/exception payloads are never echoed."""

    def __init__(self, code: Code) -> None:
        self.code = code
        super().__init__(code.value)


class FaultKind(StrEnum):
    """Typed recovery classification derived from validated audit provenance."""

    NONE = "none"
    STALE_INPUT_REJECTION = "stale_input_rejection"
    TRANSPORT_UNCERTAIN = "transport_uncertain"
    CLOCK = "clock"
    PROTOCOL = "protocol"
    STORAGE = "storage"
    AMBIGUOUS = "ambiguous"

    @property
    def blocks_recovery(self) -> bool:
        return self in (self.CLOCK, self.PROTOCOL, self.STORAGE, self.AMBIGUOUS)


class RecoveryPolicy(StrEnum):
    """Recovery semantics version; SQLite schema and existing audit bytes stay v1."""

    LEGACY_V1 = "legacy_v1"
    CLASSIFIED_V1 = "classified_v1"


class OrderState(StrEnum):
    CREATED = "CREATED"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"


OPEN_STATES = frozenset({OrderState.SUBMITTED, OrderState.PARTIALLY_FILLED})
TRANSITIONS = MappingProxyType(
    {
        OrderState.CREATED: frozenset({OrderState.SUBMITTED, OrderState.REJECTED}),
        OrderState.SUBMITTED: frozenset(
            {
                OrderState.PARTIALLY_FILLED,
                OrderState.FILLED,
                OrderState.CANCELED,
                OrderState.REJECTED,
            }
        ),
        OrderState.PARTIALLY_FILLED: frozenset(
            {OrderState.PARTIALLY_FILLED, OrderState.FILLED, OrderState.CANCELED}
        ),
        OrderState.FILLED: frozenset(),
        OrderState.CANCELED: frozenset(),
        OrderState.REJECTED: frozenset(),
    }
)


def require(condition: bool, code: Code = Code.INVALID_INPUT) -> None:
    if not condition:
        raise PaperError(code)


def identifier(value: str) -> None:
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value))


def utc(value: datetime) -> None:
    require(isinstance(value, datetime) and value.utcoffset() == timedelta(0))


def quantity(value: int, *, zero: bool = False) -> None:
    if zero and type(value) is int and value == 0:
        return
    try:
        check_quantity(value)
    except BacktestError:
        raise PaperError(Code.INVALID_INPUT) from None


def amount(value: Decimal, *, positive: bool = False, tick: str | None = None) -> Decimal:
    """Reuse audited arithmetic bounds; reject, rather than round, typed inputs."""
    require(type(value) is Decimal)
    try:
        number(value)
        parts = value.as_tuple()
        require(len(parts.digits) <= 32 and abs(parts.exponent) <= 24)
        require(value > 0 if positive else value >= 0)
        if tick == "price":
            require(price(value) == value)
        elif tick == "cent":
            require(money(value) == value)
    except BacktestError:
        raise PaperError(Code.INVALID_INPUT) from None
    return value


@dataclass(frozen=True)
class Quote:
    symbol: str
    price: Decimal
    observed_at: datetime

    def __post_init__(self) -> None:
        require(self.symbol in UNIVERSE)
        amount(self.price, positive=True, tick="price")
        utc(self.observed_at)


@dataclass(frozen=True)
class Holding:
    symbol: str
    quantity: int

    def __post_init__(self) -> None:
        require(self.symbol in UNIVERSE)
        quantity(self.quantity)


@dataclass(frozen=True)
class AccountState:
    """Explicit unreserved USD cash state, attested through a broker event sequence.

    This is synthetic input, not authenticated broker state. A fill invalidates the
    core's copy until a newer reconciled snapshot is explicitly supplied.
    """

    revision: int
    through_sequence: int
    observed_at: datetime
    cash: Decimal
    buying_power: Decimal
    holdings: tuple[Holding, ...]
    quotes: tuple[Quote, ...]

    def __post_init__(self) -> None:
        require(type(self.revision) is int and self.revision > 0)
        require(type(self.through_sequence) is int and self.through_sequence >= 0)
        utc(self.observed_at)
        amount(self.cash)
        amount(self.buying_power)
        require(self.buying_power <= self.cash)  # No margin, credit or unsettled-cash assumptions.
        for values, kind in ((self.holdings, Holding), (self.quotes, Quote)):
            require(type(values) is tuple and all(type(v) is kind for v in values))
            require(len({v.symbol for v in values}) == len(values))
        require(all(q.observed_at <= self.observed_at for q in self.quotes))
        require({h.symbol for h in self.holdings} <= {q.symbol for q in self.quotes})
        amount(self.equity, positive=True)

    @property
    @decimal_math
    def equity(self) -> Decimal:
        marks = {q.symbol: q.price for q in self.quotes}
        return self.cash + sum((h.quantity * marks[h.symbol] for h in self.holdings), ZERO)

    @classmethod
    def from_portfolio(
        cls,
        portfolio: Portfolio,
        *,
        session: date,
        revision: int,
        through_sequence: int,
        observed_at: datetime,
        buying_power: Decimal,
        quotes: tuple[Quote, ...],
    ) -> AccountState:
        """Bridge the existing ledger without replaying/settling paper fills in it."""
        utc(observed_at)
        require(type(session) is date and session <= observed_at.date())
        snapshot = portfolio.snapshot(session, {q.symbol: q.price for q in quotes})
        require(snapshot.dividend_receivables == 0)  # No paper corporate-action model yet.
        return cls(
            revision,
            through_sequence,
            observed_at,
            snapshot.cash,
            buying_power,
            tuple(Holding(v.position.symbol, v.position.quantity) for v in snapshot.positions),
            quotes,
        )


@dataclass(frozen=True)
class PaperLimits:
    """Explicit absolute USD caps (not portfolio weights), and maximum observation age."""

    max_order_notional: Decimal
    max_position_exposure: Decimal
    max_gross_exposure: Decimal
    allowed_symbols: tuple[str, ...]
    max_state_age: timedelta

    def __post_init__(self) -> None:
        for value in (
            self.max_order_notional,
            self.max_position_exposure,
            self.max_gross_exposure,
        ):
            amount(value, positive=True)
        require(
            type(self.allowed_symbols) is tuple
            and bool(self.allowed_symbols)
            and all(type(symbol) is str for symbol in self.allowed_symbols)
            and len(set(self.allowed_symbols)) == len(self.allowed_symbols)
            and set(self.allowed_symbols) <= set(UNIVERSE)
        )
        require(
            isinstance(self.max_state_age, timedelta)
            and timedelta(0) < self.max_state_age <= timedelta(minutes=5)
        )


@dataclass(frozen=True)
class OrderIntent:
    """Whole-share limit order with an explicit total fee budget; no market orders."""

    request: OrderRequest
    limit_price: Decimal
    fee_budget: Decimal

    def __post_init__(self) -> None:
        require(type(self.request) is OrderRequest)
        amount(self.limit_price, positive=True, tick="price")
        amount(self.fee_budget, tick="cent")


@dataclass(frozen=True)
class OrderRecord:
    order_id: str
    idempotency_key: str
    intent: OrderIntent
    state: OrderState
    created_at: datetime
    filled_quantity: int = 0
    filled_notional: Decimal = ZERO
    fees: Decimal = ZERO
    acknowledged: bool = False
    reason: Code = Code.CREATED

    @property
    def remaining_quantity(self) -> int:
        return (
            self.intent.request.quantity - self.filled_quantity if self.state in OPEN_STATES else 0
        )

    @property
    @decimal_math
    def reserved_cash(self) -> Decimal:
        return (
            self.remaining_quantity * self.intent.limit_price
            if self.intent.request.side == Side.BUY
            else ZERO
        )

    @property
    def reserved_shares(self) -> int:
        return self.remaining_quantity if self.intent.request.side == Side.SELL else 0

    @property
    @decimal_math
    def reserved_fees(self) -> Decimal:
        return self.intent.fee_budget - self.fees if self.state in OPEN_STATES else ZERO

    def __post_init__(self) -> None:
        identifier(self.order_id)
        identifier(self.idempotency_key)
        require(type(self.intent) is OrderIntent and type(self.state) is OrderState)
        utc(self.created_at)
        quantity(self.filled_quantity, zero=True)
        amount(self.filled_notional)
        amount(self.fees, tick="cent")
        require(type(self.acknowledged) is bool and type(self.reason) is Code)
        require(self.fees <= self.intent.fee_budget)
        require(self.filled_quantity <= self.intent.request.quantity)
        require((self.filled_quantity == 0) == (self.filled_notional == 0))
        if self.state == OrderState.FILLED:
            require(self.filled_quantity == self.intent.request.quantity and self.acknowledged)
        elif self.state == OrderState.PARTIALLY_FILLED:
            require(0 < self.filled_quantity < self.intent.request.quantity and self.acknowledged)
        elif self.state in (OrderState.CREATED, OrderState.SUBMITTED, OrderState.REJECTED):
            require(self.filled_quantity == 0 and self.fees == 0)
        else:
            require(self.filled_quantity < self.intent.request.quantity and self.acknowledged)


@dataclass(frozen=True)
class BrokerEvent:
    event_id: str
    sequence: int
    order_id: str
    occurred_at: datetime
    state: OrderState
    cumulative_quantity: int
    fill_price: Decimal | None = None
    fee: Decimal = ZERO  # Incremental fee for this fill, not cumulative.

    def __post_init__(self) -> None:
        identifier(self.event_id)
        identifier(self.order_id)
        require(type(self.sequence) is int and self.sequence > 0)
        utc(self.occurred_at)
        require(type(self.state) is OrderState and self.state != OrderState.CREATED)
        quantity(self.cumulative_quantity, zero=True)
        amount(self.fee, tick="cent")
        if self.state in (OrderState.PARTIALLY_FILLED, OrderState.FILLED):
            amount(self.fill_price, positive=True, tick="price")
        else:
            require(self.fill_price is None and self.fee == 0)


@dataclass(frozen=True)
class AuditEntry:
    sequence: int
    occurred_at: datetime | None  # Unknown on clock failure; never backdate an invented time.
    code: Code
    order: OrderRecord | None = None
    broker_event: BrokerEvent | None = None
    account: AccountState | None = None
    limits: PaperLimits | None = None

    @property
    def recovery_fault(self) -> FaultKind:
        """Unknown STALE_STATE provenance remains hard; no message parsing or defaults.

        Only the precise rejection shape emitted by submit's risk handler is
        recoverable. Journal replay must validate this record before trusting it.
        This property adds no serialized field, preserving schema-v1 audit bytes.
        """
        if type(self.code) is not Code:
            return FaultKind.AMBIGUOUS
        if self.code is Code.STALE_STATE:
            if self.broker_event is not None or self.account is not None or self.limits is not None:
                return FaultKind.AMBIGUOUS
            order = self.order
            if (
                type(order) is OrderRecord
                and order.state is OrderState.REJECTED
                and order.reason is Code.STALE_STATE
                and order.acknowledged is False
                and order.filled_quantity == 0
                and order.filled_notional == 0
                and order.fees == 0
                and type(self.occurred_at) is datetime
                and self.occurred_at == order.created_at
            ):
                return FaultKind.STALE_INPUT_REJECTION
            if order is None and self.occurred_at is None:
                return FaultKind.CLOCK
            return FaultKind.AMBIGUOUS
        return {
            Code.INVALID_EVENT: FaultKind.PROTOCOL,
            Code.STORAGE_FAILURE: FaultKind.STORAGE,
            Code.BROKER_UNCERTAIN: FaultKind.TRANSPORT_UNCERTAIN,
        }.get(self.code, FaultKind.NONE)
