"""Pure, bounded Paper runtime evidence consistency; never an authority issuer.

Inputs, source bytes, lifecycle history and clocks are supplied claims. Hashes
detect disagreement, not authenticity. No supported class-D authenticator exists
in V1, so Paper identity and operational readiness can never be established.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, fields, is_dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from alphaforge.ibkr import config_evidence as ce
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr.sdk_source import SETUP_HASH, SOURCE_HASH
from alphaforge.ibkr.supervised_exposure import ConfigurationClaim
from alphaforge.paper.financial_admission import AdmissionOutcome, validate_contract
from alphaforge.paper.readonly_models import check

SEMANTICS = "ibkr_paper_identity_runtime_readiness_v1"


class TrustClass(StrEnum):
    OPERATOR = "A_OPERATOR_ATTESTED"
    LOCAL = "B_LOCAL_OBSERVED"
    SDK = "C_SDK_RETURNED"
    BROKER = "D_INDEPENDENTLY_AUTHENTICATED"  # No accepted verifier in V1.


class Outcome(StrEnum):
    CONSISTENT_UNVERIFIED = "CONSISTENT_UNVERIFIED"
    UNKNOWN = "UNKNOWN"
    BLOCKED = "BLOCKED"
    INVALID = "INVALID"


class Dimension(StrEnum):
    ENVIRONMENT = "environment_consistency"
    PAPER = "paper_identity_confidence"
    SESSION = "session_binding_completeness"
    CONFIGURATION = "configuration_consistency"
    SOURCE = "source_provenance"
    FRESHNESS = "evidence_freshness"
    RUNTIME = "runtime_operational_readiness"


class Code(StrEnum):
    CHECKED = "required_checks_completed"
    MISSING = "missing_evidence"
    MALFORMED = "malformed_evidence"
    MISMATCH = "binding_mismatch"
    UNSUPPORTED = "unsupported_scope_or_class"
    UNAUTHENTICATED = "independent_authentication_unavailable"
    STALE = "expired_or_replayed"
    CLOCK = "clock_rollback_or_divergence"
    REVOKED = "lifecycle_invalidated"
    CORRUPT = "source_missing_or_corrupt"
    DUPLICATE = "duplicate_or_conflicting_source"
    CONFIGURATION = "configuration_not_established"
    HISTORY = "prior_attempt_unresolved_or_unknown"
    EXTERNAL = "external_broker_activity_unverified"


class Invalidation(StrEnum):
    RESTART = "tws_restart_or_replacement"
    RECONNECT = "network_reconnect"
    ACCOUNT = "account_or_client_changed"
    SESSION = "session_or_generation_changed"
    OWNER = "lease_or_owner_changed"
    SDK = "stale_sdk_response"
    CONFIGURATION = "configuration_changed_or_unverifiable"
    CLOCK = "clock_rollback_or_expiry"
    PERSISTENCE = "private_evidence_missing_or_corrupt"
    ATTEMPT = "unresolved_prior_attempt"
    EXTERNAL = "unknown_external_broker_activity"


@dataclass(frozen=True, repr=False)
class RuntimeBinding:
    """Exact intended scope, including cooperative local lease, not exclusivity."""

    schema_version: int
    binding: e.Binding
    tws_pid: int
    tws_uid: int
    tws_executable: str
    tws_started_at: datetime
    tws_instance: str
    tws_build: str
    endpoint: str
    generation: int
    connection_epoch: str
    configuration_version: str
    sdk_version: str
    sdk_source_sha256: str
    sdk_setup_sha256: str
    server_version: int


@dataclass(frozen=True, repr=False)
class ReadinessPolicy:
    schema_version: int
    semantics: str
    runtime: RuntimeBinding
    environment: e.Environment
    effective_at: datetime
    expires_at: datetime
    effective_ns: int
    expires_ns: int
    max_age: timedelta


@dataclass(frozen=True, repr=False)
class EvidenceStamp:
    provenance: e.Provenance
    runtime: RuntimeBinding
    trust_class: TrustClass
    started_ns: int
    completed_ns: int
    expires_ns: int


@dataclass(frozen=True, repr=False)
class OperatorObservation:
    environment: e.Environment
    readonly_api: bool | None
    automatic_binding_disabled: bool | None


@dataclass(frozen=True, repr=False)
class LocalObservation:
    """Supplied process/listener scope is in stamp.runtime; no OS probe here."""

    listener_pid: int
    listener_endpoint: str
    lease_held: bool | None


@dataclass(frozen=True, repr=False)
class SDKObservation:
    identity: e.AccountIdentity
    handshake_complete: bool | None
    managed_accounts_callbacks: int


@dataclass(frozen=True, repr=False)
class ObservationRecord:
    stamp: EvidenceStamp
    observation: OperatorObservation | LocalObservation | SDKObservation


@dataclass(frozen=True, repr=False)
class PrivateSource:
    """Explicitly supplied reopened bytes; this module never opens the reference."""

    evidence_id: str
    source_reference: str
    content: bytes | None


@dataclass(frozen=True, repr=False)
class ConfigurationInput:
    """Original H1 callback/payload pair, never a cached ConfigurationReport."""

    stamp: EvidenceStamp
    claim: ConfigurationClaim
    records: tuple[ce.ConfigurationRecord, ...]
    request_id: int


@dataclass(frozen=True, repr=False)
class EvidenceBundle:
    schema_version: int
    observations: tuple[ObservationRecord, ...]
    sources: tuple[PrivateSource, ...]
    configuration: ConfigurationInput | None


@dataclass(frozen=True, repr=False)
class AssessmentContext:
    """Caller-retained watermarks/history, not a new recovery or fencing ledger."""

    schema_version: int
    evaluated_at: datetime
    evaluated_ns: int
    previous_at: datetime | None
    previous_ns: int | None
    invalidations: tuple[Invalidation, ...]
    unresolved_prior_attempt: bool | None
    unknown_external_activity: bool | None


@dataclass(frozen=True)
class Finding:
    dimension: Dimension
    outcome: Outcome
    code: Code


@dataclass(frozen=True, repr=False)
class ReadinessReport:
    findings: tuple[Finding, ...]

    def outcome_for(self, dimension: Dimension) -> Outcome:
        # Directly constructed and mutated reports use the same strict boundary.
        validate_contract(self, ReadinessReport)
        check(type(dimension) is Dimension)
        outcomes: dict[Dimension, Outcome] = {}
        for subject in Dimension:
            found = [f for f in self.findings if f.dimension is subject]
            if not found:
                outcomes[subject] = Outcome.UNKNOWN
            elif len(found) != 1:
                outcomes[subject] = Outcome.INVALID
            else:
                finding = found[0]
                positive = finding.outcome is Outcome.CONSISTENT_UNVERIFIED
                if positive != (finding.code is Code.CHECKED) or (
                    positive and subject in (Dimension.PAPER, Dimension.RUNTIME)
                ):
                    outcomes[subject] = Outcome.INVALID
                else:
                    outcomes[subject] = finding.outcome
        # A hand-built report cannot hide another dimension's failure in runtime.
        if Outcome.INVALID in outcomes.values():
            outcomes[Dimension.RUNTIME] = Outcome.INVALID
        elif Outcome.BLOCKED in outcomes.values():
            outcomes[Dimension.RUNTIME] = Outcome.BLOCKED
        return outcomes[dimension]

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
        raise TypeError("Readiness evidence is not runtime or execution authorization")

    def to_json(self) -> str:
        """Fixed vocabulary only: no accounts, paths, IDs, hashes or raw callbacks."""
        validate_contract(self, ReadinessReport)
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcomes": {d.value: self.outcome_for(d).value for d in Dimension},
                "findings": [asdict(f) for f in self.findings],
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
                "authenticated": False,
                "h1_admitted": False,
            },
            sort_keys=True,
        )


def _shape(value: object, expected: type) -> None:
    validate_contract(value, expected)

    def visit(node: object) -> None:
        if type(node) is str:
            check(0 < len(node) <= 512 and all(32 <= ord(c) <= 126 for c in node))
        elif is_dataclass(node):
            if hasattr(node, "schema_version"):
                check(node.schema_version == 1)
            for field in fields(node):
                visit(getattr(node, field.name))
        elif type(node) is tuple:
            for item in node:
                visit(item)

    visit(value)


def _runtime(runtime: RuntimeBinding) -> None:
    _shape(runtime, RuntimeBinding)
    ce._shape(runtime.binding, e.Binding)
    check(0 < runtime.tws_pid < 2**31 and runtime.tws_uid < 2**31)
    check(0 < runtime.generation < 2**31 and runtime.tws_executable.startswith("/"))
    check(len(runtime.binding.account) <= 32)


def observation_source(record: ObservationRecord) -> bytes:
    """Canonical private snapshot, not a signed receipt or verified acquisition.

    Set the provenance hash to SHA256 of these bytes after capture/persistence.
    Hash fields are excluded to avoid self-reference. SDK identity provenance
    must equal the outer provenance and is therefore represented only once.
    """
    _shape(record, ObservationRecord)
    value = asdict(record)
    value["stamp"]["provenance"].pop("source_sha256")
    if type(record.observation) is SDKObservation:
        value["observation"]["identity"].pop("provenance")
    raw = json.dumps(
        {"contract": SEMANTICS, "record": value},
        default=lambda item: item.isoformat(),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    check(len(raw) <= 16384)
    return raw


def _elapsed_ns(delta: timedelta) -> int:
    return ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds) * 1000


def assess_readiness(
    bundle: EvidenceBundle,
    policy: ReadinessPolicy,
    context: AssessmentContext,
    *,
    configuration_schema: ce.ConfigurationSchema | None = None,
) -> ReadinessReport:
    """Assess explicit snapshots and times without I/O, clock reads or side effects.

    Current truth, continuous monitoring, independent authentication and global
    replay protection are unavailable. The caller must retain invalidations and
    watermarks; this pure function cannot detect omitted or rewritten history.
    """
    findings: list[Finding] = []

    def add(dimension: Dimension, outcome: Outcome, code: Code) -> None:
        finding = Finding(dimension, outcome, code)
        if finding not in findings:
            findings.append(finding)

    def unknown(dimension: Dimension, code: Code = Code.MISSING) -> None:
        add(dimension, Outcome.UNKNOWN, code)

    def blocked(dimension: Dimension, code: Code = Code.MISMATCH) -> None:
        add(dimension, Outcome.BLOCKED, code)

    # Permanent, explicit independent trust gaps, even for perfectly matching fixtures.
    unknown(Dimension.PAPER, Code.UNAUTHENTICATED)
    unknown(Dimension.RUNTIME, Code.UNAUTHENTICATED)
    try:
        _shape(policy, ReadinessPolicy)
        _shape(context, AssessmentContext)
        _runtime(policy.runtime)
        check(policy.semantics == SEMANTICS)
        check(timedelta(0) < policy.max_age <= timedelta(seconds=30))
        check(policy.effective_at < policy.expires_at)
        check(policy.effective_ns < policy.expires_ns)
        check(
            _elapsed_ns(policy.expires_at - policy.effective_at)
            == policy.expires_ns - policy.effective_ns
            <= _elapsed_ns(policy.max_age)
        )
        check(len(context.invalidations) <= len(Invalidation))
        check(len(set(context.invalidations)) == len(context.invalidations))
        check(type(bundle) is EvidenceBundle)
        check(set(vars(bundle)) == {"schema_version", "observations", "sources", "configuration"})
        check(type(bundle.schema_version) is int and bundle.schema_version == 1)
        check(type(bundle.observations) is tuple and len(bundle.observations) <= 6)
        check(type(bundle.sources) is tuple and len(bundle.sources) <= 6)
        runtime = policy.runtime
        if policy.environment is not e.Environment.PAPER:
            blocked(Dimension.ENVIRONMENT, Code.UNSUPPORTED)
            blocked(Dimension.PAPER, Code.UNSUPPORTED)
        if runtime.endpoint != "127.0.0.1:7497":
            blocked(Dimension.ENVIRONMENT, Code.UNSUPPORTED)
        if (
            runtime.sdk_version != "1052.1"
            or runtime.sdk_source_sha256 != SOURCE_HASH
            or runtime.sdk_setup_sha256 != SETUP_HASH
            or not 219 <= runtime.server_version <= 226
        ):
            blocked(Dimension.ENVIRONMENT, Code.UNSUPPORTED)
        if runtime.tws_started_at > policy.effective_at:
            blocked(Dimension.ENVIRONMENT)

        def fresh(
            start: datetime, end: datetime, expiry: datetime, ns: int, done: int, exp: int
        ) -> None:
            check(start <= end < expiry and ns <= done < exp)
            if (
                start < policy.effective_at
                or ns < policy.effective_ns
                or expiry > policy.expires_at
                or exp > policy.expires_ns
                or end > context.evaluated_at
                or done > context.evaluated_ns
                or context.evaluated_at >= expiry
                or context.evaluated_ns >= exp
                or context.evaluated_at - start >= policy.max_age
                or context.evaluated_ns - ns >= _elapsed_ns(policy.max_age)
            ):
                blocked(Dimension.FRESHNESS, Code.STALE)
            for utc_delta, ns_delta in (
                (start - policy.effective_at, ns - policy.effective_ns),
                (end - start, done - ns),
                (expiry - start, exp - ns),
            ):
                if abs(_elapsed_ns(utc_delta) - ns_delta) > 250_000_000:
                    blocked(Dimension.FRESHNESS, Code.CLOCK)

        fresh(
            policy.effective_at,
            policy.effective_at,
            policy.expires_at,
            policy.effective_ns,
            policy.effective_ns,
            policy.expires_ns,
        )
        if (
            abs(
                _elapsed_ns(context.evaluated_at - policy.effective_at)
                - (context.evaluated_ns - policy.effective_ns)
            )
            > 250_000_000
        ):
            blocked(Dimension.FRESHNESS, Code.CLOCK)
        if context.previous_at is None or context.previous_ns is None:
            unknown(Dimension.FRESHNESS)
        elif (
            context.evaluated_at < context.previous_at or context.evaluated_ns < context.previous_ns
        ):
            blocked(Dimension.FRESHNESS, Code.CLOCK)
        for reason in context.invalidations:
            blocked(Dimension.RUNTIME, Code.REVOKED)
            if reason in {
                Invalidation.RESTART,
                Invalidation.RECONNECT,
                Invalidation.ACCOUNT,
                Invalidation.SESSION,
                Invalidation.OWNER,
                Invalidation.SDK,
            }:
                blocked(Dimension.SESSION, Code.REVOKED)
                blocked(Dimension.CONFIGURATION, Code.REVOKED)
            elif reason is Invalidation.CONFIGURATION:
                blocked(Dimension.CONFIGURATION, Code.REVOKED)
            elif reason is Invalidation.CLOCK:
                blocked(Dimension.FRESHNESS, Code.CLOCK)
            elif reason is Invalidation.PERSISTENCE:
                blocked(Dimension.SOURCE, Code.CORRUPT)
        if context.unresolved_prior_attempt is not False:
            add(
                Dimension.RUNTIME,
                Outcome.BLOCKED if context.unresolved_prior_attempt else Outcome.UNKNOWN,
                Code.HISTORY,
            )
        # Even an asserted absence is not proof of global Broker history/other clients.
        unknown(Dimension.RUNTIME, Code.EXTERNAL)
        if context.unknown_external_activity is True:
            blocked(Dimension.RUNTIME, Code.EXTERNAL)

        ids: set[str] = set()
        references: set[str] = set()

        def stamp_check(stamp: EvidenceStamp, classification: TrustClass) -> None:
            _shape(stamp, EvidenceStamp)
            _runtime(stamp.runtime)
            p = stamp.provenance
            check(
                len(p.source_sha256) == 64 and all(c in "0123456789abcdef" for c in p.source_sha256)
            )
            if p.evidence_id in ids or p.source_reference in references:
                blocked(Dimension.SOURCE, Code.DUPLICATE)
            ids.add(p.evidence_id)
            references.add(p.source_reference)
            if stamp.trust_class is not classification:
                blocked(Dimension.SOURCE, Code.UNSUPPORTED)
            allowed = {
                TrustClass.OPERATOR: e.SourceKind.OPERATOR_ATTESTED,
                TrustClass.LOCAL: e.SourceKind.LOCAL_PERSISTED,
                TrustClass.SDK: e.SourceKind.BROKER_OBSERVED,
            }
            if p.kind not in {allowed[classification], e.SourceKind.SYNTHETIC}:
                blocked(Dimension.SOURCE, Code.UNSUPPORTED)
            if p.kind is not e.SourceKind.SYNTHETIC:
                unknown(Dimension.SOURCE, Code.UNAUTHENTICATED)
            if stamp.runtime != runtime or p.binding != runtime.binding:
                blocked(Dimension.SESSION)
            if any(
                getattr(stamp.runtime, name) != getattr(runtime, name)
                for name in (
                    "tws_pid",
                    "tws_uid",
                    "tws_executable",
                    "tws_started_at",
                    "tws_instance",
                    "tws_build",
                    "endpoint",
                    "sdk_version",
                    "sdk_source_sha256",
                    "sdk_setup_sha256",
                    "server_version",
                )
            ):
                blocked(Dimension.ENVIRONMENT)
            if stamp.runtime.configuration_version != runtime.configuration_version:
                blocked(Dimension.CONFIGURATION)
            if p.binding.account != runtime.binding.account:
                blocked(Dimension.PAPER)
            if p.sdk_version != runtime.sdk_version:
                blocked(Dimension.ENVIRONMENT)
            fresh(
                p.started_at,
                p.completed_at,
                p.expires_at,
                stamp.started_ns,
                stamp.completed_ns,
                stamp.expires_ns,
            )

        sources: dict[str, PrivateSource] = {}
        for source in bundle.sources:
            check(type(source) is PrivateSource)
            check(set(vars(source)) == {"evidence_id", "source_reference", "content"})
            for text in (source.evidence_id, source.source_reference):
                _shape(text, str)
            check(
                source.content is None
                or type(source.content) is bytes
                and len(source.content) <= 16384
            )
            if source.evidence_id in sources:
                blocked(Dimension.SOURCE, Code.DUPLICATE)
            sources[source.evidence_id] = source

        seen: set[type] = set()
        for record in bundle.observations:
            _shape(record, ObservationRecord)
            body = record.observation
            kind = type(body)
            classification = {
                OperatorObservation: TrustClass.OPERATOR,
                LocalObservation: TrustClass.LOCAL,
                SDKObservation: TrustClass.SDK,
            }[kind]
            if kind in seen:
                blocked(Dimension.SOURCE, Code.DUPLICATE)
            seen.add(kind)
            stamp_check(record.stamp, classification)
            p = record.stamp.provenance
            source = sources.get(p.evidence_id)
            if source is None or source.content is None:
                unknown(Dimension.SOURCE, Code.CORRUPT)
            elif (
                source.source_reference != p.source_reference
                or source.content != observation_source(record)
                or hashlib.sha256(source.content).hexdigest() != p.source_sha256
            ):
                blocked(Dimension.SOURCE, Code.CORRUPT)
            if kind is OperatorObservation:
                if body.environment is e.Environment.LIVE:
                    blocked(Dimension.ENVIRONMENT)
                    blocked(Dimension.PAPER)
                elif body.environment is not e.Environment.PAPER:
                    unknown(Dimension.ENVIRONMENT)
                for flag in (body.readonly_api, body.automatic_binding_disabled):
                    if flag is None:
                        unknown(Dimension.CONFIGURATION)
                    elif flag is not True:
                        blocked(Dimension.CONFIGURATION, Code.CONFIGURATION)
            elif kind is LocalObservation:
                if (body.listener_pid, body.listener_endpoint) != (
                    runtime.tws_pid,
                    runtime.endpoint,
                ):
                    blocked(Dimension.ENVIRONMENT)
                if body.lease_held is None:
                    unknown(Dimension.SESSION)
                elif not body.lease_held:
                    blocked(Dimension.SESSION)
            else:
                identity = body.identity
                if identity.provenance != p or identity.account != runtime.binding.account:
                    blocked(Dimension.SESSION)
                if identity.managed_accounts != (runtime.binding.account,):
                    blocked(Dimension.SESSION)
                if (identity.account, identity.managed_accounts) != (
                    runtime.binding.account,
                    (runtime.binding.account,),
                ):
                    blocked(Dimension.PAPER)
                if body.managed_accounts_callbacks != 1:
                    blocked(Dimension.SESSION, Code.DUPLICATE)
                if body.handshake_complete is None:
                    unknown(Dimension.SESSION)
                elif not body.handshake_complete:
                    blocked(Dimension.SESSION)
        if set(sources) != {r.stamp.provenance.evidence_id for r in bundle.observations}:
            blocked(Dimension.SOURCE, Code.MISMATCH)
        for missing in (OperatorObservation, LocalObservation, SDKObservation):
            if missing in seen:
                continue
            unknown(Dimension.SESSION)
            unknown(Dimension.SOURCE)
            unknown(Dimension.FRESHNESS)
            unknown(Dimension.ENVIRONMENT)
            if missing is OperatorObservation:
                unknown(Dimension.CONFIGURATION)

        config = bundle.configuration
        if config is None:
            unknown(Dimension.CONFIGURATION)
            unknown(Dimension.SOURCE)
            unknown(Dimension.FRESHNESS)
            unknown(Dimension.SESSION)
        else:
            check(type(config) is ConfigurationInput)
            check(set(vars(config)) == {"stamp", "claim", "records", "request_id"})
            stamp_check(config.stamp, TrustClass.SDK)
            _shape(config.claim, ConfigurationClaim)
            check(type(config.request_id) is int and 0 <= config.request_id < 2**31)
            if config.claim.provenance != config.stamp.provenance:
                blocked(Dimension.SOURCE)
            expected = ce.ConfigurationExpectation(
                1,
                runtime.binding,
                policy.environment,
                runtime.tws_instance,
                runtime.tws_build,
                runtime.endpoint,
                runtime.server_version,
                runtime.generation,
                config.request_id,
                runtime.configuration_version,
                config.stamp.started_ns,
                config.stamp.completed_ns,
                policy.max_age,
                bool(context.invalidations),
            )
            report = ce.assess_configuration_evidence(
                config.records,
                config.claim,
                expected,
                configuration_schema,
                evaluated_at=context.evaluated_at,
            )
            outcome = {
                AdmissionOutcome.INVALID: Outcome.INVALID,
                AdmissionOutcome.BLOCKED: Outcome.BLOCKED,
                AdmissionOutcome.INDETERMINATE: Outcome.UNKNOWN,
                AdmissionOutcome.CONSISTENT_UNVERIFIED: Outcome.CONSISTENT_UNVERIFIED,
            }[report.outcome]
            if outcome is not Outcome.CONSISTENT_UNVERIFIED:
                add(Dimension.CONFIGURATION, outcome, Code.CONFIGURATION)
            if report.setting is not False:
                add(
                    Dimension.CONFIGURATION,
                    Outcome.BLOCKED if report.setting else Outcome.UNKNOWN,
                    Code.CONFIGURATION,
                )
            for finding in report.findings:
                target = {
                    "source": Dimension.SOURCE,
                    "binding": Dimension.SESSION,
                    "session": Dimension.SESSION,
                    "time": Dimension.FRESHNESS,
                    "schema": Dimension.SOURCE,
                    "assessment": Dimension.SOURCE,
                }.get(finding.subject)
                if target is not None:
                    add(target, outcome, Code.CONFIGURATION)
        # Only this normal completion path has run all required checks, including
        # the explicit missing-evidence branches above. Never pad partial reports
        # in the report constructor/serializer or after an interrupted assessment.
        for dimension in (
            Dimension.ENVIRONMENT,
            Dimension.SESSION,
            Dimension.CONFIGURATION,
            Dimension.SOURCE,
            Dimension.FRESHNESS,
        ):
            if not any(f.dimension is dimension for f in findings):
                add(dimension, Outcome.CONSISTENT_UNVERIFIED, Code.CHECKED)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        # Malformed structure can invalidate any interpretation; publish no raw exception.
        for dimension in Dimension:
            add(dimension, Outcome.INVALID, Code.MALFORMED)
    if any(f.outcome in (Outcome.INVALID, Outcome.BLOCKED) for f in findings):
        blocked(Dimension.RUNTIME, Code.REVOKED)
    # Internal checks may diagnose several problems in one dimension. Publish
    # one actual finding, choosing the strongest conservative outcome and a stable
    # diagnostic tie-break. This is not the public contract for duplicate inputs.
    priority = {
        outcome: rank
        for rank, outcome in enumerate(
            (Outcome.INVALID, Outcome.BLOCKED, Outcome.UNKNOWN, Outcome.CONSISTENT_UNVERIFIED)
        )
    }
    summaries: dict[Dimension, Finding] = {}
    for finding in sorted(findings, key=lambda f: (priority[f.outcome], f.code.value)):
        summaries.setdefault(finding.dimension, finding)
    return ReadinessReport(tuple(summaries[d] for d in Dimension if d in summaries))
