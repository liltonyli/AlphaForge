"""Operator-scoped, single-use OFFLINE snapshot acquisition.

Reuses Collector/Bridge/Reducer/Runtime/Wire and the existing approval/lease
handoff. The only issuer requires a controlled socket-shaped fake. There is no
real-wire issuer, CLI, credential input, execution permit or trading state here.
Supplied SDK/factory Python is trusted code; verification denies real networking.
"""

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from time import monotonic_ns

from alphaforge.ibkr.activation_gate import _RETAINED, _account_match, _raw
from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence
from alphaforge.ibkr.collector import CollectorConfig
from alphaforge.ibkr.handshake import _APPROVAL_SEAL, OperatorPreflight, _HandshakeApproval
from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SOURCE_HASH
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, SDKBindings, _WireBoundary
from alphaforge.ibkr.wire_transport import _controlled_activation, _scope

OPERATION = "ibkr_paper_scoped_readonly_offline"


def _requests(config: CollectorConfig) -> dict[str, tuple]:
    return {
        "startApi": (),
        "reqAccountSummary": (
            config.summary_req_id,
            "All",
            ",".join(dict.fromkeys(tag for tag, _ in config.required_summary)),
        ),
        "cancelAccountSummary": (config.summary_req_id,),
        "reqPositions": (),
        "cancelPositions": (),
        "reqAllOpenOrders": (),
    }


class _ScopedBoundary(_WireBoundary):
    def __init__(self, *args, approval: _HandshakeApproval, **kwargs) -> None:
        self._approval = approval
        super().__init__(*args, **kwargs)
        approval._bind_lease(self.lease)
        self.deadline = self._deadline = min(self.deadline, approval._expires)
        self.connect_deadline = min(self.connect_deadline, self.deadline)
        self.cleanup_deadline = self.deadline + 250_000_000

    def record_lifecycle(self, operation: str, *, complete: bool = True) -> None:
        self.trace.add("lifecycle", operation, b"", complete=complete)

    def _check_approval(self, operation: str) -> None:
        require(self.activation.controlled_test, "scoped_offline_transport_required")
        self._approval._check(
            self.lease,
            self.clock(),
            cleanup=operation in {"cancelAccountSummary", "cancelPositions"},
        )

    def invoke(self, operation: str, args: tuple = ()) -> None:
        expected = _requests(self.config).get(operation)
        if (
            expected is None
            or type(args) is not tuple
            or args != expected
            or any(type(a) is not type(b) for a, b in zip(args, expected, strict=True))
        ):
            self._deny("scoped_request_mismatch")
        self._check_approval(operation)
        super().invoke(operation, args)

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        self._check_approval(self._active)
        super()._capture(message_id, payload, protobuf)


