"""Immutable reconciliation evidence and findings; never execution authorization."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.models import BrokerEvent, Holding, OrderRecord, identifier
from alphaforge.paper.readonly_models import (
    AccountView,
    Endpoint,
    Observation,
    OrderView,
    PositionView,
    ReadErrorCode,
    check,
    identity,
    text,
    utc_time,
)


class Outcome(StrEnum):
    MATCHED = "MATCHED"
    MISMATCH = "MISMATCH"
    INDETERMINATE = "INDETERMINATE"
    ERROR = "ERROR"


class Scope(StrEnum):
    IDENTITY = "identity"
    ORDERS = "orders"
    FULL = "full"


class FindingCode(StrEnum):
    CONSISTENT = "consistent_observed_facts"
    CONTRADICTION = "contradictory_observed_facts"
    INVALID = "invalid_input"
    READ_FAILED = "read_failed"
    MISSING = "evidence_missing"
    STALE = "evidence_stale"
    ACCOUNT = "account_identity_mismatch"
    RESTRICTED = "account_restricted"
    NON_ATOMIC = "non_atomic_observations"
    PAGINATION = "pagination_not_confirmed"
    QUERY = "query_scope_not_confirmed"
    BRACKET = "identity_bracket_missing_or_changed"
    BINDING = "explicit_order_binding_missing"
    ABSENT_ORDER = "order_not_observed_in_query"
    EXTRA_ORDER = "unexpected_remote_order"
    NO_ORDERS = "no_comparable_order_facts"
    UNRESOLVED = "local_submission_unresolved"
    RECOVERY = "local_recovery_incomplete"
    LOCAL_EVENT = "local_event_not_consumed"
    HISTORY = "local_execution_history_missing_or_incomplete"
    ADVANCING = "lifecycle_observations_not_aligned"
    REPLACEMENT = "replacement_lineage_not_available"
    UNSUPPORTED_STATE = "lifecycle_semantics_not_supported"
    PRICE = "limit_price_not_in_observation_model"
    AVERAGE = "average_rounding_or_fill_alignment_unverified"
    FEES = "remote_fees_not_observed"
    TIME = "event_clock_or_timestamp_semantics_unverified"
    BALANCE = "cash_buying_power_and_reservations_not_equivalent"
    POSITION_BASIS = "position_semantics_not_compatible"
    POSITION_CHANGE = "position_observations_not_aligned"
    EXTRA_POSITION = "unexpected_remote_position"
    OFFLINE_ORIGIN = "local_state_is_offline_mock"


@dataclass(frozen=True, repr=False)
class OrderBinding:
    """Caller-supplied identity evidence; never infer a broker UUID from a Mock ID."""

    local_order_id: str
    client_order_id: str
    broker_order_id: str | None = None

    def __post_init__(self) -> None:
        identifier(self.local_order_id)
        text(self.client_order_id)
        if self.broker_order_id is not None:
            identity(self.broker_order_id)


@dataclass(frozen=True, repr=False)
class LocalSnapshot:
    account_id: str
    captured_at: datetime
    orders: tuple[OrderRecord, ...]
    bindings: tuple[OrderBinding, ...] = ()
    events: tuple[BrokerEvent, ...] = ()
    recovery_complete: bool = False
    kill_switch: bool = True
    holdings: tuple[Holding, ...] | None = None
    holdings_at: datetime | None = None
    holdings_compatible: bool = False

    def __post_init__(self) -> None:
        identity(self.account_id)
        utc_time(self.captured_at)
        for values, cls in (
            (self.orders, OrderRecord),
            (self.bindings, OrderBinding),
            (self.events, BrokerEvent),
        ):
            check(type(values) is tuple and all(type(v) is cls for v in values))
            for value in values:
                if cls is OrderBinding:
                    value.__post_init__()
                else:
                    loads(dumps(value))  # Revalidate nested existing closed financial constructors.
        for flag in (self.recovery_complete, self.kill_switch, self.holdings_compatible):
            check(type(flag) is bool)
        if self.holdings is not None:
            check(type(self.holdings) is tuple and all(type(v) is Holding for v in self.holdings))
            for holding in self.holdings:
                loads(dumps(holding))
            check(self.holdings_at is not None)
        else:
            check(self.holdings_at is None and not self.holdings_compatible)
        if self.holdings_at is not None:
            check(utc_time(self.holdings_at) <= utc_time(self.captured_at))


@dataclass(frozen=True)
class EndpointFailure:
    endpoint: Endpoint
    code: ReadErrorCode

    def __post_init__(self) -> None:
        check(type(self.endpoint) is Endpoint and type(self.code) is ReadErrorCode)


@dataclass(frozen=True, repr=False)
class RemoteSnapshot:
    """Captured observations, not a client. Completion is an explicit acquisition assertion."""

    account: Observation[AccountView] | None = None
    orders: Observation[OrderView] | None = None
    positions: Observation[PositionView] | None = None
    orders_complete: bool = False
    failures: tuple[EndpointFailure, ...] = ()

    def __post_init__(self) -> None:
        check(type(self.orders_complete) is bool)
        check(
            type(self.failures) is tuple and all(type(v) is EndpointFailure for v in self.failures)
        )
        for failure in self.failures:
            failure.__post_init__()


@dataclass(frozen=True)
class ReconciliationPolicy:
    max_age: timedelta = timedelta(seconds=30)
    scope: Scope = Scope.FULL

    def __post_init__(self) -> None:
        check(
            type(self.max_age) is timedelta and timedelta(0) < self.max_age <= timedelta(minutes=5)
        )
        check(type(self.scope) is Scope)


@dataclass(frozen=True)
class Finding:
    subject: str  # Fixed label or SHA-256 pseudonym; never raw broker/client/account IDs.
    fact: str
    outcome: Outcome
    code: FindingCode

    def __post_init__(self) -> None:
        text(self.subject)
        text(self.fact)
        check(type(self.outcome) is Outcome and type(self.code) is FindingCode)


@dataclass(frozen=True)
class ReconciliationReport:
    evaluated_at: datetime | None
    scope: Scope
    findings: tuple[Finding, ...]
    input_hashes: tuple[str, ...] = field(default=(), repr=False)
    max_age: timedelta | None = None

    def __post_init__(self) -> None:
        if self.evaluated_at is not None:
            utc_time(self.evaluated_at)
        check(type(self.scope) is Scope)
        check(type(self.findings) is tuple and all(type(f) is Finding for f in self.findings))
        check(type(self.input_hashes) is tuple)
        if self.max_age is not None:
            ReconciliationPolicy(max_age=self.max_age, scope=self.scope)
        check(all(type(h) is str and re.fullmatch(r"[0-9a-f]{64}", h) for h in self.input_hashes))

    @property
    def outcome(self) -> Outcome:
        for status in (Outcome.ERROR, Outcome.MISMATCH, Outcome.INDETERMINATE):
            if any(f.outcome is status for f in self.findings):
                return status
        return Outcome.MATCHED if self.findings else Outcome.INDETERMINATE

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def atomic(self) -> bool:
        return False

    @property
    def account_wide_reconciled(self) -> bool:
        return False

    def to_json(self) -> str:
        return json.dumps(
            {
                "schema_version": 1,
                "evaluated_at": self.evaluated_at.isoformat() if self.evaluated_at else None,
                "scope": self.scope.value,
                "max_age_microseconds": (
                    self.max_age // timedelta(microseconds=1) if self.max_age else None
                ),
                "outcome": self.outcome.value,
                "trading_authorized": False,
                "atomic": False,
                "account_wide_reconciled": False,
                "input_hashes": self.input_hashes,
                "findings": [
                    {
                        "subject": f.subject,
                        "fact": f.fact,
                        "outcome": f.outcome.value,
                        "code": f.code.value,
                    }
                    for f in self.findings
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
        )
