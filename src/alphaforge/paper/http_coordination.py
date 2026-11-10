"""Offline single-order coordination through scripted HTTP, never a network backend.

The existing journal, risk oracle, permit registry and lifecycle validator remain
authoritative. This separate SQLite-v2 profile cannot open a fake-only database.
"""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from threading import RLock, local

from alphaforge.paper.coordination import PaperCoordinator, _CoordinationCore, _ReadinessAdapter
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import (
    FakeClockDomain,
    FakeCode,
    FakeObservation,
    FakeRequest,
    Lifecycle,
    check,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakePause
from alphaforge.paper.http_coordination_models import (
    HTTPAttempt,
    HTTPAttemptV2,
    HTTPExchange,
    HTTPFailureStage,
)
from alphaforge.paper.http_response_slots import (
    AttachmentState,
    HTTPAttachment,
    ResponseAllocation,
    ResponseBinding,
    ResponseSlot,
    ResponseSlotView,
    ResponseState,
)
from alphaforge.paper.order_http import PaperOrderHTTPClient, SyntheticOrderHTTP
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPDisposition,
    HTTPFault,
    HTTPOutcome,
    HTTPReply,
    Operation,
    OrderHTTPConfig,
    OrderHTTPRequest,
    OrderHTTPResult,
    PaperOrder,
)
from alphaforge.paper.readonly_models import timestamp, timestamp_ns
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.storage import StorageError
from alphaforge.verification.alpaca import Credentials

_ATTEMPT_TYPES = (HTTPAttempt, HTTPAttemptV2)


@dataclass(eq=False, repr=False)
class _SessionTransportLease:
    """Volatile exclusive attachment, never journal data or broker authority."""

    binding: tuple[str, str, str]
    host: object | None = None
    owner: object | None = None


def _exchange_value(record):
    check(type(record) in (HTTPExchange, *_ATTEMPT_TYPES))
    record.__post_init__()
    return record.exchange if type(record) in _ATTEMPT_TYPES else record


def _response_snapshot(reply: HTTPReply | HTTPFault) -> HTTPReply | HTTPFault:
    """Detach caller-owned wrappers without parsing or copying capabilities.

    Model fields contain immutable atoms only. Keep malformed built-in scalar
    fixtures unchanged for the existing parser; containers, subclasses and
    arbitrary objects have no snapshot contract. No deepcopy/serialization hooks.
    This does not promise atomic reads during concurrent reflective mutation.
    """
    check(type(reply) is HTTPReply or type(reply) is HTTPFault)
    try:
        if type(reply) is HTTPReply:
            status, body = reply.status, reply.body
            atoms = (type(None), bool, int, float, str, bytes)
            check(
                any(type(status) is kind for kind in atoms)
                and any(type(body) is kind for kind in atoms)
            )
            return HTTPReply(status, body)
        return HTTPFault(reply.code, reply.potentially_sent)
    except AttributeError:
        check(False)  # Incomplete model: fixed safe rejection, no partial publication.


