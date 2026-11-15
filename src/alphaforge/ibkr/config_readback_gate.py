"""Default-closed real-capable config gate; development authorization is NOT a run permit.

No reviewed issuer is installed. main refuses before TTY/files/SDK/socket access.
Future activation needs independent code acceptance AND separate operator approval.
Seals protect cooperative API boundaries, not against arbitrary trusted Python.
"""

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass, fields, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import RLock
from time import monotonic_ns

from alphaforge.ibkr import config_evidence as ce
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr.activation_gate import _RETAINED, _hold_unfenced, _pairs, _Parser
from alphaforge.ibkr.activation_io import (
    OperatorTerminal,
    PrivateEvidence,
    _private_directory,
    read_preflight,
)
from alphaforge.ibkr.callback_bridge import Limits
from alphaforge.ibkr.collector import CollectorConfig, CollectorReport, PaperEndpoint
from alphaforge.ibkr.config_readback import (
    _FLAGS,
    PURPOSE,
    PaperConfigReadbackAdapter,
    ReadbackReport,
    ReadbackScope,
    _ConfigBoundary,
    _publish_readback,
    _request_bytes,
    _verify_persisted,
    _write_verified,
)
from alphaforge.ibkr.handshake import _APPROVAL_SEAL, OperatorPreflight, _HandshakeApproval
from alphaforge.ibkr.observations import ObservationError, integer, require, text
from alphaforge.ibkr.runtime import ReadOnlyRuntimeAdapter
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SETUP_HASH, SOURCE_HASH, stage_sdk
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.ibkr.wire_transport import _Activation, _scope
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract

POLICY = "operator_attested_h1_readback_v1"
_REAL_SEAL = object()
_socket_type = (
    socket.socket
)  # Not injectable by argv/env/preflight; FakeSocket tests patch this only.


def _digest(value: dict) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    require(len(data) <= 16384, "real_config_content_bound")
    return hashlib.sha256(data).hexdigest()


def _hash(value: str) -> None:
    require(
        type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value),
        "real_config_digest",
    )


@dataclass(frozen=True, repr=False)
class _ReviewedIssuer:
    """A code/deployment review binding, not human approval or trading authority."""

    review_sha256: str
    evidence_root: str
    policy: str = POLICY

    def digest(self) -> str:
        _hash(self.review_sha256)
        require(
            self.policy == POLICY and Path(self.evidence_root).is_absolute(),
            "real_config_review_scope",
        )
        text(self.evidence_root, 1024)
        return _digest(asdict(self))


# Intentionally absent. No public setter, CLI flag, environment switch or approval
# phrase installs an issuer. A future reviewed code/deployment change is required.
_APPROVED_ISSUER: _ReviewedIssuer | None = None


def _reviewed(issuer: _ReviewedIssuer | None) -> _ReviewedIssuer:
    require(
        type(issuer) is _ReviewedIssuer and issuer is _APPROVED_ISSUER,
        "real_config_review_not_installed",
    )
    issuer.digest()
    return issuer


