"""Account/positions-only native acquisition; never a full snapshot or admission.

Uses the unchanged financial reducer in partial mode. Completion is local to this
versioned profile and requires both real End callbacks, identity and cleanup.
"""

import hashlib
import inspect
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alphaforge.ibkr import config_evidence as ce
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import observations as obs
from alphaforge.ibkr.activation_gate import _account_match, _raw
from alphaforge.ibkr.activation_io import PrivateEvidence
from alphaforge.ibkr.callback_bridge import Capture, Observation, _arguments
from alphaforge.ibkr.collector import CollectorConfig
from alphaforge.ibkr.config_readback import (
    PaperConfigReadbackAdapter,
    _quarantine_result,
    _verify_persisted,
    _write_verified,
)
from alphaforge.ibkr.handshake import _HandshakeApproval
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.runtime import ReadOnlyRuntimeAdapter
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_boundary import MESSAGE_IDS, SIGNATURES
from alphaforge.ibkr.sdk_source import SETUP_HASH, SOURCE_HASH
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, SDKBindings, _WireBoundary
from alphaforge.ibkr.wire_transport import Packet, _scope
from alphaforge.paper.financial_admission import validate_contract

PURPOSE = "account_positions_v1"
ALLOWLIST_VERSION = 1
ALLOWLIST = (
    "startApi",
    "reqAccountSummary",
    "cancelAccountSummary",
    "reqPositions",
    "cancelPositions",
    "disconnect",
)
_FLAGS = dict.fromkeys(
    (
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "sell_authorized",
        "authenticated",
    ),
    False,
)


def requests(config: CollectorConfig) -> dict[str, tuple]:
    return {
        "startApi": (),
        "reqAccountSummary": (
            config.summary_req_id,
            "All",
            ",".join(dict.fromkeys(t for t, _ in config.required_summary)),
        ),
        "cancelAccountSummary": (config.summary_req_id,),
        "reqPositions": (),
        "cancelPositions": (),
    }