class FakePaperHTTP(FakeExecutionTransport):
    """Controlled test seam: exact scripted replies, no callable/URL/credential input.

    Inherited pause/lock/sent-list semantics establish the SAME fake dispatch
    boundary as B3-B. This is not replaceable by PaperOrderHTTPTransport.
    """

    def __init__(
        self,
        submissions: tuple[HTTPReply | HTTPFault, ...] = (),
        lookups: tuple[HTTPReply | HTTPFault, ...] = (),
        *,
        before_handoff: FakePause | None = None,
        during_emission: FakePause | None = None,
        clock_domain: FakeClockDomain = FakeClockDomain.SHARED,
    ) -> None:
        super().__init__(before_handoff=before_handoff, during_emission=during_emission)
        check(type(clock_domain) is FakeClockDomain)
        self._clock_domain = clock_domain
        # No unowned response pool, including before the first attachment.
        check(type(submissions) is tuple and type(lookups) is tuple)
        check(not submissions and not lookups, FakeCode.UNSUPPORTED)
        self._session_lease = None
        self._session_guard = RLock()
        self._session_opening = local()
        self._openings = set()
        self._attachments = {}
        self._receipts = {}  # Exact database/account/path binding, retained for fake restart.
        self._slots: dict[ResponseSlot, ResponseAllocation] = {}
        self._caller = local()
        # Diagnostic compatibility only. Never selects a request's route.
        self._host_value = None
        self._playback = None
        self._http_requests = []

    def _claim_session(self, anchor):
        with self._session_guard:
            check(
                not self._openings and not self._attachments and self._session_lease is None,
                FakeCode.OWNERSHIP,
            )
            lease = _SessionTransportLease((anchor.account_id, anchor.database_id, anchor.path))
            self._session_lease = lease
            return lease

    def _release_session(self, lease):
        with self._session_guard:
            if self._session_lease is lease:
                check(not self._attachments, FakeCode.OWNERSHIP)
                if self._host_value is lease.host:
                    self._host_value = None
                self._session_lease = None

    @contextmanager
    def _session_access(self, lease=None):
        # The public coordinator defaults to no capability; a Session supplies
        # its private token only for its own pinned initialization. No T lock is
        # held while opening SQLite or acquiring the writer lease.
        with self._session_guard:
            check(self._session_lease is lease, FakeCode.OWNERSHIP)
            check(getattr(self._session_opening, "scope", None) is None, FakeCode.OWNERSHIP)
            scope = (object(), lease, [])
            self._session_opening.scope = scope
            self._openings.add(scope[0])
        try:
            yield
            with self._session_guard:
                for token, adapter in scope[2]:
                    record = self._attachments.get(token)
                    if record is not None and record.adapter is adapter:
                        check(record.state is AttachmentState.OPENING, FakeCode.OWNERSHIP)
                        check(record.host._ready and not record.host._failed, FakeCode.OWNERSHIP)
                        record.state = AttachmentState.ACTIVE
        except BaseException:
            # Only attachments allocated by this failed initialization are
            # revoked. A surviving legacy caller's route is never touched.
            for token, adapter in scope[2]:
                adapter.coordinator._fence()
                self._detach_http(token, adapter)
            raise
        finally:
            with self._session_guard:
                self._session_opening.scope = None
                self._openings.remove(scope[0])

    @contextmanager
    def _initializing(self):
        # Private core factories also participate; facade nesting is intentional.
        if getattr(self._session_opening, "scope", None) is not None:
            yield
        else:
            with self._session_access():
                yield

    def _check_session_host(self, host):
        with self._session_guard:
            lease = self._session_lease
            if lease is None:
                return
            binding = getattr(host, "_binding", None)
            check(
                type(binding) is ExecutionBinding
                and (binding.account_id, binding.database_id, binding.path) == lease.binding,
                FakeCode.OWNERSHIP,
            )
            if lease.host is None:
                scope = getattr(self._session_opening, "scope", None)
                check(scope is not None and scope[1] is lease, FakeCode.OWNERSHIP)
            else:
                check(host is lease.host, FakeCode.OWNERSHIP)

    @property
    def _host(self):
        return self._host_value

    @_host.setter
    def _host(self, host):
        with self._session_guard:
            self._check_session_host(host)
            check(any(a.host is host for a in self._attachments.values()), FakeCode.OWNERSHIP)
            self._host_value = host

    def _attach_http(self, adapter):
        host = adapter.coordinator
        with self._session_guard:
            self._check_session_host(host)
            check(type(host._binding) is ExecutionBinding, FakeCode.OWNERSHIP)
            check(
                not any(a.adapter is adapter for a in self._attachments.values()),
                FakeCode.OWNERSHIP,
            )
            token = object()
            scope = getattr(self._session_opening, "scope", None)
            self._attachments[token] = HTTPAttachment(
                adapter,
                host,
                host._binding,
                AttachmentState.OPENING if scope is not None else AttachmentState.ACTIVE,
                self._receipts.setdefault(host._binding, []),
            )
            if scope is not None:
                scope[2].append((token, adapter))
            if self._session_lease is not None:
                self._session_lease.host = host
            self._host_value = host
            return token

    def _detach_http(self, token, adapter):
        with self._session_guard:
            record = self._attachments.get(token)
            if record is not None and record.adapter is adapter:
                record.state = AttachmentState.RETIRED
                self._retire_slots(token)
                del self._attachments[token]
                if self._session_lease is not None and self._session_lease.host is record.host:
                    if record.host._closed:
                        self._release_session(self._session_lease)

    def _begin_close(self, token, adapter):
        with self._session_guard:
            record = self._attachments.get(token)
            if record is not None and record.adapter is adapter:
                record.state = AttachmentState.CLOSING
                # W serializes actual operations with writer close. An attempt
                # already selected before CLOSING may finish for this SAME
                # owner; close cannot transfer it or enqueue a late response.
                self._retire_slots(token, keep=record.inflight)

    def _retire_slots(self, token, keep=None):
        # M is held. Never parse, serialize, call callbacks or acquire W/T here.
        for slot, allocation in self._slots.items():
            if allocation.binding.attachment is token and slot is not keep:
                allocation.reply = None
                allocation.state = ResponseState.RETIRED

    def _attachment(self, token, adapter, *, closing=False):
        with self._session_guard:
            record = self._attachments.get(token)
            check(record is not None and record.adapter is adapter, FakeCode.OWNERSHIP)
            host, owner = record.host, adapter._owner
            check(
                (
                    record.state is AttachmentState.ACTIVE
                    or (
                        closing
                        and record.state is AttachmentState.CLOSING
                        and record.inflight is not None
                        and getattr(self._caller, "slot", None) is record.inflight
                    )
                )
                and adapter.coordinator is host
                and host._adapter is adapter
                and adapter._transport is self
                and adapter._http_attachment is token
                and not host._closed
                and not host._failed
                and host._binding == record.binding
                and owner.account_id == record.binding.account_id
                and owner.database_id == record.binding.database_id
                and owner.epoch == host._epoch
                and adapter._authority._owners.get(owner.account_id) is owner
                and owner.account_id not in adapter._authority._fenced,
                FakeCode.OWNERSHIP,
            )
            if self._session_lease is not None:
                self._assert_session(self._session_lease, host)
            return record

    @contextmanager
    def _from_adapter(self, adapter):
        token = adapter._http_attachment
        try:
            current = getattr(self._caller, "current", None)
            check(current is None or current == (token, adapter), FakeCode.OWNERSHIP)
            self._attachment(token, adapter)
        except BaseException:
            adapter.coordinator._fence()
            raise
        if current is not None:
            # Core refresh also scopes the inherited sent-list lookup. Its
            # adapter re-enters the SAME route; it cannot replace that route.
            yield
            return
        self._caller.current = (token, adapter)
        try:
            yield
        finally:
            self._caller.current = None
            if self._playback is not None:
                # Private one-command replay routes have deterministic lifetime.
                self._detach_http(token, adapter)

    def _request_attachment(self, request=None):
        current = getattr(self._caller, "current", None)
        check(current is not None, FakeCode.OWNERSHIP)
        token, adapter = current
        try:
            # Never add a blocking metadata wait after final authorization / G
            # admission. Contention fences this caller; it does not retry send.
            check(self._session_guard.acquire(blocking=False), FakeCode.OWNERSHIP)
            try:
                record = self._attachment(token, adapter, closing=True)
                if request is not None:
                    binding = record.host._coordination["binding"]
                    check(
                        request.account_id == binding.account_id and request.order == binding.order,
                        FakeCode.OWNERSHIP,
                    )
                return record
            finally:
                self._session_guard.release()
        except BaseException:
            adapter.coordinator._fence()
            raise

    def _diagnostic_attachment(self):
        current = getattr(self._caller, "current", None)
        with self._session_guard:
            if current is not None:
                record = self._attachments.get(current[0])
                check(record is not None and record.adapter is current[1], FakeCode.OWNERSHIP)
                return record
            check(len(self._attachments) <= 1, FakeCode.OWNERSHIP)
            return next(iter(self._attachments.values()), None)

    @property
    def _last_exchange(self):
        record = self._diagnostic_attachment()
        return record.exchange if record else None

    @_last_exchange.setter
    def _last_exchange(self, value):
        # Legacy test authors may select a supported persisted envelope. They
        # cannot replace the allocated result or its request ownership.
        exchange = _exchange_value(value)
        record = self._diagnostic_attachment()
        check(record is not None, FakeCode.OWNERSHIP)
        if self._playback is None:
            slot = getattr(self._caller, "slot", None)
            current = self._slots.get(slot)
            check(current is not None and current.record is not None)
            original = _exchange_value(current.record)
            with self._session_guard:
                allocation = self._slot(slot, record.adapter)
                check(allocation is current)
                check(exchange is original, FakeCode.OWNERSHIP)
                allocation.record = value
                record.exchange = value
        else:
            with self._session_guard:
                self._attachment(record.adapter._http_attachment, record.adapter, closing=True)
                record.exchange = value

    def _bind_session_owner(self, lease, host):
        with self._session_guard:
            check(
                self._session_lease is lease and lease.host is host and lease.owner is None,
                FakeCode.OWNERSHIP,
            )
            lease.owner = host._adapter._owner
            self._assert_session(lease, host)

    def _assert_session(self, lease, host):
        with self._session_guard:
            check(
                self._session_lease is lease and lease.host is host and self._host_value is host,
                FakeCode.OWNERSHIP,
            )
            self._check_session_host(host)
            check(
                len(self._attachments) == 1
                and self._attachments.get(host._adapter._http_attachment) is not None
                and self._attachments[host._adapter._http_attachment].adapter is host._adapter,
                FakeCode.OWNERSHIP,
            )
            owner = host._adapter._owner
            check(
                host._adapter._transport is self
                and not host._closed
                and not host._failed
                and owner is lease.owner
                and owner.account_id == lease.binding[0]
                and owner.database_id == lease.binding[1]
                and owner.epoch == host._epoch
                and host._adapter._authority._owners.get(owner.account_id) is owner
                and owner.account_id not in host._adapter._authority._fenced,
                FakeCode.OWNERSHIP,
            )

    @property
    def http_requests(self) -> tuple[OrderHTTPRequest, ...]:
        with self._lock:
            return tuple(self._http_requests)

    @property
    def requests(self) -> tuple[FakeRequest, ...]:
        with self._lock:
            if getattr(self._caller, "current", None) is not None:
                return tuple(self._request_attachment().sent)
            return tuple(self._sent)  # Aggregate test diagnostics, never caller recovery.

    def script(
        self,
        *,
        submissions: tuple[HTTPReply | HTTPFault, ...] = (),
        lookups: tuple[HTTPReply | HTTPFault, ...] = (),
    ) -> None:
        """Empty legacy calls only. Nonempty unowned replies are unsupported."""
        check(type(submissions) is tuple and type(lookups) is tuple)
        check(not submissions and not lookups, FakeCode.UNSUPPORTED)

    def _reserve_response(self, adapter, request):
        # Materialize all wire fields BEFORE M; body/target may serialize.
        method, target, body = request.method, request.target, request.body
        with self._session_guard:
            attachment = self._attachment(adapter._http_attachment, adapter)
            attachment.next_attempt += 1
            slot = ResponseSlot()
            binding = ResponseBinding(
                self,
                adapter._http_attachment,
                adapter,
                attachment.host,
                attachment.binding,
                adapter._owner,
                attachment.host._epoch,
                request,
                method,
                target,
                body,
                attachment.next_attempt,
            )
            self._slots[slot] = ResponseAllocation(binding)
            return slot

    def _slot(self, slot, adapter):
        check(type(slot) is ResponseSlot and slot in self._slots, FakeCode.OWNERSHIP)
        allocation = self._slots[slot]
        b = allocation.binding
        attachment = self._attachment(adapter._http_attachment, adapter, closing=True)
        check(
            b.transport is self
            and b.attachment is adapter._http_attachment
            and b.adapter is adapter
            and b.host is attachment.host
            and b.database == attachment.binding
            and b.owner is adapter._owner
            and b.epoch == attachment.host._epoch,
            FakeCode.OWNERSHIP,
        )
        return allocation

    def script_for(self, slot: ResponseSlot, reply: HTTPReply | HTTPFault) -> None:
        """Publish a detached value snapshot to one still-unassigned allocation."""
        snapshot = _response_snapshot(reply)  # Construct/validate outside M and G.
        with self._session_guard:
            check(type(slot) is ResponseSlot and slot in self._slots, FakeCode.OWNERSHIP)
            adapter = self._slots[slot].binding.adapter
            self._attachment(adapter._http_attachment, adapter)  # ACTIVE only for enqueue.
            allocation = self._slot(slot, adapter)
            check(allocation.state is ResponseState.RESERVED, FakeCode.CONFLICT)
            allocation.reply, allocation.state = snapshot, ResponseState.QUEUED

    @property
    def response_slots(self) -> tuple[ResponseSlotView, ...]:
        """Synthetic detached diagnostics; never used to choose a response."""
        with self._session_guard:
            return tuple(
                ResponseSlotView(
                    slot, a.binding, a.state, a.delivered, a.reply is not None, a.record
                )
                for slot, a in self._slots.items()
            )

    @contextmanager
    def _response_attempt(self, adapter, operation):
        if self._playback is not None:
            # Replay consumes only persisted HTTPExchange/Attempt evidence.
            yield
            return
        try:
            check(getattr(self._caller, "slot", None) is None, FakeCode.OWNERSHIP)
            with self._session_guard:
                self._attachment(adapter._http_attachment, adapter)
                slots = [
                    s
                    for s, a in self._slots.items()
                    if a.binding.attachment is adapter._http_attachment
                    and a.binding.request.operation is operation
                    and a.state in (ResponseState.RESERVED, ResponseState.QUEUED)
                ]
            # A missing response gets its OWN empty slot. Never borrow a later
            # or foreign reply, even if IDs, payloads and digests are identical.
            slot = slots[0] if slots else adapter._reserve_response(operation)
            with self._session_guard:
                attachment = self._attachment(adapter._http_attachment, adapter)
                check(attachment.inflight is None, FakeCode.OWNERSHIP)
                attachment.inflight = slot
                self._caller.slot = slot
        except BaseException:
            adapter.coordinator._fence()
            raise
        try:
            yield
        finally:
            self._caller.slot = None
            with self._session_guard:
                attachment = self._attachments.get(adapter._http_attachment)
                if attachment is not None and attachment.inflight is slot:
                    attachment.inflight = None
                a = self._slots[slot]
                if a.state in (ResponseState.RESERVED, ResponseState.QUEUED):
                    a.reply, a.state = None, ResponseState.RETIRED
                elif a.state in (ResponseState.CLAIMED, ResponseState.RESULT_READY):
                    a.reply, a.state = None, ResponseState.INTERRUPTED

    def _claim_reply(self, operation):
        # Called at actual handoff under T, AFTER final authorization / G.
        # M acquisition must not introduce a new blocking dispatch wait.
        attachment = self._request_attachment()
        try:
            check(self._session_guard.acquire(blocking=False), FakeCode.OWNERSHIP)
            try:
                slot = getattr(self._caller, "slot", None)
                allocation = self._slot(slot, attachment.adapter)
                check(allocation.binding.request.operation is operation, FakeCode.OWNERSHIP)
                check(allocation.state in (ResponseState.RESERVED, ResponseState.QUEUED))
                raw, allocation.reply = allocation.reply, None
                allocation.state = ResponseState.NO_REPLY if raw is None else ResponseState.CLAIMED
                return allocation, raw
            finally:
                self._session_guard.release()
        except BaseException:
            attachment.host._fence()
            raise

    def _finish_result(self, allocation, record):
        try:
            with self._session_guard:
                slot = self._caller.slot
                check(
                    self._slot(slot, allocation.binding.adapter) is allocation, FakeCode.OWNERSHIP
                )
                check(allocation.state in (ResponseState.CLAIMED, ResponseState.NO_REPLY))
                allocation.record = record
                if allocation.state is ResponseState.CLAIMED:
                    allocation.state = (
                        ResponseState.INTERRUPTED
                        if record.failure is not None
                        else ResponseState.RESULT_READY
                    )
        except BaseException:
            allocation.binding.host._fence()
            raise

    def _take_result(self, adapter, response):
        record = self._last_exchange
        check(record is not None)
        exchange = _exchange_value(record)  # Full model validation outside M.
        check(response is exchange.result)
        if self._playback is None:
            candidate = self._slots.get(getattr(self._caller, "slot", None))
            check(candidate is not None, FakeCode.OWNERSHIP)
            binding = candidate.binding
            expected_digest = hashlib.sha256(
                binding.body or binding.target.encode("ascii")
            ).hexdigest()
            check(
                exchange.operation is binding.request.operation
                and exchange.order == binding.request.order
                and exchange.request_sha256 == expected_digest,
                FakeCode.OWNERSHIP,
            )
        with self._session_guard:
            self._attachment(adapter._http_attachment, adapter, closing=True)
            if self._playback is None:
                allocation = self._slot(self._caller.slot, adapter)
                check(
                    allocation.state
                    in (
                        ResponseState.RESULT_READY,
                        ResponseState.NO_REPLY,
                        ResponseState.INTERRUPTED,
                    )
                    and not allocation.delivered
                    and allocation.record is record,
                    FakeCode.OWNERSHIP,
                )
                check(exchange.order == allocation.binding.request.order)
                allocation.delivered = True
                if allocation.state is ResponseState.RESULT_READY:
                    allocation.state = ResponseState.DELIVERED
            return record

    def _exchange(self, operation):
        host = self._request_attachment().host
        scope = host._coordination
        binding = scope["binding"]
        order = PaperOrder(
            binding.account_id,
            scope["plan"][1].asset.asset_id,
            binding.order.client_order_id,
            binding.order.intent,
        )
        request = OrderHTTPRequest(operation, order)
        allocation, raw = (
            (None, None) if self._playback is not None else self._claim_reply(operation)
        )
        if allocation is not None:
            try:
                check(
                    allocation.binding.request == request
                    and allocation.binding.method == request.method
                    and allocation.binding.target == request.target
                    and allocation.binding.body == request.body,
                    FakeCode.OWNERSHIP,
                )
            except BaseException:
                host._fence()
                raise
        self._http_requests.append(request)
        # Sample AFTER fake handoff. Replay consumes exactly this recorded sample;
        # neither replay nor recovery invokes even the caller's scripted HTTP seam.
        try:
            at = host._read_clock()
        except Exception:
            # No valid acquisition sample: retain the interrupted declaration,
            # never commit an operation that cannot be replayed coherently.
            host._fence()
            raise StorageError() from None
        if self._playback is not None:
            record = self._playback
            exchange = _exchange_value(record)
            check(exchange.operation is operation and exchange.order == order)
            check(exchange.acquired_at == at)
        else:
            raw_hash, exchange, failure = None, None, None
            stage = HTTPFailureStage.RESPONSE
            try:
                policy = scope["plan"][2]
                if raw is None:
                    raise StorageError()  # NO_REPLY: possible handoff, no broker evidence.
                scripted = SyntheticOrderHTTP((raw,))
                # Synthetic constants only; no configuration loader or user secrets.
                config = OrderHTTPConfig(
                    binding.account_id,
                    policy.limits.max_state_age,
                    policy.max_collection_span,
                    Credentials("OFFLINE-D5-DUMMY-KEY", "OFFLINE-D5-DUMMY-SECRET"),
                )
                client = PaperOrderHTTPClient(config, clock=lambda: at, transport=scripted)
                if type(raw) is HTTPReply and type(raw.body) is bytes:
                    raw_hash = hashlib.sha256(raw.body).hexdigest()
                # Durable identity/claim, NOT this ephemeral client cache, prevents
                # another POST across restart. All post-clock handling is covered.
                result = (
                    client.submit(order) if operation is Operation.SUBMIT else client.lookup(order)
                )
                exchange = HTTPExchange(
                    operation,
                    order,
                    result,
                    at,
                    raw_hash,
                    hashlib.sha256(request.body or request.target.encode("ascii")).hexdigest(),
                )
                stage = HTTPFailureStage.HANDLING
                if self._during is not None:
                    self._during.wait()
            except Exception:
                # Fixed diagnostic only: exceptions cannot establish NOT_SENT.
                # Never persist exception bodies, payloads or sensitive text.
                failure = stage
                if exchange is None:
                    exchange = HTTPExchange(
                        operation,
                        order,
                        OrderHTTPResult(
                            operation,
                            HTTPOutcome.UNCERTAIN,
                            HTTPCode.MALFORMED,
                            HTTPDisposition.POTENTIALLY_SENT,
                        ),
                        at,
                        raw_hash,
                        hashlib.sha256(request.body or request.target.encode("ascii")).hexdigest(),
                    )
            record = HTTPAttemptV2(exchange, self._clock_domain, failure)
            self._finish_result(allocation, record)
        self._last_exchange = record
        return exchange.result

    def _send(self, request: FakeRequest):
        with self._lock:
            attachment = self._request_attachment(request)
            self._sent.append(request)  # Actual fake handoff; no further dispatch locks.
            attachment.sent.append(request)
            return self._exchange(Operation.SUBMIT)

    def _query(self, client_order_id):
        with self._lock:
            host = self._request_attachment().host
            check(client_order_id == host._coordination["binding"].order.client_order_id)
            return self._exchange(Operation.LOOKUP)