@dataclass(frozen=True, repr=False)
class _Claims:
    schema_version: int
    purpose: str
    policy: str
    host: str
    port: int
    profile: str
    account: str
    client_id: int
    request_id: int
    server_version: int
    sdk_version: str
    timeout_ns: int
    tws_pid: int
    tws_uid: int
    tws_executable: str
    tws_started_at: datetime
    tws_instance: str
    tws_build: str
    session: str
    session_generation: int
    paper_login: str
    readonly_api: str
    automatic_binding: str
    client_id_checked: bool
    historical_state: str
    observed_at: datetime

    def content(self) -> dict:
        validate_contract(self, _Claims)
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is str:
                text(
                    value,
                    512
                    if field.name == "tws_executable"
                    else 64
                    if field.name == "tws_build"
                    else 128,
                )
        return asdict(self) | {
            "observed_at": self.observed_at.isoformat(),
            "tws_started_at": self.tws_started_at.isoformat(),
        }

    def validate(self, now: datetime) -> CollectorConfig:
        self.content()
        require(
            self.schema_version == 1 and self.purpose == PURPOSE and self.policy == POLICY,
            "real_config_purpose_policy",
        )
        require(
            self.sdk_version == "1052.1" and 219 <= self.server_version <= 226,
            "real_config_sdk_server",
        )
        require(
            type(self.timeout_ns) is int and 0 < self.timeout_ns <= 10_000_000_000,
            "real_config_timeout_bound",
        )
        for value in (self.client_id, self.tws_pid, self.session_generation):
            integer(value, 1)
        integer(self.request_id)
        integer(self.tws_uid)
        require(
            self.tws_uid == os.getuid()
            and self.tws_pid != os.getpid()
            and Path(self.tws_executable).is_absolute(),
            "real_config_process_owner",
        )
        require(
            self.observed_at.tzinfo is UTC
            and self.tws_started_at.tzinfo is UTC
            and self.tws_started_at <= self.observed_at <= now
            and (now - self.observed_at) <= timedelta(seconds=30),
            "real_config_claims_not_fresh",
        )
        require(
            self.paper_login == "OPERATOR_ATTESTED_PAPER"
            and self.readonly_api == "OPERATOR_ATTESTED_ON"
            and self.automatic_binding == "OPERATOR_ATTESTED_OFF"
            and self.client_id_checked is True
            and self.historical_state == "OPERATOR_ATTESTED_NO_UNRESOLVED_ATTEMPT",
            "real_config_unknown_or_conflicting_claims",
        )
        return CollectorConfig(
            PaperEndpoint(self.host, self.port, self.profile),
            self.account,
            self.client_id,
            self.request_id,
            (self.client_id,),
            limits=Limits(timeout_ns=self.timeout_ns),
        )

    def preflight(self, config: CollectorConfig) -> OperatorPreflight:
        return OperatorPreflight(
            _scope(config),
            _digest(self.content()),
            self.observed_at,
            self.tws_build,
            "OPERATOR_ATTESTED",
            "OPERATOR_ATTESTED",
            True,
            True,
            True,
        )


def _parse_claims(data: bytes) -> _Claims:
    require(type(data) is bytes and 0 < len(data) <= 16384, "real_config_preflight_bound")
    try:
        value = json.loads(data, object_pairs_hook=_pairs)
        require(
            type(value) is dict and set(value) == {f.name for f in fields(_Claims)},
            "real_config_preflight_fields",
        )
        for name in ("observed_at", "tws_started_at"):
            require(type(value[name]) is str, "real_config_utc_required")
            value[name] = datetime.fromisoformat(value[name])
        claims = _Claims(**value)
        claims.validate(datetime.now(UTC))
        return claims
    except (ValueError, TypeError, KeyError, OverflowError):
        raise ObservationError("real_config_preflight_invalid") from None


@dataclass(frozen=True, repr=False)
class _LocalObservation:
    """Local OS facts (B), never independently authenticated Broker facts (D)."""

    pid: int
    uid: int
    executable: str
    started_at: datetime
    endpoint: str
    observed_at: datetime

    def content(self) -> dict:
        validate_contract(self, _LocalObservation)
        text(self.executable, 512)
        text(self.endpoint, 64)
        require(
            self.observed_at.tzinfo is UTC and self.started_at.tzinfo is UTC, "real_config_os_utc"
        )
        return asdict(self) | {
            "started_at": self.started_at.isoformat(),
            "observed_at": self.observed_at.isoformat(),
        }

    def identity(self) -> dict:
        return {k: v for k, v in self.content().items() if k != "observed_at"}

    def validate(self, claims: _Claims) -> None:
        self.content()
        require(
            (self.pid, self.uid, self.executable, self.started_at, self.endpoint)
            == (
                claims.tws_pid,
                claims.tws_uid,
                claims.tws_executable,
                claims.tws_started_at,
                "127.0.0.1:7497",
            )
            and claims.observed_at <= self.observed_at <= datetime.now(UTC)
            and datetime.now(UTC) - self.observed_at <= timedelta(seconds=2),
            "real_config_os_claim_conflict",
        )


