"""Offline synthetic Session inputs and display data; none are capabilities."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import StrEnum

from alphaforge.paper.codec import dumps
from alphaforge.paper.models import identifier, utc
from alphaforge.paper.readiness_models import ReadinessEvidence, ReadinessPolicy, ReadinessRequest


class SessionPhase(StrEnum):
    OBSERVER = "OBSERVER"
    PINNED_OWNER = "PINNED_OWNER"
    RECOVERY_ONLY = "RECOVERY_ONLY"
    CURRENT_STATE_VALIDATED = "CURRENT_STATE_VALIDATED"
    EXPLICIT_REARM = "EXPLICIT_REARM"
    AWAIT_CONFIRMATION = "AWAIT_CONFIRMATION"
    AUTHORIZED_ONCE = "AUTHORIZED_ONCE"
    CONSUMED = "CONSUMED"
    FENCED = "FENCED"


class OwnerSessionError(ValueError):
    def __init__(self):
        super().__init__("offline_owner_session_denied")


def require(condition):
    if not condition:
        raise OwnerSessionError()


def fingerprint(value) -> str:
    return hashlib.sha256(dumps(asdict(value)).encode("ascii")).hexdigest()


@dataclass(frozen=True, repr=False)
class SyntheticSessionPlan:
    request: ReadinessRequest
    evidence: ReadinessEvidence
    policy: ReadinessPolicy
    idempotency_key: str
    synthetic_session_id: str
    financial_expires_at: datetime
    expires_at: datetime

    def __post_init__(self):
        identifier(self.idempotency_key)
        identifier(self.synthetic_session_id)
        utc(self.request.deadline)
        utc(self.financial_expires_at)
        utc(self.expires_at)


@dataclass(frozen=True, repr=False)
class CanonicalBinding:
    database_id: str
    owner_id: str
    owner_epoch: int
    journal_sequence: int
    journal_sha256: str
    account_revision: int
    adapter_revision: int
    control: tuple[int, bool, int, bool]
    checkpoint_sha256: str


@dataclass(frozen=True, repr=False)
class OwnerScope:
    account_id: str
    environment: str
    operator_id: str
    owner_session_id: str
    canonical: CanonicalBinding
    plan: SyntheticSessionPlan
    evidence_expires_at: datetime
    owner_expires_at: datetime
    expires_at: datetime


@dataclass(frozen=True, repr=False)
class OperatorChallenge:
    challenge_id: str
    scope_sha256: str
    nonce: str
    scope: OwnerScope

    @property
    def trading_authorized(self):
        return False

    def display(self) -> str:
        # Synthetic-only, deliberately complete confirmation scope. Never use
        # authentic account data here or confuse display hashes with identity.
        return json.dumps(
            asdict(self),
            default=lambda v: v.isoformat() if isinstance(v, datetime) else str(v),
            sort_keys=True,
        )


@dataclass(frozen=True, repr=False)
class SyntheticConfirmation:
    challenge_id: str
    scope_sha256: str
    nonce: str

    def __post_init__(self):
        identifier(self.challenge_id)
        identifier(self.nonce)
        require(type(self.scope_sha256) is str and len(self.scope_sha256) == 64)