class _HTTPAdapter(_ReadinessAdapter):
    @property
    def _transport(self):
        return self._transport_value

    @_transport.setter
    def _transport(self, transport):
        old = getattr(self, "_transport_value", None)
        if old is transport:
            return
        previous = getattr(self, "_http_attachment", None)
        try:
            token = transport._attach_http(self) if type(transport) is FakePaperHTTP else None
        except BaseException:
            self.coordinator._fence()
            raise
        self._transport_value, self._http_attachment = transport, token
        self.coordinator._http_attached_adapter = self
        if type(old) is FakePaperHTTP:
            old._detach_http(previous, self)

    def _release_http(self):
        if type(self._transport) is FakePaperHTTP:
            self._transport._detach_http(self._http_attachment, self)

    def dispatch(self, order, permit):
        transport = self._transport
        if type(transport) is FakePaperHTTP:
            with transport._from_adapter(self):
                with transport._response_attempt(self, Operation.SUBMIT):
                    return super().dispatch(order, permit)
        return super().dispatch(order, permit)

    def refresh(self, order):
        transport = self._transport
        if type(transport) is FakePaperHTTP:
            with transport._from_adapter(self):
                with transport._response_attempt(self, Operation.LOOKUP):
                    return super().refresh(order)
        return super().refresh(order)

    def _reserve_response(self, operation: Operation) -> ResponseSlot:
        """Explicit synthetic allocation after canonical prepare, under W."""
        host = self.coordinator
        check(type(self._transport) is FakePaperHTTP)
        # Fail promptly for CLOSING without waiting behind that caller's W.
        # Release M before acquiring W; the transport repeats the check below.
        with self._transport._session_guard:
            self._transport._attachment(self._http_attachment, self)
        with host._lock:
            check(type(operation) is Operation)
            check(type(self._transport) is FakePaperHTTP)
            scope = host._coordination
            check(scope is not None, FakeCode.OWNERSHIP)
            b = scope["binding"]
            request = OrderHTTPRequest(
                operation,
                PaperOrder(
                    b.account_id,
                    scope["plan"][1].asset.asset_id,
                    b.order.client_order_id,
                    b.order.intent,
                ),
            )
            return self._transport._reserve_response(self, request)

    def _check_transport(self, transport):
        self.coordinator._check_transport(transport)

    def _broker_updated_at(self, observation: FakeObservation) -> int:
        """Bind a projection to its retained source; never invent an event time.

        Original HTTPExchange projections carry local receipt time. HTTPAttempt
        projections carry broker updated_at's datetime view. Both retain the
        exact broker timestamp in OrderView, which is the comparison domain.
        """
        records = [r for r in self.coordinator._http_history if _hash(r) == observation.event_id]
        check(records and all(r == records[0] for r in records))  # Exact duplicates are valid.
        record = records[0]
        exchange = _exchange_value(record)
        check(exchange.result.evidence is not None)
        view = exchange.result.evidence.order
        event_at = dict(view.timestamps)["updated_at"]
        check(event_at is not None)
        check(observation.broker_order_id == view.order_id)
        check(observation.client_order_id == view.client_order_id)
        expected = exchange.acquired_at if type(record) is HTTPExchange else timestamp(event_at)
        check(observation.occurred_at == expected)
        return timestamp_ns(event_at)

    def _check_observation_order(self, response: FakeObservation, prior: FakeObservation) -> None:
        if type(self.coordinator._http_history[-1]) is not HTTPAttemptV2:
            # Original unwrapped/V1 records retain their original validator,
            # including historical hard-fault results. Never migrate on replay.
            return super()._check_observation_order(response, prior)
        # New evidence is compared with prior broker event times, including those
        # retained in legacy records. Never compare an event with a prior receipt.
        check(self._broker_updated_at(response) >= self._broker_updated_at(prior))

    def _observe(self, entry, response):
        host = self.coordinator
        try:
            record = self._transport._take_result(self, response)
        except BaseException:
            host._fence()
            raise
        projected = host._retain_exchange(record)
        return super()._observe(entry, projected)

    def _apply_response(self, entry, response):
        record = self.coordinator._http_history[-1]
        exchange = _exchange_value(record)
        if response is None:
            if self.coordinator._http_projection_failed:
                return self._unknown(entry, FakeCode.MALFORMED)
            if type(record) in _ATTEMPT_TYPES and record.failure is HTTPFailureStage.RESPONSE:
                return self._unknown(entry, FakeCode.UNCERTAIN)
            if exchange.result.evidence is not None and entry.handoff_at is None:
                return self._unknown(entry, FakeCode.UNCERTAIN)
            code = (
                FakeCode.UNSUPPORTED
                if exchange.result.code is HTTPCode.UNSUPPORTED
                else FakeCode.MALFORMED
                if exchange.result.evidence is not None
                or exchange.result.code in (HTTPCode.MALFORMED, HTTPCode.CONFLICT)
                else FakeCode.UNCERTAIN
            )
            return self._unknown(entry, code)
        result = super()._apply_response(entry, response)
        # HTTP averages are not execution amounts or fee evidence. Never invent
        # those fields, release funds, or certify a financially complete fill.
        if entry.quarantine is None and (
            response.filled_quantity
            or result.lifecycle in (Lifecycle.CANCELED, Lifecycle.EXPIRED, Lifecycle.REJECTED)
        ):
            return self._unknown(entry, FakeCode.UNCERTAIN)
        return result