def _command(argv: tuple[str, ...], deadline_ns: int) -> str:
    remaining = (deadline_ns - monotonic_ns()) / 1e9
    require(remaining > 0, "real_config_probe_expired")
    result = subprocess.run(
        argv,
        capture_output=True,
        timeout=min(1.0, remaining),
        check=False,
        env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LC_ALL": "C", "TZ": "UTC"},
    )
    require(
        result.returncode == 0 and len(result.stdout) <= 8192 and len(result.stderr) <= 8192,
        "real_config_os_probe_failed",
    )
    return result.stdout.decode("ascii", errors="strict")


def _observe_local(claims: _Claims, deadline_ns: int) -> _LocalObservation:
    """Only process/listener metadata, not account/config files or a socket query."""
    require(sys.platform == "darwin", "real_config_mac_required")
    process = (
        _command(
            ("/bin/ps", "-p", str(claims.tws_pid), "-o", "pid=,uid=,lstart=,comm="), deadline_ns
        )
        .strip()
        .split(maxsplit=7)
    )
    require(len(process) == 8, "real_config_process_fields")
    pid, uid = int(process[0]), int(process[1])
    started = datetime.strptime(" ".join(process[2:7]), "%a %b %d %H:%M:%S %Y").replace(tzinfo=UTC)
    lines = _command(
        (
            "/usr/sbin/lsof",
            "-nP",
            "-a",
            "-p",
            str(claims.tws_pid),
            "-iTCP:7497",
            "-sTCP:LISTEN",
            "-FpnTf",
        ),
        deadline_ns,
    ).splitlines()
    require(
        [line for line in lines if line.startswith("p")] == [f"p{pid}"]
        and [line for line in lines if line.startswith("n")] == ["n127.0.0.1:7497"]
        and [line for line in lines if line.startswith("TST=")] == ["TST=LISTEN"]
        and len([line for line in lines if line.startswith("f")]) == 1
        and all(line.startswith(("p", "n", "T", "f")) for line in lines),
        "real_config_listener_binding",
    )
    result = _LocalObservation(pid, uid, process[7], started, "127.0.0.1:7497", datetime.now(UTC))
    result.validate(claims)
    return result


@dataclass(frozen=True, repr=False)
class _RealScope(ReadbackScope):
    preflight_sha256: str
    local_observation_sha256: str
    review_sha256: str
    runner_pid: int
    runner_uid: int

    def content(self) -> dict:
        validate_contract(self, _RealScope)
        # Preserve the existing version-1 offline scope encoding unchanged.
        core = ReadbackScope(**{f.name: getattr(self, f.name) for f in fields(ReadbackScope)})
        for value in (self.preflight_sha256, self.local_observation_sha256, self.review_sha256):
            _hash(value)
        require(
            type(self.runner_pid) is int
            and self.runner_pid == os.getpid()
            and type(self.runner_uid) is int
            and self.runner_uid == os.getuid(),
            "real_config_runner_changed",
        )
        return core.content() | {
            "real_scope_version": 1,
            "preflight_sha256": self.preflight_sha256,
            "local_observation_sha256": self.local_observation_sha256,
            "review_sha256": self.review_sha256,
            "runner_pid": self.runner_pid,
            "runner_uid": self.runner_uid,
        }


def _intent(scope: _RealScope, claims: _Claims, baseline: _LocalObservation) -> dict:
    return {
        "scope": scope.content(),
        "scope_sha256": scope.digest(),
        "operator_claims_A": claims.content(),
        "local_observations_B": baseline.content(),
        "sdk_observations_C": "NOT_ACQUIRED",
        "independent_broker_facts_D": "NOT_ESTABLISHED",
    }


