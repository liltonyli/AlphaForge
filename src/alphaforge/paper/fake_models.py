"""In-memory synthetic execution evidence. These records authorize no network access."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from alphaforge.backtesting.models import Side
from alphaforge.paper.models import OrderIntent, amount, identifier, quantity, utc
from alphaforge.paper.readonly_models import identity


class FakeCode(StrEnum):
    INVALID = "invalid_synthetic_input"
    AUTHORIZATION = "fake_authorization_denied"
    OWNERSHIP = "simulated_ownership_unresolved"
    RISK = "offline_risk_denied"
    STOPPED = "fake_dispatch_stopped"
    STALE = "fake_evidence_stale"
    CONFLICT = "fake_identity_conflict"
    MALFORMED = "malformed_fake_response"
    UNCERTAIN = "fake_outcome_unknown"
    UNSUPPORTED = "unsupported_fake_lifecycle"
    ACCEPTED = "fake_acknowledged"
    REJECTED = "fake_rejected"
    OBSERVED = "fake_observation"


class FakeError(ValueError):
    def __init__(self, code: FakeCode) -> None:
        self.code = code
        super().__init__(code.value)


def check(condition: bool, code: FakeCode = FakeCode.INVALID) -> None:
    if not condition:
        raise FakeError(code)


class Transmission(StrEnum):
    NOT_SENT = "NOT_SENT"
    POTENTIALLY_SENT = "POTENTIALLY_SENT"
    BROKER_CONFIRMED = "BROKER_CONFIRMED"  # A simulated broker only.


class DispatchOutcome(StrEnum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    UNCERTAIN = "UNCERTAIN"
    MALFORMED = "MALFORMED"
    DENIED = "DENIED"


class Lifecycle(StrEnum):
    OPEN = "OPEN_ACKNOWLEDGED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCEL_PENDING = "CANCEL_PENDING"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    REPLACEMENT = "UNSUPPORTED_REPLACEMENT"
    UNKNOWN = "UNKNOWN"


class FakeClockDomain(StrEnum):
    SHARED = "shared_simulated_utc"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class SessionWindow:
    """Authored regular-session interval, not a verified exchange/broker clock."""

    session_id: str
    opens_at: datetime
    cutoff_at: datetime

    def __post_init__(self) -> None:
        identifier(self.session_id)
        utc(self.opens_at)
        utc(self.cutoff_at)
        check(self.opens_at < self.cutoff_at)


@dataclass(frozen=True, repr=False)
class PreparedOrder:
    order_id: str
    client_order_id: str
    idempotency_key: str
    intent: OrderIntent
    prepared_at: datetime


@dataclass(frozen=True, repr=False)
class OperatorApproval:
    """Explicit synthetic operator input; never an approval for real Paper activity."""

    consent_id: str
    account_id: str
    order_id: str
    intent_digest: str
    policy_version: str
    session_id: str
    expires_at: datetime

    def __post_init__(self) -> None:
        identifier(self.consent_id)
        identity(self.account_id)
        identifier(self.order_id)
        identifier(self.policy_version)
        identifier(self.session_id)
        check(
            type(self.intent_digest) is str
            and len(self.intent_digest) == 64
            and all(c in "0123456789abcdef" for c in self.intent_digest)
        )
        utc(self.expires_at)


@dataclass(frozen=True, repr=False, eq=False)
class FakePermit:
    """Identity-only handle. Public construction creates no registry membership."""


@dataclass(frozen=True)
class Reservation:
    cash: Decimal
    shares: int
    fees: Decimal


@dataclass(frozen=True, repr=False)
class FakeRequest:
    account_id: str
    order: PreparedOrder
    at: datetime


@dataclass(frozen=True, repr=False)
class FakeObservation:
    """Cumulative synthetic facts; SHARED attests the injected simulation clock.

    Datetime timestamps have exact microsecond precision, with no rounding or clock
    skew allowance. Unrelated or coarsened clocks must be marked UNVERIFIED.
    """

    event_id: str
    account_id: str
    client_order_id: str
    broker_order_id: str
    symbol: str
    side: Side
    quantity: int
    limit_price: Decimal
    status: str
    filled_quantity: int
    filled_notional: Decimal | None
    fees: Decimal | None
    occurred_at: datetime
    order_type: str = "limit"
    time_in_force: str = "day"
    extended_hours: bool = False
    cancel_rejected: bool = False
    clock_domain: FakeClockDomain = FakeClockDomain.SHARED

    def __post_init__(self) -> None:
        identifier(self.event_id)
        identity(self.account_id)
        identifier(self.client_order_id)
        identity(self.broker_order_id)
        identifier(self.symbol)
        check(type(self.side) is Side)
        quantity(self.quantity)
        quantity(self.filled_quantity, zero=True)
        check(self.filled_quantity <= self.quantity)
        amount(self.limit_price, positive=True, tick="price")
        check(type(self.status) is str and 0 < len(self.status) <= 64)
        check(self.status.isascii() and self.status.isidentifier())
        if self.filled_notional is not None:
            amount(self.filled_notional)
            check((self.filled_quantity == 0) == (self.filled_notional == 0))
            if self.filled_quantity:
                amount(self.filled_notional, positive=True, tick="price")
        if self.fees is not None:
            amount(self.fees, tick="cent")
        utc(self.occurred_at)
        check(self.order_type == "limit" and self.time_in_force == "day")
        check(self.extended_hours is False and type(self.cancel_rejected) is bool)
        check(type(self.clock_domain) is FakeClockDomain)


@dataclass(frozen=True, repr=False)
class DispatchResult:
    outcome: DispatchOutcome
    transmission: Transmission
    code: FakeCode
    lifecycle: Lifecycle | None
    reservation: Reservation

    @property
    def trading_authorized(self) -> bool:
        return False
