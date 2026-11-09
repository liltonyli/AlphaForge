"""Paper wire contracts only: no permits, financial ledger or execution lifecycle."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from urllib.parse import urlencode

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.models import OrderIntent, identifier
from alphaforge.paper.readonly_models import OrderView, identity, utc_time
from alphaforge.verification.alpaca import Credentials

PAPER_ORIGIN = "https://paper-api.alpaca.markets"


class HTTPCode(StrEnum):
    DISABLED = "network_mode_disabled"
    INVALID = "invalid_wire_contract"
    DUPLICATE = "client_order_id_already_attempted"
    CONFLICT = "conflicting_order_identity_or_payload"
    TIMEOUT = "timeout"
    CONNECTION = "connection_lost"
    TLS = "tls_error"
    MALFORMED = "malformed_or_unsafe_response"
    REDIRECT = "redirect_rejected"
    AUTHENTICATION = "authentication_failed"
    AUTHORIZATION = "http_forbidden"
    RATE_LIMIT = "rate_limited"
    SERVER = "server_error"
    HTTP = "unexpected_http_status"
    NOT_FOUND = "not_found_in_this_query"
    STALE = "stale_or_ambiguous_observation_time"
    UNSUPPORTED = "unsupported_broker_status_or_contract"
    OBSERVED = "validated_order_fields_only"
    REJECTED = "broker_order_status_rejected"


class HTTPOutcome(StrEnum):
    DISABLED = "DISABLED"
    BLOCKED = "BLOCKED"
    ACCEPTED = "ACCEPTED"
    OBSERVED = "OBSERVED"
    REJECTED = "REJECTED"
    TIMEOUT = "TIMEOUT"
    CONNECTION_LOST = "CONNECTION_LOST"
    MALFORMED = "MALFORMED"
    UNCERTAIN = "UNCERTAIN"
    NOT_FOUND = "NOT_FOUND"


class HTTPDisposition(StrEnum):
    """Wire progress, deliberately distinct from durable Transmission confirmation."""

    NOT_SENT = "NOT_SENT"
    POTENTIALLY_SENT = "POTENTIALLY_SENT"
    RESPONSE_RECEIVED = "RESPONSE_RECEIVED"


class Operation(StrEnum):
    SUBMIT = "submit_limit_day"
    LOOKUP = "lookup_client_order_id"


class OrderHTTPError(ValueError):
    def __init__(self, code: HTTPCode):
        self.code = code
        super().__init__(code.value)


def require(condition: bool, code: HTTPCode = HTTPCode.INVALID) -> None:
    if not condition:
        raise OrderHTTPError(code)


@dataclass(frozen=True, repr=False)
class PaperOrder:
    """Expected fields supplied by a future coordinator; constructing this is no consent."""

    account_id: str
    asset_id: str
    client_order_id: str
    intent: OrderIntent

    @decimal_math
    def __post_init__(self) -> None:
        identity(self.account_id)
        identity(self.asset_id)
        identifier(
            self.client_order_id
        )  # Project's deliberate 64-character subset of vendor <=128.
        require(type(self.intent) is OrderIntent)
        self.intent.__post_init__()
        self.intent.request.__post_init__()
        require(self.intent.request.side is Side.BUY)
        price = self.intent.limit_price
        increment = Decimal(".01") if price >= 1 else Decimal(".0001")
        require(price % increment == 0)  # Reject; never round executable prices.


@dataclass(frozen=True, repr=False)
class OrderHTTPRequest:
    operation: Operation
    order: PaperOrder
    origin: str = PAPER_ORIGIN

    def __post_init__(self) -> None:
        require(type(self.operation) is Operation and type(self.order) is PaperOrder)
        self.order.__post_init__()
        require(self.origin == PAPER_ORIGIN)

    @property
    def method(self) -> str:
        return "POST" if self.operation is Operation.SUBMIT else "GET"

    @property
    def target(self) -> str:
        if self.operation is Operation.SUBMIT:
            return "/v2/orders"
        return "/v2/orders:by_client_order_id?" + urlencode(
            {"client_order_id": self.order.client_order_id}
        )

    @property
    def body(self) -> bytes | None:
        if self.operation is Operation.LOOKUP:
            return None
        intent = self.order.intent
        return json.dumps(
            {
                "client_order_id": self.order.client_order_id,
                "symbol": intent.request.symbol,
                "side": "buy",
                "qty": str(intent.request.quantity),
                "type": "limit",
                "limit_price": format(intent.limit_price, "f"),
                "time_in_force": "day",
                "order_class": "simple",
                "extended_hours": False,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")


@dataclass(frozen=True, repr=False)
class OrderHTTPConfig:
    account_id: str
    max_observation_age: timedelta
    max_collection_span: timedelta
    credentials: Credentials | None = (
        None  # Explicit provision only; never load from the environment.
    )
    connect_timeout: float = 5.0
    read_timeout: float = 10.0

    def __post_init__(self) -> None:
        identity(self.account_id)
        for value in (self.max_observation_age, self.max_collection_span):
            require(type(value) is timedelta and timedelta(0) < value <= timedelta(minutes=5))
        require(self.credentials is None or type(self.credentials) is Credentials)
        if self.credentials is not None:
            self.credentials.__post_init__()
        for value in (self.connect_timeout, self.read_timeout):
            require(type(value) in (int, float) and 0 < value <= 30)


@dataclass(frozen=True, repr=False)
class HTTPReply:
    status: int
    body: bytes


@dataclass(frozen=True, repr=False)
class HTTPFault:
    code: HTTPCode
    potentially_sent: bool

    def __post_init__(self) -> None:
        require(
            type(self.code) is HTTPCode
            and self.code in (HTTPCode.TIMEOUT, HTTPCode.CONNECTION, HTTPCode.TLS)
        )
        require(type(self.potentially_sent) is bool)


@dataclass(frozen=True, repr=False)
class OrderHTTPEvidence:
    """Validated scoped observation, not an authenticated account or durable acknowledgement."""

    order: OrderView
    expected_account_id: str
    started_at: datetime
    completed_at: datetime
    raw_sha256: str
    normalized_sha256: str
    simulation_only: bool = True


@dataclass(frozen=True, repr=False)
class OrderHTTPResult:
    operation: Operation
    outcome: HTTPOutcome
    code: HTTPCode
    disposition: HTTPDisposition
    status: int | None = None
    evidence: OrderHTTPEvidence | None = None

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def durably_confirmed(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("HTTP results are not execution permits")

    def to_json(self) -> str:
        return json.dumps(
            {
                "simulation_only": True,
                "operation": self.operation.value,
                "disposition_scope": "this_http_request_only",
                "outcome": self.outcome.value,
                "code": self.code.value,
                "disposition": self.disposition.value,
                "http_status": self.status,
                "order_fields_validated": self.evidence is not None,
                "account_identity_verified": False,
                "trading_authorized": False,
                "durably_confirmed": False,
            },
            sort_keys=True,
        )


def observation_time(value: datetime) -> datetime:
    return utc_time(value)