class _HTTPCore(_CoordinationCore):
    _profile = "offline-single-order-http-v1"
    _adapter_class = _HTTPAdapter

    @classmethod
    def create(cls, *args, transport, **kwargs):
        with transport._initializing():
            return super().create(*args, transport=transport, **kwargs)

    @classmethod
    def open(cls, *args, transport, **kwargs):
        with transport._initializing():
            return super().open(*args, transport=transport, **kwargs)

    @classmethod
    def open_pinned(cls, *args, transport, **kwargs):
        with transport._initializing():
            return super().open_pinned(*args, transport=transport, **kwargs)

    def close(self):
        adapter = getattr(self, "_http_attached_adapter", None)
        if adapter is not None and type(adapter._transport) is FakePaperHTTP:
            adapter._transport._begin_close(adapter._http_attachment, adapter)
        with self._lock:
            super().close()
            adapter = getattr(self, "_http_attached_adapter", None)
            if adapter is not None:
                adapter._release_http()

    def refresh(self, order):
        # Same-thread callbacks cannot start a nested START frame or take a
        # second slot while an outer synthetic request owns the caller context.
        check(getattr(self._adapter._transport._caller, "slot", None) is None, FakeCode.OWNERSHIP)
        with self._lock:
            transport = self._adapter._transport
            with transport._from_adapter(self._adapter):
                # The inherited handoff search sees only this attachment's
                # receipts, even if another database generated identical IDs.
                return super().refresh(order)

    def dispatch(self, order, permit):
        check(getattr(self._adapter._transport._caller, "slot", None) is None, FakeCode.OWNERSHIP)
        return super().dispatch(order, permit)

    def _check_transport(self, transport):
        check(
            type(transport) is FakePaperHTTP
            or (self._replaying and type(transport) is FakeExecutionTransport),
            FakeCode.UNSUPPORTED,
        )
        if type(transport) is FakePaperHTTP:
            transport._check_session_host(self)

    def _construct(self, transport):
        self._http_history = ()
        self._http_projection_failed = False
        self._check_transport(transport)
        super()._construct(transport)

    def _snapshot(self):
        return {
            **super()._snapshot(),
            "http_history": self._http_history,
            "http_projection_failed": self._http_projection_failed,
        }

    def _project(self, record):
        exchange = _exchange_value(record)
        clock_domain = (
            record.clock_domain if type(record) in _ATTEMPT_TYPES else FakeClockDomain.SHARED
        )
        scope = self._coordination
        binding = scope["binding"]
        expected = PaperOrder(
            binding.account_id,
            scope["plan"][1].asset.asset_id,
            binding.order.client_order_id,
            binding.order.intent,
        )
        check(exchange.order == expected and type(exchange.operation) is Operation)
        request = OrderHTTPRequest(exchange.operation, expected)
        check(
            exchange.request_sha256
            == hashlib.sha256(request.body or request.target.encode("ascii")).hexdigest()
        )
        result = exchange.result
        check(result.operation is exchange.operation)
        evidence = result.evidence
        if evidence is None:
            return None
        check(result.outcome in (HTTPOutcome.ACCEPTED, HTTPOutcome.OBSERVED, HTTPOutcome.REJECTED))
        view = evidence.order
        view.__post_init__()
        check(evidence.simulation_only is True)
        check(evidence.expected_account_id == expected.account_id)
        check(evidence.started_at == evidence.completed_at == exchange.acquired_at)
        check(evidence.raw_sha256 == exchange.response_sha256)
        check(evidence.normalized_sha256 == _hash((request, view)))
        check(
            view.client_order_id == expected.client_order_id
            and view.asset_id == expected.asset_id
            and view.symbol == expected.intent.request.symbol
            and view.side == "buy"
            and view.order_type == "limit"
            and view.quantity == expected.intent.request.quantity
            and view.filled_quantity == view.filled_quantity.to_integral_value()
        )
        entry = self._adapter._entry(binding.order)
        if exchange.operation is Operation.SUBMIT:
            check(entry.handoff_at is not None)
        if entry.handoff_at is not None and clock_domain is FakeClockDomain.SHARED:
            check(
                timestamp_ns(dict(view.timestamps)["submitted_at"])
                >= timestamp_ns(entry.handoff_at)
            )
        for previous in self._http_history:
            old = _exchange_value(previous).result.evidence
            if old is not None:
                check(old.order.order_id == view.order_id, FakeCode.CONFLICT)
                check(view.filled_quantity >= old.order.filled_quantity, FakeCode.CONFLICT)
                before, after = dict(old.order.timestamps), dict(view.timestamps)
                for name in ("created_at", "submitted_at"):
                    check(timestamp_ns(before[name]) == timestamp_ns(after[name]))
                check(timestamp_ns(after["updated_at"]) >= timestamp_ns(before["updated_at"]))
                if view.filled_quantity and old.order.filled_quantity == view.filled_quantity:
                    check(old.order.filled_average_price == view.filled_average_price)
        if entry.handoff_at is None:
            # A GET observes an order, not the lost local handoff. Keep the typed
            # HTTP facts without inventing a dispatch timestamp or confirmation.
            return None
        event_at = dict(view.timestamps)["updated_at"]
        if clock_domain is FakeClockDomain.SHARED:
            check(
                timestamp_ns(entry.handoff_at)
                <= timestamp_ns(event_at)
                <= timestamp_ns(exchange.acquired_at)
            )
        if type(record) in _ATTEMPT_TYPES and record.failure is not None:
            # Apply the inherited retention/lifecycle rules to received facts,
            # but never certify their observation after handling failed. This
            # preserves terminal/partial evidence as well as quantities, without
            # introducing another lifecycle machine. The source clock label and
            # failure remain unchanged in the durable envelope.
            clock_domain = FakeClockDomain.UNVERIFIED
        return FakeObservation(
            _hash(record),
            expected.account_id,
            expected.client_order_id,
            view.order_id,
            view.symbol,
            expected.intent.request.side,
            expected.intent.request.quantity,
            expected.intent.limit_price,
            view.status.value,
            int(view.filled_quantity),
            Decimal(0) if not view.filled_quantity else None,
            None,
            # Existing valid records retain their original replay representation.
            # New records use broker time, after exact nanosecond comparisons.
            timestamp(event_at) if type(record) in _ATTEMPT_TYPES else exchange.acquired_at,
            clock_domain=clock_domain,
        )

    def _retain_exchange(self, exchange):
        self._http_projection_failed = False
        try:
            projected = self._project(exchange)
        except Exception:
            # Retain contradictory typed evidence as well; NEVER discard earlier
            # records. A fixed malformed projection quarantines the original order.
            projected = None
            self._http_projection_failed = True
        self._http_history += (exchange,)
        return projected

    def _playback_transport(self, response, broker):
        if not broker:
            return super()._playback_transport(response, broker)
        transport = FakePaperHTTP()
        transport._playback = broker[0]["state"]["http_history"][-1]
        return transport

    def _invoke(self, command, args):
        if command == "refresh":
            entry = self._adapter._entry(self._order(args[0]))
            if entry.claimed and entry.handoff_at is None and args[1] is None:
                # An explicit lookup is safe even without a retained sent-list.
                # It can neither prove NOT_SENT nor synthesize fake handoff evidence.
                return self._adapter.refresh(entry.prepared)
        return super()._invoke(command, args)

    def _restore_handoff(self, entry, saved_entry, evidence):
        if saved_entry["handoff_at"] is None:
            check(
                _exchange_value(evidence["state"]["http_history"][-1]).operation is Operation.LOOKUP
            )
            check(entry.handoff_at is None)
            return
        super()._restore_handoff(entry, saved_entry, evidence)

    def _restore_broker_context(self, evidence):
        from alphaforge.paper.durable_execution import _response_value

        history = evidence["state"]["http_history"]
        check(type(history) is tuple and len(history) == len(self._http_history) + 1)
        check(history[:-1] == self._http_history)
        projected = self._retain_exchange(history[-1])
        check(projected == _response_value(evidence["response"]))


