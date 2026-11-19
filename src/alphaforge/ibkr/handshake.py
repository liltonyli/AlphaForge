"""One-shot handshake acquisition; activation_gate owns the explicit human gate.

Operator attestations remain claims, not authenticated Paper/Read-Only proof or
a sandbox for arbitrary injected Python. Default adapter entry points stay inert.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import RLock
from time import monotonic_ns
from typing import Literal

from alphaforge.ibkr.collector import CollectorConfig, CollectorReport, PaperReadOnlyCollector
from alphaforge.ibkr.observations import ObservationError, integer, require, text
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, SDKBindings, WireReport, _WireBoundary
from alphaforge.ibkr.wire_transport import _Activation, _controlled_activation, _scope

type SettingEvidence = Literal["OPERATOR_ATTESTED", "UNKNOWN", "BLOCKED"]
_APPROVAL_SEAL = object()


@dataclass(frozen=True, slots=True)
class OperatorPreflight:
    """No credentials or raw account/configuration payloads belong here.

    A future issuer must review the referenced operator evidence, its origin and
    freshness. Constructing this record or supplying a digest does not do that.
    """

    config_sha256: str = field(repr=False)
    evidence_sha256: str = field(repr=False)
    observed_at: datetime
    tws_build: str
    paper_session: SettingEvidence = "UNKNOWN"
    readonly_api: SettingEvidence = "UNKNOWN"
    endpoint_confirmed: bool = False
    automatic_binding_disabled: bool = False
    client_id_checked: bool = False

    def _validate(self, config: CollectorConfig, now: datetime) -> None:
        require(self.config_sha256 == _scope(config), "preflight_config_scope")
        require(
            type(self.evidence_sha256) is str
            and len(self.evidence_sha256) == 64
            and all(c in "0123456789abcdef" for c in self.evidence_sha256),
            "operator_evidence_required",
        )
        require(
            type(self.observed_at) is datetime and self.observed_at.tzinfo is UTC,
            "preflight_utc_required",
        )
        require(0 <= (now - self.observed_at).total_seconds() <= 300, "preflight_not_fresh")
        text(self.tws_build, 64)
        require(
            self.paper_session == "OPERATOR_ATTESTED" and self.readonly_api == "OPERATOR_ATTESTED",
            "preflight_unknown_or_blocked",
        )
        require(
            self.endpoint_confirmed is True
            and self.automatic_binding_disabled is True
            and self.client_id_checked is True,
            "preflight_incomplete",
        )


class _HandshakeApproval:
    """Sealed, process-local single-use handoff, not cryptographic authority."""

    _activation_type = _Activation

    def __init__(
        self,
        seal: object,
        *,
        config: CollectorConfig,
        generation: int,
        preflight: OperatorPreflight,
        operator_approved: bool,
        activation: _Activation,
        issued_ns: int,
        expires_ns: int,
        lease_epoch: str | None = None,
        purpose: Literal[
            "handshake_only", "snapshot", "config_readback_once", "account_positions_v1"
        ] = "handshake_only",
        purpose_scope_sha256: str | None = None,
    ) -> None:
        require(seal is _APPROVAL_SEAL, "handshake_approval_required")
        require(operator_approved is True, "explicit_operator_approval_required")
        require(type(preflight) is OperatorPreflight, "operator_preflight_required")
        integer(generation, 1)
        preflight._validate(config, datetime.now(UTC))
        require(type(activation) is self._activation_type, "handshake_activation_required")
        require(
            purpose
            in {"handshake_only", "snapshot", "config_readback_once", "account_positions_v1"}
            and activation._purpose == purpose,
            "approval_purpose_mismatch",
        )
        require(
            type(issued_ns) is int
            and type(expires_ns) is int
            and 0 <= issued_ns < expires_ns <= issued_ns + 10_000_000_000,
            "handshake_approval_deadline",
        )
        if purpose in {"config_readback_once", "account_positions_v1"}:
            require(
                type(purpose_scope_sha256) is str
                and len(purpose_scope_sha256) == 64
                and all(c in "0123456789abcdef" for c in purpose_scope_sha256)
                and type(lease_epoch) is str,
                "config_approval_scope_required",
            )
        else:
            require(purpose_scope_sha256 is None, "approval_purpose_scope")
        self._purpose_scope_sha256 = purpose_scope_sha256
        self._scope, self._generation = _scope(config), generation
        self._preflight, self._activation = preflight, activation
        self._issued, self._expires = issued_ns, expires_ns
        self._pid, self._used, self._epoch = os.getpid(), False, None
        self._expected_epoch = lease_epoch
        self._purpose = purpose
        self._lock = RLock()

    def _claim(
        self,
        config: CollectorConfig,
        generation: int,
        now: int,
        *,
        purpose: str = "handshake_only",
        purpose_scope_sha256: str | None = None,
    ) -> None:
        with self._lock:
            require(not self._used, "handshake_approval_reused")
            self._used = True  # A failed claim/lease/start never grants a retry.
            require(
                os.getpid() == self._pid
                and self._scope == _scope(config)
                and self._generation == generation,
                "handshake_approval_owner",
            )
            require(self._purpose == purpose, "approval_purpose_mismatch")
            require(self._purpose_scope_sha256 == purpose_scope_sha256, "approval_purpose_scope")
            require(
                type(now) is int and self._issued <= now < self._expires,
                "handshake_approval_expired_or_clock",
            )
            self._preflight._validate(config, datetime.now(UTC))

    def _bind_lease(self, lease: LocalClientLease) -> None:
        with self._lock:
            require(self._used and self._epoch is None, "handshake_lease_binding")
            lease.check()
            require(
                self._expected_epoch is None or lease.epoch == self._expected_epoch,
                "handshake_lease_binding",
            )
            self._epoch = lease.epoch

    def _check(self, lease: LocalClientLease, now: int, *, cleanup: bool = False) -> None:
        lease.check()
        require(
            os.getpid() == self._pid and self._used and lease.epoch == self._epoch,
            "handshake_approval_owner",
        )
        require(
            type(now) is int
            and self._issued <= now < self._expires + (250_000_000 if cleanup else 0),
            "handshake_approval_expired_or_clock",
        )


class _HandshakeBoundary(_WireBoundary):
    def __init__(self, *args, approval: _HandshakeApproval, **kwargs) -> None:
        self._approval = approval
        super().__init__(*args, **kwargs)
        approval._bind_lease(self.lease)
        self.deadline = self._deadline = min(self.deadline, approval._expires)
        self.connect_deadline = min(self.connect_deadline, self.deadline)

    def record_lifecycle(self, operation: str, *, complete: bool = True) -> None:
        self.trace.add("lifecycle", operation, b"", complete=complete)

    def invoke(self, operation: str, args: tuple = ()) -> None:
        if operation != "startApi" or args:
            self._deny("handshake_operation_forbidden")
        if self._begun:
            self._deny("handshake_start_reused")
        self._approval._check(self.lease, self.clock())
        super().invoke(operation, args)

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        # An independently enforced final gate; even a coordinator regression or
        # unbound SDK query cannot turn a prepared intent into a data request.
        if self._active != "startApi" or message_id != (271 if protobuf else 71):
            self._deny("handshake_message_forbidden")
        self._approval._check(self.lease, self.clock())
        super()._capture(message_id, payload, protobuf)


@dataclass(frozen=True, slots=True)
class HandshakeReport:
    status: Literal["DISABLED", "PENDING", "OBSERVED", "INCOMPLETE"]
    wire: WireReport
    generation: int
    lease_epoch: str | None
    connect_attempts: int
    connect_returns: int
    close_attempts: int
    close_confirmations: int
    close_failures: int
    transport_closed: bool
    lease_released: bool
    native_close_seen: bool
    handshake_evidence_sha256: str | None
    snapshot_status: Literal["INCOMPLETE"] = "INCOMPLETE"
    paper_identity: Literal["UNKNOWN"] = "UNKNOWN"
    readonly_api: Literal["UNKNOWN"] = "UNKNOWN"
    execution_authorized: Literal[False] = False


class PaperHandshakeOnlyAdapter(PaperReadOnlyWireAdapter):
    """Only the private, reviewed-issuer handoff can start a future wire run.

    OBSERVED means a supported handshake prefix and successful physical cleanup,
    never authenticated Paper, verified Read-Only, a full snapshot or execution.
    """

    _activation_purpose = "handshake_only"

    def __init__(
        self,
        config: CollectorConfig,
        *,
        sdk: SDKBindings | None = None,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        require(config.limits.timeout_ns <= 10_000_000_000, "handshake_timeout_bound")
        self._approval: _HandshakeApproval | None = None
        self._handshake: CollectorReport | None = None
        self._reserved_lease: LocalClientLease | None = None
        super().__init__(config, sdk=sdk, clock=clock)

    def _make_collector(
        self, config: CollectorConfig, clock: Callable[[], int]
    ) -> PaperReadOnlyCollector:
        return PaperReadOnlyCollector(config, clock=clock, handshake_only=True)

    def _start_with_activation(self, activation: _Activation) -> None:
        raise ObservationError("handshake_operator_approval_required")

    def _start_with_approval(
        self, approval: _HandshakeApproval, *, reserved_lease: LocalClientLease | None = None
    ) -> None:
        with self._lock:
            require(
                type(approval) is _HandshakeApproval and self._approval is None,
                "handshake_approval_required",
            )
            approval._claim(self._config, self.generation, self._clock())
            if reserved_lease is not None:
                require(
                    type(reserved_lease) is LocalClientLease
                    and reserved_lease.client_id == self._config.client_id,
                    "handshake_reserved_lease",
                )
                reserved_lease.check()
                self._reserved_lease = reserved_lease
            self._approval = approval
            PaperReadOnlyWireAdapter._start_with_activation(self, approval._activation)

    def _acquire_lease(self) -> LocalClientLease:
        if self._reserved_lease is None:
            return super()._acquire_lease()
        self._reserved_lease.check()
        return self._reserved_lease

    def _make_boundary(self) -> _HandshakeBoundary:
        require(self._approval is not None, "handshake_approval_required")
        return _HandshakeBoundary(
            self._sdk,
            self._wrapper,
            self._lease,
            config=self._config,
            activation=self._activation,
            clock=self._clock,
            approval=self._approval,
            deadline_ns=self._collector._bridge.observation().deadline_ns,
        )

    def _call(self, operation: str, args: tuple = ()) -> None:
        if operation != "startApi":
            self._faults.add("handshake_operation_forbidden")
            raise ObservationError("handshake_operation_forbidden")
        super()._call(operation, args)

    def pump(self) -> HandshakeReport:
        # The SDK can dispatch two native callbacks from one protobuf message.
        # Acceptance belongs after the complete packet and bounded queue drain,
        # never reentrantly inside the first/last callback of a decoder call.
        with self._lock:
            super().pump()
            if not self._finished and not self._busy and self._packet_inflight is None:
                report = self._inspect()
                port = self._port
                ready = (
                    report.stage == "handshake_ready"
                    and not self._faults
                    and port is not None
                    and not port.queue.pending()
                    and not port.connection.has_buffered_bytes
                )
                if not ready:
                    return self.poll()
                try:
                    self._approval._check(self._lease, self._clock())
                except ObservationError:
                    self._faults.add("handshake_approval_invalid")
                    self._finish()
                    return self.poll()
                self._handshake = report
                self._finish()  # No candidate: full-snapshot requirements remain intact.
            return self.poll()

    def poll(self) -> HandshakeReport:
        with self._lock:
            wire = super().poll()
            # The expected local close invalidates the live Collector, but may
            # not hide evidence loss or another callback problem during close.
            if self._handshake is not None and set(wire.current.problems) - {
                "connection_closed",
                "local_disconnect",
                "reducer:incomplete_stream",
            }:
                self._faults.add("handshake_evidence_incomplete")
                wire = super().poll()
            port = self._port
            records = port.trace.records if port else ()
            counts = {
                name: sum(r.operation == name for r in records)
                for name in (
                    "connect_attempt",
                    "connect_returned",
                    "physical_close_attempt",
                    "physical_close_confirmed",
                    "physical_close_failed",
                )
            }
            closed = port is not None and port.closed
            released = self._lease is not None and self._lease._fd is None
            observed = (
                self._handshake is not None
                and not wire.problems
                and closed
                and released
                and self._native_close_seen
                and counts["connect_attempt"] == 1
                and counts["connect_returned"] == 1
                and counts["physical_close_attempt"] == counts["physical_close_confirmed"]
                and counts["physical_close_confirmed"] >= 1
                and counts["physical_close_failed"] == 0
            )
            status = (
                "OBSERVED"
                if observed
                else "INCOMPLETE"
                if self._finished
                else "PENDING"
                if self._approval is not None
                else "DISABLED"
            )
            return HandshakeReport(
                status,
                wire,
                self.generation,
                wire.lease_epoch,
                counts["connect_attempt"],
                counts["connect_returned"],
                counts["physical_close_attempt"],
                counts["physical_close_confirmed"],
                counts["physical_close_failed"],
                closed,
                released,
                self._native_close_seen,
                self._handshake.evidence_sha256 if self._handshake else None,
            )


def _controlled_handshake_approval(
    adapter: PaperHandshakeOnlyAdapter,
    preflight: OperatorPreflight,
    *,
    operator_approved: bool,
    socket_factory: Callable,
) -> _HandshakeApproval:
    """Test-only issuer; the production activation gate never uses this helper."""
    now = adapter._clock()
    return _HandshakeApproval(
        _APPROVAL_SEAL,
        config=adapter._config,
        generation=adapter.generation,
        preflight=preflight,
        operator_approved=operator_approved,
        activation=_controlled_activation(
            adapter._config, socket_factory, purpose="handshake_only", generation=adapter.generation
        ),
        issued_ns=now,
        expires_ns=now + adapter._config.limits.timeout_ns,
    )
