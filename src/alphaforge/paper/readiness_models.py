"""Immutable assessment inputs. Public evidence records are never dispatch capabilities."""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from alphaforge.paper.models import OrderIntent, PaperLimits, amount, identifier, quantity
from alphaforge.paper.readonly_models import Observation, check, identity, text, utc_time


class ReadinessOutcome(StrEnum):
    READY_FOR_FUTURE_AUTHORIZATION = "READY_FOR_FUTURE_AUTHORIZATION"
    BLOCKED = "BLOCKED"
    INDETERMINATE = "INDETERMINATE"
    ERROR = "ERROR"


class EvidenceKind(StrEnum):
    SYNTHETIC = "synthetic"
    IMPORTED_UNVERIFIED = "imported_unverified"


class SessionClockBasis(StrEnum):
    ACQUISITION_UTC = "acquisition_utc"
    UNVERIFIED = "unverified"


class ReadinessCode(StrEnum):
    PREREQUISITES_MET = "scoped_prerequisites_met"
    INVALID = "invalid_or_contradictory_input"
    MISSING = "required_evidence_missing"
    PROVENANCE = "provenance_missing_or_unsupported"
    STALE = "stale_evidence"
    IDENTITY = "account_identity_mismatch"
    RESTRICTED = "account_or_asset_restricted"
    ORDER = "unsupported_order_contract"
    SCOPE = "observation_scope_not_supported"
    INCOMPLETE = "incomplete_acquisition"
    NON_ATOMIC = "non_atomic_collection_not_accepted"
    CHANGED = "account_brackets_missing_or_changed"
    DUPLICATE = "duplicate_or_conflicting_records"
    ACTIVITY = "existing_or_unresolved_activity"
    EXPOSURE = "existing_positions_not_supported"
    OVERLAP = "reservation_overlap_not_supported"
    LOCAL = "local_recovery_or_inventory_not_ready"
    QUOTE = "quotation_not_eligible"
    FEES = "fee_bound_not_supported"
    SESSION = "session_or_deadline_not_eligible"
    SESSION_TIME = "session_observation_time_ambiguous"
    RISK = "risk_limit_exceeded"
    ORDER_TERMS = "scoped_paper_order_terms_consistent"
    ASSET_TERMS_UNOBSERVED = "asset_currency_increment_unobserved_order_terms_used"


def _optional(value, validator):
    if value is not None:
        validator(value)


def _bool(value):
    check(type(value) is bool)


def _ids(value):
    check(type(value) is tuple)
    for item in value:
        text(item)
    check(len(set(value)) == len(value))


@dataclass(frozen=True, repr=False)
class EvidenceStamp:
    """Capture claims, not authenticated provenance or historical availability proof."""

    kind: EvidenceKind
    provider: str | None
    reference: str | None
    started_at: datetime
    completed_at: datetime
    artifact_sha256: str | None

    def __post_init__(self):
        check(type(self.kind) is EvidenceKind)
        _optional(self.provider, text)
        _optional(self.reference, lambda v: text(v, maximum=512))
        check(utc_time(self.started_at) <= utc_time(self.completed_at))
        if self.artifact_sha256 is not None:
            check(type(self.artifact_sha256) is str)
            check(re.fullmatch(r"[0-9a-f]{64}", self.artifact_sha256) is not None)


def _stamp(value):
    if value is not None:
        check(type(value) is EvidenceStamp)
        value.__post_init__()


@dataclass(frozen=True, repr=False)
class BrokerCapture:
    observation: Observation
    stamp: EvidenceStamp | None
    complete: bool | None

    def __post_init__(self):
        check(type(self.observation) is Observation)
        self.observation.__post_init__()
        _stamp(self.stamp)
        _optional(self.complete, _bool)


@dataclass(frozen=True, repr=False)
class AssetEvidence:
    symbol: str
    asset_id: str | None
    asset_class: str | None
    currency: str | None
    status: str | None
    tradable: bool | None
    price_increment: Decimal | None
    stamp: EvidenceStamp | None

    def __post_init__(self):
        identifier(self.symbol)
        _optional(self.asset_id, identity)
        for item in (self.asset_class, self.currency, self.status):
            _optional(item, text)
        _optional(self.tradable, _bool)
        _optional(self.price_increment, lambda v: amount(v, positive=True, tick="price"))
        _stamp(self.stamp)


