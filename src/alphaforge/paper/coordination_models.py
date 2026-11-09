"""Offline single-order evidence bindings, never broker execution capabilities."""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from alphaforge.backtesting.models import Side
from alphaforge.paper.fake_models import (
    DispatchResult,
    FakeCode,
    FakePermit,
    PreparedOrder,
    Reservation,
    Transmission,
    check,
)
from alphaforge.paper.models import PaperLimits, amount, identifier, utc
from alphaforge.paper.readonly_models import identity


class CoordinationOutcome(StrEnum):
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    INDETERMINATE = "INDETERMINATE"
    ERROR = "ERROR"


def digest(value):
    check(type(value) is str and len(value) == 64)
    check(all(c in "0123456789abcdef" for c in value))


@dataclass(frozen=True, repr=False)
class CoordinationBinding:
    account_id: str
    database_id: str
    prepared_owner: str
    prepared_epoch: int
    session_id: str
    order: PreparedOrder
    order_type: str
    time_in_force: str
    readiness_fingerprint: str
    policy_fingerprint: str
    policy_version: str
    readiness_expires_at: datetime
    deadline: datetime
    limits: PaperLimits
    cash_budget: Decimal
    fee_upper_bound: Decimal

    def __post_init__(self):
        identity(self.account_id)
        for value in (self.database_id, self.prepared_owner, self.session_id, self.policy_version):
            identifier(value)
        check(type(self.prepared_epoch) is int and self.prepared_epoch > 0)
        check(type(self.order) is PreparedOrder)
        for value in (self.order.order_id, self.order.client_order_id, self.order.idempotency_key):
            identifier(value)
        self.order.intent.__post_init__()
        self.order.intent.request.__post_init__()
        check(self.order.intent.request.side is Side.BUY)
        check(self.order_type == "limit" and self.time_in_force == "day")
        for value in (self.readiness_fingerprint, self.policy_fingerprint):
            digest(value)
        for value in (self.order.prepared_at, self.readiness_expires_at, self.deadline):
            utc(value)
        check(self.order.prepared_at < self.readiness_expires_at <= self.deadline)
        check(type(self.limits) is PaperLimits)
        self.limits.__post_init__()
        amount(self.cash_budget, positive=True)
        amount(self.fee_upper_bound, tick="cent")

    @property
    def fingerprint(self) -> str:
        from alphaforge.paper.reconciliation import _hash

        return _hash(("offline-coordination-binding-v1", self))

    @property
    def payload_fingerprint(self) -> str:
        from alphaforge.paper.reconciliation import _hash

        return _hash(
            (
                "offline-limit-day-payload-v1",
                self.order.intent,
                self.order_type,
                self.time_in_force,
                "simple",
                False,
            )
        )


@dataclass(frozen=True, repr=False)
class CoordinationApproval:
    """Explicit synthetic consent. A public instance alone is not a permit."""

    operator_id: str
    nonce: str
    binding_fingerprint: str
    owner_epoch: int
    issued_at: datetime
    expires_at: datetime
    scope: str  # Only offline_single_limit_day_buy; no Paper HTTP capability.

    def __post_init__(self):
        identifier(self.operator_id)
        identifier(self.nonce)
        digest(self.binding_fingerprint)
        check(type(self.owner_epoch) is int and self.owner_epoch > 0)
        utc(self.issued_at)
        utc(self.expires_at)
        check(self.issued_at < self.expires_at)
        check(self.scope == "offline_single_limit_day_buy")


@dataclass(frozen=True, repr=False)
class CoordinationReport:
    outcome: CoordinationOutcome
    code: FakeCode
    prepared: bool | None
    permit_issued_in_process: bool
    transmission: Transmission
    transport_reached: bool | None
    reservation: Reservation | None
    result: DispatchResult | None
    recovery_required: bool
    kill_switch: bool
    evidence_quarantined: bool
    binding_fingerprint: str | None

    @property
    def trading_authorized(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("coordination reports are not permits")

    def to_json(self) -> str:
        return json.dumps(
            {
                "schema_version": 1,
                "simulation_only": True,
                "trading_authorized": False,
                "outcome": self.outcome.value,
                "code": self.code.value,
                "prepared": self.prepared,
                "permit_issued_in_process": self.permit_issued_in_process,
                "transmission": self.transmission.value,
                "transport_reached": self.transport_reached,
                "reservation": None
                if self.reservation is None
                else {
                    "cash": str(self.reservation.cash),
                    "fees": str(self.reservation.fees),
                    "shares": self.reservation.shares,
                },
                "broker_outcome": self.result.outcome.value if self.result else None,
                "lifecycle": self.result.lifecycle.value
                if self.result and self.result.lifecycle
                else None,
                "recovery_required": self.recovery_required,
                "kill_switch": self.kill_switch,
                "evidence_quarantined": self.evidence_quarantined,
                "binding_fingerprint": self.binding_fingerprint,
            },
            sort_keys=True,
        )


@dataclass(frozen=True, repr=False)
class PreparationResult:
    binding: CoordinationBinding | None
    report: CoordinationReport


@dataclass(frozen=True, repr=False)
class AuthorizationResult:
    permit: FakePermit | None
    report: CoordinationReport
