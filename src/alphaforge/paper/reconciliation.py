"""Pure, deterministic comparison of explicit local snapshots and captured Paper reads."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import fields, is_dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from fractions import Fraction
from typing import TYPE_CHECKING

from alphaforge.backtesting.models import PRICE_TICK, Side, decimal_math
from alphaforge.paper.alpaca_readonly import ACCOUNT_STATUSES, CLOSED_STATUSES
from alphaforge.paper.models import TRANSITIONS, BrokerEvent, Code, OrderRecord, OrderState
from alphaforge.paper.readonly_models import (
    SYMBOLS,
    AccountView,
    Endpoint,
    Observation,
    OrderSelection,
    OrdersQuery,
    OrderView,
    PositionView,
    RemoteOrderStatus,
    check,
    timestamp_ns,
    utc_time,
)
from alphaforge.paper.reconciliation_models import (
    Finding,
    FindingCode,
    LocalSnapshot,
    OrderBinding,
    Outcome,
    ReconciliationPolicy,
    ReconciliationReport,
    RemoteSnapshot,
    Scope,
)

if TYPE_CHECKING:
    from alphaforge.paper.durable import DurablePaperCore

AddFinding = Callable[[str, str, Outcome, FindingCode], None]


class _History(Enum):
    MISSING = "missing"
    INCOMPLETE = "incomplete"
    CONSISTENT = "consistent"
    UNCONSUMED = "unconsumed"


@decimal_math
def _history(
    record: OrderRecord, events: tuple[BrokerEvent, ...], positions: dict[int, int]
) -> _History:
    """Validate existing Mock execution semantics without applying/replaying any event.

    Only an initial acknowledgement/rejection and an uninterrupted sequence through
    the compared prefix support exact totals. Across gaps/suffixes, each distinct
    execution proves at least one whole share, not its cumulative quantity. Typed
    Mock fees are incremental and nonnegative; no rebates/corrections are modeled.
    """
    if not events:
        return _History.MISSING
    total = record.intent.request.quantity
    complete = events[0].state in (OrderState.SUBMITTED, OrderState.REJECTED)
    qty, notional, fees = 0, Decimal(0), Decimal(0)
    known_qty, known_notional, known_fees = 0, Decimal(0), Decimal(0)
    matched = record.state is OrderState.SUBMITTED and not record.acknowledged
    previous = None
    for event in events:
        check(record.created_at <= event.occurred_at)
        check(event.cumulative_quantity <= total)
        fill = event.state in (OrderState.PARTIALLY_FILLED, OrderState.FILLED)
        if fill:
            check(0 < event.cumulative_quantity)
            check((event.state is OrderState.FILLED) == (event.cumulative_quantity == total))
            check(event.fee <= record.intent.fee_budget)
            check(
                event.fill_price <= record.intent.limit_price
                if record.intent.request.side is Side.BUY
                else event.fill_price >= record.intent.limit_price
            )
        elif event.state in (OrderState.SUBMITTED, OrderState.REJECTED):
            check(event.cumulative_quantity == 0)
        else:
            check(event.cumulative_quantity < total)
        if previous is not None:
            contiguous = (
                event.sequence - previous.sequence
                == positions[event.sequence] - positions[previous.sequence]
            )
            complete = complete and contiguous
            check(event.state in TRANSITIONS[previous.state])
            check(event.cumulative_quantity >= qty)
            if fill:
                check(event.cumulative_quantity > qty)
            elif contiguous:
                check(event.cumulative_quantity == qty)
        if fill and event.cumulative_quantity <= record.filled_quantity:
            # This execution cannot be after the snapshot's cumulative quantity.
            # Without a consecutive predecessor, the execution delta is unknown
            # but is at least one whole share. Never multiply by cumulative qty.
            delta = event.cumulative_quantity - qty if previous is not None and contiguous else 1
            known_qty += delta
            known_notional += delta * event.fill_price
            known_fees += event.fee
            # Remaining shares have a contract minimum price tick. This is a
            # mathematical bound, not an imputed price or an account cash flow.
            minimum = known_notional + (record.filled_quantity - known_qty) * PRICE_TICK
            check(minimum <= record.filled_notional and known_fees <= record.fees)
        if complete:
            if fill:
                # fill_price and fee are incremental; cancellation/status quantities
                # are cumulative and must never be counted as another execution.
                notional += (event.cumulative_quantity - qty) * event.fill_price
                fees += event.fee
                check(fees <= record.intent.fee_budget)
            if (
                record.acknowledged
                and event.state is record.state
                and event.cumulative_quantity == record.filled_quantity
            ):
                check(notional == record.filled_notional and fees == record.fees)
                matched = True
        qty, previous = event.cumulative_quantity, event
    last = events[-1]
    aligned = last.state is record.state and qty == record.filled_quantity
    if complete:
        if matched:
            return _History.CONSISTENT if aligned and record.acknowledged else _History.UNCONSUMED
        # A snapshot may be ahead of a truncated export, but cannot be an
        # impossible earlier prefix of an uninterrupted execution history.
        check(bool(TRANSITIONS[last.state]))
        if qty >= record.filled_quantity:
            check(
                qty == record.filled_quantity
                and record.state in (OrderState.CANCELED, OrderState.REJECTED)
                and record.state in TRANSITIONS[last.state]
            )
    if not aligned and (qty > record.filled_quantity or last.state in TRANSITIONS[record.state]):
        return _History.UNCONSUMED
    return _History.INCOMPLETE


def _encoded(value: object) -> object:
    """Closed, type-preserving hash encoding; hashes are integrity, not authentication."""
    if isinstance(value, Enum):
        return [type(value).__name__, value.value]
    if type(value) in (str, int, bool) or value is None:
        return value
    if type(value) is Decimal:
        return ["decimal", str(value)]
    if type(value) is datetime:
        return ["datetime", utc_time(value).isoformat()]
    if type(value) is timedelta:
        return ["timedelta_microseconds", value // timedelta(microseconds=1)]
    if type(value) is tuple:
        return [_encoded(v) for v in value]
    if is_dataclass(value):
        return [
            type(value).__name__,
            {f.name: _encoded(getattr(value, f.name)) for f in fields(value)},
        ]
    raise ValueError("unsupported reconciliation evidence")


def _hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(_encoded(value), sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def _subject(prefix: str, value: str) -> str:
    return prefix + "/" + hashlib.sha256(value.encode("ascii")).hexdigest()


def _unique(values: Sequence[object]) -> None:
    check(len(values) == len(set(values)))


def _validate(local: LocalSnapshot, remote: RemoteSnapshot, now: datetime) -> dict[str, _History]:
    check(type(local) is LocalSnapshot and type(remote) is RemoteSnapshot)
    local.__post_init__()
    remote.__post_init__()
    _unique([r.order_id for r in local.orders])
    _unique([r.idempotency_key for r in local.orders])
    _unique([b.local_order_id for b in local.bindings])
    _unique([b.client_order_id for b in local.bindings])
    _unique([b.broker_order_id for b in local.bindings if b.broker_order_id is not None])
    ids = {r.order_id for r in local.orders}
    check(all(r.intent.request.symbol in SYMBOLS for r in local.orders))
    check(all(b.local_order_id in ids for b in local.bindings))
    check(utc_time(local.captured_at) <= now)
    check(all(utc_time(r.created_at) <= utc_time(local.captured_at) for r in local.orders))
    _unique([e.event_id for e in local.events])
    _unique([e.sequence for e in local.events])
    check(
        all(
            e.order_id in ids and utc_time(e.occurred_at) <= utc_time(local.captured_at)
            for e in local.events
        )
    )
    ordered = sorted(local.events, key=lambda e: e.sequence)
    check(tuple(ordered) == local.events)
    check(all(a.occurred_at <= b.occurred_at for a, b in zip(ordered, ordered[1:], strict=False)))
    positions = {event.sequence: index for index, event in enumerate(ordered)}
    histories = {
        record.order_id: _history(
            record, tuple(e for e in ordered if e.order_id == record.order_id), positions
        )
        for record in local.orders
    }
    if local.holdings is not None:
        _unique([h.symbol for h in local.holdings])
    _unique([failure.endpoint for failure in remote.failures])
    for name, cls, endpoint in (
        ("account", AccountView, Endpoint.ACCOUNT),
        ("orders", OrderView, Endpoint.ORDERS),
        ("positions", PositionView, Endpoint.POSITIONS),
    ):
        observation = getattr(remote, name)
        if observation is None:
            continue
        check(type(observation) is Observation)
        observation.__post_init__()
        check(observation.endpoint is endpoint)
        check(utc_time(observation.completed_at) <= now)
        for record in observation.records:
            check(type(record) is cls)
            record.__post_init__()
            check(
                utc_time(observation.started_at)
                <= utc_time(record.retrieved_at)
                <= utc_time(observation.completed_at)
            )
        if endpoint is Endpoint.ACCOUNT:
            check(observation.query is None)
            check(len(observation.records) == 1)
            check(observation.records[0].account_id == observation.account_id)
            check(observation.records[0].status in ACCOUNT_STATUSES)
        elif endpoint is Endpoint.ORDERS:
            _unique([r.order_id for r in observation.records])
            _unique([r.client_order_id for r in observation.records])
            if observation.query is not None:
                check(type(observation.query) is OrdersQuery)
                observation.query.__post_init__()
                q = observation.query
                for record in observation.records:
                    check(not q.symbols or record.symbol in q.symbols)
                    check(q.side is None or record.side == q.side)
                    check(
                        q.status is OrderSelection.ALL
                        or (record.status.value in CLOSED_STATUSES)
                        == (q.status is OrderSelection.CLOSED)
                    )
                    check(q.after is None or record.submitted_ns > timestamp_ns(q.after))
                    check(q.until is None or record.submitted_ns < timestamp_ns(q.until))
        else:
            check(observation.query is None)
            _unique([r.symbol for r in observation.records])
            _unique([r.asset_id for r in observation.records])
    return histories


def reconcile(
    local: LocalSnapshot,
    remote: RemoteSnapshot,
    *,
    evaluated_at: datetime,
    policy: ReconciliationPolicy | None = None,
) -> ReconciliationReport:
    """No IO or clock reads. ERROR > MISMATCH > INDETERMINATE > scoped MATCHED.

    FULL can never certify an atomic account: the current acquisition model has
    no common broker sequence/cut. Even IDENTITY-only MATCHED never authorizes trading.
    """
    findings = []
    scope, now, hashes = Scope.FULL, None, ()

    def add(subject, fact, outcome, code):
        findings.append(Finding(subject, fact, outcome, code))

    def report():
        return ReconciliationReport(
            now,
            scope,
            tuple(sorted(findings, key=lambda f: (f.subject, f.fact, f.code.value))),
            hashes,
            policy.max_age,
        )

    def fresh(at):
        return now - utc_time(at) <= policy.max_age

    def evidence(name, endpoint):
        if any(f.endpoint is endpoint for f in remote.failures):
            return None
        observation = getattr(remote, name)
        if observation is None:
            add(name, "acquisition", Outcome.INDETERMINATE, FindingCode.MISSING)
            return None
        if observation.account_id != local.account_id:
            add(name, "identity", Outcome.MISMATCH, FindingCode.ACCOUNT)
            return None
        if not fresh(observation.started_at):
            add(name, "freshness", Outcome.INDETERMINATE, FindingCode.STALE)
            return None
        return observation

    try:
        now = utc_time(evaluated_at)
        policy = ReconciliationPolicy() if policy is None else policy
        check(type(policy) is ReconciliationPolicy)
        policy.__post_init__()
        scope = policy.scope
        histories = _validate(local, remote, now)
        hashes = (_hash(local), _hash(remote), _hash(policy))
        relevant = {Endpoint.ACCOUNT}
        if scope is not Scope.IDENTITY:
            relevant.add(Endpoint.ORDERS)
        if scope is Scope.FULL:
            relevant.add(Endpoint.POSITIONS)
        for failure in remote.failures:
            if failure.endpoint in relevant:
                name = failure.endpoint.value.rsplit("/", 1)[-1]
                add(name, "acquisition", Outcome.ERROR, FindingCode.READ_FAILED)
        if not fresh(local.captured_at):
            add("local", "freshness", Outcome.INDETERMINATE, FindingCode.STALE)
            return report()
        account = evidence("account", Endpoint.ACCOUNT)
        if account is None:
            return report()  # Quarantine all comparisons if expected account cannot be established.
        add("account", "identity", Outcome.MATCHED, FindingCode.CONSISTENT)
        if scope is Scope.IDENTITY:
            return report()
        if account.records[0].restricted:
            add("account", "restrictions", Outcome.INDETERMINATE, FindingCode.RESTRICTED)
        if not local.recovery_complete:
            add("local", "recovery", Outcome.INDETERMINATE, FindingCode.RECOVERY)
        orders = evidence("orders", Endpoint.ORDERS)
        if orders is not None:
            if not remote.orders_complete:
                add("orders", "pagination", Outcome.INDETERMINATE, FindingCode.PAGINATION)
            elif orders.query is None:
                add("orders", "query", Outcome.INDETERMINATE, FindingCode.QUERY)
            else:
                if len(orders.identity_hashes) != 2 or len(set(orders.identity_hashes)) != 1:
                    add("orders", "identity_bracket", Outcome.INDETERMINATE, FindingCode.BRACKET)
                _orders(local, orders, histories, add)
        if scope is Scope.FULL:
            add("portfolio", "atomicity", Outcome.INDETERMINATE, FindingCode.NON_ATOMIC)
            add("local", "origin", Outcome.INDETERMINATE, FindingCode.OFFLINE_ORIGIN)
            add("account", "balances", Outcome.INDETERMINATE, FindingCode.BALANCE)
            positions = evidence("positions", Endpoint.POSITIONS)
            if positions is not None:
                if len(positions.identity_hashes) != 2 or len(set(positions.identity_hashes)) != 1:
                    add("positions", "identity_bracket", Outcome.INDETERMINATE, FindingCode.BRACKET)
                _positions(local, positions, fresh, add)
        return report()
    except Exception:
        # Invalid/mutated typed inputs are quarantined; no arbitrary exception text is retained.
        return ReconciliationReport(
            now, scope, (Finding("input", "validation", Outcome.ERROR, FindingCode.INVALID),)
        )


def _orders(
    local: LocalSnapshot,
    observation: Observation[OrderView],
    histories: dict[str, _History],
    add: AddFinding,
) -> None:
    if not local.orders and not observation.records:
        add("orders", "comparison", Outcome.INDETERMINATE, FindingCode.NO_ORDERS)
        return
    by_id = {o.order_id: o for o in observation.records}
    by_client = {o.client_order_id: o for o in observation.records}
    bindings = {b.local_order_id: b for b in local.bindings}
    used = set()
    for record in sorted(local.orders, key=lambda o: o.order_id):
        subject = _subject("order", record.order_id)
        history = histories[record.order_id]
        add(
            subject,
            "local_history",
            Outcome.MATCHED if history is _History.CONSISTENT else Outcome.INDETERMINATE,
            FindingCode.CONSISTENT if history is _History.CONSISTENT else FindingCode.HISTORY,
        )
        unresolved = not record.acknowledged or record.reason is Code.BROKER_UNCERTAIN
        if unresolved:
            add(subject, "lifecycle", Outcome.INDETERMINATE, FindingCode.UNRESOLVED)
        binding = bindings.get(record.order_id)
        if binding is None:
            add(subject, "identity", Outcome.INDETERMINATE, FindingCode.BINDING)
            continue
        remote = by_id.get(binding.broker_order_id) or by_client.get(binding.client_order_id)
        if remote is None:
            add(subject, "presence", Outcome.INDETERMINATE, FindingCode.ABSENT_ORDER)
            continue  # Successful bounded pagination is never proof of nonexistence.
        used.add(remote.order_id)
        if remote.status in (RemoteOrderStatus.REPLACED, RemoteOrderStatus.PENDING_REPLACE):
            # Replacement can change identity/terms; this view carries no authenticated lineage.
            add(subject, "lifecycle", Outcome.INDETERMINATE, FindingCode.REPLACEMENT)
            continue
        if remote.client_order_id != binding.client_order_id or (
            binding.broker_order_id is not None and remote.order_id != binding.broker_order_id
        ):
            add(subject, "identity", Outcome.MISMATCH, FindingCode.CONTRADICTION)
            continue
        add(
            subject,
            "identity",
            Outcome.MATCHED if binding.broker_order_id else Outcome.INDETERMINATE,
            FindingCode.CONSISTENT if binding.broker_order_id else FindingCode.BINDING,
        )
        request = record.intent.request
        for fact, left, right in (
            ("symbol", request.symbol, remote.symbol),
            ("side", request.side.value, remote.side),
            ("order_type", "limit", remote.order_type),
            ("quantity", request.quantity, remote.quantity),
        ):
            add(
                subject,
                fact,
                Outcome.MATCHED if left == right else Outcome.MISMATCH,
                FindingCode.CONSISTENT if left == right else FindingCode.CONTRADICTION,
            )
        add(subject, "limit_price", Outcome.INDETERMINATE, FindingCode.PRICE)
        add(subject, "fees", Outcome.INDETERMINATE, FindingCode.FEES)
        if unresolved:
            continue
        if history is _History.UNCONSUMED:
            add(subject, "local_event", Outcome.INDETERMINATE, FindingCode.LOCAL_EVENT)
            continue
        _lifecycle(record, remote, subject, add)
        add(subject, "event_time", Outcome.INDETERMINATE, FindingCode.TIME)
        if record.filled_quantity == remote.filled_quantity:
            if record.filled_quantity == 0:
                add(subject, "fill_average", Outcome.MATCHED, FindingCode.CONSISTENT)
            else:
                equal = Fraction(record.filled_notional) == (
                    Fraction(remote.filled_average_price) * record.filled_quantity
                )
                add(
                    subject,
                    "fill_average",
                    Outcome.MATCHED if equal else Outcome.INDETERMINATE,
                    FindingCode.CONSISTENT if equal else FindingCode.AVERAGE,
                )
    for record in observation.records:
        if record.order_id not in used:
            add(
                _subject("remote_order", record.order_id),
                "presence",
                Outcome.INDETERMINATE,
                FindingCode.EXTRA_ORDER,
            )


def _lifecycle(local: OrderRecord, remote: OrderView, subject: str, add: AddFinding) -> None:
    mapping = {
        RemoteOrderStatus.NEW: OrderState.SUBMITTED,
        RemoteOrderStatus.ACCEPTED: OrderState.SUBMITTED,
        RemoteOrderStatus.PENDING_NEW: OrderState.SUBMITTED,
        RemoteOrderStatus.PARTIALLY_FILLED: OrderState.PARTIALLY_FILLED,
        RemoteOrderStatus.FILLED: OrderState.FILLED,
        RemoteOrderStatus.CANCELED: OrderState.CANCELED,
        RemoteOrderStatus.REJECTED: OrderState.REJECTED,
    }
    state = mapping.get(remote.status)
    if state is None:
        add(subject, "lifecycle", Outcome.INDETERMINATE, FindingCode.UNSUPPORTED_STATE)
        return
    terminal = (OrderState.FILLED, OrderState.CANCELED, OrderState.REJECTED)
    equal = state is local.state
    confirmed = state in terminal and local.state in terminal
    add(
        subject,
        "lifecycle",
        Outcome.MATCHED if equal else Outcome.MISMATCH if confirmed else Outcome.INDETERMINATE,
        FindingCode.CONSISTENT
        if equal
        else FindingCode.CONTRADICTION
        if confirmed
        else FindingCode.ADVANCING,
    )
    same_qty = local.filled_quantity == remote.filled_quantity
    add(
        subject,
        "filled_quantity",
        Outcome.MATCHED if same_qty else Outcome.MISMATCH if confirmed else Outcome.INDETERMINATE,
        FindingCode.CONSISTENT
        if same_qty
        else FindingCode.CONTRADICTION
        if confirmed
        else FindingCode.ADVANCING,
    )


def _positions(
    local: LocalSnapshot,
    observation: Observation[PositionView],
    fresh: Callable[[datetime], bool],
    add: AddFinding,
) -> None:
    if local.holdings is None or not local.holdings_compatible:
        add("positions", "basis", Outcome.INDETERMINATE, FindingCode.POSITION_BASIS)
        return
    if not fresh(local.holdings_at):
        add("positions", "freshness", Outcome.INDETERMINATE, FindingCode.STALE)
        return
    holdings = {h.symbol: h.quantity for h in local.holdings}
    remote = {p.symbol: p.quantity for p in observation.records}
    for symbol in sorted(set(holdings) | set(remote)):
        if symbol in remote and symbol not in holdings:
            add(symbol, "position_quantity", Outcome.INDETERMINATE, FindingCode.EXTRA_POSITION)
        elif holdings.get(symbol, 0) == remote.get(symbol, 0):
            add(symbol, "position_quantity", Outcome.MATCHED, FindingCode.CONSISTENT)
        else:
            add(symbol, "position_quantity", Outcome.INDETERMINATE, FindingCode.POSITION_CHANGE)


def capture_local(
    core: DurablePaperCore,
    *,
    account_id: str,
    captured_at: datetime,
    bindings: tuple[OrderBinding, ...] = (),
) -> LocalSnapshot:
    """Read an already-open DurablePaperCore under its owner lock. Never open/recover SQLite.

    The narrow private-lock integration avoids a torn multi-property memory export;
    the core's existing public accessors perform no IOutcome. Holdings are not inferred.
    """
    from alphaforge.paper.durable import DurablePaperCore

    check(type(core) is DurablePaperCore)
    with core._lock:
        return LocalSnapshot(
            account_id,
            captured_at,
            core.orders,
            bindings,
            core.mock_events,
            not core.recovery_required,
            core.kill_switch,
        )
