"""Isolated B3-B experiment. No durable state, broker adapter wiring or network permission."""

import hashlib
import json
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from threading import Event, RLock

from alphaforge.backtesting.models import PRICE_TICK, Side, decimal_math
from alphaforge.paper.broker import MockBroker
from alphaforge.paper.codec import dumps
from alphaforge.paper.core import OfflinePaperCore
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    DispatchResult,
    FakeClockDomain,
    FakeCode,
    FakeError,
    FakeObservation,
    FakePermit,
    FakeRequest,
    Lifecycle,
    OperatorApproval,
    PreparedOrder,
    Reservation,
    SessionWindow,
    Transmission,
    check,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport
from alphaforge.paper.models import (
    AccountState,
    OrderIntent,
    OrderRecord,
    OrderState,
    PaperLimits,
    identifier,
    utc,
)
from alphaforge.paper.readonly_models import identity


@dataclass(frozen=True, repr=False, eq=False)
class SimulatedOwner:
    account_id: str
    database_id: str  # An authored fixture label, not an opened database.
    owner_id: str
    epoch: int
    expires_at: datetime


class FakeOwnershipAuthority:
    """Cooperating owners sharing this object only; no file/account/global fencing.

    A new authority cannot recover a prior authority. Restarts, copies, restored
    databases and multi-host deployment are unsupported and must not be enabled.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._owners: dict[str, SimulatedOwner] = {}
        self._attached: set[str] = set()
        self._fenced: set[str] = set()

    def claim(
        self,
        account_id: str,
        database_id: str,
        owner_id: str,
        epoch: int,
        expires_at: datetime,
        *,
        mode: str = "simulated_single_instance",
    ) -> SimulatedOwner:
        identity(account_id)
        identifier(database_id)
        identifier(owner_id)
        utc(expires_at)
        check(type(epoch) is int and epoch > 0)
        with self._lock:
            if mode != "simulated_single_instance" or account_id in self._owners:
                self._fenced.add(account_id)
                raise FakeError(FakeCode.OWNERSHIP)
            check(account_id not in self._fenced, FakeCode.OWNERSHIP)
            owner = SimulatedOwner(account_id, database_id, owner_id, epoch, expires_at)
            self._owners[account_id] = owner
            return owner

    def revoke(self, account_id: str) -> None:
        with self._lock:
            self._fenced.add(account_id)

    def _attach(self, owner: SimulatedOwner) -> None:
        with self._lock:
            if owner.account_id in self._attached:
                self._fenced.add(owner.account_id)
                raise FakeError(FakeCode.OWNERSHIP)
            check(self._owners.get(owner.account_id) is owner, FakeCode.OWNERSHIP)
            self._attached.add(owner.account_id)

    @contextmanager
    def _guard(self, owner: SimulatedOwner, at: datetime):
        # Held through fake emission, serializing simulated authority revocation.
        with self._lock:
            check(type(owner) is SimulatedOwner, FakeCode.OWNERSHIP)
            check(
                self._owners.get(owner.account_id) is owner
                and owner.account_id not in self._fenced
                and at < owner.expires_at,
                FakeCode.OWNERSHIP,
            )
            yield


def intent_digest(intent: OrderIntent) -> str:
    check(type(intent) is OrderIntent)
    intent.__post_init__()
    intent.request.__post_init__()
    return hashlib.sha256(dumps(intent).encode("ascii")).hexdigest()


@dataclass
class _Entry:
    prepared: PreparedOrder
    risk_order: OrderRecord
    claimed: bool = False
    result: DispatchResult | None = None
    observation: FakeObservation | None = None  # Latest consistent input, not clock authority.
    handoff_at: datetime | None = None
    evidence: tuple[FakeObservation, ...] = ()
    quarantine: FakeCode | None = None


@dataclass(frozen=True)
class _Grant:
    entry: _Entry
    approval: OperatorApproval
    revision: int


STATES = {
    "new": Lifecycle.OPEN,
    "accepted": Lifecycle.OPEN,
    "partially_filled": Lifecycle.PARTIAL,
    "filled": Lifecycle.FILLED,
    "pending_cancel": Lifecycle.CANCEL_PENDING,
    "canceled": Lifecycle.CANCELED,
    "expired": Lifecycle.EXPIRED,
    "rejected": Lifecycle.REJECTED,
    "pending_replace": Lifecycle.REPLACEMENT,
    "replaced": Lifecycle.REPLACEMENT,
}
TERMINAL = frozenset({Lifecycle.FILLED, Lifecycle.CANCELED, Lifecycle.EXPIRED, Lifecycle.REJECTED})


class FakeExecutionAdapter:
    """One isolated synthetic session, with no recovery/production conversion API.

    The existing OfflinePaperCore is a private reservation/risk oracle using its
    own concrete MockBroker. Fake remote fills are never imported into it. Keep
    full original reservations even after terminal observations; B3-C must supply
    compatible balance/fee evidence before implementing any such release.
    """

    def __init__(
        self,
        *,
        authority: FakeOwnershipAuthority,
        owner: SimulatedOwner,
        account: AccountState,
        limits: PaperLimits,
        namespace: str,
        policy_version: str,
        session: SessionWindow,
        clock: Callable[[], datetime],
        transport: FakeExecutionTransport | None = None,
    ) -> None:
        check(type(authority) is FakeOwnershipAuthority and type(owner) is SimulatedOwner)
        check(type(account) is AccountState and type(limits) is PaperLimits)
        check(type(session) is SessionWindow and callable(clock))
        identifier(namespace)
        check(len(namespace) <= 16)
        identifier(policy_version)
        session.__post_init__()
        account.__post_init__()
        limits.__post_init__()
        transport = FakeExecutionTransport() if transport is None else transport
        self._check_transport(transport)
        self._gate = RLock()
        self._stops = Event()
        self._control = RLock()
        self._waiting_stops = 0
        self._authority, self._owner = authority, owner
        self._namespace, self._policy, self._session = namespace, policy_version, session
        self._clock, self._last_at = clock, None
        self._revision, self._killed = 0, True
        self._protocol_fault, self._needs_baseline = False, False
        self._entries: dict[str, _Entry] = {}
        self._permits: dict[FakePermit, _Grant] = {}
        self._consents: set[str] = set()
        self._revoked: set[FakePermit] = set()
        self._broker_ids: dict[str, str] = {}
        self._seen: dict[str, FakeObservation] = {}
        self._audit: list[tuple[datetime | None, FakeCode]] = []
        now = self._now()
        # All multi-lock transport operations use transport -> gate -> authority.
        # Construction has no externally available adapter gate yet.
        with transport._lock, authority._guard(owner, now):
            authority._attach(owner)
            transport._attach()
        self._transport = transport
        self._risk = OfflinePaperCore(MockBroker(), limits, session_id=namespace, clock=self._now)
        self._risk.initialize_fresh(account)

    def _check_transport(self, transport) -> None:
        check(type(transport) is FakeExecutionTransport)

    def _now(self) -> datetime:
        try:
            at = self._clock()
            utc(at)
            check(self._last_at is None or at >= self._last_at)
            self._last_at = at
            return at
        except Exception:
            self._protocol_fault, self._killed = True, True
            self._stops.set()
            raise FakeError(FakeCode.STALE) from None

    def _blocked(self) -> bool:
        return (
            self._protocol_fault
            or self._needs_baseline
            or any(
                e.result is not None
                and (
                    e.result.outcome in (DispatchOutcome.UNCERTAIN, DispatchOutcome.MALFORMED)
                    or e.result.lifecycle is Lifecycle.CANCEL_PENDING
                )
                for e in self._entries.values()
            )
        )

    def _ready(self, now: datetime) -> None:
        check(not self._killed and not self._stops.is_set(), FakeCode.STOPPED)
        check(not self._blocked(), FakeCode.STOPPED)
        self._fresh(now)

    def _fresh(self, now: datetime) -> None:
        check(self._session.opens_at <= now < self._session.cutoff_at, FakeCode.STALE)
        # Existing audited risk code also checks per-quote age on prepare().
        check(
            now - self._risk._account.observed_at <= self._risk._limits.max_state_age
            and all(
                now - quote.observed_at <= self._risk._limits.max_state_age
                for quote in self._risk._account.quotes
            ),
            FakeCode.STALE,
        )

    @property
    def kill_switch(self) -> bool:
        with self._gate:
            return self._killed

    @property
    def stop_pending(self) -> bool:
        with self._control:
            return self._waiting_stops > 0

    def set_kill_switch(self, enabled: bool) -> None:
        check(type(enabled) is bool)
        if enabled:
            with self._control:
                self._waiting_stops += 1
                self._stops.set()  # Priority latch before waiting for an in-flight emission.
        try:
            with self._gate:
                now = self._now()
                if not enabled:
                    with self._control:
                        check(self._waiting_stops == 0, FakeCode.STOPPED)
                    check(not self._blocked(), FakeCode.STOPPED)
                    with self._authority._guard(self._owner, now):
                        now = self._now()
                        check(now < self._owner.expires_at, FakeCode.OWNERSHIP)
                        self._fresh(now)
                        self._risk.set_kill_switch(False)
                    with self._control:
                        # A stop may have queued while authority validation waited.
                        check(self._waiting_stops == 0, FakeCode.STOPPED)
                        self._stops.clear()
                else:
                    self._risk.set_kill_switch(True)
                self._killed = enabled
                self._revision += 1
                self._audit.append((now, FakeCode.STOPPED))
        finally:
            if enabled:
                with self._control:
                    self._waiting_stops -= 1

    def change_context(self, *, policy_version: str, session: SessionWindow) -> None:
        identifier(policy_version)
        check(type(session) is SessionWindow)
        session.__post_init__()
        with self._gate:
            self._policy, self._session = policy_version, session
            self._revision += 1

    def _entry(self, order: PreparedOrder) -> _Entry:
        check(type(order) is PreparedOrder)
        entry = self._entries.get(order.idempotency_key)
        check(entry is not None and entry.prepared is order, FakeCode.AUTHORIZATION)
        return entry

    def _before_acceptance(self, now: datetime) -> datetime:
        """Optional offline evidence check before creating the shadow reservation."""
        return now

    def prepare(self, intent: OrderIntent, idempotency_key: str) -> PreparedOrder:
        intent_digest(intent)
        identifier(idempotency_key)
        with self._gate:
            if idempotency_key in self._entries:
                entry = self._entries[idempotency_key]
                check(entry.prepared.intent == intent, FakeCode.CONFLICT)
                return entry.prepared
            now = self._now()
            self._ready(now)
            with self._authority._guard(self._owner, now):
                now = self._now()
                self._ready(now)
                now = self._before_acceptance(now)
                check(now < self._owner.expires_at, FakeCode.OWNERSHIP)
                try:
                    risk_order = self._risk.submit(intent, idempotency_key)
                except Exception:
                    raise FakeError(FakeCode.RISK) from None
            check(risk_order.state is OrderState.SUBMITTED, FakeCode.RISK)
            client_id = f"af-fake-{self._namespace}-{len(self._entries) + 1:08d}"
            order = PreparedOrder(client_id, client_id, idempotency_key, intent, now)
            self._entries[idempotency_key] = _Entry(order, risk_order)
            self._revision += 1
            return order

    def authorize(self, order: PreparedOrder, approval: OperatorApproval) -> FakePermit:
        check(type(approval) is OperatorApproval, FakeCode.AUTHORIZATION)
        approval.__post_init__()
        with self._gate:
            entry = self._entry(order)
            now = self._now()
            self._ready(now)
            with self._authority._guard(self._owner, now):
                now = self._now()
                self._ready(now)
                check(now < self._owner.expires_at, FakeCode.OWNERSHIP)
                check(not entry.claimed and entry.result is None, FakeCode.AUTHORIZATION)
                check(
                    approval.account_id == self._owner.account_id
                    and approval.order_id == order.order_id
                    and approval.intent_digest == intent_digest(order.intent)
                    and approval.policy_version == self._policy
                    and approval.session_id == self._session.session_id
                    and now < approval.expires_at <= self._session.cutoff_at
                    and approval.consent_id not in self._consents,
                    FakeCode.AUTHORIZATION,
                )
                permit = FakePermit()
                self._permits[permit] = _Grant(entry, approval, self._revision)
                self._consents.add(approval.consent_id)
                return permit

    def revoke(self, permit: FakePermit) -> None:
        with self._gate:
            check(type(permit) is FakePermit and permit in self._permits)
            self._revoked.add(permit)

    def _reservation(self, entry: _Entry) -> Reservation:
        r = entry.risk_order
        return Reservation(r.reserved_cash, r.reserved_shares, r.reserved_fees)

    def reservation(self, order: PreparedOrder) -> Reservation:
        with self._gate:
            return self._reservation(self._entry(order))

    def _denied(self, entry: _Entry, code: FakeCode) -> DispatchResult:
        # Only called before fake handoff, never from uncertain response handling.
        try:
            entry.risk_order = self._risk.cancel(entry.risk_order.order_id)
            self._revision += 1
        except Exception:
            self._protocol_fault, self._killed = True, True
            self._stops.set()  # Keep full reservation if the oracle cannot release safely.
        result = DispatchResult(
            DispatchOutcome.DENIED, Transmission.NOT_SENT, code, None, self._reservation(entry)
        )
        entry.result = result
        self._audit.append((self._last_at, code))
        return result

    def _unknown(self, entry: _Entry, code: FakeCode) -> DispatchResult:
        code = entry.quarantine or code  # Query failures cannot erase a hard-fault reason.
        self._killed = True
        self._stops.set()
        if code in (FakeCode.MALFORMED, FakeCode.UNSUPPORTED):
            self._protocol_fault = True
            entry.quarantine = code
        result = DispatchResult(
            DispatchOutcome.MALFORMED if code is FakeCode.MALFORMED else DispatchOutcome.UNCERTAIN,
            Transmission.POTENTIALLY_SENT,
            code,
            entry.result.lifecycle if entry.result else None,
            self._reservation(entry),
        )
        entry.result = result
        self._audit.append((self._last_at, code))
        return result

    def _before_dispatch(self) -> None:
        """Offline persistence seam, before the final clock/authorization checks."""

    def _last_chance(self, now: datetime) -> datetime:
        """Validated local time after any additional offline evidence work."""
        self._ready(now)
        return now

    def _admit_handoff(self, entry: _Entry, request: FakeRequest) -> None:
        """Versioned profiles may arbitrate here; legacy behavior is unchanged."""

    def dispatch(self, order: PreparedOrder, permit: FakePermit) -> DispatchResult:
        with self._gate:
            entry = self._entry(order)
            check(type(permit) is FakePermit and permit in self._permits, FakeCode.AUTHORIZATION)
            grant = self._permits[permit]
            check(grant.entry is entry, FakeCode.AUTHORIZATION)
            if entry.result is not None:
                return entry.result  # Stable accepted/denied/uncertain result; never another send.
            check(not entry.claimed, FakeCode.CONFLICT)
            entry.claimed = True  # Volatile only: NOT a durable DISPATCH_COMMITTED.
        try:
            self._transport._setup()  # Deterministic pause before the final gate.
        except BaseException as error:
            with self._gate:
                result = self._denied(entry, FakeCode.STOPPED)
            if not isinstance(error, Exception):
                raise
            return result
        # Wait without holding the authorization gate: stop/revoke/context changes
        # must remain possible while a transport reader owns its lock.
        with self._transport._lock, self._gate:
            handed_off = False
            try:
                now = self._now()
                with self._authority._guard(self._owner, now):
                    self._before_dispatch()
                    # Recheck only after ALL potentially blocking dispatch locks.
                    now = self._now()
                    now = self._last_chance(now)
                    check(now < self._owner.expires_at, FakeCode.OWNERSHIP)
                    check(
                        permit not in self._revoked
                        and grant.revision == self._revision
                        and now < grant.approval.expires_at
                        and grant.approval.policy_version == self._policy
                        and grant.approval.session_id == self._session.session_id,
                        FakeCode.AUTHORIZATION,
                    )
                    # _send re-enters the transport RLock without blocking.
                    # Legacy profiles linearize at its sent-list append; the
                    # explicit v2 hook arbitrates admission earlier under G.
                    request = FakeRequest(self._owner.account_id, order, now)
                    self._admit_handoff(entry, request)
                    entry.handoff_at = now
                    handed_off = True
                    response = self._transport._send(request)
            except FakeError as error:
                return (
                    self._unknown(entry, FakeCode.UNCERTAIN)
                    if handed_off or entry.handoff_at is not None
                    else self._denied(entry, error.code)
                )
            except BaseException as error:
                result = self._unknown(entry, FakeCode.UNCERTAIN)
                if not isinstance(error, Exception):
                    raise
                return result
            return self._observe(entry, response)

    def _check_observation_order(self, response: FakeObservation, prior: FakeObservation) -> None:
        """Default fake observations share the same authored event-time domain."""
        check(response.occurred_at >= prior.occurred_at)

    @decimal_math
    def _observe(self, entry: _Entry, response: object) -> DispatchResult:
        try:
            if entry.quarantine is not None:
                # No protocol/unsupported-state recovery contract exists in B3-B.
                check(entry.result is not None)
                return entry.result
            check(type(response) is FakeObservation)
            response.__post_init__()
            p, r = entry.prepared, response
            now = self._now()
            check(
                r.account_id == self._owner.account_id
                and r.client_order_id == p.client_order_id
                and r.symbol == p.intent.request.symbol
                and r.side is p.intent.request.side
                and r.quantity == p.intent.request.quantity
                and r.limit_price == p.intent.limit_price
            )
            shared_clock = r.clock_domain is FakeClockDomain.SHARED
            check(entry.handoff_at is not None)
            if shared_clock:
                check(p.prepared_at <= entry.handoff_at <= r.occurred_at <= now)
            check(self._broker_ids.get(r.broker_order_id, p.client_order_id) == p.client_order_id)
            old = entry.observation
            check(old is None or old.broker_order_id == r.broker_order_id)
            if r.event_id in self._seen:
                check(self._seen[r.event_id] == r)
                check(entry.result is not None)
                return entry.result
            state = STATES.get(r.status, Lifecycle.UNKNOWN)
            check(state is not Lifecycle.FILLED or r.filled_quantity == r.quantity)
            check(state is not Lifecycle.PARTIAL or 0 < r.filled_quantity < r.quantity)
            check(state not in (Lifecycle.OPEN, Lifecycle.REJECTED) or r.filled_quantity == 0)
            check(
                state in (Lifecycle.FILLED, Lifecycle.UNKNOWN, Lifecycle.REPLACEMENT)
                or r.filled_quantity < r.quantity
            )
            if r.filled_notional is not None:
                bound = r.filled_quantity * r.limit_price
                check(r.filled_notional >= r.filled_quantity * PRICE_TICK)
                check(
                    r.filled_notional <= bound if r.side is Side.BUY else r.filled_notional >= bound
                )
            check(r.fees is None or r.fees <= p.intent.fee_budget)
            if old is not None:
                previous = (
                    entry.result.lifecycle
                    if entry.result
                    else STATES.get(old.status, Lifecycle.UNKNOWN)
                )
                check(previous not in TERMINAL or state is previous)
                check(previous is not Lifecycle.PARTIAL or state is not Lifecycle.OPEN)
                if previous in TERMINAL:
                    check(r.filled_quantity == old.filled_quantity)
                if previous is Lifecycle.CANCEL_PENDING and state in (
                    Lifecycle.OPEN,
                    Lifecycle.PARTIAL,
                ):
                    if not r.cancel_rejected:
                        state = Lifecycle.CANCEL_PENDING
            for prior in entry.evidence:
                # Arrival order constrains cumulative facts even when event clocks
                # cannot be compared. No stale-query/correction semantics are supported.
                check(prior.broker_order_id == r.broker_order_id)
                check(r.filled_quantity >= prior.filled_quantity)
                if shared_clock and prior.clock_domain is FakeClockDomain.SHARED:
                    self._check_observation_order(r, prior)
                for attr in ("filled_notional", "fees"):
                    a, b = getattr(prior, attr), getattr(r, attr)
                    if a is not None:
                        check(b is not None and b >= a)
                        if r.filled_quantity == prior.filled_quantity:
                            check(b == a)  # No unsupported corrections or duplicate charges.
                if prior.filled_notional is not None and r.filled_notional is not None:
                    delta = r.filled_quantity - prior.filled_quantity
                    cost = r.filled_notional - prior.filled_notional
                    check(cost >= delta * PRICE_TICK)
                    check(
                        cost <= delta * r.limit_price
                        if r.side is Side.BUY
                        else cost >= delta * r.limit_price
                    )
            # Retention is not verification: preserve original clock labels/times.
            entry.evidence += (r,)
            entry.observation = r
            self._broker_ids[r.broker_order_id] = p.client_order_id
            self._seen[r.event_id] = r
            if r.filled_quantity or state in TERMINAL:
                self._needs_baseline = True  # Possible fills cannot be erased by a query.
            if state in (Lifecycle.UNKNOWN, Lifecycle.REPLACEMENT):
                result = self._unknown(entry, FakeCode.UNSUPPORTED)
                entry.result = replace(result, lifecycle=state)
                return entry.result
            if not shared_clock:
                result = self._unknown(entry, FakeCode.UNCERTAIN)
                entry.result = replace(result, lifecycle=state)
                return entry.result
            if state is Lifecycle.CANCEL_PENDING or self._needs_baseline:
                self._killed = True
                self._stops.set()
            result = DispatchResult(
                DispatchOutcome.REJECTED
                if state is Lifecycle.REJECTED
                else DispatchOutcome.ACCEPTED,
                Transmission.BROKER_CONFIRMED,
                FakeCode.REJECTED if state is Lifecycle.REJECTED else FakeCode.OBSERVED,
                state,
                self._reservation(entry),
            )
            entry.result = result
            self._audit.append((now, result.code))
            return result
        except Exception:
            return self._unknown(entry, FakeCode.MALFORMED)

    def refresh(self, order: PreparedOrder) -> DispatchResult:
        # Same order as dispatch, including scripted queries, prevents inversion.
        with self._transport._lock, self._gate:
            entry = self._entry(order)
            check(
                entry.result is not None and entry.result.transmission is not Transmission.NOT_SENT
            )
            try:
                response = self._transport._query(order.client_order_id)
            except Exception:
                return self._unknown(entry, FakeCode.UNCERTAIN)
            if response is None:
                return self._unknown(entry, FakeCode.UNCERTAIN)
            return self._observe(entry, response)

    def audit_json(self) -> str:
        with self._gate:
            return json.dumps(
                {
                    "offline_only": True,
                    "durable": False,
                    "trading_authorized": False,
                    "events": [
                        {"at": at.isoformat() if at else None, "code": code.value}
                        for at, code in self._audit
                    ],
                },
                sort_keys=True,
            )
