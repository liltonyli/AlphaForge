"""Default-deny GET provenance vocabulary. No authenticated issuer exists here."""

import json
from dataclasses import dataclass, fields
from datetime import datetime
from enum import StrEnum

from alphaforge.paper.models import identifier
from alphaforge.paper.readonly_models import check
from alphaforge.paper.recovery_get_models import RecoveryLookupContext, date, digest


class DeclaredSource(StrEnum):
    SYNTHETIC = "OFFLINE_SYNTHETIC"
    IMPORTED = "IMPORTED_UNVERIFIED"


class DeclaredIssuerState(StrEnum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"
    UNKNOWN = "UNKNOWN"


class ProvenanceOutcome(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    INCOMPLETE = "INCOMPLETE"
    INVALID = "INVALID"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    AUTHORITY_UNAVAILABLE = "AUTHORITY_UNAVAILABLE"


class ProvenanceCode(StrEnum):
    DECLARED_ONLY = "caller_assertions_only"
    MISSING = "required_evidence_missing"
    UNKNOWN = "declared_issuer_state_unknown"
    INVALID = "invalid_or_unsupported_contract"
    BINDING = "declared_context_changed"
    CLOCK = "invalid_or_rolled_back_clock"
    EXPIRED = "evidence_or_registration_expired"
    REVOKED = "declared_or_local_revocation"
    NOT_CURRENT = "original_collector_cannot_revalidate"
    UNAVAILABLE = "protected_broker_authority_not_implemented"
    PROCESS = "process_changed_during_assessment"


def _shape(value: object, expected: type) -> None:
    check(type(value) is expected and set(vars(value)) == {f.name for f in fields(expected)})


@dataclass(frozen=True, repr=False)
class DeclaredGETRegistration:
    """Untrusted registration assertions, including credential/owner labels only.

    lookup supplies the exact Paper origin/account, credential identity label and
    generation, session, time limits, request/order and local recovery context.
    ACTIVE is not independently checked registration or revocation authority.
    """

    schema_version: int
    issuer_label: str
    registration_id: str
    source: DeclaredSource
    state: DeclaredIssuerState
    lookup: RecoveryLookupContext

    def __post_init__(self) -> None:
        _shape(self, DeclaredGETRegistration)
        check(type(self.schema_version) is int and self.schema_version == 1)
        for label in (self.issuer_label, self.registration_id):
            check(type(label) is str)
            identifier(label)
        check(type(self.source) is DeclaredSource and type(self.state) is DeclaredIssuerState)
        check(type(self.lookup) is RecoveryLookupContext)
        self.lookup.__post_init__()


_CODES = {
    ProvenanceOutcome.UNVERIFIED: {ProvenanceCode.DECLARED_ONLY},
    ProvenanceOutcome.INCOMPLETE: {ProvenanceCode.MISSING, ProvenanceCode.UNKNOWN},
    ProvenanceOutcome.INVALID: {
        ProvenanceCode.INVALID,
        ProvenanceCode.BINDING,
        ProvenanceCode.CLOCK,
        ProvenanceCode.NOT_CURRENT,
        ProvenanceCode.PROCESS,
    },
    ProvenanceOutcome.EXPIRED: {ProvenanceCode.EXPIRED},
    ProvenanceOutcome.REVOKED: {ProvenanceCode.REVOKED},
    ProvenanceOutcome.AUTHORITY_UNAVAILABLE: {ProvenanceCode.UNAVAILABLE},
}


@dataclass(frozen=True, repr=False)
class GETProvenanceAssessment:
    """Diagnostic decision at evaluation time, never an authentication certificate.

    Fingerprints bind examined data only; consumers must not use this result as
    a reusable currentness proof. No positive authenticated outcome is representable.
    """

    schema_version: int
    outcome: ProvenanceOutcome
    code: ProvenanceCode
    evaluated_at: datetime | None
    declared_sha256: str | None
    response_sha256: str | None

    def __post_init__(self) -> None:
        _shape(self, GETProvenanceAssessment)
        check(type(self.schema_version) is int and self.schema_version == 1)
        check(type(self.outcome) is ProvenanceOutcome and type(self.code) is ProvenanceCode)
        check(self.code in _CODES[self.outcome])
        if self.evaluated_at is not None:
            date(self.evaluated_at)
        for value in (self.declared_sha256, self.response_sha256):
            if value is not None:
                digest(value)
        if self.outcome is ProvenanceOutcome.AUTHORITY_UNAVAILABLE:
            check(self.evaluated_at is not None and self.declared_sha256 is not None)

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def retry_authorized(self) -> bool:
        return False

    @property
    def durably_confirmed(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("GET provenance diagnostics are not authentication or execution permits")

    def to_json(self) -> str:
        try:
            GETProvenanceAssessment.__post_init__(self)
            outcome, code = self.outcome.value, self.code.value
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
            outcome, code = ProvenanceOutcome.INVALID.value, ProvenanceCode.INVALID.value
        return json.dumps(
            {
                "schema_version": 1,
                "mode": "OFFLINE_PROVENANCE_BOUNDARY",
                "outcome": outcome,
                "code": code,
                "authenticated": False,
                "trading_authorized": False,
                "retry_authorized": False,
                "durably_confirmed": False,
                "authority_available": False,
                "currentness": "NOT_ASSESSED",
                "scope": "single_client_order_id_lookup",
                "account_inventory_complete": False,
            },
            sort_keys=True,
        )
