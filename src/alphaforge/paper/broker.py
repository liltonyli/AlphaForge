"""Broker-shaped interface and deterministic in-memory mock; no network implementation."""

from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from threading import RLock
from typing import Protocol

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.models import (
    OPEN_STATES,
    ZERO,
    BrokerEvent,
    Code,
    OrderRecord,
    OrderState,
    PaperError,
    amount,
    identifier,
    quantity,
    require,
    synchronized,
    utc,
)


class Broker(Protocol):
    """Future adapter seam; Phase 3A's core only permits the concrete MockBroker.

    A future adapter must normalize events and reconcile its journal. This protocol
    alone provides neither broker authentication nor crash-safe idempotency.
    """

    @property
    def sequence(self) -> int: ...

    def submit(self, order: OrderRecord, at: datetime) -> BrokerEvent: ...

    def cancel(self, order_id: str, at: datetime) -> BrokerEvent: ...


class FailureMode(StrEnum):
    NONE = "none"
    REJECT = "reject_before_acceptance"
    UNCERTAIN = "raise_after_acceptance"


class MockBroker:
    """Explicitly authored fills only; no automatic matching, cash or P&L ledger."""

    def __init__(self, failure: FailureMode = FailureMode.NONE) -> None:
        require(type(failure) is FailureMode)
        self._lock = RLock()
        self._failure = failure
        self._attached = False
        self._orders: dict[str, OrderRecord] = {}
        self._keys: dict[str, BrokerEvent] = {}
        self._cancels: dict[str, BrokerEvent] = {}
        self._events: list[BrokerEvent] = []
        self._submit_calls = 0

    @property
    @synchronized
    def sequence(self) -> int:
        return len(self._events)

    @property
    @synchronized
    def events(self) -> tuple[BrokerEvent, ...]:
        return tuple(self._events)

    @property
    @synchronized
    def submit_calls(self) -> int:
        return self._submit_calls

    @synchronized
    def attach_fresh(self) -> None:
        require(not self._attached and not self._events, Code.RECOVERY_REQUIRED)
        self._attached = True

    def _emit(
        self,
        order: OrderRecord,
        at: datetime,
        *,
        fill_price: Decimal | None = None,
        fee: Decimal = ZERO,
    ) -> BrokerEvent:
        utc(at)
        require(at >= order.created_at and (not self._events or at >= self._events[-1].occurred_at))
        seq = len(self._events) + 1
        event = BrokerEvent(
            f"mock-{seq:08d}",
            seq,
            order.order_id,
            at,
            order.state,
            order.filled_quantity,
            fill_price,
            fee,
        )
        self._events.append(event)
        self._orders[order.order_id] = order
        return event

    @synchronized
    def submit(self, order: OrderRecord, at: datetime) -> BrokerEvent:
        require(self._attached, Code.RECOVERY_REQUIRED)
        require(type(order) is OrderRecord and order.state == OrderState.SUBMITTED)
        identifier(order.order_id)
        identifier(order.idempotency_key)
        self._submit_calls += 1
        if order.idempotency_key in self._keys:
            event = self._keys[order.idempotency_key]
            previous = self._orders[event.order_id]
            require(
                previous.intent == order.intent and previous.order_id == order.order_id,
                Code.KEY_CONFLICT,
            )
            return event
        require(order.order_id not in self._orders, Code.KEY_CONFLICT)
        mode, self._failure = self._failure, FailureMode.NONE
        state = OrderState.REJECTED if mode == FailureMode.REJECT else OrderState.SUBMITTED
        accepted = replace(order, state=state, acknowledged=True)
        event = self._emit(accepted, at)
        self._keys[order.idempotency_key] = event
        if mode == FailureMode.UNCERTAIN:
            # Acceptance already happened. A caller must not treat this as rejection/retry.
            raise PaperError(Code.BROKER_UNCERTAIN)
        return event

    @synchronized
    @decimal_math
    def fill(
        self, order_id: str, shares: int, execution_price: Decimal, fee: Decimal, at: datetime
    ) -> BrokerEvent:
        require(order_id in self._orders, Code.INVALID_EVENT)
        order = self._orders[order_id]
        require(order.state in OPEN_STATES, Code.INVALID_EVENT)
        quantity(shares)
        amount(execution_price, positive=True, tick="price")
        amount(fee, tick="cent")
        total = order.filled_quantity + shares
        require(total <= order.intent.request.quantity, Code.INVALID_EVENT)
        require(order.fees + fee <= order.intent.fee_budget, Code.INVALID_EVENT)
        limit = order.intent.limit_price
        require(
            execution_price <= limit
            if order.intent.request.side == Side.BUY
            else execution_price >= limit,
            Code.INVALID_EVENT,
        )
        updated = replace(
            order,
            state=OrderState.FILLED
            if total == order.intent.request.quantity
            else OrderState.PARTIALLY_FILLED,
            filled_quantity=total,
            filled_notional=order.filled_notional + shares * execution_price,
            fees=order.fees + fee,
        )
        return self._emit(updated, at, fill_price=execution_price, fee=fee)

    @synchronized
    def cancel(self, order_id: str, at: datetime) -> BrokerEvent:
        require(order_id in self._orders, Code.INVALID_EVENT)
        if order_id in self._cancels:
            return self._cancels[order_id]
        order = self._orders[order_id]
        require(order.state in OPEN_STATES, Code.INVALID_EVENT)
        event = self._emit(replace(order, state=OrderState.CANCELED), at)
        self._cancels[order_id] = event
        return event