def request_digest(config: CollectorConfig) -> str:
    return hashlib.sha256(
        json.dumps(
            {
                "version": ALLOWLIST_VERSION,
                "requests": requests(config),
                "disconnect": "safe_local_close",
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def request_payload(sdk: SDKBindings, config: CollectorConfig, operation: str) -> bytes:
    """Build exact field-presence expectations using the pinned SDK message types."""
    require(operation in requests(config), "account_positions_operation_denied")
    method = getattr(sdk.client, operation + "ProtoBuf")
    parameters = tuple(inspect.signature(method).parameters.values())
    require(len(parameters) == 2, "account_positions_request_signature")
    message_type = parameters[1].annotation
    fields = {
        "startApi": {"clientId": config.client_id},
        "reqAccountSummary": {
            "reqId": config.summary_req_id,
            "group": "All",
            "tags": requests(config)["reqAccountSummary"][2],
        },
        "cancelAccountSummary": {"reqId": config.summary_req_id},
        "reqPositions": {},
        "cancelPositions": {},
    }[operation]
    return message_type(**fields).SerializeToString(deterministic=True)


@dataclass(frozen=True, repr=False)
class AccountPositionsScope:
    """Versioned, bounded intent content; equality is consistency, not authority."""

    schema_version: int
    purpose: str
    attempt_id: str
    approval_id: str
    config_sha256: str
    binding: e.Binding
    tws_instance: str
    tws_build: str
    generation: int
    server_version: int | None
    request_id: int
    request_sha256: str
    acquisition_session_version: str
    sdk_version: str
    sdk_source_sha256: str
    sdk_setup_sha256: str
    evidence_directory: str
    issued_ns: int
    expires_ns: int
    issued_at: datetime
    expires_at: datetime

    def content(self) -> dict:
        validate_contract(self, AccountPositionsScope)
        ce._shape(self.binding, e.Binding)
        for name, value in vars(self).items():
            if type(value) is str:
                require(
                    0 < len(value) <= (1024 if name == "evidence_directory" else 128)
                    and all(32 <= ord(c) <= 126 for c in value),
                    "config_scope_string_bound",
                )
        value = asdict(self)
        value.update(issued_at=self.issued_at.isoformat(), expires_at=self.expires_at.isoformat())
        return value

    def digest(self) -> str:
        data = json.dumps(self.content(), sort_keys=True, separators=(",", ":")).encode()
        require(len(data) <= 8192, "config_scope_bound")
        return hashlib.sha256(data).hexdigest()

    def _valid_version_policy(self) -> bool:
        return type(self.server_version) is int and 219 <= self.server_version <= 226

    def validate(self, adapter: "PaperAccountPositionsAdapter", lease: LocalClientLease) -> None:
        # Content validation bounds all inputs before canonical serialization.
        self.digest()
        for value in (self.attempt_id, self.approval_id):
            require(len(value) == 32 and all(c in "0123456789abcdef" for c in value), "config_id")
        require(
            self.schema_version == 1
            and self.purpose == PURPOSE
            and self.config_sha256 == _scope(adapter._config)
            and self.binding.account == adapter._config.account
            and self.binding.client_id == adapter._config.client_id == lease.client_id
            and self.binding.lease_epoch == lease.epoch
            and self.generation == adapter.generation
            and self._valid_version_policy(),
            "config_scope_binding",
        )
        require(
            self.sdk_version == "1052.1"
            and self.sdk_source_sha256 == SOURCE_HASH
            and self.sdk_setup_sha256 == SETUP_HASH
            and self.request_sha256 == request_digest(adapter._config)
            and self.request_id == adapter._config.summary_req_id,
            "config_sdk_request_binding",
        )
        require(
            0
            <= self.issued_ns
            < self.expires_ns
            <= self.issued_ns + adapter._config.limits.timeout_ns
            and self.issued_at.tzinfo is UTC
            and self.expires_at.tzinfo is UTC
            and self.expires_at - self.issued_at
            == timedelta(microseconds=(self.expires_ns - self.issued_ns) // 1000)
            and Path(self.evidence_directory).is_absolute(),
            "config_scope_time_or_path",
        )
        lease.check()
        self.digest()


class _AccountPositionsBoundary(_WireBoundary):
    # Local profile only: the Snapshot/Handshake/memory allowlists are unchanged.
    _signatures = {k: SIGNATURES[k] for k in ALLOWLIST}
    _message_ids = {k: MESSAGE_IDS[k] for k in ALLOWLIST if k != "disconnect"}

    def validated_server_version(self) -> int:
        """Offline scopes retain their exact-version pin; real policy overrides only this hook."""
        require(
            type(self.negotiated_version) is int
            and self.negotiated_version == self.scope.server_version,
            "config_negotiated_version",
        )
        return self.negotiated_version

    def __init__(
        self, *args, approval: _HandshakeApproval, scope: AccountPositionsScope, **kwargs
    ) -> None:
        self.approval, self.scope = approval, scope
        super().__init__(*args, **kwargs)
        approval._bind_lease(self.lease)
        self.deadline = self._deadline = min(self.deadline, scope.expires_ns, approval._expires)
        self.connect_deadline = min(self.connect_deadline, self.deadline)
        self.cleanup_deadline = self.deadline + 250_000_000

    def _check(self) -> None:
        require(self.activation.controlled_test, "config_approval_binding")
        self._check_binding()

    def _check_binding(self) -> None:
        require(
            self.activation._purpose == self.approval._purpose == PURPOSE
            and self.activation is self.approval._activation
            and self.activation._scope
            == self.approval._scope
            == self.scope.config_sha256
            == _scope(self.config)
            and self.activation._generation == self.approval._generation == self.scope.generation
            and self.approval._purpose_scope_sha256 == self.scope.digest()
            and self.approval._issued == self.scope.issued_ns
            and self.approval._expires == self.scope.expires_ns
            and self.approval._expected_epoch == self.scope.binding.lease_epoch == self.lease.epoch
            and type(self._client.clientId) is int
            and self._client.clientId == self.config.client_id == self.scope.binding.client_id,
            "config_approval_binding",
        )
        self.approval._check(self.lease, self.clock())
        now = datetime.now(UTC)
        require(self.scope.issued_at <= now < self.scope.expires_at, "config_utc_expired_or_clock")
        final_now_ns = self.clock()
        # The relation sample must itself be authorized. A prior valid sample
        # and <=250 ms clock agreement cannot extend the approval's lifetime.
        self.approval._check(self.lease, final_now_ns)
        require(
            abs(
                (now - self.scope.issued_at).total_seconds()
                - (final_now_ns - self.scope.issued_ns) / 1e9
            )
            <= 0.25,
            "config_clock_divergence",
        )

    def invoke(self, operation: str, args: tuple = ()) -> None:
        try:
            self._check()
            expected = requests(self.config).get(operation)
            require(
                expected is not None
                and type(args) is tuple
                and args == expected
                and all(type(a) is type(b) for a, b in zip(args, expected, strict=True)),
                "account_positions_request_denied",
            )
            _WireBoundary.invoke(self, operation, args)
        except BaseException:
            self.fail("account_positions_dispatch_rejected")
            raise

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        try:
            self._check()
            self.validated_server_version()
            require(
                protobuf is True
                and type(payload) is bytes
                and payload == request_payload(self.sdk, self.config, self._active),
                "account_positions_request_bytes",
            )
            _WireBoundary._capture(self, message_id, payload, protobuf)
        except BaseException:
            self.fail("account_positions_dispatch_rejected")
            raise

    def record_lifecycle(self, operation: str, *, complete: bool = True) -> None:
        self.trace.add("lifecycle", operation, b"", complete=complete)

    @property
    def closed(self) -> bool:
        # Runtime releases the lease only after BOTH descriptor and worker fence.
        return super().closed and (self.reader is None or not self.reader.is_alive())


@dataclass(frozen=True, repr=False)
class AccountPositionsReport:
    status: str
    finished: bool
    acquisition_complete: bool
    summary: tuple[dict, ...]
    positions: tuple[dict, ...]
    problems: tuple[str, ...]
    transport_closed: bool
    lease_released: bool
    reader_stopped: bool
    native_close_seen: bool

    def __bool__(self) -> bool:
        raise TypeError("Read-only acquisition is not admission")

    def public(self) -> dict:
        return asdict(self) | {
            "operation": PURPOSE,
            "account": "REDACTED",
            "paper_identity": "OPERATOR_ATTESTED_ONLY",
            "provenance": "UNAUTHENTICATED_WIRE",
            "full_snapshot_complete": False,
            **_FLAGS,
        }


class PaperAccountPositionsAdapter(PaperConfigReadbackAdapter):
    """Independent completion, sharing the sealed start/lease and native cleanup."""

    _activation_purpose = PURPOSE
    _scope_type = AccountPositionsScope

    def __init__(self, *args, **kwargs) -> None:
        self._retained: tuple[Capture, ...] = ()
        self._receiving = False
        self._phase = "handshake"
        self._account_snapshot: obs.Snapshot | None = None
        super().__init__(*args, **kwargs)

    def _make_wrapper(self) -> object:
        self._collector._bridge._enable_bootstrap(self._wrapper_type, snapshot=True)
        return ReadOnlyRuntimeAdapter._make_wrapper(self)

    def _make_boundary(self) -> _AccountPositionsBoundary:
        return _AccountPositionsBoundary(
            self._sdk,
            self._wrapper,
            self._lease,
            config=self._config,
            activation=self._activation,
            approval=self._approval,
            scope=self._scope_content,
            clock=self._clock,
            deadline_ns=self._scope_content.expires_ns,
        )

    def _check_bridge(self) -> Observation | None:
        try:
            raw = self._collector._bridge.observation()
            if any(
                sum(c.name == name for c in raw.captures) > 1
                for name in ("connectAck", "nextValidId", "managedAccounts")
            ):
                self._faults.add("account_positions_duplicate_bootstrap")
            expected = {"reducer:incomplete_stream"}
            if self._bootstrap is None:
                expected.add("missing_next_valid_id")
            if self._collector._bridge._active_packet is not None:
                expected.add("bootstrap_pair_pending")
            self._faults.update(p for p in raw.problems if p not in expected)
            if not self._receiving and raw.captures != self._retained:
                self._faults.add("account_positions_evidence_changed")
            return raw
        except Exception:
            self._faults.add("account_positions_bridge_failed")
            return None

    def _call(self, operation: str, args: tuple = ()) -> None:
        require(operation in requests(self._config), "account_positions_operation_denied")
        ReadOnlyRuntimeAdapter._call(self, operation, args)

    def receive(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        with self._lock:
            bridge = self._collector._bridge
            before = bridge.observation()
            if before.captures != self._retained:
                self._faults.add("account_positions_evidence_changed")
            self._receiving = True
            try:
                if self._bootstrap is None and not (name == "connectionClosed" and self._closing):
                    super().receive(generation, name, *args, **kwargs)
                else:
                    bridge.receive(generation, name, *args, **kwargs)
                    capture = self._retained_callback(
                        before, bridge.observation(), generation, name
                    )
                    if name == "connectionClosed":
                        require(
                            self._closing
                            and not self._native_close_seen
                            and self._port.native_close_expected
                            and self._packet_inflight is None
                            and capture.packet_id is None
                            and capture.message_id is None
                            and _arguments(capture.source) == ((), {}),
                            "account_positions_close_callback",
                        )
                        self._native_close_capture = capture
                        self._native_close_seen = True
                    else:
                        canonical = name.removesuffix("ProtoBuf")
                        allowed = {
                            "summary": {"accountSummary", "accountSummaryEnd"},
                            "positions": {"position", "positionEnd"},
                        }
                        require(
                            not self._finished and canonical in allowed.get(self._phase, set()),
                            "account_positions_callback_order",
                        )
                        operation = (
                            "reqAccountSummary" if self._phase == "summary" else "reqPositions"
                        )
                        packet = self._packet_inflight
                        write = self._port.connection.writes.get(operation)
                        require(
                            packet is not None
                            and write is not None
                            and write.completed_record is not None
                            and packet.first_record > write.completed_record,
                            "account_positions_callback_window",
                        )
                after = bridge.observation()
                self._retained_callback(before, after, generation, name)
                self._retained = after.captures
            except BaseException:
                self._faults.add("account_positions_callback_rejected")
                raise
            finally:
                self._receiving = False
                self._check_bridge()

    def _decode_packet(self, packet: Packet) -> None:
        mid, _ = self._port._message(packet)
        require(
            mid
            in (
                {209, 215, 204}
                if self._bootstrap is None
                else {263, 264}
                if self._phase == "summary"
                else {261, 262}
            ),
            "account_positions_inbound_denied",
        )
        PaperReadOnlyWireAdapter._decode_packet(self, packet)

    def pump(self) -> AccountPositionsReport:
        with self._lock:
            try:
                PaperReadOnlyWireAdapter.pump(self)
                if self._finished or self._approval is None:
                    return self.poll()
                self._port._check()
                port = self._port
                if (
                    self._busy
                    or self._packet_inflight is not None
                    or port.queue.pending()
                    or port.connection.has_buffered_bytes
                ):
                    return self.poll()
                raw = self._check_bridge()
                require(raw is not None and not self._faults, "account_positions_invalid")
                state = obs.replay(self._config.policy(self.generation), raw.events, complete=False)
                if self._bootstrap is None and self._inspect().stage == "handshake_ready":
                    require(_account_match(self) == "MATCH", "account_positions_account_pin")
                    self._bootstrap = self._last_report
                    self._phase = "summary"
                    self._summary_pending = True
                    self._call("reqAccountSummary", requests(self._config)["reqAccountSummary"])
                elif self._phase == "summary" and state.summary_end:
                    self._cancel_summary()
                    self._phase = "positions"
                    self._positions_pending = True
                    self._call("reqPositions")
                elif self._phase == "positions" and state.positions_end:
                    require(
                        state.connected
                        and state.managed
                        and not state.faulted
                        and state.summary_end
                        and not state.orders_end
                        and not state.orders,
                        "account_positions_incomplete",
                    )
                    self._account_snapshot = state
                    self._finish()
            except (Exception, KeyboardInterrupt):
                self._faults.add("account_positions_attempt_failed")
                try:
                    self._finish()
                except Exception:
                    self._faults.add("account_positions_cleanup_unproven")
            return self.poll()

    def poll(self) -> AccountPositionsReport:
        with self._lock:
            self._check_bridge()
            port = self._port
            if port is not None:
                self._faults.update(port.problems)
                if port.violated:
                    self._faults.add("sdk_boundary_violation")
            closed = port is not None and port.closed
            released = self._lease is not None and self._lease._fd is None
            stopped = port is not None and (port.reader is None or not port.reader.is_alive())
            counts = {
                n: sum(r.operation == n for r in port.trace.records) if port else 0
                for n in (
                    "connect_attempt",
                    "connect_returned",
                    "physical_close_attempt",
                    "physical_close_confirmed",
                    "physical_close_failed",
                )
            }
            clean = (
                closed
                and released
                and stopped
                and self._native_close_seen
                and counts["connect_attempt"] == counts["connect_returned"] == 1
                and counts["physical_close_attempt"] == counts["physical_close_confirmed"]
                and counts["physical_close_confirmed"] >= 1
                and counts["physical_close_failed"] == 0
            )
            complete = bool(
                self._finished and self._account_snapshot is not None and clean and not self._faults
            )
            state = self._account_snapshot
            return AccountPositionsReport(
                "OBSERVED"
                if complete
                else "INCOMPLETE"
                if self._finished or self._faults
                else "PENDING"
                if self._approval
                else "DISABLED",
                self._finished,
                complete,
                tuple(
                    {"tag": s.tag, "currency": s.currency, "value": s.value}
                    for s in state.summaries
                )
                if complete
                else (),
                tuple(
                    {
                        "symbol": p.contract.symbol,
                        "currency": p.contract.currency,
                        "quantity": str(p.position),
                        "average_cost": p.avgCost,
                    }
                    for p in state.positions
                )
                if complete
                else (),
                tuple(sorted(self._faults)),
                closed,
                released,
                stopped,
                self._native_close_seen,
            )


def publish(
    adapter: PaperAccountPositionsAdapter,
    lease: LocalClientLease,
    evidence: PrivateEvidence,
    scope: AccountPositionsScope,
) -> dict:
    """Success is acknowledged only after private bytes survive readback verification."""
    try:
        raw = _raw(adapter) | {
            "scope": scope.content(),
            "scope_sha256": scope.digest(),
            "dispatches": [asdict(d) for d in adapter._dispatches],
            "lease_epoch": lease.epoch,
            "allowlist_version": ALLOWLIST_VERSION,
            "requests": requests(adapter._config),
        }
        _write_verified(evidence, "raw.json", raw)
        digest = hashlib.sha256(
            (json.dumps(raw, sort_keys=True, separators=(",", ":")) + "\n").encode()
        ).hexdigest()
        reference = {
            "attempt_id": scope.attempt_id,
            "raw_file": "raw.json",
            "raw_sha256": digest,
            "scope_sha256": scope.digest(),
        }
        result = adapter.poll().public() | {"evidence": reference}
        _write_verified(evidence, "result.json", result)
        _verify_persisted(evidence, "raw.json", raw)
        require(
            result == adapter.poll().public() | {"evidence": reference},
            "account_positions_result_changed",
        )
        return result
    except BaseException:
        adapter._faults.add("account_positions_evidence_failed")
        _quarantine_result(evidence)
        raise