class HTTPPaperCoordinator(PaperCoordinator):
    """Fake HTTP only, one accepted intent per canonical SQLite database lifetime."""

    @classmethod
    def create(cls, path: Path, *, transport: FakePaperHTTP, **kwargs) -> HTTPPaperCoordinator:
        check(type(transport) is FakePaperHTTP, FakeCode.UNSUPPORTED)
        with transport._session_access():
            return cls(_HTTPCore.create(path, transport=transport, **kwargs))

    @classmethod
    def open(cls, path: Path, *, transport: FakePaperHTTP, **kwargs) -> HTTPPaperCoordinator:
        check(type(transport) is FakePaperHTTP, FakeCode.UNSUPPORTED)
        with transport._session_access():
            core = _HTTPCore.open(path, transport=transport, **kwargs)
            transport._host = core
            return cls(core)

    def __init__(self, core):
        check(type(core) is _HTTPCore)
        self._core = core

    def reserve_response(self, operation: Operation) -> ResponseSlot:
        """Test-only reply allocation; never authorizes dispatch or contacts a broker."""
        return self._core._adapter._reserve_response(operation)

    @property
    def http_evidence(self) -> tuple[HTTPExchange, ...]:
        with self._core._lock:
            return tuple(_exchange_value(r) for r in self._core._http_history)

    @property
    def http_attempts(self) -> tuple[HTTPExchange | HTTPAttempt, ...]:
        """Retained response/handling/clock evidence, including original records."""
        with self._core._lock:
            return self._core._http_history
