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
from collections.abc import Iterator
from contextlib import contextmanager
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

POLICY = "single_user_paper_readonly_v2"
ORDER_BINDING_POLICY = "NONZERO_CLIENT_NO_BINDING_REQUESTS_V1"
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


@dataclass(frozen=True, repr=False)
class _AcceptedDeployment:
    """Trusted deployment record, installed ONLY by a separately reviewed bootstrap.

    This record is not self-authenticating. No parser or public installer exists.
    The bootstrap must authenticate independent acceptance before importing code.
    """

    deployment_id: str
    reviewer: str
    issuer_sha256: str
    artifact_root: str
    artifact_sha256: str
    claims_sha256: str
    attempt_id: str
    accepted_at: datetime
    expires_at: datetime
    purpose: str = PURPOSE
    revoked: bool = False
    policy: str = POLICY
    order_binding_policy: str = ORDER_BINDING_POLICY

    def content(self) -> dict:
        validate_contract(self, _AcceptedDeployment)
        for value in (self.issuer_sha256, self.artifact_sha256, self.claims_sha256):
            _hash(value)
        for value in (self.deployment_id, self.reviewer):
            text(value, 128)
        require(
            len(self.attempt_id) == 32
            and all(c in "0123456789abcdef" for c in self.attempt_id)
            and self.purpose == PURPOSE
            and self.policy == POLICY
            and self.order_binding_policy == ORDER_BINDING_POLICY
            and Path(self.artifact_root).is_absolute()
            and self.accepted_at.tzinfo is UTC
            and self.expires_at.tzinfo is UTC
            and timedelta(0) < self.expires_at - self.accepted_at <= timedelta(minutes=10),
            "real_config_deployment_contract",
        )
        return asdict(self) | {
            "accepted_at": self.accepted_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
        }

    def digest(self) -> str:
        return _digest(self.content())


# Both trust anchors remain absent. Only a future independently accepted private
# bootstrap may install them together. CLI/env/TTY alone confer no review authority.
_APPROVED_ISSUER: _ReviewedIssuer | None = None
_ACCEPTED_DEPLOYMENT: _AcceptedDeployment | None = None
_CONSUMED_DEPLOYMENTS: set[str] = set()
_DEPLOYMENT_LOCK = RLock()
_APPROVAL_NS = 120_000_000_000


def _artifact_digest() -> str:
    """Exact source-tree deployment, including old launchers and dependency pins.

    Deployment must be immutable from before import until process exit. Disk
    hashing is correspondence, not authentication or a hostile-Python sandbox.
    """
    root = Path(__file__).resolve().parents[3]
    paths = sorted(
        [
            *root.joinpath("src").rglob("*.py"),
            *root.joinpath("tools").rglob("*.py"),
            root / "pyproject.toml",
            root / "uv.lock",
        ]
    )
    require(0 < len(paths) <= 1024, "real_config_artifact_count")
    manifest, total = {}, 0
    for path in paths:
        require(path == path.resolve(strict=True), "real_config_artifact_path")
        with path.open("rb") as source:
            data = source.read(2_097_153)
        total += len(data)
        require(len(data) <= 2_097_152 and total <= 16_777_216, "real_config_artifact_bound")
        manifest[path.relative_to(root).as_posix()] = hashlib.sha256(data).hexdigest()
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def _reviewed(issuer: _ReviewedIssuer | None) -> _ReviewedIssuer:
    require(
        type(issuer) is _ReviewedIssuer and issuer is _APPROVED_ISSUER,
        "real_config_review_not_installed",
    )
    deployment = _ACCEPTED_DEPLOYMENT
    require(type(deployment) is _AcceptedDeployment, "real_config_deployment_not_installed")
    deployment.digest()
    require(
        not deployment.revoked
        and deployment.issuer_sha256 == issuer.digest()
        and Path(issuer.evidence_root) == Path(issuer.evidence_root).resolve(strict=True)
        and deployment.artifact_root == str(Path(__file__).resolve().parents[3])
        and deployment.artifact_sha256 == _artifact_digest()
        and _ACCEPTED_DEPLOYMENT is deployment
        and _APPROVED_ISSUER is issuer
        and deployment.accepted_at <= datetime.now(UTC) < deployment.expires_at,
        "real_config_deployment_not_accepted",
    )
    return issuer


