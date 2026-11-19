"""Single-use config acquisition exercised ONLY through controlled offline Wire.

No real launcher or issuer exists. SDK/factory Python remains trusted code, not a
sandbox; run verification under OS network/credential denial. Supplied bindings,
TTY phrases and source digests never authenticate a Broker, Paper account or H1.
"""

import hashlib
import inspect
import json
import os
import stat
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic_ns

from alphaforge.ibkr import config_evidence as ce
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr.activation_gate import _RETAINED, _account_match, _raw
from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence
from alphaforge.ibkr.callback_bridge import Capture, Observation, _arguments
from alphaforge.ibkr.collector import CollectorConfig, CollectorReport, PaperReadOnlyCollector
from alphaforge.ibkr.handshake import _APPROVAL_SEAL, OperatorPreflight, _HandshakeApproval
from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SETUP_HASH, SOURCE_HASH
from alphaforge.ibkr.supervised_exposure import ConfigurationClaim
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, SDKBindings, _WireBoundary
from alphaforge.ibkr.wire_transport import Packet, _controlled_activation, _scope
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract

PURPOSE = "config_readback_once"
REQUEST_SCHEMA_SHA256 = "891fb8a8c3809f0738c54f31a8dc85352a0fb96f2ac0bed9253af79457eae093"
_FLAGS = dict.fromkeys(
    (
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "authenticated",
        "h1_admitted",
    ),
    False,
)


def _request(sdk: SDKBindings, request_id: int) -> object:
    require(type(request_id) is int and 0 <= request_id < 2**31, "config_request_id")
    method = sdk.client.reqConfigProtoBuf
    parameters = inspect.signature(method).parameters
    require(tuple(parameters) == ("self", "configRequestProto"), "config_request_signature")
    cls = parameters["configRequestProto"].annotation
    require(
        cls.__name__ == "ConfigRequest"
        and cls.__module__ == "ConfigRequest_pb2"
        and hashlib.sha256(cls.DESCRIPTOR.file.serialized_pb).hexdigest() == REQUEST_SCHEMA_SHA256,
        "config_request_schema",
    )
    return cls(reqId=request_id)


def _request_bytes(sdk: SDKBindings, request_id: int) -> bytes:
    return sdk.comm.make_msg_proto(
        308, _request(sdk, request_id).SerializeToString(deterministic=True)
    )


@dataclass(frozen=True, repr=False)
class ReadbackScope:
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
    configuration_version: str
    sdk_version: str
    sdk_source_sha256: str
    sdk_setup_sha256: str
    evidence_directory: str
    issued_ns: int
    expires_ns: int
    issued_at: datetime
    expires_at: datetime

    def content(self) -> dict:
        validate_contract(self, ReadbackScope)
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

    def validate(self, adapter: "PaperConfigReadbackAdapter", lease: LocalClientLease) -> None:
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
            and self.request_sha256
            == hashlib.sha256(_request_bytes(adapter._sdk, self.request_id)).hexdigest(),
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


