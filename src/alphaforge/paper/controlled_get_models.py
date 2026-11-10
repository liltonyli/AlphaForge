"""Versioned offline acquisition metadata; never authenticated provenance or authority."""

import json
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from alphaforge.paper.evidence_bridge import PaperEvidenceReport
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.market_evidence import MarketCapture, QuoteFeed
from alphaforge.paper.models import identifier
from alphaforge.paper.paper_spending_cap import SEMANTICS
from alphaforge.paper.readiness_models import ReadinessPolicy, ReadinessRequest, SessionClockBasis
from alphaforge.paper.readonly_models import ReadErrorCode, check, identity

COLLECTOR = "offline-controlled-paper-get-v1"
SCOPES = ("account", "open_orders", "positions", "asset", "quotation", "session")
CONTRACTS = ("paper-observation-bundle-v1", "paper-readiness-v2", SEMANTICS)
PAPER = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"


class CollectionOutcome(StrEnum):
    OFFLINE = "OFFLINE"
    COLLECTED_UNVERIFIED = "COLLECTED_UNVERIFIED"
    INCOMPLETE = "INCOMPLETE"
    INVALID = "INVALID"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


@dataclass(frozen=True, repr=False)
class AcquisitionContext:
    schema_version: int
    collector_id: str
    session_id: str
    environment: str
    paper_origin: str
    data_origin: str
    expected_account_id: str
    credential_context_id: str
    credential_epoch: int
    registered_at: datetime
    expires_at: datetime
    credential_expires_at: datetime
    request: ReadinessRequest
    policy: ReadinessPolicy
    contracts: tuple[str, ...]
    scopes: tuple[str, ...]
    quote_feed: QuoteFeed
    clock_basis: SessionClockBasis
    page_size: int
    max_pages: int

    def __post_init__(self) -> None:
        check(self.schema_version == 1 and self.collector_id == COLLECTOR)
        for value in (self.session_id, self.credential_context_id):
            identifier(value)
        identity(self.expected_account_id)
        check(self.environment == "alpaca-paper")
        check((self.paper_origin, self.data_origin) == (PAPER, DATA))
        check(self.request.expected_account_id == self.expected_account_id)
        check(self.contracts == CONTRACTS and self.scopes == SCOPES)
        check(self.credential_epoch > 0)
        check(self.registered_at < min(self.expires_at, self.credential_expires_at))
        check(1 <= self.page_size <= 500 and 1 <= self.max_pages <= 10)


@dataclass(frozen=True, repr=False)
class GETRequestFact:
    origin: str
    path: str
    parameters: tuple[tuple[str, str], ...]
    method: str = "GET"


@dataclass(frozen=True, repr=False)
class ScriptedGET:
    """Synthetic bytes only. Labels are checked for consistency, not authenticated."""

    context_sha256: str
    session_id: str
    credential_context_id: str
    credential_epoch: int
    response_id: str
    request: GETRequestFact
    status: int
    body: bytes
    fault: ReadErrorCode | None = None


@dataclass(frozen=True, repr=False)
class GETReceipt:
    context_sha256: str
    session_id: str
    credential_context_id: str
    credential_epoch: int
    response_id: str
    request: GETRequestFact
    started_at: datetime
    completed_at: datetime
    status: int
    body_sha256: str
    fault: ReadErrorCode | None


@dataclass(frozen=True, repr=False)
class ControlledGETReport:
    schema_version: int
    context: AcquisitionContext | None
    outcome: CollectionOutcome
    failure: ReadErrorCode | None
    started_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime | None
    receipts: tuple[GETReceipt, ...]
    market: tuple[MarketCapture, ...]
    bridge: PaperEvidenceReport | None
    collector_instance_id: str | None

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def reconciled(self) -> bool:
        return False

    @property
    def scope_complete(self) -> bool:
        return self.outcome is CollectionOutcome.COLLECTED_UNVERIFIED

    def __bool__(self):
        raise TypeError("GET collection reports are not permits")

    def to_json(self) -> str:
        try:
            validate_contract(self, ControlledGETReport)
            check(self.schema_version == 1)
            outcome, failure = self.outcome.value, self.failure.value if self.failure else None
            count, complete = len(self.receipts), self.scope_complete
            readiness = self.bridge.outcome.value if self.bridge is not None else None
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
            outcome, failure, count, complete, readiness = "INVALID", "invalid_data", 0, False, None
        return json.dumps(
            {
                "schema_version": 1,
                "mode": "OFFLINE_SYNTHETIC",
                "outcome": outcome,
                "failure": failure,
                "requests_observed": count,
                "scope_complete": complete,
                "readiness": readiness,
                "financial_validation_status": "NOT_ASSESSED",
                "missing_evidence": ["fees", "funds", "local", "activity_liability_coverage"],
                "authenticated": False,
                "trading_authorized": False,
                "reconciled": False,
            },
            sort_keys=True,
        )