class _RealActivation(_Activation):
    """Separate real handoff: shares claim(), NEVER the controlled constructor/open.

    Old exact-type gates reject this type. No test_factory parameter exists here.
    """

    def __init__(
        self,
        seal: object,
        *,
        issuer: _ReviewedIssuer,
        claims: _Claims,
        baseline: _LocalObservation,
        scope: _RealScope,
        config: CollectorConfig,
        evidence: PrivateEvidence,
        approval_record: dict,
    ) -> None:
        require(seal is _REAL_SEAL, "real_config_issuer_required")
        _reviewed(issuer)
        require(
            type(scope) is _RealScope
            and type(claims) is _Claims
            and type(baseline) is _LocalObservation,
            "real_config_handoff_types",
        )
        require(type(evidence) is PrivateEvidence, "real_config_evidence_handoff")
        self.issuer, self.claims, self.baseline, self.scope = issuer, claims, baseline, scope
        self.evidence = evidence
        self.approval_record = json.loads(json.dumps(approval_record))
        self._scope, self._purpose, self._generation = _scope(config), PURPOSE, scope.generation
        self._operator_evidence_sha256 = _digest(claims.content())
        self._claimed = self._opened = False
        self._lock = RLock()
        self._approval = self._lease = None
        self._boundary: _RealBoundary | None = None
        self._failed = False

    @property
    def controlled_test(self) -> bool:
        return False

    def bind(
        self, approval: "_RealApproval", lease: LocalClientLease, boundary: "_RealBoundary"
    ) -> None:
        require(
            self._approval is None
            and type(approval) is _RealApproval
            and type(boundary) is _RealBoundary
            and self._claimed
            and approval._used,
            "real_config_handoff_binding",
        )
        self._approval, self._lease = approval, lease
        self._boundary = boundary
        self.check_authorization()

    def check_authorization(self) -> None:
        try:
            self._check_authorization()
        except BaseException as exc:
            self._failed = True  # Clock recovery never rearms a rejected handoff.
            if self._boundary is not None:
                self._boundary.fail("real_config_authorization_rejected")
                # Only fixed local findings enter public/persisted diagnostics.
                if type(exc) is ObservationError and str(exc) in {
                    "config_utc_expired_or_clock",
                    "config_clock_divergence",
                    "handshake_approval_expired_or_clock",
                }:
                    self._boundary.fail(str(exc))
            raise

    def _check_authorization(self) -> None:
        require(
            not self._failed
            and self._boundary is not None
            and not self._boundary.violated
            and not self._boundary.closing
            and not self._boundary.closed,
            "real_config_authorization_terminal",
        )
        _reviewed(self.issuer)
        _clean_root(
            self.issuer, Path(self.scope.evidence_directory), self.evidence, self.scope.attempt_id
        )
        require(
            type(self._approval) is _RealApproval
            and self._claimed
            and self._boundary.approval is self._approval
            and self._boundary.scope is self.scope
            and self._boundary.lease is self._lease
            and self._purpose == self._approval._purpose == self.scope.purpose == PURPOSE
            and self._scope == self._approval._scope == self.scope.config_sha256
            and self._generation == self._approval._generation == self.scope.generation
            and type(self._lease) is LocalClientLease
            and self._lease.client_id == self.scope.binding.client_id
            and self._lease.epoch
            == self.scope.binding.lease_epoch
            == self._approval._expected_epoch
            and self._approval._activation is self
            and self._approval._purpose_scope_sha256 == self.scope.digest()
            and self.scope.preflight_sha256
            == self._operator_evidence_sha256
            == _digest(self.claims.content())
            and self.scope.local_observation_sha256 == _digest(self.baseline.content())
            and self.scope.review_sha256 == self.issuer.digest()
            and self._approval._preflight.evidence_sha256 == self._operator_evidence_sha256,
            "real_config_authorization_scope",
        )
        _verify_persisted(
            self.evidence, "intent.json", _intent(self.scope, self.claims, self.baseline)
        )
        _verify_persisted(self.evidence, "approval.json", self.approval_record)
        self.claims.validate(datetime.now(UTC))
        self._approval._check(self._lease, monotonic_ns())
        # Reuse the COMPLETE binding/dual-clock guard with fresh samples, after
        # evidence/OS work and before construction, connect or each socket send.
        # Its strict UTC/monotonic expiry is never extended by the 250 ms skew.
        self._boundary._check_binding()

    def verify_local(self) -> None:
        _reviewed(self.issuer)
        _clean_root(
            self.issuer, Path(self.scope.evidence_directory), self.evidence, self.scope.attempt_id
        )
        current = _observe_local(self.claims, self.scope.expires_ns)
        require(
            current.identity() == self.baseline.identity(),
            "real_config_process_restarted_or_changed",
        )

    def open_socket(self) -> socket.socket:
        with self._lock:
            require(self._claimed and not self._opened, "real_config_socket_reuse_or_unclaimed")
            self._opened = True  # Every failure consumes the sole construction attempt.
        self.check_authorization()
        self.verify_local()
        self.check_authorization()  # Recheck expiry/revocation AFTER bounded OS probes.
        return _socket_type(socket.AF_INET, socket.SOCK_STREAM)


