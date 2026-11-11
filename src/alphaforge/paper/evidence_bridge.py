"""Pure captured-observation bridge. No acquisition, storage or execution capability."""

import json
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from alphaforge.paper.readiness import PAPER_ORIGIN, assess_readiness, readiness_is_current
from alphaforge.paper.readiness_models import (
    AssetEvidence,
    BrokerCapture,
    EvidenceStamp,
    FeeEvidence,
    FundsEvidence,
    LocalReadinessEvidence,
    OrderTermsEvidence,
    QuotationEvidence,
    ReadinessCode,
    ReadinessEvidence,
    ReadinessFinding,
    ReadinessOutcome,
    ReadinessPolicy,
    ReadinessReport,
    ReadinessRequest,
    SessionEvidence,
)
from alphaforge.paper.readonly_models import Endpoint, Observation, check, utc_time
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.reconciliation_models import RemoteSnapshot


class FinancialValidationStatus(StrEnum):
    NOT_ASSESSED = "NOT_ASSESSED"
    CLAIMS_CONSISTENT_UNVERIFIED = "CLAIMS_CONSISTENT_UNVERIFIED"
    INCOMPLETE_OR_INVALID = "INCOMPLETE_OR_INVALID"


def observation_fingerprint(remote: RemoteSnapshot) -> str:
    """Normalized bundle identity, including scopes, page hashes and failure claims.

    This is not a raw-response hash or authentication. Capture this fingerprint
    in source.artifact_sha256; retain the original raw page hashes in Observation.
    """
    check(type(remote) is RemoteSnapshot)
    remote.__post_init__()
    for observation in (remote.account, remote.orders, remote.positions):
        if observation is not None:
            check(type(observation) is Observation)
            observation.__post_init__()
    return _hash(("paper-observation-bundle-v1", remote))


@dataclass(frozen=True, repr=False)
class PaperEvidenceInputs:
    """Explicit captured facts and assertions; no client, core, path or credential.

    source attributes the normalized RemoteSnapshot to a claimed Paper origin.
    Asset/quote/session records are already normalized captures, not API parsers.
    Funds, fees and local inventory retain their own separately reviewed claims.
    Missing values remain missing. No successful GET supplies those assertions.
    """

    remote: RemoteSnapshot
    source: EvidenceStamp | None
    asset: AssetEvidence | None
    quotation: QuotationEvidence | None
    session: SessionEvidence | None
    fees: FeeEvidence | None
    funds: FundsEvidence | None
    local: LocalReadinessEvidence | None

    def __post_init__(self) -> None:
        observation_fingerprint(self.remote)
        for value, cls in (
            (self.source, EvidenceStamp),
            (self.asset, AssetEvidence),
            (self.quotation, QuotationEvidence),
            (self.session, SessionEvidence),
            (self.fees, FeeEvidence),
            (self.funds, FundsEvidence),
            (self.local, LocalReadinessEvidence),
        ):
            if value is not None:
                check(type(value) is cls)
                value.__post_init__()


