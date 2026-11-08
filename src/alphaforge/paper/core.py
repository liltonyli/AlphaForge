"""Fail-closed, process-local offline order management and conservative reservations."""

import json
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from decimal import Decimal
from threading import RLock

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.broker import MockBroker
from alphaforge.paper.models import (
    OPEN_STATES,
    TRANSITIONS,
    ZERO,
    AccountState,
    AuditEntry,
    BrokerEvent,
    Code,
    OrderIntent,
    OrderRecord,
    OrderState,
    PaperError,
    PaperLimits,
    amount,
    identifier,
    require,
    synchronized,
    utc,
)


class OfflinePaperCore:
    """Only MockBroker is enabled. This class cannot authorize historical/live execution.

    Starts killed and uninitialized. Explicit initialization is for a NEW offline
    session, never automatic restart recovery. No state or key survives a process.
    """

    def __init__(
        self,
        broker: MockBroker,
        limits: PaperLimits,
        *,
        session_id: str,
        clock: Callable[[], datetime],
    ) -> None:
        require(type(broker) is MockBroker and type(limits) is PaperLimits)
        identifier(session_id)
        require(len(session_id) <= 24 and callable(clock))
        self._lock = RLock()
        self._broker, self._limits = broker, limits
        self._session_id, self._clock = session_id, clock
        self._last_now: datetime | None = None
        now = self._now()
        broker.attach_fresh()  # Refuse reattachment to an existing in-memory session.
        self._account: AccountState | None = None
        self._account_valid = False
        self._initialized = False
        self._halted = False
        self._killed = True
        self._orders: dict[str, OrderRecord] = {}
        self._keys: dict[str, str] = {}
        self._seen: dict[str, BrokerEvent] = {}
        self._last_sequence = 0
        self._last_event_at: datetime | None = None
        self._audit: list[AuditEntry] = []
        self._record(now, Code.CONFIGURED, limits=limits)
        self._record(now, Code.KILL_ON)

    def _now(self) -> datetime:
        try:
            now = self._clock()
            utc(now)
            require(self._last_now is None or now >= self._last_now, Code.STALE_STATE)
        except Exception:
            if hasattr(self, "_audit"):
                self._halted, self._killed, self._account_valid = True, True, False
                self._record(None, Code.STALE_STATE)
            raise PaperError(Code.STALE_STATE) from None
        self._last_now = now
        return now

    def _record(self, now: datetime | None, code: Code, **fields) -> None:
        self._audit.append(AuditEntry(len(self._audit) + 1, now, code, **fields))

    def _before_transport(self) -> None:
        """Persistence extension point: commit reservations before any broker call."""

    @property
    @synchronized
    def orders(self) -> tuple[OrderRecord, ...]:
        return tuple(self._orders.values())

    @property
    @synchronized
    def audit(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    @property
    @synchronized
    def kill_switch(self) -> bool:
        return self._killed

    @property
    @synchronized
    def recovery_required(self) -> bool:
        return not self._initialized or self._halted

    @synchronized
    def audit_json(self) -> str:
        def encode(value):
            if isinstance(value, datetime):
                return value.isoformat()
            if isinstance(value, Decimal):
                return str(value)
            if isinstance(value, timedelta):
                return value.total_seconds()
            raise TypeError("unsupported audit value")

        return json.dumps([asdict(e) for e in self._audit], default=encode, allow_nan=False)

    def _set_account(self, account: AccountState, now: datetime) -> None:
        require(type(account) is AccountState)
        require(
            account.through_sequence == self._last_sequence == self._broker.sequence,
            Code.RECOVERY_REQUIRED,
        )
        require(
            account.observed_at <= now and now - account.observed_at <= self._limits.max_state_age,
            Code.STALE_STATE,
        )
        if self._account is not None:
            require(account.revision > self._account.revision, Code.STALE_STATE)
            require(account.observed_at >= self._account.observed_at, Code.STALE_STATE)
        require(
            self._last_event_at is None or account.observed_at >= self._last_event_at,
            Code.STALE_STATE,
        )
        self._account, self._account_valid = account, True
        self._record(now, Code.ACCOUNT_UPDATED, account=account)

    @synchronized
    def initialize_fresh(self, account: AccountState) -> None:
        """Caller explicitly starts a NEW isolated session; this is not restore()."""
        require(not self._initialized and not self._halted)
        require(all(o.state == OrderState.REJECTED for o in self._orders.values()))
        self._set_account(account, self._now())
        self._initialized = True

    @synchronized
    def update_account(self, account: AccountState) -> None:
        require(self._initialized and not self._halted, Code.RECOVERY_REQUIRED)
        self._set_account(account, self._now())

    @synchronized
    def set_kill_switch(self, enabled: bool) -> None:
        require(type(enabled) is bool)
        if enabled:
            self._killed = True  # A broken clock cannot prevent the local stop.
        now = self._now()
        if not enabled:
            require(self._initialized and not self._halted, Code.RECOVERY_REQUIRED)
        self._killed = enabled
        self._record(now, Code.KILL_ON if enabled else Code.KILL_OFF)
        # No broker.cancel call: open orders can still fill while submissions are killed.

    @decimal_math
    def _check_risk(self, intent: OrderIntent, now: datetime) -> None:
        require(not self._killed, Code.KILL_ON)
        require(self._initialized and not self._halted, Code.RECOVERY_REQUIRED)
        require(self._account is not None and self._account_valid, Code.ACCOUNT_UNKNOWN)
        account = self._account
        require(self._broker.sequence == self._last_sequence, Code.RECOVERY_REQUIRED)
        require(now - account.observed_at <= self._limits.max_state_age, Code.STALE_STATE)
        request = intent.request
        require(request.symbol in self._limits.allowed_symbols, Code.SYMBOL)
        pending = [o for o in self._orders.values() if o.state in OPEN_STATES]
        require(all(o.acknowledged for o in pending), Code.RECOVERY_REQUIRED)
        quotes = {q.symbol: q for q in account.quotes}
        required = {h.symbol for h in account.holdings} | {request.symbol}
        required.update(o.intent.request.symbol for o in pending)
        require(required <= set(quotes), Code.ACCOUNT_UNKNOWN)
        require(
            all(now - quotes[s].observed_at <= self._limits.max_state_age for s in required),
            Code.STALE_STATE,
        )
        reference = quotes[request.symbol].price
        require(
            request.quantity * max(reference, intent.limit_price)
            <= self._limits.max_order_notional,
            Code.ORDER_LIMIT,
        )
        holdings = {h.symbol: h.quantity for h in account.holdings}
        exposures = {s: q * quotes[s].price for s, q in holdings.items()}
        projected_shares = holdings.copy()
        cash_reserved, fees_reserved, premiums = ZERO, ZERO, ZERO
        sales: dict[str, int] = {}
        remaining = [
            (o.intent, o.intent.request.quantity - o.filled_quantity, o.fees) for o in pending
        ]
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
        require(cash_reserved + fees_reserved <= account.buying_power, Code.BUYING_POWER)
        # Sales never lend future proceeds or exposure capacity to another order.
        # A sale can reduce a passive absolute-cap breach; it cannot add long exposure.
        if request.side == Side.BUY:
            require(
                all(shares <= 10**9 for shares in projected_shares.values()), Code.POSITION_LIMIT
            )
            equity_floor = account.equity - fees_reserved - premiums
            gross = sum(exposures.values(), ZERO)
            require(
                gross <= self._limits.max_gross_exposure and gross <= equity_floor,
                Code.GROSS_LIMIT,
            )
            require(
                all(value <= self._limits.max_position_exposure for value in exposures.values()),
                Code.POSITION_LIMIT,
            )

    def _halt(
        self,
        now: datetime,
        code: Code,
        order: OrderRecord | None = None,
        event: BrokerEvent | None = None,
    ) -> None:
        self._halted, self._killed, self._account_valid = True, True, False
        if order is not None:
            order = replace(order, reason=code)
            self._orders[order.order_id] = order
        self._record(now, code, order=order, broker_event=event)

    @synchronized
    def submit(self, intent: OrderIntent, idempotency_key: str) -> OrderRecord:
        require(type(intent) is OrderIntent)
        identifier(idempotency_key)
        now = self._now()
        if idempotency_key in self._keys:
            order = self._orders[self._keys[idempotency_key]]
            require(order.intent == intent, Code.KEY_CONFLICT)
            self._record(now, Code.REQUEST_REPLAY, order=order)
            return order
        order = OrderRecord(
            f"paper-{self._session_id}-{len(self._orders) + 1:08d}",
            idempotency_key,
            intent,
            OrderState.CREATED,
            now,
        )
        self._orders[order.order_id] = order
        self._keys[idempotency_key] = order.order_id
        self._record(now, Code.CREATED, order=order)
        try:
            self._check_risk(intent, now)
        except PaperError as error:
            order = replace(order, state=OrderState.REJECTED, reason=error.code)
            self._orders[order.order_id] = order
            self._record(now, error.code, order=order)
            return order
        order = replace(order, state=OrderState.SUBMITTED, reason=Code.SUBMITTED)
        self._orders[order.order_id] = order  # Reserve key/cash BEFORE any transport call.
        self._record(now, Code.SUBMITTED, order=order)
        try:
            self._before_transport()
            event = self._broker.submit(order, now)
        except BaseException as error:
            self._halt(now, Code.BROKER_UNCERTAIN, order)
            if not isinstance(error, Exception):
                raise  # Preserve interrupts/SystemExit after fencing in-memory execution.
            return self._orders[order.order_id]
        self._receive(event, now, expected_order=order.order_id)
        return self._orders[order.order_id]

    @synchronized
    def cancel(self, order_id: str) -> OrderRecord:
        require(order_id in self._orders, Code.INVALID_EVENT)
        now, order = self._now(), self._orders[order_id]
        if order.state == OrderState.CANCELED:
            self._record(now, Code.REQUEST_REPLAY, order=order)
            return order
        require(not self._halted and order.acknowledged, Code.RECOVERY_REQUIRED)
        require(order.state in OPEN_STATES, Code.INVALID_EVENT)
        require(self._broker.sequence == self._last_sequence, Code.RECOVERY_REQUIRED)
        # Kill switch/stale account do not block explicit mock cancellation.
        try:
            self._before_transport()
            event = self._broker.cancel(order_id, now)
        except BaseException as error:
            self._halt(now, Code.BROKER_UNCERTAIN, order)
            if not isinstance(error, Exception):
                raise
            return self._orders[order_id]
        self._receive(event, now, expected_order=order_id)
        return self._orders[order_id]

    @synchronized
    def receive(self, event: BrokerEvent) -> OrderRecord:
        return self._receive(event, self._now())

    @decimal_math
    def _receive(
        self, event: BrokerEvent, now: datetime, *, expected_order: str | None = None
    ) -> OrderRecord:
        try:
            require(type(event) is BrokerEvent, Code.INVALID_EVENT)
            require(expected_order is None or event.order_id == expected_order, Code.INVALID_EVENT)
            if event.event_id in self._seen:
                require(self._seen[event.event_id] == event, Code.INVALID_EVENT)
                order = self._orders[event.order_id]
                self._record(now, Code.REPLAY, order=order, broker_event=event)
                return order
            require(event.sequence == self._last_sequence + 1, Code.INVALID_EVENT)
            journal = self._broker.events
            require(
                event.sequence <= len(journal) and journal[event.sequence - 1] == event,
                Code.INVALID_EVENT,
            )
            require(event.order_id in self._orders, Code.INVALID_EVENT)
            order = self._orders[event.order_id]
            require(order.created_at <= event.occurred_at <= now, Code.INVALID_EVENT)
            require(
                self._last_event_at is None or event.occurred_at >= self._last_event_at,
                Code.INVALID_EVENT,
            )
            delta = event.cumulative_quantity - order.filled_quantity
            if event.state == OrderState.SUBMITTED:
                require(
                    order.state == OrderState.SUBMITTED and not order.acknowledged and delta == 0,
                    Code.INVALID_EVENT,
                )
                code = Code.ACKNOWLEDGED
            else:
                require(
                    order.acknowledged or event.state == OrderState.REJECTED, Code.INVALID_EVENT
                )
                require(event.state in TRANSITIONS[order.state], Code.INVALID_EVENT)
                code = {
                    OrderState.CANCELED: Code.CANCELED,
                    OrderState.REJECTED: Code.BROKER_REJECTED,
                }.get(event.state, Code.FILL)
            notional, fees = order.filled_notional, order.fees
            if code == Code.FILL:
                total = order.intent.request.quantity
                require(0 < delta and event.cumulative_quantity <= total, Code.INVALID_EVENT)
                require(
                    (event.state == OrderState.FILLED) == (event.cumulative_quantity == total),
                    Code.INVALID_EVENT,
                )
                limit = order.intent.limit_price
                require(
                    event.fill_price <= limit
                    if order.intent.request.side == Side.BUY
                    else event.fill_price >= limit,
                    Code.INVALID_EVENT,
                )
                notional += delta * event.fill_price
                fees += event.fee
                amount(notional)
                require(
                    notional <= self._limits.max_order_notional and fees <= order.intent.fee_budget,
                    Code.INVALID_EVENT,
                )
            else:
                require(delta == 0, Code.INVALID_EVENT)
            updated = replace(
                order,
                state=event.state,
                acknowledged=True,
                filled_quantity=event.cumulative_quantity,
                filled_notional=notional,
                fees=fees,
                reason=code,
            )
        except (PaperError, TypeError, KeyError, AttributeError):
            safe = event if type(event) is BrokerEvent else None
            self._halt(now, Code.INVALID_EVENT, event=safe)
            raise PaperError(Code.INVALID_EVENT) from None
        try:
            if code == Code.FILL:
                # Invalidate BEFORE advancing the event sequence: an interrupted
                # commit must never expose old cash/holdings as current state.
                self._account_valid = False
            self._orders[order.order_id] = updated
            self._seen[event.event_id] = event
            self._last_sequence, self._last_event_at = event.sequence, event.occurred_at
            self._record(now, code, order=updated, broker_event=event)
        except BaseException:
            self._halt(now, Code.INVALID_EVENT, event=event)
            raise
        return updated
