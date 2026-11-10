"""Versioned synthetic recovery observations, never execution capabilities."""

import hashlib
import json
import posixpath
import re
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from typing import get_type_hints

from alphaforge.paper.alpaca_readonly import MAX_RESPONSE_BYTES
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.models import identifier
from alphaforge.paper.order_http_models import (
    PAPER_ORIGIN,
    HTTPCode,
    HTTPFault,
    HTTPReply,
    Operation,
    OrderHTTPRequest,
    PaperOrder,
)
from alphaforge.paper.readonly_models import OrderView, check, identity, utc_time


class RecoveryOutcome(StrEnum):
    OFFLINE = "OFFLINE"
    OBSERVED_UNVERIFIED = "OBSERVED_UNVERIFIED"
    NOT_FOUND = "NOT_FOUND"
    INCOMPLETE = "INCOMPLETE"
    INVALID = "INVALID"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class RecoveryFinding(StrEnum):
    UNVERIFIED = "synthetic_fields_only"
    MISSING_ACCOUNT = "response_account_id_missing"
    MISSING_REPLY = "synthetic_response_missing"
    NOT_FOUND = "not_found_in_this_get_only"
    BINDING = "context_or_request_mismatch"
    WIRE = "http_query_failed"
    INVALID = "invalid_contract_or_response"
    STALE = "expired_context_or_observation"
    CLOCK = "clock_rollback_or_ambiguity"
    REVOKED = "collector_revoked"
    USED = "collection_already_attempted"


def date(value: datetime) -> datetime:
    # Fixed-offset aware datetimes only: no caller tzinfo callbacks / implicit domain.
    check(type(value) is datetime and type(value.tzinfo) is timezone)
    return utc_time(value)


def digest(value: str) -> None:
    check(type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None)


def _shape(value, cls):
    check(type(value) is cls and set(vars(value)) == {f.name for f in fields(cls)})


def validate_response(value: HTTPReply | HTTPFault) -> None:
    check(type(value) is HTTPReply or type(value) is HTTPFault)
    if type(value) is HTTPReply:
        _shape(value, HTTPReply)
        check(type(value.status) is int and 100 <= value.status <= 599)
        check(type(value.body) is bytes and len(value.body) <= MAX_RESPONSE_BYTES)
    else:
        validate_contract(value, HTTPFault)


@dataclass(frozen=True, repr=False)
class RecoveryLookupContext:
    schema_version: int
    environment: str
    paper_origin: str
    expected_account_id: str
    credential_context_id: str
    credential_epoch: int
    session_id: str
    registered_at: datetime
    expires_at: datetime
    credential_expires_at: datetime
    max_observation_age: timedelta
    max_collection_span: timedelta
    order: PaperOrder
    expected_broker_id: str | None
    local_order_id: str
    database: ExecutionBinding
    owner_id: str
    owner_epoch: int
    journal_sequence: int
    journal_sha256: str
    checkpoint_revision: int
    checkpoint_sha256: str
    account_revision: int

    def __post_init__(self):
        _shape(self, RecoveryLookupContext)
        for at in (self.registered_at, self.expires_at, self.credential_expires_at):
            date(at)
        for name, annotation in get_type_hints(RecoveryLookupContext).items():
            validate_contract(getattr(self, name), annotation)
        check(self.schema_version == 1)
        check(self.environment == "alpaca-paper" and self.paper_origin == PAPER_ORIGIN)
        identity(self.expected_account_id)
        if self.expected_broker_id is not None:
            identity(self.expected_broker_id)
        check(self.expected_account_id == self.order.account_id == self.database.account_id)
        for value in (
            self.credential_context_id,
            self.session_id,
            self.local_order_id,
            self.owner_id,
        ):
            identifier(value)
        check(self.credential_epoch > 0 and self.owner_epoch > 0 and self.account_revision > 0)
        check(self.registered_at < min(self.expires_at, self.credential_expires_at))
        check(self.expires_at - self.registered_at <= timedelta(minutes=5))
        check(
            timedelta(0)
            < self.max_collection_span
            <= self.max_observation_age
            <= timedelta(minutes=5)
        )
        digest(self.journal_sha256)
        digest(self.checkpoint_sha256)
        # Lexical assertion only, never resolve/stat/read the supplied path.
        path = self.database.path
        check(
            path.startswith("/") and not path.startswith("//") and posixpath.normpath(path) == path
        )


@dataclass(frozen=True, repr=False)
class RecoveryGETResponse:
    schema_version: int
    context_sha256: str
    response_id: str
    request: OrderHTTPRequest
    reply: HTTPReply | HTTPFault

    def __post_init__(self):
        _shape(self, RecoveryGETResponse)
        check(type(self.schema_version) is int and self.schema_version == 1)
        digest(self.context_sha256)
        check(type(self.response_id) is str)
        identifier(self.response_id)
        validate_contract(self.request, OrderHTTPRequest)
        check(self.request.operation is Operation.LOOKUP)
        validate_response(self.reply)