@dataclass(frozen=True, repr=False)
class PaperEvidenceReport:
    """Auditable assessment, never a dispatch permission or authenticated capture."""

    evidence: ReadinessEvidence | None
    readiness: ReadinessReport
    input_fingerprint: str | None

    @property
    def outcome(self) -> ReadinessOutcome:
        return self.readiness.outcome

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def financial_validation_status(self) -> FinancialValidationStatus:
        # Generic READY concerns supplied assertions, never current E4A validation.
        # A detached projection cannot carry the full validator's result here.
        return FinancialValidationStatus.NOT_ASSESSED

    @property
    def approval_authenticated(self) -> bool:
        return False

    @property
    def funds_source_authenticated(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("evidence reports are not authorization")

    def to_json(self) -> str:
        """Fixed diagnostics and hashes only; do not serialize sensitive inputs."""
        return json.dumps(
            {
                "schema_version": 1,
                "input_fingerprint": self.input_fingerprint,
                "readiness": json.loads(self.readiness.to_json()),
                "trading_authorized": False,
                "financial_validation_status": self.financial_validation_status.value,
                "approval_authenticated": False,
                "funds_source_authenticated": False,
                "limitations": [
                    "caller_supplied_origin_and_completion_claims",
                    "normalized_fingerprints_not_raw_authentication",
                    "broker_cash_not_settlement_evidence",
                    "fees_and_local_inventory_separately_asserted",
                    "non_atomic_quiescent_account_only",
                    "no_acquisition_storage_or_dispatch",
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
        )


def bridge_paper_observations(
    request: ReadinessRequest,
    inputs: PaperEvidenceInputs,
    policy: ReadinessPolicy,
    *,
    evaluated_at: datetime,
    order_terms: OrderTermsEvidence | None = None,
) -> PaperEvidenceReport:
    """Map captured claims; reuse all existing readiness/risk/calendar decisions.

    Account and positions are single-response successful captures unless an
    endpoint failure is supplied. Orders require explicit orders_complete; the
    Observation.pagination_exhausted convenience property is never consulted.
    Source failures do not export an apparently valid partial evidence bundle.
    """
    now = fingerprint = None
    findings: list[ReadinessFinding] = []

    def add(subject, outcome, code):
        findings.append(ReadinessFinding(subject, outcome, code))

    try:
        now = utc_time(evaluated_at)
        for value, cls in (
            (request, ReadinessRequest),
            (inputs, PaperEvidenceInputs),
            (policy, ReadinessPolicy),
        ):
            check(type(value) is cls)
            value.__post_init__()
        if order_terms is not None:
            check(type(order_terms) is OrderTermsEvidence)
            order_terms.__post_init__()
        fingerprint = (
            _hash(("paper-evidence-bridge-v1", request, inputs, policy))
            if order_terms is None
            else _hash(("paper-evidence-bridge-u6-v1", request, inputs, policy, order_terms))
        )
        remote, source = inputs.remote, inputs.source
        observations = tuple(
            o for o in (remote.account, remote.orders, remote.positions) if o is not None
        )
        if source is None:
            add("source", ReadinessOutcome.INDETERMINATE, ReadinessCode.PROVENANCE)
        else:
            if (
                source.provider is None
                or source.reference is None
                or source.artifact_sha256 is None
            ):
                add("source", ReadinessOutcome.INDETERMINATE, ReadinessCode.PROVENANCE)
            if source.provider not in (None, "alpaca-paper") or source.reference not in (
                None,
                PAPER_ORIGIN,
            ):
                add("source", ReadinessOutcome.BLOCKED, ReadinessCode.PROVENANCE)
            if source.artifact_sha256 is not None:
                check(source.artifact_sha256 == observation_fingerprint(remote))
            check(source.completed_at <= now)
            if observations:
                check(source.started_at == min(o.started_at for o in observations))
                check(source.completed_at == max(o.completed_at for o in observations))

        failures = [f.endpoint for f in remote.failures]
        if any(e not in (Endpoint.ACCOUNT, Endpoint.ORDERS, Endpoint.POSITIONS) for e in failures):
            add("source", ReadinessOutcome.ERROR, ReadinessCode.INCOMPLETE)
        if len(failures) != len(set(failures)):
            add("source", ReadinessOutcome.ERROR, ReadinessCode.DUPLICATE)

        def capture(subject, observation, endpoint, complete):
            if endpoint in failures:
                add(subject, ReadinessOutcome.ERROR, ReadinessCode.INCOMPLETE)
            if observation is None:
                return None
            check(observation.endpoint is endpoint)
            stamp = None
            if source is not None:
                # A new *derived* stamp binds the normalized projection. No raw
                # hash or acquisition/event timestamp is overwritten or invented.
                stamp = EvidenceStamp(
                    source.kind,
                    source.provider,
                    source.reference + endpoint.value if source.reference is not None else None,
                    observation.started_at,
                    observation.completed_at,
                    _hash(observation),
                )
            return BrokerCapture(observation, stamp, complete and endpoint not in failures)

        evidence = ReadinessEvidence(
            capture("account", remote.account, Endpoint.ACCOUNT, True),
            capture("orders", remote.orders, Endpoint.ORDERS, remote.orders_complete),
            capture("positions", remote.positions, Endpoint.POSITIONS, True),
            inputs.asset,
            inputs.quotation,
            inputs.session,
            inputs.fees,
            inputs.funds,
            inputs.local,
        )
        readiness = assess_readiness(
            request, evidence, policy, evaluated_at=now, order_terms=order_terms
        )
        if findings:
            readiness = replace(
                readiness,
                findings=tuple(
                    sorted(
                        set(findings)
                        | {
                            f
                            for f in readiness.findings
                            if f.code is not ReadinessCode.PREREQUISITES_MET
                        },
                        key=lambda f: (f.subject, f.outcome.value, f.code.value),
                    )
                ),
            )
        return PaperEvidenceReport(evidence if not findings else None, readiness, fingerprint)
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
        add("source", ReadinessOutcome.ERROR, ReadinessCode.INVALID)
        return PaperEvidenceReport(
            None,
            ReadinessReport(now, None, None, None, None, tuple(findings)),
            fingerprint,
        )


def paper_evidence_is_current(
    report: PaperEvidenceReport,
    request: ReadinessRequest,
    inputs: PaperEvidenceInputs,
    policy: ReadinessPolicy,
    *,
    evaluated_at: datetime,
    order_terms: OrderTermsEvidence | None = None,
) -> bool:
    """Recompute both source and readiness bindings; never a dispatch check."""
    if type(report) is not PaperEvidenceReport or report.outcome is not (
        ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION
    ):
        return False
    current = bridge_paper_observations(
        request, inputs, policy, evaluated_at=evaluated_at, order_terms=order_terms
    )
    return (
        current.outcome is ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION
        and report.input_fingerprint == current.input_fingerprint
        and current.evidence is not None
        and readiness_is_current(
            report.readiness,
            request,
            current.evidence,
            policy,
            evaluated_at=evaluated_at,
            order_terms=order_terms,
        )
    )