@dataclass(frozen=True, repr=False)
class OrderTermsEvidence:
    """Versioned, request-bound compatibility claim; never asset or Broker authentication."""

    version: int
    account_id: str
    asset_id: str
    client_order_id: str
    symbol: str
    context_sha256: str
    origin: str
    product: str
    currency: str
    lct_enabled: bool
    fx_conversion: bool
    rule_version: str
    applicable_from: datetime
    expires_at: datetime
    stamp: EvidenceStamp

    def __post_init__(self) -> None:
        check(type(self.version) is int and self.version == 1)
        identity(self.account_id)
        identity(self.asset_id)
        identifier(self.client_order_id)
        identifier(self.symbol)
        check(type(self.context_sha256) is str)
        check(re.fullmatch(r"[0-9a-f]{64}", self.context_sha256) is not None)
        for value in (self.origin, self.product, self.currency, self.rule_version):
            text(value)
        _bool(self.lct_enabled)
        _bool(self.fx_conversion)
        check(utc_time(self.applicable_from) < utc_time(self.expires_at))
        check(type(self.stamp) is EvidenceStamp)
        self.stamp.__post_init__()


@dataclass(frozen=True, repr=False)
class QuotationEvidence:
    symbol: str
    bid: Decimal | None
    ask: Decimal | None
    quoted_at: datetime | None
    feed: str | None
    delayed: bool | None
    price_basis: str | None
    stamp: EvidenceStamp | None

    def __post_init__(self):
        identifier(self.symbol)
        for value in (self.bid, self.ask):
            _optional(value, lambda v: amount(v, positive=True, tick="price"))
        _optional(self.quoted_at, utc_time)
        _optional(self.feed, text)
        _optional(self.delayed, _bool)
        _optional(self.price_basis, text)
        _stamp(self.stamp)
        if self.bid is not None and self.ask is not None:
            check(self.bid <= self.ask)


@dataclass(frozen=True, repr=False)
class SessionEvidence:
    """State observed in an explicit clock domain, bounded by its capture interval.

    ACQUISITION_UTC asserts an acquisition-side observation instant, not that a
    vendor clock has been synchronized or that public evidence is authenticated.
    """

    session_date: str
    opens_at: datetime | None
    closes_at: datetime | None
    market_open: bool | None
    stamp: EvidenceStamp | None
    observed_at: datetime | None
    clock_basis: SessionClockBasis | None

    def __post_init__(self):
        check(type(self.session_date) is str)
        check(date.fromisoformat(self.session_date).isoformat() == self.session_date)
        _optional(self.opens_at, utc_time)
        _optional(self.closes_at, utc_time)
        _optional(self.market_open, _bool)
        _optional(self.observed_at, utc_time)
        if self.clock_basis is not None:
            check(type(self.clock_basis) is SessionClockBasis)
        if self.opens_at is not None and self.closes_at is not None:
            check(self.opens_at < self.closes_at)
        _stamp(self.stamp)


@dataclass(frozen=True, repr=False)
class FeeEvidence:
    """An attributed total-charge upper bound, not an observed fee or an assumed zero."""

    total_upper_bound: Decimal | None
    currency: str | None
    semantics: str | None
    stamp: EvidenceStamp | None

    def __post_init__(self):
        _optional(self.total_upper_bound, lambda v: amount(v, tick="cent"))
        _optional(self.currency, text)
        _optional(self.semantics, text)
        _stamp(self.stamp)


@dataclass(frozen=True, repr=False)
class FundsEvidence:
    """Explicit supported spendable cash; never inferred from cash or margin buying power."""

    account_id: str
    spendable_cash: Decimal | None
    currency: str | None
    semantics: str | None
    stamp: EvidenceStamp | None

    def __post_init__(self):
        identity(self.account_id)
        _optional(self.spendable_cash, amount)
        _optional(self.currency, text)
        _optional(self.semantics, text)
        _stamp(self.stamp)


@dataclass(frozen=True, repr=False)
class LocalReadinessEvidence:
    """Explicit inventory claims; no core handle, SQLite reader, importer or state machine."""

    account_id: str
    revision: int
    inventory_complete: bool | None
    recovery_complete: bool | None
    kill_switch_enabled: bool | None
    outstanding_order_ids: tuple[str, ...] | None
    unresolved_order_ids: tuple[str, ...] | None
    reserved_cash: Decimal | None
    reserved_fees: Decimal | None
    reserved_shares: tuple[tuple[str, int], ...] | None
    pending_adjustments: tuple[str, ...] | None
    stamp: EvidenceStamp | None

    def __post_init__(self):
        identity(self.account_id)
        check(type(self.revision) is int and self.revision > 0)
        for value in (self.inventory_complete, self.recovery_complete, self.kill_switch_enabled):
            _optional(value, _bool)
        for value in (
            self.outstanding_order_ids,
            self.unresolved_order_ids,
            self.pending_adjustments,
        ):
            _optional(value, _ids)
        for value in (self.reserved_cash, self.reserved_fees):
            _optional(value, amount)
        if self.reserved_shares is not None:
            check(type(self.reserved_shares) is tuple)
            symbols = []
            for entry in self.reserved_shares:
                check(type(entry) is tuple and len(entry) == 2)
                identifier(entry[0])
                quantity(entry[1])
                symbols.append(entry[0])
            check(len(symbols) == len(set(symbols)))
        _stamp(self.stamp)