class PaperScopedReadOnlyAdapter(PaperReadOnlyWireAdapter):
    """Default inert; an exact generation/scope/lease approval is mandatory.

    COMPLETE retains the existing Wire meaning: scoped initial observations and
    successful cleanup, never financial completeness or authenticated identity.
    """

    def __init__(
        self,
        config: CollectorConfig,
        *,
        sdk: SDKBindings | None = None,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        require(config.limits.timeout_ns <= 10_000_000_000, "scoped_timeout_bound")
        self._approval: _HandshakeApproval | None = None
        self._reserved_lease: LocalClientLease | None = None
        super().__init__(config, sdk=sdk, clock=clock)

    def _start_with_activation(self, activation) -> None:
        raise ObservationError("scoped_operator_approval_required")

    def _start_with_approval(
        self, approval: _HandshakeApproval, *, reserved_lease: LocalClientLease
    ) -> None:
        with self._lock:
            require(
                type(approval) is _HandshakeApproval and self._approval is None,
                "scoped_operator_approval_required",
            )
            approval._claim(self._config, self.generation, self._clock())
            activation = approval._activation
            require(
                activation.controlled_test
                and activation._purpose == "snapshot"
                and activation._generation == self.generation,
                "scoped_offline_transport_required",
            )
            require(
                type(reserved_lease) is LocalClientLease
                and reserved_lease.client_id == self._config.client_id
                and approval._expected_epoch == reserved_lease.epoch,
                "scoped_reserved_lease",
            )
            reserved_lease.check()
            self._reserved_lease, self._approval = reserved_lease, approval
            PaperReadOnlyWireAdapter._start_with_activation(self, activation)

    def _acquire_lease(self) -> LocalClientLease:
        require(self._reserved_lease is not None, "scoped_reserved_lease")
        self._reserved_lease.check()
        return self._reserved_lease

    def _make_boundary(self) -> _ScopedBoundary:
        return _ScopedBoundary(
            self._sdk,
            self._wrapper,
            self._lease,
            config=self._config,
            activation=self._activation,
            clock=self._clock,
            approval=self._approval,
            deadline_ns=self._collector._bridge.observation().deadline_ns,
        )


def run_scoped_offline(
    config: CollectorConfig,
    preflight: OperatorPreflight,
    sdk: SDKBindings,
    terminal: OperatorTerminal,
    evidence: PrivateEvidence,
    attempt_id: str,
    *,
    socket_factory: Callable,
) -> dict:
    """Owned offline gate; test seams use fictional terminal/evidence/fake peers.

    Production-like use supplies the existing controlling OperatorTerminal and
    exclusive PrivateEvidence. This function never selects a real socket factory.
    A failed evidence write raises; no successful public result is returned.
    """
    require(not _RETAINED, "unresolved_retained_run")
    require(callable(socket_factory), "scoped_offline_transport_required")
    preflight._validate(config, datetime.now(UTC))
    lease = LocalClientLease(config.client_id)
    adapter = None
    try:
        issued = monotonic_ns()
        approval_end = issued + 120_000_000_000
        intent = {
            "attempt_id": attempt_id,
            "operation": OPERATION,
            "config": asdict(config),
            "config_sha256": _scope(config),
            "preflight": asdict(preflight) | {"observed_at": preflight.observed_at.isoformat()},
            "required_sdk_source_sha256": SOURCE_HASH,
            "lease_epoch": lease.epoch,
            "requests": _requests(config),
            "approval_deadline_ns": approval_end,
            "offline_only": True,
        }
        scope_hash = hashlib.sha256(json.dumps(intent, sort_keys=True).encode()).hexdigest()
        evidence.write("intent.json", intent)
        account = terminal.read(
            "Confirm exact pinned Paper account (hidden): ", secret=True, deadline_ns=approval_end
        )
        require(account == config.account, "operator_account_mismatch")
        phrase = f"APPROVE ONE OFFLINE SCOPED SNAPSHOT {attempt_id} {scope_hash}"
        response = terminal.read(
            f"OFFLINE fake transport only. clientId {config.client_id}; exact summary scope, "
            f"positions and all API open orders; cancel subscriptions then close. "
            f"Timeout {config.limits.timeout_ns / 1e9:g}s. No execution authority.\n"
            f"Review intent.json. Type exactly:\n{phrase}\n> ",
            secret=False,
            deadline_ns=approval_end,
        )
        now = monotonic_ns()
        require(
            response == phrase and issued <= now < approval_end,
            "operator_approval_missing_or_expired",
        )
        preflight._validate(config, datetime.now(UTC))
        lease.check()
        adapter = PaperScopedReadOnlyAdapter(config, sdk=sdk)
        expires = min(approval_end, now + config.limits.timeout_ns)
        evidence.write(
            "approval.json",
            {
                "scope_sha256": scope_hash,
                "generation": adapter.generation,
                "lease_epoch": lease.epoch,
                "expires_ns": expires,
                "approved_at_utc": datetime.now(UTC).isoformat(),
            },
        )
        approval = _HandshakeApproval(
            _APPROVAL_SEAL,
            config=config,
            generation=adapter.generation,
            preflight=preflight,
            operator_approved=True,
            activation=_controlled_activation(
                config, socket_factory, generation=adapter.generation
            ),
            issued_ns=now,
            expires_ns=expires,
            lease_epoch=lease.epoch,
        )
        try:
            adapter._start_with_approval(approval, reserved_lease=lease)
            while not adapter.pump().finished:
                time.sleep(0.005)
        except (Exception, KeyboardInterrupt):
            adapter._faults.add("scoped_attempt_failed")
        finally:
            try:
                adapter.close()
            except Exception:
                pass  # Never release an unproven physical fence below.
        report = adapter.poll()
        evidence.write(
            "raw.json",
            {
                **_raw(adapter),
                "requests": [asdict(r) for r in report.current.requests],
                "dispatches": [asdict(d) for d in report.dispatches],
                "config_sha256": _scope(config),
                "lease_epoch": report.lease_epoch,
            },
        )
        public = {
            "attempt_id": attempt_id,
            "operation": OPERATION,
            "scope_sha256": scope_hash,
            "status": "SCOPED_SNAPSHOT_COMPLETE" if report.status == "COMPLETE" else "INCOMPLETE",
            "evidence_kind": report.evidence_kind,
            "generation": adapter.generation,
            "lease_epoch": report.lease_epoch,
            "account_match": _account_match(adapter),
            "callback_count": report.current.capture_count,
            "wire_sha256": report.wire_sha256,
            "snapshot_sha256": report.initial_snapshot.evidence_sha256
            if report.initial_snapshot
            else None,
            "problems": report.problems,
            "transport_closed": adapter._port.closed if adapter._port else True,
            "lease_released": lease._fd is None,
            "paper_identity": "UNKNOWN",
            "readonly_api": "UNKNOWN",
            "financial_complete": False,
            "execution_authorized": False,
        }
        evidence.write("result.json", public)
        return public
    finally:
        if adapter is None or adapter._port is None or adapter._port.closed:
            lease.close()
        else:
            _RETAINED.append(adapter)