class _RealApproval(_HandshakeApproval):
    _activation_type = _RealActivation


class _RealBoundary(_ConfigBoundary):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        require(
            type(self.activation) is _RealActivation and type(self.approval) is _RealApproval,
            "real_config_boundary_types",
        )
        self.activation.bind(self.approval, self.lease, self)

    def _check(self) -> None:
        require(
            type(self.activation) is _RealActivation and not self.activation.controlled_test,
            "real_config_transport_kind",
        )
        self.activation.check_authorization()

    def invoke(self, operation: str, args: tuple = ()) -> None:
        try:
            if operation == "reqConfigProtoBuf":
                self.activation.verify_local()
            super().invoke(operation, args)
        except BaseException:
            self.fail("real_config_dispatch_rejected")
            raise


class _RealAdapter(PaperConfigReadbackAdapter):
    _approval_type = _RealApproval
    _scope_type = _RealScope
    _source_kind = e.SourceKind.BROKER_OBSERVED
    _source_reference = "unverified-real-config-wire"

    def _activate_approved(self, activation: _RealActivation) -> None:
        require(
            type(activation) is _RealActivation and self._activation is None,
            "real_config_activation_required",
        )
        activation.claim(self._config, purpose=PURPOSE, generation=self.generation)
        self._activation = activation
        ReadOnlyRuntimeAdapter.start_offline(self)

    def _make_boundary(self) -> _RealBoundary:
        return _RealBoundary(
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

    def _finish(self, *, candidate: CollectorReport | None = None) -> None:
        if self._finished:
            return
        try:
            super()._finish(candidate=candidate)
        except BaseException:
            self._faults.add("real_config_cleanup_unproven")
            raise

    def _lease_released(self, lease: LocalClientLease) -> bool:
        return lease._fd is None and "real_config_cleanup_unproven" not in self._faults

    def _assess(self) -> None:
        self._activation.verify_local()
        super()._assess()

    @staticmethod
    def _value_observed(validation: ce.ConfigurationReport | None) -> bool:
        if validation is None or type(validation.setting) is not bool:
            return False
        # A real source stays INDETERMINATE/PROVENANCE; never relabel SYNTHETIC.
        return all(
            (f.subject == "source" and f.outcome is O.INDETERMINATE and f.code is C.PROVENANCE)
            or (
                f.subject == "setting"
                and validation.setting is True
                and f.outcome is O.BLOCKED
                and f.code is C.RESTRICTED
            )
            for f in validation.findings
        )

    def poll(self) -> ReadbackReport:
        report = super().poll()
        return replace(
            report,
            provenance="REAL_WIRE_UNAUTHENTICATED",
            lease_released=report.lease_released
            and "real_config_cleanup_unproven" not in self._faults,
        )


def _clean_root(
    issuer: _ReviewedIssuer, directory: Path, evidence: PrivateEvidence, attempt: str
) -> None:
    require(
        directory.resolve().parent == Path(issuer.evidence_root) and directory.name == attempt,
        "real_config_evidence_root",
    )
    root_fd = _private_directory(directory.parent)
    try:
        # No history parser/ledger/recovery waiver: any prior or unknown attempt STOPs.
        require(os.listdir(root_fd) == [attempt], "real_config_unknown_historical_attempt")
        owned, actual = (
            os.fstat(evidence._fd),
            os.stat(attempt, dir_fd=root_fd, follow_symlinks=False),
        )
        require(
            (owned.st_dev, owned.st_ino) == (actual.st_dev, actual.st_ino),
            "real_config_evidence_inode",
        )
    finally:
        os.close(root_fd)


def _run_real_gate(
    data: bytes,
    sdk: SDKBindings,
    terminal: OperatorTerminal,
    evidence: PrivateEvidence,
    attempt: str,
    *,
    directory: Path,
    issuer: _ReviewedIssuer,
) -> dict:
    """Reviewed issuer core. Tests patch OS/socket observations under network denial.

    Public main supplies only real TTY, pinned staging and the code-installed
    issuer; this function cannot accept a socket factory or an authorization flag.
    """
    issuer = _reviewed(issuer)
    require(not _RETAINED, "unresolved_retained_run")
    claims = _parse_claims(data)
    config = claims.validate(datetime.now(UTC))
    _clean_root(issuer, directory, evidence, attempt)
    adapter = _RealAdapter(config, sdk=sdk)
    lease = LocalClientLease(config.client_id)
    try:
        start, utc = monotonic_ns(), datetime.now(UTC)
        baseline = _observe_local(claims, start + config.limits.timeout_ns)
        baseline.validate(claims)
        scope = _RealScope(
            1,
            PURPOSE,
            attempt,
            uuid.uuid4().hex,
            _scope(config),
            e.Binding(
                config.account,
                claims.session,
                config.client_id,
                f"uid:{os.getuid()}:pid:{os.getpid()}",
                claims.session_generation,
                lease.epoch,
                "private-evidence-files",
                1,
                POLICY,
            ),
            claims.tws_instance,
            claims.tws_build,
            adapter.generation,
            claims.server_version,
            claims.request_id,
            hashlib.sha256(_request_bytes(sdk, claims.request_id)).hexdigest(),
            f"{claims.session_generation}:{claims.tws_started_at.isoformat()}",
            "1052.1",
            SOURCE_HASH,
            SETUP_HASH,
            str(directory.resolve()),
            start,
            start + config.limits.timeout_ns,
            utc,
            utc + timedelta(microseconds=config.limits.timeout_ns // 1000),
            _digest(claims.content()),
            _digest(baseline.content()),
            issuer.digest(),
            os.getpid(),
            os.getuid(),
        )
        scope.validate(adapter, lease)
        _write_verified(evidence, "intent.json", _intent(scope, claims, baseline))
        try:
            account = terminal.read(
                "Confirm exact Paper account (hidden, no credentials): ",
                secret=True,
                deadline_ns=scope.expires_ns,
            )
            phrase = f"APPROVE ONE REAL PAPER CONFIG READBACK {attempt} {scope.digest()}"
            answer = terminal.read(
                "ONE REAL READ-ONLY CONFIG REQUEST; review intent.json. "
                "No trading authority.\nType exactly:\n" + phrase + "\n> ",
                secret=False,
                deadline_ns=scope.expires_ns,
            )
            require(
                account == config.account
                and answer == phrase
                and monotonic_ns() < scope.expires_ns,
                "real_config_operator_approval_missing_or_expired",
            )
            claims.validate(datetime.now(UTC))
            lease.check()
            approval_record = {
                "scope_sha256": scope.digest(),
                "approval_id": scope.approval_id,
                "approved_at": datetime.now(UTC).isoformat(),
                "expires_ns": scope.expires_ns,
                "generation": scope.generation,
                "lease_epoch": lease.epoch,
            }
            _write_verified(evidence, "approval.json", approval_record)
            activation = _RealActivation(
                _REAL_SEAL,
                issuer=issuer,
                claims=claims,
                baseline=baseline,
                scope=scope,
                config=config,
                evidence=evidence,
                approval_record=approval_record,
            )
            approval = _RealApproval(
                _APPROVAL_SEAL,
                config=config,
                generation=adapter.generation,
                preflight=claims.preflight(config),
                operator_approved=True,
                activation=activation,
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
            adapter._faults.add("real_config_attempt_failed")
        finally:
            try:
                adapter.close()
            except Exception:
                adapter._faults.add("config_cleanup_unproven")
        if adapter._lease is None:
            try:
                lease.close()
            except Exception:
                adapter._faults.add("real_config_cleanup_unproven")
        try:
            if adapter._activation is not None:
                adapter._activation.verify_local()  # Metadata only; no new socket after close.
        except Exception:
            adapter._faults.add("real_config_final_identity_unproven")
        return _publish_readback(adapter, lease, evidence, scope)
    finally:
        if (
            adapter._port is not None and not adapter._port.closed
        ) or "real_config_cleanup_unproven" in adapter._faults:
            _RETAINED.append(adapter)
        elif adapter._lease is None and lease._fd is not None:
            try:
                lease.close()
            except Exception:
                adapter._faults.add("real_config_cleanup_unproven")
                _RETAINED.append(adapter)


def main(argv: list[str] | None = None) -> int:
    """Isolated launcher: no reviewed issuer is currently installed, so always deny."""
    terminal = evidence = None
    try:
        issuer = _reviewed(_APPROVED_ISSUER)  # Before any preflight/TTY/SDK/OS/socket access.
        parser = _Parser(description="One separately authorized real-capable Paper config readback")
        parser.add_argument("--preflight", type=Path, required=True)
        parser.add_argument("--sdk-source", type=Path, required=True)
        parser.add_argument("--evidence-dir", type=Path, required=True)
        args = parser.parse_args(argv)
        require(sys.flags.isolated == 1 and sys.platform == "darwin", "isolated_mac_required")
        terminal = OperatorTerminal()
        data = read_preflight(args.preflight)
        attempt = uuid.uuid4().hex
        evidence = PrivateEvidence(args.evidence_dir, attempt)
        with stage_sdk(args.sdk_source) as sdk:
            result = _run_real_gate(
                data,
                sdk,
                terminal,
                evidence,
                attempt,
                directory=args.evidence_dir / attempt,
                issuer=issuer,
            )
        print(json.dumps(result, sort_keys=True))
        return 0 if result["acquisition_complete"] else 1
    except (Exception, KeyboardInterrupt):
        print(
            json.dumps(
                {
                    "operation": PURPOSE,
                    "status": "BLOCKED",
                    "reason": "real_config_not_approved_or_attempt_failed",
                    **_FLAGS,
                },
                sort_keys=True,
            )
        )
        return 1
    finally:
        if _RETAINED and terminal is not None:
            try:
                _hold_unfenced(
                    terminal,
                    prompt=(
                        "Cleanup or lease-release proof incomplete; safety fence retained. "
                        "Investigate manually. Ctrl+C explicitly terminates this process; "
                        "no retry or unlock is performed.\n"
                    ),
                )
            except KeyboardInterrupt:
                pass
        if evidence is not None:
            evidence.close()
        if terminal is not None:
            terminal.close()