@dataclass(frozen=True, repr=False)
class ReadinessEvidence:
    account: BrokerCapture | None
    orders: BrokerCapture | None
    positions: BrokerCapture | None
    asset: AssetEvidence | None
    quotation: QuotationEvidence | None
    session: SessionEvidence | None
    fees: FeeEvidence | None
    funds: FundsEvidence | None
    local: LocalReadinessEvidence | None

    def __post_init__(self):
        for value, cls in (
            (self.account, BrokerCapture),
            (self.orders, BrokerCapture),
            (self.positions, BrokerCapture),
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
class ReadinessRequest:
    expected_account_id: str
    intent: OrderIntent
    order_type: str
    time_in_force: str
    order_class: str
    extended_hours: bool
    deadline: datetime

    def __post_init__(self):
        identity(self.expected_account_id)
        check(type(self.intent) is OrderIntent)
        self.intent.__post_init__()
        self.intent.request.__post_init__()
        for value in (self.order_type, self.time_in_force, self.order_class):
            text(value)
        _bool(self.extended_hours)
        utc_time(self.deadline)


@dataclass(frozen=True, repr=False)
class ReadinessPolicy:
    version: str
    limits: PaperLimits
    cash_budget: Decimal
    max_quote_age: timedelta
    max_collection_span: timedelta
    readiness_ttl: timedelta
    session_buffer: timedelta
    quote_provider: str
    quote_feed: str
    fee_policy_reference: str
    funds_reference: str
    accept_quiescent_non_atomic: bool

    def __post_init__(self):
        identifier(self.version)
        check(type(self.limits) is PaperLimits)
        self.limits.__post_init__()
        amount(self.cash_budget, positive=True)
        for value in (self.max_quote_age, self.max_collection_span, self.readiness_ttl):
            check(type(value) is timedelta and timedelta(0) < value <= self.limits.max_state_age)
        check(
            type(self.session_buffer) is timedelta
            and timedelta(0) <= self.session_buffer < timedelta(hours=1)
        )
        text(self.quote_provider)
        text(self.quote_feed)
        text(self.fee_policy_reference, maximum=512)
        text(self.funds_reference, maximum=512)
        _bool(self.accept_quiescent_non_atomic)


@dataclass(frozen=True)
class ReadinessFinding:
    subject: str
    outcome: ReadinessOutcome
    code: ReadinessCode

    def __post_init__(self):
        identifier(self.subject)
        check(type(self.outcome) is ReadinessOutcome and type(self.code) is ReadinessCode)


@dataclass(frozen=True, repr=False)
class ReadinessReport:
    evaluated_at: datetime | None
    expires_at: datetime | None
    context_fingerprint: str | None
    policy_version: str | None
    evidence_kind: EvidenceKind | None
    findings: tuple[ReadinessFinding, ...]

    def __post_init__(self):
        _optional(self.evaluated_at, utc_time)
        _optional(self.expires_at, utc_time)
        _optional(self.policy_version, identifier)
        if self.context_fingerprint is not None:
            check(re.fullmatch(r"[0-9a-f]{64}", self.context_fingerprint) is not None)
        if self.evidence_kind is not None:
            check(type(self.evidence_kind) is EvidenceKind)
        check(type(self.findings) is tuple)
        for finding in self.findings:
            check(type(finding) is ReadinessFinding)
            finding.__post_init__()

    @property
    def outcome(self) -> ReadinessOutcome:
        for value in (
            ReadinessOutcome.ERROR,
            ReadinessOutcome.BLOCKED,
            ReadinessOutcome.INDETERMINATE,
        ):
            if any(f.outcome is value for f in self.findings):
                return value
        if self.findings and self.expires_at is not None and self.context_fingerprint is not None:
            return ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION
        return ReadinessOutcome.INDETERMINATE

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def atomic(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("readiness reports are not authorization")

    def to_json(self) -> str:
        return json.dumps(
            {
                "schema_version": 1,
                "evaluated_at": self.evaluated_at.isoformat() if self.evaluated_at else None,
                "expires_at": self.expires_at.isoformat() if self.expires_at else None,
                "context_fingerprint": self.context_fingerprint,
                "policy_version": self.policy_version,
                "evidence_kind": self.evidence_kind.value if self.evidence_kind else None,
                "outcome": self.outcome.value,
                "trading_authorized": False,
                "atomic": False,
                "scope": "quiescent_flat_account_single_limit_day_buy",
                "limitations": [
                    "capture_claims_not_authenticated",
                    "non_atomic_observations",
                    "no_dispatch_capability",
                    "no_reservation_or_account_mutation",
                ],
                "findings": [
                    {"subject": f.subject, "outcome": f.outcome.value, "code": f.code.value}
                    for f in self.findings
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
        )