def _claims_identity(claims: "_Claims") -> str:
    return _digest({k: v for k, v in claims.content().items() if k != "observed_at"})


def _review_clock(start: int, utc: datetime) -> tuple[int, datetime]:
    now = datetime.now(UTC)
    final_ns = monotonic_ns()
    require(
        start <= final_ns < start + _APPROVAL_NS
        and utc <= now < utc + timedelta(seconds=120)
        and abs((now - utc).total_seconds() - (final_ns - start) / 1e9) <= 0.25,
        "real_config_operator_approval_missing_or_expired",
    )
    return final_ns, now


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
    server_version: int | None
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
    order_binding_policy: str
    client_id_checked: bool
    historical_state: str
    observed_at: datetime
    resubmission: str
    localhost_only: str = "UNKNOWN"
    download_open_orders: str = "UNKNOWN"
    global_binding_state: str = "UNKNOWN"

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
            self.schema_version == 2 and self.purpose == PURPOSE and self.policy == POLICY,
            "real_config_purpose_policy",
        )
        require(
            self.sdk_version == "1052.1"
            and (
                self.server_version is None
                or type(self.server_version) is int
                and 219 <= self.server_version <= 226
            ),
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
            and self.order_binding_policy == ORDER_BINDING_POLICY
            and self.global_binding_state == "UNKNOWN"
            and self.resubmission == "OPERATOR_ATTESTED_OFF"
            and self.localhost_only == "OPERATOR_ATTESTED_ON"
            and self.download_open_orders == "OPERATOR_ATTESTED_OFF"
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
        # The legacy internal boolean describes this connection's disabled binding
        # capability, enforced by the positive client ID and native request allowlist.
        # It is NOT evidence of global/other-client binding OFF. The versioned
        # claims and approval scope retain that state as UNKNOWN.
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
    listener_address: str = "127.0.0.1:7497"
    listener_family: str = "IPv4"
    network_isolation: str = "NOT_ESTABLISHED_SINGLE_USER_POLICY"

    def content(self) -> dict:
        validate_contract(self, _LocalObservation)
        text(self.executable, 512)
        text(self.endpoint, 64)
        text(self.listener_address, 64)
        require(self.listener_family in {"IPv4", "IPv6"}, "real_config_listener_family")
        require(
            self.network_isolation == "NOT_ESTABLISHED_SINGLE_USER_POLICY",
            "real_config_no_os_isolation_claim",
        )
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
            "-FpnTft",
        ),
        deadline_ns,
    ).splitlines()
    require(
        [line for line in lines if line.startswith("p")] == [f"p{pid}"]
        and len([line for line in lines if line.startswith("n")]) == 1
        and len([line for line in lines if line.startswith("t")]) == 1
        and [line for line in lines if line.startswith("TST=")] == ["TST=LISTEN"]
        and len([line for line in lines if line.startswith("f")]) == 1
        and all(line.startswith(("p", "n", "T", "f", "t")) for line in lines),
        "real_config_listener_binding",
    )
    address = next(line[1:] for line in lines if line.startswith("n"))
    family = next(line[1:] for line in lines if line.startswith("t"))
    require(
        (family, address) in {("IPv4", "127.0.0.1:7497"), ("IPv4", "*:7497"), ("IPv6", "*:7497")},
        "real_config_listener_binding",
    )
    # Versioned single-user policy: an observed bind is not an ingress verdict.
    # Both literal and wildcard listeners require current local-only attestation.
    # Production callers still pass the independent issuer/deployment checks.
    require(
        claims.policy == POLICY and claims.localhost_only == "OPERATOR_ATTESTED_ON",
        "real_config_listener_policy",
    )
    result = _LocalObservation(
        pid,
        uid,
        process[7],
        started,
        "127.0.0.1:7497",
        datetime.now(UTC),
        address,
        family,
    )
    result.validate(claims)
    return result


