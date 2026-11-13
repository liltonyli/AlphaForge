"""Bounded immutable callback snapshots; never brokerage or execution authority.

Callback records retain native IBKR field names. Envelope generation/sequence are
synthetic acquisition metadata, not fields supplied or authenticated by IBKR.
Only a single initial snapshot per connection generation is supported.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal

from alphaforge.backtesting.models import decimal_math
from alphaforge.paper.readonly_models import (
    SYMBOLS,
    ReadOnlyError,
    decimal_value,
    signed_decimal_value,
)


class ObservationError(ValueError):
    """Fixed diagnostics without account data or callback bodies."""


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ObservationError(code)


def integer(value: object, minimum: int = 0) -> None:
    require(type(value) is int and minimum <= value < 2**31 - 1, "invalid_integer")


def text(value: object, maximum: int = 128, *, empty: bool = False) -> None:
    require(type(value) is str and (empty or bool(value)), "invalid_text")
    require(len(value) <= maximum and all(32 <= ord(c) <= 126 for c in value), "invalid_text")


@decimal_math
def number(value: object, *, signed: bool = False, price: bool = False) -> Decimal:
    """Preserve native float price meaning via repr; quantities must be Decimal.

    A float callback cannot establish an exact exchange price. The resulting
    Decimal records its shortest round-trip decimal representation only.
    """
    if price:
        require(type(value) is float and math.isfinite(value), "invalid_number")
        value = str(value)
    try:
        result = signed_decimal_value(value) if signed else decimal_value(value)
    except ReadOnlyError:
        raise ObservationError("invalid_number") from None
    require(not (result.is_zero() and result.is_signed()), "negative_zero")
    return result


@dataclass(frozen=True, slots=True, repr=False)
class NativeOrderIdentity:
    """Offline expected identity, not an allocation, ownership lease or permit."""

    account: str
    clientId: int
    orderId: int
    permId: int
    conId: int
    symbol: str


@dataclass(frozen=True, slots=True)
class Policy:
    """Pin one expected native Paper account ID, never a login credential."""

    account: str
    generation: int
    reqId: int
    clientIds: tuple[int, ...] = (0,)
    required_summary: tuple[tuple[str, str], ...] = (("NetLiquidation", "USD"),)
    max_events: int = 1024
    native_orders: tuple[NativeOrderIdentity, ...] = ()


@dataclass(frozen=True, slots=True)
class Contract:
    conId: int
    symbol: str
    secType: str
    currency: str
    exchange: str
    primaryExchange: str = ""


@dataclass(frozen=True, slots=True)
class ConnectAck:
    pass


@dataclass(frozen=True, slots=True)
class ConnectionClosed:
    pass


@dataclass(frozen=True, slots=True)
class ManagedAccounts:
    accountsList: str


@dataclass(frozen=True, slots=True)
class AccountSummary:
    reqId: int
    account: str
    tag: str
    value: str
    currency: str


@dataclass(frozen=True, slots=True)
class AccountSummaryEnd:
    reqId: int


@dataclass(frozen=True, slots=True)
class OpenOrder:
    orderId: int
    clientId: int
    permId: int
    account: str
    contract: Contract
    status: str
    totalQuantity: Decimal
    parentId: int = 0


@dataclass(frozen=True, slots=True)
class OrderStatus:
    orderId: int
    status: str
    filled: Decimal
    remaining: Decimal
    avgFillPrice: float
    permId: int
    parentId: int
    lastFillPrice: float
    clientId: int
    whyHeld: str
    mktCapPrice: float


@dataclass(frozen=True, slots=True)
class OpenOrderEnd:
    pass


@dataclass(frozen=True, slots=True)
class Position:
    account: str
    contract: Contract
    position: Decimal
    avgCost: float


@dataclass(frozen=True, slots=True)
class PositionEnd:
    pass


@dataclass(frozen=True, slots=True)
class Error:
    reqId: int
    errorTime: int
    errorCode: int
    errorString: str
    advancedOrderRejectJson: str = ""


@dataclass(frozen=True, slots=True, repr=False)
class NativeExecution:
    reqId: int
    identity: NativeOrderIdentity
    execId: str
    time: str
    exchange: str
    side: str
    shares: Decimal
    price: float
    cumQty: Decimal
    avgPrice: float
    orderRef: str


@dataclass(frozen=True, slots=True, repr=False)
class NativeCommission:
    execId: str
    commissionAndFees: float
    currency: str


@dataclass(frozen=True, slots=True)
class NativeExecutionEnd:
    reqId: int


@dataclass(frozen=True, slots=True, repr=False)
class NativeStatusIdentity:
    orderId: int
    clientId: int
    permId: int


# Local records project selected callback fields; they are not SDK objects.
type Callback = (
    ConnectAck
    | ConnectionClosed
    | ManagedAccounts
    | AccountSummary
    | AccountSummaryEnd
    | OpenOrder
    | OrderStatus
    | OpenOrderEnd
    | Position
    | PositionEnd
    | Error
    | NativeExecution
    | NativeCommission
    | NativeExecutionEnd
    | NativeStatusIdentity
)


@dataclass(frozen=True, slots=True)
class Event:
    generation: int
    sequence: int
    callback: Callback


@dataclass(frozen=True, slots=True)
class Snapshot:
    policy: Policy
    events: tuple[Event, ...] = ()
    connected: bool = False
    managed: bool = False
    summaries: tuple[AccountSummary, ...] = ()
    orders: tuple[OpenOrder, ...] = ()
    statuses: tuple[OrderStatus, ...] = ()
    positions: tuple[Position, ...] = ()
    errors: tuple[Error, ...] = ()
    summary_end: bool = False
    orders_end: bool = False
    positions_end: bool = False
    faulted: bool = False
    executions: tuple[NativeExecution, ...] = ()
    commissions: tuple[NativeCommission, ...] = ()
    execution_ends: tuple[int, ...] = ()
    native_quarantine: tuple[str, ...] = ()

    @property
    def execution_authorized(self) -> bool:
        return False


SUMMARY_TAGS = frozenset(
    {
        "NetLiquidation",
        "TotalCashValue",
        "BuyingPower",
        "AvailableFunds",
        "ExcessLiquidity",
        "GrossPositionValue",
        "MaintMarginReq",
        "InitMarginReq",
    }
)
STATUSES = frozenset(
    {
        "ApiPending",
        "PendingSubmit",
        "PreSubmitted",
        "Submitted",
        "PendingCancel",
        "ApiCancelled",
        "Cancelled",
        "Filled",
        "Inactive",
    }
)
TERMINAL = frozenset({"ApiCancelled", "Cancelled", "Filled", "Inactive"})
# Conservative observation consistency, not an execution state machine. Native
# streams outside this partial ordering require a separately audited extension.
RANK = {"ApiPending": 0, "PendingSubmit": 1, "PreSubmitted": 2, "Submitted": 3, "PendingCancel": 4}


def _policy(policy: Policy) -> None:
    require(type(policy) is Policy, "invalid_policy")
    text(policy.account, 32)
    # text() has enforced ASCII and the existing 32-character bound. The pin
    # must be DU or DUR followed by digits; its shape does not authenticate a session.
    require(
        any(
            policy.account.startswith(prefix) and policy.account[len(prefix) :].isdecimal()
            for prefix in ("DU", "DUR")
        ),
        "invalid_account",
    )
    integer(policy.generation, 1)
    integer(policy.reqId)
    require(type(policy.clientIds) is tuple and 0 < len(policy.clientIds) <= 16, "invalid_clients")
    for client in policy.clientIds:
        integer(client)
    require(len(set(policy.clientIds)) == len(policy.clientIds), "duplicate_client")
    integer(policy.max_events, 1)
    require(policy.max_events <= 4096, "invalid_bound")
    require(
        type(policy.required_summary) is tuple and 0 < len(policy.required_summary) <= 32,
        "invalid_summary_scope",
    )
    for key in policy.required_summary:
        require(type(key) is tuple and len(key) == 2, "invalid_summary_scope")
        tag, currency = key
        text(tag)
        _currency(currency)
        require(tag in SUMMARY_TAGS, "unsupported_summary")
    require(
        len(set(policy.required_summary)) == len(policy.required_summary), "duplicate_summary_scope"
    )
    require(type(policy.native_orders) is tuple and len(policy.native_orders) <= 16, "native_bound")
    for identity in policy.native_orders:
        _native_identity(identity)
        require(identity.account == policy.account, "native_account_binding")
        require(identity.clientId in policy.clientIds, "native_client_binding")
    require(
        len({(i.clientId, i.orderId) for i in policy.native_orders}) == len(policy.native_orders)
        and len({i.permId for i in policy.native_orders}) == len(policy.native_orders),
        "native_duplicate_identity",
    )


def _native_identity(identity: NativeOrderIdentity) -> None:
    require(type(identity) is NativeOrderIdentity, "native_identity_type")
    text(identity.account, 32)
    integer(identity.clientId, 1)
    integer(identity.orderId)
    integer(identity.conId, 1)
    require(type(identity.permId) is int and 0 < identity.permId < 2**63, "native_perm_id")
    require(
        type(identity.symbol) is str and identity.symbol in SYMBOLS,
        "native_symbol",
    )


def _native_fold(state: Snapshot, callback: object) -> Snapshot:
    """Native evidence sets only. No totals, lifecycle, bookings or release logic."""
    require(bool(state.policy.native_orders), "native_evidence_disabled")
    if type(callback) is NativeStatusIdentity:
        integer(callback.orderId)
        integer(callback.clientId, 1)
        require(type(callback.permId) is int and 0 < callback.permId < 2**63, "native_perm_id")
        require(
            any(
                (i.orderId, i.clientId, i.permId)
                == (callback.orderId, callback.clientId, callback.permId)
                for i in state.policy.native_orders
            ),
            "native_identity_binding",
        )
        return state  # Identity corroboration only; no fill accounting.
    if type(callback) is NativeExecutionEnd:
        require(
            type(callback.reqId) is int and callback.reqId == state.policy.reqId,
            "native_request_binding",
        )
        require(callback.reqId not in state.execution_ends, "native_duplicate_execution_end")
        return replace(state, execution_ends=(*state.execution_ends, callback.reqId))
    if type(callback) is NativeCommission:
        text(callback.execId)
        require(
            type(callback.currency) is str and callback.currency == "USD", "native_fee_currency"
        )
        number(callback.commissionAndFees, price=True)
        previous = next((c for c in state.commissions if c.execId == callback.execId), None)
        require(
            previous is None
            or previous.commissionAndFees.hex() == callback.commissionAndFees.hex(),
            "native_conflicting_commission",
        )
        return state if previous else replace(state, commissions=(*state.commissions, callback))
    require(type(callback) is NativeExecution, "native_callback_type")
    c = callback
    _native_identity(c.identity)
    require(c.identity in state.policy.native_orders, "native_identity_binding")
    require(type(c.reqId) is int and c.reqId in {-1, state.policy.reqId}, "native_request_binding")
    require(c.reqId not in state.execution_ends, "native_details_after_request_end")
    for value in (c.execId, c.time, c.exchange):
        text(value)
    text(c.orderRef, empty=True)
    require(c.side in {"BOT", "SLD"}, "native_side")
    require(type(c.shares) is Decimal and number(c.shares) > 0, "native_shares")
    require(type(c.cumQty) is Decimal and number(c.cumQty) >= c.shares, "native_cumulative")
    require(number(c.price, price=True) > 0 and number(c.avgPrice, price=True) > 0, "native_price")
    require(
        all(x.side == c.side for x in state.executions if x.identity == c.identity),
        "native_order_side_conflict",
    )
    previous = next((x for x in state.executions if x.execId == c.execId), None)
    if previous is not None:
        # reqId is query provenance, not execution identity. Never count a replay
        # from another query as a new execution. Preserve both source envelopes.
        require(
            replace(c, reqId=previous.reqId) == previous
            and c.shares.as_tuple() == previous.shares.as_tuple()
            and c.cumQty.as_tuple() == previous.cumQty.as_tuple()
            and c.price.hex() == previous.price.hex()
            and c.avgPrice.hex() == previous.avgPrice.hex(),
            "native_conflicting_execution",
        )
        return state
    family, separator, revision = c.execId.rpartition(".")
    uncertain = not separator or not family or revision != "01"
    uncertain = uncertain or any(x.execId.rpartition(".")[0] == family for x in state.executions)
    quarantine = state.native_quarantine
    if uncertain:
        quarantine = tuple(dict.fromkeys((*quarantine, "execution_correction_or_unknown_relation")))
    # Out-of-order callbacks are evidence, not permission to infer a gap-free
    # cumulative ledger. Do not order by broker time or subtract cumQty values.
    return replace(state, executions=(*state.executions, c), native_quarantine=quarantine)


def _currency(value: str) -> None:
    require(
        type(value) is str
        and len(value) == 3
        and value.isascii()
        and value.isupper()
        and value.isalpha(),
        "invalid_currency",
    )


def _contract(contract: Contract) -> None:
    require(type(contract) is Contract, "invalid_contract")
    integer(contract.conId, 1)
    require(
        contract.symbol in SYMBOLS and contract.secType == "STK" and contract.currency == "USD",
        "unsupported_contract",
    )
    text(contract.exchange, 32, empty=True)  # reqPositions can omit exchange.
    text(contract.primaryExchange, 32, empty=True)


def _identity(order: OpenOrder | OrderStatus, policy: Policy) -> None:
    integer(order.orderId, 1)  # Unbound/manual TWS orderId=0 is ambiguous in V1.
    integer(order.clientId)
    require(order.clientId in policy.clientIds, "foreign_client")
    require(type(order.permId) is int and 0 < order.permId < 2**63 - 1, "invalid_permid")
    integer(order.parentId)
    require(order.parentId == 0, "unsupported_parent_order")
    text(order.status, 32)
    require(order.status in STATUSES, "unsupported_status")


def _progress(before: str, after: str) -> None:
    require(
        before == after
        or (before not in TERMINAL and (after in TERMINAL or RANK[after] >= RANK[before])),
        "status_regression",
    )


def _same_contracts(state: Snapshot, contract: Contract) -> None:
    for old in (*state.orders, *state.positions):
        if old.contract.conId == contract.conId:
            # Exchange routing may differ; economic identity must agree.
            require(
                (old.contract.symbol, old.contract.secType, old.contract.currency)
                == (contract.symbol, contract.secType, contract.currency),
                "contract_conflict",
            )


@decimal_math
def _fold(state: Snapshot, event: Event) -> Snapshot:
    p = state.policy
    require(type(event) is Event, "invalid_event")
    integer(event.generation, 1)
    integer(event.sequence, 1)
    require(event.generation == p.generation, "stale_generation")
    require(event.sequence == len(state.events) + 1, "event_sequence")
    require(len(state.events) < p.max_events, "event_bound")
    c = event.callback
    if type(c) is ConnectAck:
        require(not state.events, "duplicate_connection")
        return replace(state, connected=True, events=(event,))
    state = replace(state, events=(*state.events, event))
    if type(c) is ConnectionClosed:
        return replace(state, connected=False, faulted=True)
    if type(c) is Error:
        integer(c.reqId, -1)
        require(type(c.errorTime) is int and 0 <= c.errorTime < 2**63 - 1, "invalid_error_time")
        integer(c.errorCode, 1)
        text(c.errorString, 1024)
        text(c.advancedOrderRejectJson, 4096, empty=True)
        # Only reviewed connectivity informational messages are nonfatal.
        return replace(
            state,
            errors=(*state.errors, c),
            faulted=state.faulted
            or not state.connected
            or c.errorCode not in {2104, 2106, 2158}
            or c.reqId != -1
            or bool(c.advancedOrderRejectJson),
        )
    require(state.connected, "disconnected")
    require(not state.faulted, "faulted_stream")
    if type(c) is ManagedAccounts:
        require(not state.managed, "duplicate_accounts")
        require(c.accountsList == p.account, "foreign_or_ambiguous_account")
        return replace(state, managed=True)
    require(state.managed, "missing_managed_accounts")
    if type(c) in {NativeExecution, NativeCommission, NativeExecutionEnd, NativeStatusIdentity}:
        return _native_fold(state, c)
    if type(c) is AccountSummary:
        require(not state.summary_end, "summary_after_end")
        integer(c.reqId)
        require(c.reqId == p.reqId and c.account == p.account, "summary_identity")
        _currency(c.currency)
        text(c.tag)
        require((c.tag, c.currency) in p.required_summary, "unrequested_summary")
        require(type(c.value) is str, "invalid_summary_value")
        number(c.value, signed=True)
        require(
            not any((s.tag, s.currency) == (c.tag, c.currency) for s in state.summaries),
            "duplicate_summary",
        )
        return replace(state, summaries=(*state.summaries, c))
    if type(c) is AccountSummaryEnd:
        integer(c.reqId)
        require(c.reqId == p.reqId and not state.summary_end, "summary_end_identity")
        require(
            {(s.tag, s.currency) for s in state.summaries} == set(p.required_summary),
            "incomplete_summary",
        )
        return replace(state, summary_end=True)
    if type(c) is OpenOrder:
        require(not state.orders_end, "order_after_end")
        _identity(c, p)
        require(c.account == p.account, "foreign_order_account")
        _contract(c.contract)
        _same_contracts(state, c.contract)
        require(
            type(c.totalQuantity) is Decimal and number(c.totalQuantity) > 0, "invalid_quantity"
        )
        require(
            not any(
                (o.clientId, o.orderId) == (c.clientId, c.orderId) or o.permId == c.permId
                for o in state.orders
            ),
            "duplicate_order_identity",
        )
        return replace(state, orders=(*state.orders, c))
    if type(c) is OrderStatus:
        require(not state.orders_end, "status_after_end")
        _identity(c, p)
        order = next(
            (o for o in state.orders if (o.clientId, o.orderId) == (c.clientId, c.orderId)), None
        )
        require(
            order is not None and order.permId == c.permId and order.parentId == c.parentId,
            "unknown_or_conflicting_order",
        )
        require(type(c.filled) is Decimal and type(c.remaining) is Decimal, "invalid_quantity")
        filled, remaining = number(c.filled), number(c.remaining)
        require(filled + remaining == order.totalQuantity, "quantity_conservation")
        avg, last, cap = (
            number(v, price=True) for v in (c.avgFillPrice, c.lastFillPrice, c.mktCapPrice)
        )
        require(
            (filled == 0 and avg == last == 0) or (filled > 0 and avg > 0 and last > 0),
            "fill_price_contradiction",
        )
        require(cap == 0, "unsupported_capped_order")
        text(c.whyHeld, 128, empty=True)
        require(c.status != "Filled" or (remaining == 0 and filled > 0), "incomplete_fill")
        require(remaining != 0 or c.status == "Filled", "missing_filled_status")
        previous = next(
            (s for s in state.statuses if (s.clientId, s.orderId) == (c.clientId, c.orderId)), None
        )
        _progress(previous.status if previous else order.status, c.status)
        if previous:
            require(
                filled >= previous.filled and remaining <= previous.remaining, "fill_regression"
            )
            if c == previous:
                return state  # Native identical orderStatus duplicates are safe.
            require(previous.status not in TERMINAL, "terminal_mutation")
            if filled == previous.filled:
                require(
                    (c.avgFillPrice, c.lastFillPrice)
                    == (previous.avgFillPrice, previous.lastFillPrice),
                    "fill_price_mutation",
                )
        statuses = tuple(
            s for s in state.statuses if (s.clientId, s.orderId) != (c.clientId, c.orderId)
        )
        return replace(state, statuses=(*statuses, c))
    if type(c) is OpenOrderEnd:
        require(
            not state.orders_end and len(state.orders) == len(state.statuses), "incomplete_orders"
        )
        return replace(state, orders_end=True)
    if type(c) is Position:
        require(not state.positions_end and c.account == p.account, "position_identity")
        _contract(c.contract)
        _same_contracts(state, c.contract)
        require(type(c.position) is Decimal, "invalid_position")
        number(c.position, signed=True)
        number(c.avgCost, price=True)
        require(
            not any(o.contract.conId == c.contract.conId for o in state.positions),
            "duplicate_position",
        )
        return replace(state, positions=(*state.positions, c))
    if type(c) is PositionEnd:
        require(not state.positions_end, "duplicate_position_end")
        return replace(state, positions_end=True)
    raise ObservationError("unsupported_callback")


def replay(policy: Policy, events: Iterable[Event], *, complete: bool = True) -> Snapshot:
    """Replay once, bounded while iterating; no clock, I/O, SDK, or mutable alias."""
    _policy(policy)
    state = Snapshot(policy)
    for event in events:
        state = _fold(state, event)
    if complete:
        require(
            state.connected
            and state.managed
            and not state.faulted
            and state.summary_end
            and state.orders_end
            and state.positions_end,
            "incomplete_stream",
        )
    return state


def reduce(state: Snapshot, event: Event) -> Snapshot:
    """Pure append with independent reconstruction of all prior callback facts."""
    require(type(state) is Snapshot, "invalid_snapshot")
    verified = replay(state.policy, state.events, complete=False)
    require(verified == state, "snapshot_mismatch")
    return _fold(verified, event)
