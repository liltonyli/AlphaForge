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
        # The concrete D4 seam validates types; no injected HTTP callbacks.
        self._http_submissions = SyntheticOrderHTTP(submissions)
        self._http_lookups = SyntheticOrderHTTP(lookups)
        self._session_lease = None
        self._session_guard = RLock()
        self._session_opening = local()
        self._legacy_openers = 0
        self._host_value = None
        self._playback = None
        self._last_exchange = None
        self._http_requests = []

    def _claim_session(self, anchor):
        with self._session_guard:
            check(not self._legacy_openers, FakeCode.OWNERSHIP)
            prior = self._session_lease
            # Closed cores cannot send again. This also supports a synthetic
            # process-death fixture that closed its writer without Session.close.
            check(
                prior is None or (prior.host is not None and prior.host._closed), FakeCode.OWNERSHIP
            )
            check(self._host_value is None or self._host_value._closed, FakeCode.OWNERSHIP)
            lease = _SessionTransportLease((anchor.account_id, anchor.database_id, anchor.path))
            self._session_lease = lease
            return lease

    def _release_session(self, lease):
        with self._session_guard:
            if self._session_lease is lease:
                if self._host_value is lease.host:
                    self._host_value = None
                self._session_lease = None

    @contextmanager
    def _session_access(self, lease=None):
        # The public coordinator defaults to no capability; a Session supplies
        # its private token only for its own pinned initialization. No T lock is
        # held while opening SQLite or acquiring the writer lease.
        with self._session_guard:
            prior = self._session_lease
            if (
                lease is None
                and prior is not None
                and prior.host is not None
                and prior.host._closed
            ):
                self._release_session(prior)
            check(self._session_lease is lease, FakeCode.OWNERSHIP)
            check(getattr(self._session_opening, "lease", None) is None, FakeCode.OWNERSHIP)
            self._session_opening.lease = lease
            self._legacy_openers += lease is None
        try:
            yield
        finally:
            with self._session_guard:
                self._session_opening.lease = None
                self._legacy_openers -= lease is None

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
                check(getattr(self._session_opening, "lease", None) is lease, FakeCode.OWNERSHIP)
            else:
                check(host is lease.host, FakeCode.OWNERSHIP)

    @property
    def _host(self):
        return self._host_value

    @_host.setter
    def _host(self, host):
        with self._session_guard:
            self._check_session_host(host)
            if self._session_lease is not None:
                self._session_lease.host = host
            self._host_value = host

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

    def _session_handoff(self, request=None):
        lease = self._session_lease
        if lease is not None:
            try:
                self._assert_session(lease, lease.host)
                if request is not None:
                    binding = lease.host._coordination["binding"]
                    check(
                        request.account_id == binding.account_id and request.order == binding.order,
                        FakeCode.OWNERSHIP,
                    )
            except BaseException:
                # A local attachment failure is not a replayable broker result.
                # Keep the last valid declaration rather than inventing DONE.
                lease.host._fence()
                raise

    @property
    def http_requests(self) -> tuple[OrderHTTPRequest, ...]:
        with self._lock:
            return tuple(self._http_requests)

    def script(
        self,
        *,
        submissions: tuple[HTTPReply | HTTPFault, ...] = (),
        lookups: tuple[HTTPReply | HTTPFault, ...] = (),
    ) -> None:
        """Append authored test replies after the stable client ID is prepared."""
        send, query = SyntheticOrderHTTP(submissions), SyntheticOrderHTTP(lookups)
        with self._lock:
            self._http_submissions._replies.extend(send._replies)
            self._http_lookups._replies.extend(query._replies)

    def _exchange(self, operation):
        self._session_handoff()
        host = self._host
        scope = host._coordination
        binding = scope["binding"]
        order = PaperOrder(
            binding.account_id,
            scope["plan"][1].asset.asset_id,
            binding.order.client_order_id,
            binding.order.intent,
        )
        request = OrderHTTPRequest(operation, order)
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
                scripted = (
                    self._http_submissions if operation is Operation.SUBMIT else self._http_lookups
                )
                # Synthetic constants only; no configuration loader or user secrets.
                config = OrderHTTPConfig(
                    binding.account_id,
                    policy.limits.max_state_age,
                    policy.max_collection_span,
                    Credentials("OFFLINE-D5-DUMMY-KEY", "OFFLINE-D5-DUMMY-SECRET"),
                )
                client = PaperOrderHTTPClient(config, clock=lambda: at, transport=scripted)
                if scripted._replies:
                    raw = scripted._replies[0]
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
        self._last_exchange = record
        return exchange.result

    def _send(self, request: FakeRequest):
        with self._lock:
            self._session_handoff(request)
            self._sent.append(request)  # Actual fake handoff; no further dispatch locks.
            return self._exchange(Operation.SUBMIT)

    def _query(self, client_order_id):
        with self._lock:
            self._session_handoff()
            check(client_order_id == self._host._coordination["binding"].order.client_order_id)
            return self._exchange(Operation.LOOKUP)


class _HTTPAdapter(_ReadinessAdapter):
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
        record = self._transport._last_exchange
        check(record is not None and response is _exchange_value(record).result)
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
        if type(transport) is FakePaperHTTP:
            transport._host = self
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
        transport._host = self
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

    @property
    def http_evidence(self) -> tuple[HTTPExchange, ...]:
        with self._core._lock:
            return tuple(_exchange_value(r) for r in self._core._http_history)

    @property
    def http_attempts(self) -> tuple[HTTPExchange | HTTPAttempt, ...]:
        """Retained response/handling/clock evidence, including original records."""
        with self._core._lock:
            return self._core._http_history