@dataclass(frozen=True, repr=False)
class RecoveryLookupReport:
    schema_version: int
    context: RecoveryLookupContext | None
    request: OrderHTTPRequest | None
    outcome: RecoveryOutcome
    findings: tuple[RecoveryFinding, ...]
    response_id: str | None
    response: HTTPReply | HTTPFault | None
    raw_sha256: str | None
    wire_code: HTTPCode | None
    observation: OrderView | None
    started_at: datetime | None
    completed_at: datetime | None
    monotonic_started_ns: int | None
    monotonic_completed_ns: int | None
    expires_at: datetime | None
    collector_instance_id: str | None

    def __post_init__(self):
        validate_report(self)

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def durably_confirmed(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def retry_authorized(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("Recovery GET reports are not execution permits")

    def to_json(self) -> str:
        try:
            validate_report(self)
            outcome = self.outcome.value
            findings = [f.value for f in self.findings]
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
            outcome, findings = "INVALID", [RecoveryFinding.INVALID.value]
        return json.dumps(
            {
                "schema_version": 1,
                "mode": "OFFLINE_SYNTHETIC",
                "outcome": outcome,
                "findings": findings,
                "authenticated": False,
                "durably_confirmed": False,
                "trading_authorized": False,
                "retry_authorized": False,
                "previous_post_disposition": "UNKNOWN",
                "durable_recovery_complete": False,
                "currentness": "NOT_ASSESSED",
            },
            sort_keys=True,
        )


def validate_report(report: RecoveryLookupReport) -> None:
    _shape(report, RecoveryLookupReport)
    for value in (report.started_at, report.completed_at, report.expires_at):
        if value is not None:
            date(value)
    if report.context is not None:
        check(type(report.context) is RecoveryLookupContext)
        report.context.__post_init__()
    if report.observation is not None:
        check(type(report.observation) is OrderView)
        date(report.observation.retrieved_at)
    for name, annotation in get_type_hints(RecoveryLookupReport).items():
        if name != "response":
            validate_contract(getattr(report, name), annotation)
    check(report.schema_version == 1 and report.findings)
    if report.response is not None:
        validate_response(report.response)
    if report.raw_sha256 is not None:
        digest(report.raw_sha256)
    raw = report.response
    check(
        report.raw_sha256
        == (hashlib.sha256(raw.body).hexdigest() if type(raw) is HTTPReply else None)
    )
    if report.context is not None:
        check(report.request == OrderHTTPRequest(Operation.LOOKUP, report.context.order))
    else:
        check(report.request is None and report.observation is None and report.response is None)
    if report.observation is not None:
        c, o = report.context, report.observation
        check(c is not None and o.client_order_id == c.order.client_order_id)
        check(o.asset_id == c.order.asset_id and o.symbol == c.order.intent.request.symbol)
        check(o.side == c.order.intent.request.side.value and o.order_type == "limit")
        check(o.quantity == c.order.intent.request.quantity)
        check(c.expected_broker_id is None or c.expected_broker_id == o.order_id)
    expected_findings = {
        RecoveryOutcome.OFFLINE: (RecoveryFinding.MISSING_REPLY,),
        RecoveryOutcome.OBSERVED_UNVERIFIED: (RecoveryFinding.UNVERIFIED,),
        RecoveryOutcome.NOT_FOUND: (RecoveryFinding.NOT_FOUND,),
        RecoveryOutcome.INCOMPLETE: (
            RecoveryFinding.WIRE,
            RecoveryFinding.MISSING_ACCOUNT,
            RecoveryFinding.MISSING_REPLY,
            RecoveryFinding.CLOCK,
        ),
        RecoveryOutcome.INVALID: (
            RecoveryFinding.INVALID,
            RecoveryFinding.BINDING,
            RecoveryFinding.USED,
        ),
        RecoveryOutcome.EXPIRED: (RecoveryFinding.STALE,),
        RecoveryOutcome.REVOKED: (RecoveryFinding.REVOKED,),
    }
    check(len(report.findings) == 1 and report.findings[0] in expected_findings[report.outcome])
    if report.outcome in (RecoveryOutcome.OBSERVED_UNVERIFIED, RecoveryOutcome.NOT_FOUND):
        check(report.context is not None and report.response is not None)
        check(report.collector_instance_id is not None and report.response_id is not None)
        check(report.started_at <= report.completed_at < report.expires_at)
        check(report.monotonic_started_ns <= report.monotonic_completed_ns)
        check(
            (report.observation is not None)
            == (report.outcome is RecoveryOutcome.OBSERVED_UNVERIFIED)
        )
