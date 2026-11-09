"""Offline single-order coordination through scripted HTTP, never a network backend.

The existing journal, risk oracle, permit registry and lifecycle validator remain
authoritative. This separate SQLite-v2 profile cannot open a fake-only database.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from pathlib import Path

from alphaforge.paper.coordination import PaperCoordinator, _CoordinationCore, _ReadinessAdapter
from alphaforge.paper.fake_models import (
    FakeCode,
    FakeObservation,
    FakeRequest,
    Lifecycle,
    check,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakePause
from alphaforge.paper.http_coordination_models import HTTPExchange
from alphaforge.paper.order_http import PaperOrderHTTPClient, SyntheticOrderHTTP
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPFault,
    HTTPOutcome,
    HTTPReply,
    Operation,
    OrderHTTPConfig,
    OrderHTTPRequest,
    OrderHTTPResult,
    PaperOrder,
)
from alphaforge.paper.readonly_models import timestamp_ns
from alphaforge.paper.reconciliation import _hash
from alphaforge.verification.alpaca import Credentials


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
    ) -> None:
        super().__init__(before_handoff=before_handoff, during_emission=during_emission)
        # The concrete D4 seam validates types; no injected HTTP callbacks.
        self._http_submissions = SyntheticOrderHTTP(submissions)
        self._http_lookups = SyntheticOrderHTTP(lookups)
        self._host = None
        self._playback = None
        self._last_exchange = None
        self._http_requests = []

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
        at = host._read_clock()
        if self._playback is not None:
            exchange = self._playback
            check(exchange.operation is operation and exchange.order == order)
            check(exchange.acquired_at == at)
        else:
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
            raw_hash = None
            if scripted._replies:
                raw = scripted._replies[0]
                if type(raw) is HTTPReply and type(raw.body) is bytes:
                    raw_hash = hashlib.sha256(raw.body).hexdigest()
            # Durable identity/claim and retained evidence, NOT this ephemeral
            # client's cache, prevent another POST across process restarts.
            result = client.submit(order) if operation is Operation.SUBMIT else client.lookup(order)
            exchange = HTTPExchange(
                operation,
                order,
                result,
                at,
                raw_hash,
                hashlib.sha256(request.body or request.target.encode("ascii")).hexdigest(),
            )
        self._last_exchange = exchange
        if self._during is not None:
            self._during.wait()
        return exchange.result

    def _send(self, request: FakeRequest):
        with self._lock:
            self._sent.append(request)  # Actual fake handoff; no further dispatch locks.
            return self._exchange(Operation.SUBMIT)

    def _query(self, client_order_id):
        with self._lock:
            check(client_order_id == self._host._coordination["binding"].order.client_order_id)
            return self._exchange(Operation.LOOKUP)


class _HTTPAdapter(_ReadinessAdapter):
    def _check_transport(self, transport):
        self.coordinator._check_transport(transport)

    def _observe(self, entry, response):
        host = self.coordinator
        exchange = self._transport._last_exchange
        check(exchange is not None and response is exchange.result)
        projected = host._retain_exchange(exchange)
        return super()._observe(entry, projected)

    def _apply_response(self, entry, response):
        exchange = self.coordinator._http_history[-1]
        if response is None:
            if self.coordinator._http_projection_failed:
                return self._unknown(entry, FakeCode.MALFORMED)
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

    def _construct(self, transport):
        self._http_history = ()
        self._http_projection_failed = False
        if type(transport) is FakePaperHTTP:
            transport._host = self
        super()._construct(transport)

    def _snapshot(self):
        return {
            **super()._snapshot(),
            "http_history": self._http_history,
            "http_projection_failed": self._http_projection_failed,
        }

    def _project(self, exchange):
        check(type(exchange) is HTTPExchange and type(exchange.result) is OrderHTTPResult)
        exchange.__post_init__()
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
            check(
                timestamp_ns(dict(view.timestamps)["submitted_at"])
                >= timestamp_ns(entry.handoff_at)
            )
        for previous in self._http_history:
            old = previous.result.evidence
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
        return FakeObservation(
            _hash(exchange),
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
            exchange.acquired_at,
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
            check(evidence["state"]["http_history"][-1].operation is Operation.LOOKUP)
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
        return cls(_HTTPCore.create(path, transport=transport, **kwargs))

    @classmethod
    def open(cls, path: Path, *, transport: FakePaperHTTP, **kwargs) -> HTTPPaperCoordinator:
        check(type(transport) is FakePaperHTTP, FakeCode.UNSUPPORTED)
        core = _HTTPCore.open(path, transport=transport, **kwargs)
        transport._host = core
        return cls(core)

    def __init__(self, core):
        check(type(core) is _HTTPCore)
        self._core = core

    @property
    def http_evidence(self) -> tuple[HTTPExchange, ...]:
        with self._core._lock:
            return self._core._http_history