@dataclass(frozen=True, repr=False)
class ReadbackReport:
    status: str
    finished: bool
    acquisition_complete: bool
    observation: str
    validation: ce.ConfigurationReport | None
    problems: tuple[str, ...]
    transport_closed: bool
    lease_released: bool
    reader_stopped: bool
    native_close_seen: bool
    provenance: str = "SYNTHETIC_UNAUTHENTICATED"

    @property
    def funding_admitted(self) -> bool:
        return False

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def h1_admitted(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("Config acquisition is not execution admission")

    def public(self) -> dict:
        return {
            "operation": PURPOSE,
            "status": self.status,
            "finished": self.finished,
            "acquisition_complete": self.acquisition_complete,
            "observation": self.observation,
            "validation": json.loads(self.validation.to_json())
            if self.validation is not None
            else None,
            "problems": self.problems,
            "transport_closed": self.transport_closed,
            "lease_released": self.lease_released,
            "reader_stopped": self.reader_stopped,
            "native_close_seen": self.native_close_seen,
            "provenance": self.provenance,
            "paper_identity": "UNKNOWN",
            **_FLAGS,
        }


class _ConfigBoundary(_WireBoundary):
    # Local profile only: the Snapshot/Handshake/memory allowlists are unchanged.
    _signatures = {"startApi": (), "reqConfigProtoBuf": ("configRequestProto",), "disconnect": ()}
    _message_ids = {"startApi": 71, "reqConfigProtoBuf": 108}

    def validated_server_version(self) -> int:
        """Offline scopes retain their exact-version pin; real policy overrides only this hook."""
        require(
            type(self.negotiated_version) is int
            and self.negotiated_version == self.scope.server_version,
            "config_negotiated_version",
        )
        return self.negotiated_version

    def __init__(self, *args, approval: _HandshakeApproval, scope: ReadbackScope, **kwargs) -> None:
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
            if operation == "startApi":
                require(type(args) is tuple and not args, "config_start_parameters")
            elif operation == "reqConfigProtoBuf":
                expected = _request(self.sdk, self.scope.request_id)
                require(
                    type(args) is tuple
                    and len(args) == 1
                    and type(args[0]) is type(expected)
                    and args[0].SerializeToString(deterministic=True)
                    == expected.SerializeToString(deterministic=True),
                    "config_request_parameters",
                )
            else:
                self._deny("config_operation_forbidden")
            super().invoke(operation, args)

        except BaseException:
            self.fail("config_dispatch_rejected")
            raise

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        try:
            self._check()
            self.validated_server_version()
            if self._active == "startApi":
                require(
                    protobuf is True and message_id == 271, "config_bootstrap_protobuf_required"
                )
            elif self._active == "reqConfigProtoBuf":
                require(
                    protobuf is True
                    and message_id == 308
                    and type(payload) is bytes
                    and hashlib.sha256(
                        self.sdk.comm.make_msg_proto(message_id, payload)
                    ).hexdigest()
                    == self.scope.request_sha256,
                    "config_request_bytes",
                )
            else:
                self._deny("config_message_forbidden")
            super()._capture(message_id, payload, protobuf)

        except BaseException:
            self.fail("config_dispatch_rejected")
            raise

    def record_lifecycle(self, operation: str, *, complete: bool = True) -> None:
        self.trace.add("lifecycle", operation, b"", complete=complete)

    @property
    def closed(self) -> bool:
        # Runtime releases the lease only after BOTH descriptor and worker fence.
        return super().closed and (self.reader is None or not self.reader.is_alive())


class PaperConfigReadbackAdapter(PaperReadOnlyWireAdapter):
    """Inert by default; only the offline, exact-purpose single-use handoff exists."""

    _activation_purpose = PURPOSE
    _approval_type = _HandshakeApproval
    _scope_type = ReadbackScope
    _source_kind = e.SourceKind.SYNTHETIC
    _source_reference = "controlled-fake-wire"

    def __init__(
        self,
        config: CollectorConfig,
        *,
        sdk: SDKBindings | None = None,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        require(config.limits.timeout_ns <= 10_000_000_000, "config_timeout_bound")
        self._approval: _HandshakeApproval | None = None
        self._reserved_lease: LocalClientLease | None = None
        self._scope_content: ReadbackScope | None = None
        self._request_sent = False
        self._records: list[ce.ConfigurationRecord] = []
        self._validation: ce.ConfigurationReport | None = None
        self._bootstrap: CollectorReport | None = None
        self._bootstrap_captures: tuple[Capture, ...] = ()
        self._native_close_capture: Capture | None = None
        super().__init__(config, sdk=sdk, clock=clock)

    def _make_collector(
        self, config: CollectorConfig, clock: Callable[[], int]
    ) -> PaperReadOnlyCollector:
        return PaperReadOnlyCollector(config, clock=clock, handshake_only=True)

    def _start_with_activation(self, activation) -> None:
        raise ObservationError("config_exact_approval_required")

    def _start_with_approval(
        self,
        approval: _HandshakeApproval,
        *,
        scope: ReadbackScope,
        reserved_lease: LocalClientLease,
    ) -> None:
        with self._lock:
            require(
                type(approval) is self._approval_type and self._approval is None,
                "config_exact_approval_required",
            )
            # Consume before scope/lease validation: a rejected attempt cannot retry.
            try:
                digest = scope.digest() if type(scope) is self._scope_type else None
            except (ValueError, TypeError, AttributeError, OverflowError):
                digest = None
            approval._claim(
                self._config,
                self.generation,
                self._clock(),
                purpose=self._activation_purpose,
                purpose_scope_sha256=digest,
            )
            require(
                type(scope) is self._scope_type and type(reserved_lease) is LocalClientLease,
                "config_scope_required",
            )
            scope.validate(self, reserved_lease)
            require(
                approval._issued == scope.issued_ns
                and approval._expires == scope.expires_ns
                and approval._expected_epoch == reserved_lease.epoch
                and approval._preflight.tws_build == scope.tws_build,
                "config_receipt_scope",
            )
            self._scope_content, self._approval, self._reserved_lease = (
                scope,
                approval,
                reserved_lease,
            )
            self._activate_approved(approval._activation)

    def _activate_approved(self, activation) -> None:
        PaperReadOnlyWireAdapter._start_with_activation(self, activation)

    def _acquire_lease(self) -> LocalClientLease:
        require(self._reserved_lease is not None, "config_reserved_lease")
        self._reserved_lease.check()
        return self._reserved_lease

    def _make_boundary(self) -> _ConfigBoundary:
        return _ConfigBoundary(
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
        """Latch evidence loss independently of physical closure and Collector phase.

        Only incomplete financial projection is expected after config ingress;
        every other Bridge diagnostic remains a terminal acquisition fault.
        """
        try:
            raw = self._collector._bridge.observation()
            expected = {"reducer:incomplete_stream"}
            if self._bootstrap is None:
                expected.add("missing_next_valid_id")
                if self._collector._bridge._active_packet is not None:
                    expected.add("bootstrap_pair_pending")
            else:
                # ConfigResponse deliberately has no financial reducer projection.
                if self._records:
                    expected.add("unsupported_callback")
                retained = self._bootstrap_captures + tuple(r.capture for r in self._records)
                if self._native_close_capture is not None:
                    retained += (self._native_close_capture,)
                if raw.captures != retained:
                    self._faults.add("config_bridge_capture_mismatch")
            self._faults.update(p for p in raw.problems if p not in expected)
            self._faults.update(c.problem for c in raw.captures if c.problem is not None)
            if self._native_close_seen and (
                self._native_close_capture is None or self._native_close_capture not in raw.captures
            ):
                self._native_close_seen = False
                self._faults.add("config_native_close_evidence_missing")
            return raw
        except Exception:
            self._native_close_seen = False
            self._faults.add("config_bridge_observation_failed")
            return None

    @staticmethod
    def _retained_callback(
        before: Observation, after: Observation, generation: int, name: str
    ) -> Capture:
        require(
            len(after.captures) == len(before.captures) + 1
            and after.captures[:-1] == before.captures,
            "config_callback_capture_missing",
        )
        capture = after.captures[-1]
        require(
            capture.generation == generation
            and capture.name == name
            and capture.sequence == len(after.captures)
            and capture.problem is None,
            "config_callback_capture_invalid",
        )
        return capture

    def _inspect(self) -> CollectorReport:
        self._check_bridge()
        if self._bootstrap is None:
            return super()._inspect()
        # Collector has completed its unchanged handshake-only routing. Config
        # uses its SAME Bridge for capture, never the financial snapshot reducer.
        self._lease.check()
        if self._port.violated:
            self._faults.add("sdk_boundary_violation")
        return self._bootstrap

    def _drain(self) -> None:
        if self._bootstrap is None:
            super()._drain()

    def _call(self, operation: str, args: tuple = ()) -> None:
        require(operation in {"startApi", "reqConfigProtoBuf"}, "config_operation_forbidden")
        super()._call(operation, args)

    def receive(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        try:
            with self._lock:
                if self._bootstrap is None and not (name == "connectionClosed" and self._closing):
                    return super().receive(generation, name, *args, **kwargs)
                bridge = self._collector._bridge
                before = bridge.observation()
                bridge.receive(generation, name, *args, **kwargs)  # Preserve even rejected ingress.
                after = bridge.observation()
                capture = self._retained_callback(before, after, generation, name)
                if (
                    name == "connectionClosed"
                    and self._closing
                    and not self._native_close_seen
                    and generation == self.generation
                    and self._port.native_close_expected
                    and self._packet_inflight is None
                ):
                    require(
                        capture.packet_id is None
                        and capture.message_id is None
                        and _arguments(capture.source) == ((), {}),
                        "config_native_close_capture_invalid",
                    )
                    self._native_close_capture = capture
                    self._native_close_seen = True
                    return
                packet = self._packet_inflight
                write = self._port.connection.writes.get("reqConfigProtoBuf")
                require(
                    not self._finished
                    and self._request_sent
                    and name == ce.CALLBACK
                    and generation == self.generation
                    and packet is not None
                    and write is not None
                    and write.completed_record is not None
                    and packet.first_record > write.completed_record,
                    "config_callback_window",
                )
                require(len(self._records) < 2, "config_response_bound")
                mid, payload = self._port._message(packet)
                require(mid == ce.MESSAGE_ID, "config_response_message")
                self._records.append(ce.ConfigurationRecord(capture, payload))

        except BaseException:
            self._faults.add("config_callback_rejected")
            raise
        finally:
            self._check_bridge()

    def _decode_packet(self, packet: Packet) -> None:
        mid, _ = self._port._message(packet)
        require(
            mid in ({209, 215, 204} if self._bootstrap is None else {310}),
            "config_inbound_forbidden",
        )
        super()._decode_packet(packet)  # Official decoder and original Bridge packet identity.

    def _assess(self) -> None:
        scope = self._scope_content
        version = self._port.validated_server_version()
        now_ns, now = self._clock(), datetime.now(UTC)
        self._port._check()
        records = tuple(self._records)
        schema = ce.configuration_schema(self._sdk.wrapper, sdk_version=scope.sdk_version)
        value = None
        if len(records) == 1:
            message = schema.response_type.FromString(records[0].payload)
            if (
                message.HasField("api")
                and message.api.HasField("settings")
                and message.api.settings.HasField(ce.SETTING)
            ):
                value = getattr(message.api.settings, ce.SETTING)
        provenance = e.Provenance(
            1,
            scope.attempt_id,
            self._source_kind,
            scope.binding,
            self._source_reference,
            ce.configuration_source_sha256(records),
            scope.sdk_version,
            scope.issued_at,
            now,
            scope.expires_at,
        )
        claim = ConfigurationClaim(
            provenance,
            scope.tws_instance,
            scope.tws_build,
            "127.0.0.1:7497",
            version,
            scope.request_id,
            now,
            self.generation,
            scope.configuration_version,
            value,
            False,
            False,
            False,
            False,
        )
        expected = ce.ConfigurationExpectation(
            1,
            scope.binding,
            e.Environment.PAPER,
            scope.tws_instance,
            scope.tws_build,
            "127.0.0.1:7497",
            version,
            self.generation,
            scope.request_id,
            scope.configuration_version,
            scope.issued_ns,
            now_ns,
            timedelta(seconds=10),
            False,
        )
        self._validation = ce.assess_configuration_evidence(
            records, claim, expected, schema, evaluated_at=now
        )

    def pump(self) -> ReadbackReport:
        with self._lock:
            try:
                PaperReadOnlyWireAdapter.pump(self)
                if self._finished or self._approval is None:
                    return self.poll()
                self._port._check()
                port = self._port
                # No dispatch/acceptance during a callback, partial packet or queue drain.
                stable = (
                    not self._busy
                    and self._packet_inflight is None
                    and not port.queue.pending()
                    and not port.connection.has_buffered_bytes
                )
                if not stable:
                    return self.poll()
                if self._bootstrap is None and self._inspect().stage == "handshake_ready":
                    require(_account_match(self) == "MATCH", "config_account_pin")
                    self._bootstrap = self._last_report
                    self._bootstrap_captures = self._collector._bridge.observation().captures
                    self._request_sent = True  # Failed write is not permission to retry.
                    self._call(
                        "reqConfigProtoBuf", (_request(self._sdk, self._scope_content.request_id),)
                    )
                elif self._records:
                    self._assess()
                    self._finish()
            except (Exception, KeyboardInterrupt):
                self._faults.add("config_attempt_failed_or_expired")
                try:
                    self._finish()
                except Exception:
                    self._faults.add("config_cleanup_unproven")
            return self.poll()

    def _lease_released(self, lease: LocalClientLease) -> bool:
        return lease._fd is None

    def _version_evidence(self) -> dict:
        return {"negotiated_server_version": getattr(self._port, "negotiated_version", None)}

    @staticmethod
    def _value_observed(validation: ce.ConfigurationReport | None) -> bool:
        # True is a complete NEGATIVE observation, never a passing H1 value.
        return validation is not None and (
            validation.outcome is O.CONSISTENT_UNVERIFIED
            or (
                validation.setting is True
                and all(f.subject == "setting" for f in validation.findings)
            )
        )

    def poll(self) -> ReadbackReport:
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
            v = self._validation
            value_known = self._value_observed(v)
            complete = bool(value_known and clean and not self._faults)
            return ReadbackReport(
                "OBSERVED"
                if complete
                else "INCOMPLETE"
                if self._finished or self._faults
                else "PENDING"
                if self._approval is not None
                else "DISABLED",
                self._finished,
                complete,
                "EXPLICIT_FALSE"
                if complete and v.setting is False
                else "EXPLICIT_TRUE_NEGATIVE"
                if complete and v.setting is True
                else "UNKNOWN",
                v,
                tuple(sorted(self._faults)),
                closed,
                released,
                stopped,
                self._native_close_seen,
            )


def _write_verified(evidence: PrivateEvidence, name: str, value: dict) -> None:
    """Read back this attempt's owned file; an unverified write is no success."""
    evidence.write(name, value)
    _verify_persisted(evidence, name, value)


def _verify_persisted(evidence: PrivateEvidence, name: str, value: dict) -> None:
    """Verify an existing owned record without rewriting or acknowledging it anew."""
    expected = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    fd = os.open(
        name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=evidence._fd
    )
    try:
        info = os.fstat(fd)
        require(
            stat.S_ISREG(info.st_mode)
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == os.getuid()
            and info.st_nlink == 1
            and info.st_size == len(expected),
            "config_persisted_evidence_invalid",
        )
        data = bytearray()
        while len(data) < len(expected):
            chunk = os.read(fd, min(65536, len(expected) - len(data)))
            require(bool(chunk), "config_persisted_evidence_truncated")
            data.extend(chunk)
        require(data == expected, "config_persisted_evidence_mismatch")
    finally:
        os.close(fd)


def _quarantine_result(evidence: PrivateEvidence) -> None:
    """Preserve a failed publication forensics file; never leave it as result.json."""
    try:
        os.stat("result.json", dir_fd=evidence._fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    target = "result.unacknowledged.json"
    # The directory is exclusive to this attempt; do not replace prior evidence.
    try:
        os.stat(target, dir_fd=evidence._fd, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        raise ObservationError("config_result_quarantine_exists")
    os.rename("result.json", target, src_dir_fd=evidence._fd, dst_dir_fd=evidence._fd)
    os.fsync(evidence._fd)


def _publish_readback(
    adapter: PaperConfigReadbackAdapter,
    lease: LocalClientLease,
    evidence: PrivateEvidence,
    scope: ReadbackScope,
) -> dict:
    """Shared H1-RB-01 publication; no second evidence store or success shortcut."""
    try:
        raw_bridge = adapter._check_bridge()
        report = adapter.poll()
        _write_verified(
            evidence,
            "raw.json",
            _raw(adapter)
            | {
                "scope_sha256": scope.digest(),
                "source_kind": adapter._source_kind.value,
                "dispatches": [asdict(d) for d in adapter._dispatches],
                "lease_epoch": lease.epoch,
                "version_observation": adapter._version_evidence(),
                "cleanup": report.public(),
                "publication": "PRE_PUBLICATION_CANDIDATE",
                "bridge_problems": raw_bridge.problems
                if raw_bridge is not None
                else ("config_bridge_observation_failed",),
            },
        )
        # A write hook/fault must not publish the earlier immutable candidate.
        result = adapter.poll().public() | {"lease_released": adapter._lease_released(lease)}
        _write_verified(evidence, "result.json", result)
        require(
            result == adapter.poll().public() | {"lease_released": adapter._lease_released(lease)},
            "config_result_changed_during_persistence",
        )
        return result
    except BaseException:
        adapter._faults.add("config_evidence_persistence_failed")
        try:
            _quarantine_result(evidence)
        except Exception:
            adapter._faults.add("config_result_quarantine_failed")
        raise  # No public success or acknowledged result after persistence failure.


def run_config_readback_offline(
    config: CollectorConfig,
    preflight: OperatorPreflight,
    sdk: SDKBindings,
    terminal: OperatorTerminal,
    evidence: PrivateEvidence,
    attempt_id: str,
    *,
    evidence_directory: Path,
    binding: e.Binding,
    tws_instance: str,
    server_version: int,
    request_id: int,
    configuration_version: str,
    approval_id: str,
    socket_factory: Callable,
) -> dict:
    """Fictional offline orchestration only. No production CLI or real factory path.

    The existing exclusive PrivateEvidence directory prevents replay across runs;
    a durable approval is written before socket creation. Files and networking
    are separate operations, never an atomic transaction. Any failure needs a
    new attempt, approval and independently reviewed recovery; there is no retry.
    """
    require(callable(socket_factory), "config_offline_transport_required")
    require(not _RETAINED, "unresolved_retained_run")
    preflight._validate(config, datetime.now(UTC))
    require(type(evidence) is PrivateEvidence, "config_private_evidence_required")
    info, owned = os.stat(evidence_directory, follow_symlinks=False), os.fstat(evidence._fd)
    require(
        (info.st_dev, info.st_ino) == (owned.st_dev, owned.st_ino)
        and evidence_directory.name == attempt_id,
        "config_evidence_directory_binding",
    )
    adapter = PaperConfigReadbackAdapter(config, sdk=sdk)
    lease = LocalClientLease(config.client_id)
    try:
        start, utc = monotonic_ns(), datetime.now(UTC)
        binding = replace(binding, lease_epoch=lease.epoch)
        # The entire <=10s window includes intent persistence and operator review.
        scope = ReadbackScope(
            1,
            PURPOSE,
            attempt_id,
            approval_id,
            _scope(config),
            binding,
            tws_instance,
            preflight.tws_build,
            adapter.generation,
            server_version,
            request_id,
            hashlib.sha256(_request_bytes(sdk, request_id)).hexdigest(),
            configuration_version,
            "1052.1",
            SOURCE_HASH,
            SETUP_HASH,
            str(evidence_directory.resolve()),
            start,
            start + config.limits.timeout_ns,
            utc,
            utc + timedelta(microseconds=config.limits.timeout_ns // 1000),
        )
        # Binding uses this newly reserved lease, not an operator-guessed epoch.
        scope.validate(adapter, lease)
        evidence.write(
            "intent.json",
            scope.content()
            | {
                "scope_sha256": scope.digest(),
                "preflight": asdict(preflight) | {"observed_at": preflight.observed_at.isoformat()},
            },
        )
        try:
            account = terminal.read(
                "Confirm fictional pinned Paper account (hidden): ",
                secret=True,
                deadline_ns=scope.expires_ns,
            )
            phrase = f"APPROVE ONE OFFLINE CONFIG READBACK {attempt_id} {scope.digest()}"
            response = terminal.read(
                "CONTROLLED FAKE ONLY; review intent.json, one reqConfigProtoBuf, physical close. "
                "No Broker authentication or execution authority.\nType exactly:\n"
                + phrase
                + "\n> ",
                secret=False,
                deadline_ns=scope.expires_ns,
            )
            require(account == config.account and response == phrase, "config_operator_approval")
            require(monotonic_ns() < scope.expires_ns, "config_approval_expired")
            evidence.write(
                "approval.json",
                {
                    "scope_sha256": scope.digest(),
                    "approval_id": approval_id,
                    "approved_at": datetime.now(UTC).isoformat(),
                    "expires_ns": scope.expires_ns,
                    "generation": adapter.generation,
                    "lease_epoch": lease.epoch,
                },
            )
            approval = _HandshakeApproval(
                _APPROVAL_SEAL,
                config=config,
                generation=adapter.generation,
                preflight=preflight,
                operator_approved=True,
                activation=_controlled_activation(
                    config, socket_factory, purpose=PURPOSE, generation=adapter.generation
                ),
                issued_ns=scope.issued_ns,
                expires_ns=scope.expires_ns,
                lease_epoch=lease.epoch,
                purpose=PURPOSE,
                purpose_scope_sha256=scope.digest(),
            )
            adapter._start_with_approval(approval, scope=scope, reserved_lease=lease)
            while not adapter.pump().finished:
                time.sleep(0.001)
        except (Exception, KeyboardInterrupt):
            adapter._faults.add("config_attempt_failed")
        finally:
            try:
                adapter.close()
            except Exception:
                adapter._faults.add("config_cleanup_unproven")
        if adapter._port is None or adapter._port.closed:
            lease.close()
        return _publish_readback(adapter, lease, evidence, scope)
    finally:
        if adapter._port is None or adapter._port.closed:
            lease.close()
        else:
            _RETAINED.append(adapter)