@dataclass(frozen=True, repr=False)
class _RealScope(ReadbackScope):
    preflight_sha256: str
    local_observation_sha256: str
    review_sha256: str
    runner_pid: int
    runner_uid: int
    deployment_sha256: str
    review_intent_sha256: str

    def _valid_version_policy(self) -> bool:
        return self.server_version is None or super()._valid_version_policy()

    def content(self) -> dict:
        validate_contract(self, _RealScope)
        # Preserve the existing version-1 offline scope encoding unchanged.
        core = ReadbackScope(**{f.name: getattr(self, f.name) for f in fields(ReadbackScope)})
        for value in (
            self.preflight_sha256,
            self.local_observation_sha256,
            self.review_sha256,
            self.deployment_sha256,
            self.review_intent_sha256,
        ):
            _hash(value)
        require(
            type(self.runner_pid) is int
            and self.runner_pid == os.getpid()
            and type(self.runner_uid) is int
            and self.runner_uid == os.getuid(),
            "real_config_runner_changed",
        )
        return core.content() | {
            "real_scope_version": 5,
            "trust_policy": POLICY,
            "order_binding_policy": ORDER_BINDING_POLICY,
            "global_binding_state": "UNKNOWN",
            "os_network_exclusivity": "NOT_CLAIMED",
            "accepted_server_versions": [219, 226],
            "preflight_sha256": self.preflight_sha256,
            "local_observation_sha256": self.local_observation_sha256,
            "review_sha256": self.review_sha256,
            "runner_pid": self.runner_pid,
            "runner_uid": self.runner_uid,
            "deployment_sha256": self.deployment_sha256,
            "review_intent_sha256": self.review_intent_sha256,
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
        self._deployment = _ACCEPTED_DEPLOYMENT
        self.evidence = evidence
        self.approval_record = json.loads(json.dumps(approval_record))
        self._scope, self._purpose, self._generation = _scope(config), PURPOSE, scope.generation
        self._operator_evidence_sha256 = _digest(claims.content())
        self._claimed = self._opened = False
        self._lock = RLock()
        self._approval = self._lease = None
        self._boundary: _RealBoundary | None = None
        self._negotiated_binding: tuple[str, str, int, int] | None = None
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

    def _authorization_failed(self, exc: BaseException) -> None:
        self._failed = True  # Clock recovery never rearms a rejected handoff.
        if self._boundary is not None:
            self._boundary.fail("real_config_authorization_rejected")
            # Only fixed local findings enter public/persisted diagnostics.
            if type(exc) is ObservationError and str(exc) in {
                "config_utc_expired_or_clock",
                "config_clock_divergence",
                "handshake_approval_expired_or_clock",
                "real_config_deployment_not_accepted",
                "real_config_deployment_changed",
                "real_config_deployment_busy",
            }:
                self._boundary.fail(str(exc))

    def check_authorization(self) -> None:
        try:
            self._check_authorization()
        except BaseException as exc:
            self._authorization_failed(exc)
            raise

    @contextmanager
    def authorized_io(self) -> Iterator[None]:
        # Evidence/artifact/lease I/O stays outside the deployment mutex. A
        # cooperating revoker can establish revocation while those reads block.
        self.check_authorization()
        # Never wait behind a stalled revoker or silently consume extra time.
        if not _DEPLOYMENT_LOCK.acquire(blocking=False):
            exc = ObservationError("real_config_deployment_busy")
            self._authorization_failed(exc)
            raise exc
        try:
            try:
                self._final_authorization()
            except BaseException as exc:
                self._authorization_failed(exc)
                raise
            # The trusted bootstrap MUST use this same lock for local revocation.
            # No external-source/socket atomicity or future-clock guarantee.
            yield
        finally:
            _DEPLOYMENT_LOCK.release()

    def _final_authorization(self) -> None:
        """No filesystem/probe/lease I/O after this final in-memory decision.

        Recheck after the full binding check (which itself reads the lease), and
        again under the existing deployment lock immediately around each action.
        Immutable deployment/code and cooperative revocation remain prerequisites.
        """
        deployment = self._deployment
        if self._negotiated_binding is not None:
            require(
                self._negotiated_binding
                == (
                    self.scope.digest(),
                    self._lease.epoch,
                    self.scope.generation,
                    self._boundary.negotiated_version,
                ),
                "real_config_negotiation_changed",
            )
        require(
            not self._failed
            and self._boundary is not None
            and not self._boundary.violated
            and not self._boundary.closing
            and not self._boundary.closed
            and self._boundary.activation is self
            and self._boundary.scope is self.scope
            and self._boundary.approval is self._approval
            and self._boundary.lease is self._lease
            and self._approval._used
            and self._lease._fd is not None
            and self._lease.epoch == self.scope.binding.lease_epoch
            and self.scope.digest() == self._approval._purpose_scope_sha256,
            "real_config_authorization_terminal",
        )
        require(
            deployment is _ACCEPTED_DEPLOYMENT
            and self.issuer is _APPROVED_ISSUER
            and deployment.digest() == self.scope.deployment_sha256
            and deployment.issuer_sha256 == self.issuer.digest() == self.scope.review_sha256
            and deployment.purpose == self._purpose == self.scope.purpose == PURPOSE,
            "real_config_deployment_changed",
        )
        now, now_ns = datetime.now(UTC), monotonic_ns()
        require(
            deployment is _ACCEPTED_DEPLOYMENT
            and self.issuer is _APPROVED_ISSUER
            and not deployment.revoked
            and deployment.accepted_at <= now < deployment.expires_at,
            "real_config_deployment_not_accepted",
        )
        require(self.scope.issued_at <= now < self.scope.expires_at, "config_utc_expired_or_clock")
        require(
            self.scope.issued_ns <= now_ns < self.scope.expires_ns,
            "handshake_approval_expired_or_clock",
        )
        require(
            abs(
                (now - self.scope.issued_at).total_seconds() - (now_ns - self.scope.issued_ns) / 1e9
            )
            <= 0.25,
            "config_clock_divergence",
        )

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
        require(
            self.scope.deployment_sha256 == _ACCEPTED_DEPLOYMENT.digest()
            and self.scope.attempt_id == _ACCEPTED_DEPLOYMENT.attempt_id
            and _claims_identity(self.claims) == _ACCEPTED_DEPLOYMENT.claims_sha256,
            "real_config_deployment_changed",
        )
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
        require(
            self.approval_record["acquisition_intent"]
            == _intent(self.scope, self.claims, self.baseline),
            "real_config_acquisition_intent_changed",
        )
        _verify_persisted(self.evidence, "approval.json", self.approval_record)
        review = self.approval_record["review_intent"]
        require(
            _digest(review) == self.scope.review_intent_sha256, "real_config_review_intent_changed"
        )
        _verify_persisted(self.evidence, "intent.json", review)
        claim_now = datetime.now(UTC)
        require(
            self.scope.issued_at <= claim_now < self.scope.expires_at, "config_utc_expired_or_clock"
        )
        self.claims.validate(claim_now)
        self._approval._check(self._lease, monotonic_ns())
        # Artifact correspondence must also survive the preceding evidence work.
        _reviewed(self.issuer)
        # Reuse the COMPLETE binding/dual-clock guard with fresh samples, after
        # evidence/OS work and before construction, connect or each socket send.
        # Its strict UTC/monotonic expiry is never extended by the 250 ms skew.
        self._boundary._check_binding()
        # Its final lease check can block: deployment and acquisition lifetime
        # must both still hold after it returns, not merely before evidence I/O.
        self._final_authorization()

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
        with self.authorized_io():  # Fresh full check after probes, then locked final check.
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

    def validated_server_version(self) -> int:
        """Bind the native hello once, without mutating the approved scope or its clocks."""
        version = self.negotiated_version
        require(
            type(version) is int
            and 219 <= version <= 226
            and (self.scope.server_version is None or version == self.scope.server_version),
            "config_negotiated_version",
        )
        binding = (self.scope.digest(), self.lease.epoch, self.scope.generation, version)
        if self.activation._negotiated_binding is None:
            require(self._active == "startApi", "real_config_negotiation_order")
            self.activation._negotiated_binding = binding
        require(
            self.activation._negotiated_binding == binding,
            "real_config_negotiation_changed",
        )
        return version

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

    def _version_evidence(self) -> dict:
        binding = getattr(self._activation, "_negotiated_binding", None)
        return super()._version_evidence() | {
            "accepted_server_versions": [219, 226],
            "binding": dict(
                zip(("scope_sha256", "lease_epoch", "generation", "version"), binding, strict=True)
            )
            if binding is not None
            else None,
            "provenance": "REAL_WIRE_UNAUTHENTICATED",
        }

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
    deployment = _ACCEPTED_DEPLOYMENT
    require(
        attempt == deployment.attempt_id and _claims_identity(claims) == deployment.claims_sha256,
        "real_config_deployment_claims",
    )
    with _DEPLOYMENT_LOCK:
        require(
            deployment.deployment_id not in _CONSUMED_DEPLOYMENTS, "real_config_deployment_consumed"
        )
        _CONSUMED_DEPLOYMENTS.add(deployment.deployment_id)
    # No Adapter/Bridge or client lease exists while the operator reviews.
    review_start, review_utc = monotonic_ns(), datetime.now(UTC)
    initial = _observe_local(claims, review_start + _APPROVAL_NS)
    initial.validate(claims)
    review = {
        "phase": "operator_review_v1",
        "attempt_id": attempt,
        "approval_id": uuid.uuid4().hex,
        "deployment_sha256": deployment.digest(),
        "accepted_deployment": deployment.content(),
        "reviewed_issuer": asdict(issuer),
        "sdk_source_sha256": SOURCE_HASH,
        "sdk_setup_sha256": SETUP_HASH,
        "operator_claims_A": claims.content(),
        "local_observations_B": initial.content(),
        "evidence_directory": str(directory.resolve()),
        "issued_ns": review_start,
        "expires_ns": review_start + _APPROVAL_NS,
        "issued_at": review_utc.isoformat(),
        "expires_at": (review_utc + timedelta(seconds=120)).isoformat(),
    }
    _write_verified(evidence, "intent.json", review)
    _review_clock(review_start, review_utc)
    account = terminal.read(
        "Confirm exact Paper account (hidden, no credentials): ",
        secret=True,
        deadline_ns=review_start + _APPROVAL_NS,
    )
    _review_clock(review_start, review_utc)
    phrase = (
        f"REAFFIRM ALL CLAIMS AND APPROVE ONE REAL PAPER CONFIG READBACK {attempt} "
        f"{_digest(review)}"
    )
    answer = terminal.read(
        "Review intent.json and recheck every exact session/settings claim now. "
        "Unknown or changed prerequisites require refusal. No trading authority.\nType exactly:\n"
        + phrase
        + "\n> ",
        secret=False,
        deadline_ns=review_start + _APPROVAL_NS,
    )
    approved_ns, approved_at = _review_clock(review_start, review_utc)
    require(
        account == config.account and answer == phrase,
        "real_config_operator_approval_missing_or_expired",
    )
    # Explicit final re-attestation is retained alongside the ORIGINAL claims.
    claims = replace(claims, observed_at=approved_at)
    claims.validate(approved_at)
    _verify_persisted(evidence, "intent.json", review)
    baseline = _observe_local(claims, review_start + _APPROVAL_NS)
    baseline.validate(claims)
    require(baseline.identity() == initial.identity(), "real_config_process_restarted_or_changed")
    _reviewed(issuer)
    require(_ACCEPTED_DEPLOYMENT is deployment, "real_config_deployment_changed")
    _clean_root(issuer, directory, evidence, attempt)
    _review_clock(review_start, review_utc)
    # Acquisition begins only after approval and fresh checks. Construction counts
    # against this one scope; no deadline or bridge is reset after construction.
    start, utc = _review_clock(review_start, review_utc)
    adapter = _RealAdapter(config, sdk=sdk)
    lease = LocalClientLease(config.client_id)
    try:
        scope = _RealScope(
            1,
            PURPOSE,
            attempt,
            review["approval_id"],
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
            deployment.digest(),
            _digest(review),
        )
        scope.validate(adapter, lease)
        try:
            baseline.validate(claims)
            claims.validate(datetime.now(UTC))
            lease.check()
            approval_record = {
                "acquisition_intent": _intent(scope, claims, baseline),
                "scope_sha256": scope.digest(),
                "approval_id": scope.approval_id,
                "approved_at": approved_at.isoformat(),
                "approved_ns": approved_ns,
                "review_intent": review,
                "reaffirmed_claims_sha256": _digest(claims.content()),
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
        require(args.evidence_dir == Path(issuer.evidence_root), "real_config_evidence_root")
        attempt = _ACCEPTED_DEPLOYMENT.attempt_id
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
