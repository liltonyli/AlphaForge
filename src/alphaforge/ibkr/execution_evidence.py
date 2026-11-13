"""Bounded offline IBKR claims. Source labels never authenticate their contents.

No SDK, acquisition, storage, permit or execution integration. None means unknown,
including for zero balances, restrictions, coverage and reservations. Native USD
summary tags retain their meaning; neither cash nor buying power is settled cash.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from alphaforge.paper.financial_evidence import FeeCategory
from alphaforge.paper.models import OrderIntent

SCHEMA_VERSION = 1


class SourceKind(StrEnum):
    BROKER_OBSERVED = "BROKER_OBSERVED"
    OPERATOR_ATTESTED = "OPERATOR_ATTESTED"
    LOCAL_PERSISTED = "LOCAL_PERSISTED"
    SYNTHETIC = "SYNTHETIC"
    UNSUPPORTED = "UNSUPPORTED"


class Environment(StrEnum):
    PAPER = "PAPER"
    LIVE = "LIVE"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, repr=False)
class Binding:
    account: str
    session: str
    client_id: int
    owner: str
    owner_epoch: int
    lease_epoch: str
    database: str
    database_revision: int
    policy_version: str


@dataclass(frozen=True, repr=False)
class Provenance:
    schema_version: int
    evidence_id: str
    kind: SourceKind
    binding: Binding
    source_reference: str
    source_sha256: str
    sdk_version: str
    started_at: datetime
    completed_at: datetime
    expires_at: datetime


@dataclass(frozen=True, repr=False)
class SessionAttestation:
    provenance: Provenance
    environment: Environment
    account_confirmed: bool | None
    automatic_binding_disabled: bool | None


@dataclass(frozen=True, repr=False)
class AccountIdentity:
    """Observed account/session equality, not authenticated Paper identity."""

    provenance: Provenance
    managed_accounts: tuple[str, ...]
    account: str


@dataclass(frozen=True, repr=False)
class AccountEligibility:
    provenance: Provenance
    currency: str
    restrictions_complete: bool | None
    trading_allowed: bool | None
    account_restricted: bool | None
    borrowing_disabled: bool | None
    borrowed_cash: Decimal | None


@dataclass(frozen=True, repr=False)
class NativeContract:
    con_id: int
    symbol: str
    security_type: str
    currency: str
    exchange: str
    primary_exchange: str
    multiplier: str


@dataclass(frozen=True, repr=False)
class ContractEvidence:
    provenance: Provenance
    contract: NativeContract
    eligible: bool | None
    minimum_tick: Decimal | None


@dataclass(frozen=True, repr=False)
class NativeAmount:
    tag: str
    currency: str
    value: Decimal | None


@dataclass(frozen=True, repr=False)
class FinancialObservation:
    provenance: Provenance
    complete: bool | None
    cash: NativeAmount
    buying_power: NativeAmount
    equity: NativeAmount


@dataclass(frozen=True, repr=False)
class OutstandingOrder:
    """Existing obligations block this profile; they are never netted away."""

    client_id: int
    order_id: int
    perm_id: int | None
    contract: NativeContract
    remaining_shares: Decimal | None
    cash_obligation: Decimal | None
    fee_obligation: Decimal | None


@dataclass(frozen=True, repr=False)
class OutstandingOrders:
    provenance: Provenance
    all_clients_and_accounts_covered: bool | None
    end_observed: bool | None
    unresolved: bool | None
    orders: tuple[OutstandingOrder, ...]


@dataclass(frozen=True, repr=False)
class LocalReservations:
    provenance: Provenance
    complete: bool | None
    recovery_complete: bool | None
    unresolved: bool | None
    cash: Decimal | None
    fees: Decimal | None
    share_contract: NativeContract
    shares: Decimal | None
    other_share_reservations_present: bool | None


@dataclass(frozen=True, repr=False)
class LiabilityCoverage:
    provenance: Provenance
    complete: bool | None
    covered_from: datetime
    covered_through: datetime
    unresolved: bool | None
    pending_transfers: Decimal | None
    gross_adjustments: Decimal | None
    order_obligations: Decimal | None
    existing_fees: Decimal | None
    other_liabilities: Decimal | None


@dataclass(frozen=True, repr=False)
class FeeBound:
    category: FeeCategory
    upper_bound: Decimal | None
    applicability: str


@dataclass(frozen=True, repr=False)
class FeeCoverage:
    """Claimed total candidate bounds, including every possible partial fill.

    No fee schedule is supplied or authenticated here. Nonzero constants and
    documented zeros are equally caller claims. Per-fill estimates alone cannot
    satisfy all_fills_covered. Existing liabilities belong to LiabilityCoverage.
    """

    provenance: Provenance
    context_sha256: str
    schedule: str
    currency: str
    complete: bool | None
    all_fills_covered: bool | None
    bounds: tuple[FeeBound, ...]


@dataclass(frozen=True, repr=False)
class PositionOwnership:
    provenance: Provenance
    contract: NativeContract
    all_positions_covered: bool | None
    end_observed: bool | None
    ownership_supported: bool | None
    quantity: Decimal | None
    unreserved_shares: Decimal | None
    other_positions_present: bool | None


@dataclass(frozen=True, repr=False)
class Quotation:
    provenance: Provenance
    contract: NativeContract
    bid: Decimal | None
    ask: Decimal | None
    event_at: datetime
    non_delayed: bool | None
    regular_session: bool | None


@dataclass(frozen=True, repr=False)
class Candidate:
    schema_version: int
    binding: Binding
    contract: NativeContract
    intent: OrderIntent
    order_type: str
    time_in_force: str
    outside_rth: bool


@dataclass(frozen=True, repr=False)
class ExecutionEvidence:
    schema_version: int
    session: SessionAttestation | None
    identity: AccountIdentity | None
    eligibility: AccountEligibility | None
    contract: ContractEvidence | None
    financial: FinancialObservation | None
    orders: OutstandingOrders | None
    local: LocalReservations | None
    liabilities: LiabilityCoverage | None
    fees: FeeCoverage | None
    position: PositionOwnership | None
    quotation: Quotation | None
