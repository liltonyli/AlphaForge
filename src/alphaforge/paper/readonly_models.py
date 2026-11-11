"""Observation-only Alpaca contracts; never inputs to the offline execution core."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException
from enum import StrEnum
from uuid import UUID

from alphaforge.verification.alpaca import Credentials

SYMBOLS = ("SPY", "QQQ", "NVDA", "AMD", "MSFT")
ORDER_TIMESTAMPS = (
    "created_at",
    "submitted_at",
    "updated_at",
    "filled_at",
    "canceled_at",
    "expired_at",
    "failed_at",
    "replaced_at",
)


class ReadErrorCode(StrEnum):
    OFFLINE = "offline"
    CREDENTIALS = "paper_credentials_required"
    CONFIGURATION = "invalid_readonly_configuration"
    FORBIDDEN = "forbidden_request"
    AUTHENTICATION = "authentication_failed"
    AUTHORIZATION = "authorization_failed"
    RATE_LIMIT = "rate_limited"
    SERVER = "server_error"
    HTTP = "http_error"
    REDIRECT = "redirect_rejected"
    TIMEOUT = "timeout"
    TLS = "tls_error"
    CONNECTION = "connection_error"
    JSON = "invalid_json"
    DATA = "invalid_data"
    UNSUPPORTED = "unsupported_observation"
    SENSITIVE = "unsafe_response"
    IDENTITY = "account_identity_mismatch"
    PAGINATION = "incomplete_pagination"
    CLOCK = "invalid_observation_clock"


class ReadOnlyError(ValueError):
    """Fixed diagnostics only. No HTTP bodies, account identifiers or credentials."""

    def __init__(self, code: ReadErrorCode, *, completed_pages: int = 0) -> None:
        self.code = code
        self.completed_pages = completed_pages
        super().__init__(code.value)


def check(condition: bool, code: ReadErrorCode = ReadErrorCode.DATA) -> None:
    if not condition:
        raise ReadOnlyError(code)


def identity(value: object) -> str:
    check(type(value) is str)
    try:
        check(str(UUID(value)) == value)
    except (ValueError, AttributeError):
        raise ReadOnlyError(ReadErrorCode.DATA) from None
    return value


def text(value: object, *, maximum: int = 128) -> str:
    check(type(value) is str and 0 < len(value) <= maximum)
    check(all(33 <= ord(c) <= 126 for c in value))
    return value


def decimal_value(value: object, *, positive: bool = False) -> Decimal:
    """Exact, bounded nonnegative financial observations; never accept binary floats."""
    check(type(value) in (str, Decimal, int))
    encoded = str(value)
    check(len(encoded) <= 80 and re.fullmatch(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", encoded))
    try:
        result = Decimal(encoded)
        check(result.is_finite())
        parts = result.as_tuple()
        check(len(parts.digits) <= 38 and -18 <= parts.exponent <= 18)
        check(result >= 0 and (not positive or result > 0) and result <= Decimal("1e18"))
    except DecimalException:
        raise ReadOnlyError(ReadErrorCode.DATA) from None
    return result


def signed_decimal_value(value: object) -> Decimal:
    """Parse signed Broker amounts exactly, without context-sensitive arithmetic."""
    check(type(value) in (str, Decimal, int))
    encoded = str(value)
    check(len(encoded) <= 80 and re.fullmatch(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", encoded))
    try:
        result = Decimal(encoded)
        check(result.is_finite())
        parts = result.as_tuple()
        check(len(parts.digits) <= 38 and -18 <= parts.exponent <= 18)
        check(Decimal("-1e18") <= result <= Decimal("1e18"))
        check(not (result.is_zero() and parts.sign == 1))
    except DecimalException:
        raise ReadOnlyError(ReadErrorCode.DATA) from None
    return result


def timestamp(value: object) -> datetime:
    check(type(value) is str and len(value) <= 40)
    # Preserve original nanosecond text on orders; datetime is the UTC comparison view.
    check(
        re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?"
            r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
            value,
        )
    )
    try:
        result = datetime.fromisoformat(value)
        check(result.utcoffset() is not None)
        return result.astimezone(UTC)
    except (ValueError, OverflowError):
        raise ReadOnlyError(ReadErrorCode.DATA) from None


def utc_time(value: object) -> datetime:
    check(type(value) is datetime, ReadErrorCode.CLOCK)
    try:
        check(value.utcoffset() is not None, ReadErrorCode.CLOCK)
        return value.astimezone(UTC)
    except (ValueError, OverflowError, NotImplementedError):
        raise ReadOnlyError(ReadErrorCode.CLOCK) from None


def timestamp_ns(value: str | datetime) -> int:
    """Exact epoch nanoseconds for ordering/filtering, including sub-microsecond broker times."""
    parsed = utc_time(value) if type(value) is datetime else timestamp(value)
    delta = parsed - datetime(1970, 1, 1, tzinfo=UTC)
    result = ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds) * 1000
    if type(value) is str:
        fraction = re.search(r"\.(\d+)", value)
        if fraction:
            result += int(fraction[1].ljust(9, "0")) % 1000
    return result


class Endpoint(StrEnum):
    ACCOUNT = "/v2/account"
    ACTIVITIES = "/v2/account/activities"
    ORDERS = "/v2/orders"
    POSITIONS = "/v2/positions"


class OrderSelection(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    ALL = "all"


class RemoteOrderStatus(StrEnum):
    NEW = "new"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    DONE_FOR_DAY = "done_for_day"
    CANCELED = "canceled"
    EXPIRED = "expired"
    REPLACED = "replaced"
    PENDING_CANCEL = "pending_cancel"
    PENDING_REPLACE = "pending_replace"
    ACCEPTED = "accepted"
    PENDING_NEW = "pending_new"
    ACCEPTED_FOR_BIDDING = "accepted_for_bidding"
    STOPPED = "stopped"
    REJECTED = "rejected"
    SUSPENDED = "suspended"
    CALCULATED = "calculated"
    HELD = "held"


# A populated event timestamp must agree with the observed lifecycle status.
# Nullable fields remain nullable; absence of a timestamp does not invent an event.
# CALCULATED is documented as either filled or done-for-day pending settlement.
STATUS_TIMESTAMP_FIELDS: dict[RemoteOrderStatus, frozenset[str]] = {
    **{
        status: frozenset()
        for status in (
            RemoteOrderStatus.NEW,
            RemoteOrderStatus.PARTIALLY_FILLED,
            RemoteOrderStatus.DONE_FOR_DAY,
            RemoteOrderStatus.PENDING_CANCEL,
            RemoteOrderStatus.PENDING_REPLACE,
            RemoteOrderStatus.ACCEPTED,
            RemoteOrderStatus.PENDING_NEW,
            RemoteOrderStatus.ACCEPTED_FOR_BIDDING,
            RemoteOrderStatus.STOPPED,
            RemoteOrderStatus.SUSPENDED,
            RemoteOrderStatus.HELD,
        )
    },
    RemoteOrderStatus.FILLED: frozenset({"filled_at"}),
    RemoteOrderStatus.CANCELED: frozenset({"canceled_at"}),
    RemoteOrderStatus.EXPIRED: frozenset({"expired_at"}),
    RemoteOrderStatus.REPLACED: frozenset({"replaced_at"}),
    RemoteOrderStatus.REJECTED: frozenset({"failed_at"}),
    RemoteOrderStatus.CALCULATED: frozenset({"filled_at"}),
}


@dataclass(frozen=True)
class PaperReadConfig:
    enabled: bool = False
    credentials: Credentials | None = field(default=None, repr=False)
    account_id: str | None = field(default=None, repr=False)
    connect_timeout: float = 3.0
    read_timeout: float = 10.0
    page_size: int = 500
    max_pages: int = 10

    def __post_init__(self) -> None:
        check(type(self.enabled) is bool, ReadErrorCode.CONFIGURATION)
        for value in (self.connect_timeout, self.read_timeout):
            check(type(value) in (int, float) and 0 < value <= 60, ReadErrorCode.CONFIGURATION)
        check(
            type(self.page_size) is int and 1 <= self.page_size <= 500, ReadErrorCode.CONFIGURATION
        )
        check(
            type(self.max_pages) is int and 1 <= self.max_pages <= 100, ReadErrorCode.CONFIGURATION
        )
        if self.credentials is not None:
            check(type(self.credentials) is Credentials, ReadErrorCode.CONFIGURATION)
        if self.account_id is not None:
            identity(self.account_id)


@dataclass(frozen=True)
class PaperDiscoveryConfig:
    """Explicit account-number trust input, usable only for a single account GET."""

    enabled: bool = False
    credentials: Credentials | None = field(default=None, repr=False)
    expected_account_number: str | None = field(default=None, repr=False)
    connect_timeout: float = 3.0
    read_timeout: float = 10.0

    def __post_init__(self) -> None:
        PaperReadConfig(
            enabled=self.enabled,
            credentials=self.credentials,
            connect_timeout=self.connect_timeout,
            read_timeout=self.read_timeout,
        )
        if self.expected_account_number is not None:
            account_number(self.expected_account_number)


def account_number(value: object) -> str:
    """Conservative supported subset, not a claim about every broker numbering scheme."""
    check(type(value) is str and re.fullmatch(r"[A-Za-z0-9]{1,32}", value))
    return value


@dataclass(frozen=True)
class OrdersQuery:
    status: OrderSelection = OrderSelection.ALL
    symbols: tuple[str, ...] = ()
    side: str | None = None
    after: datetime | None = None  # Exclusive; locally filtered after exhaustive ID pagination.
    until: datetime | None = None

    def __post_init__(self) -> None:
        check(type(self.status) is OrderSelection, ReadErrorCode.CONFIGURATION)
        check(type(self.symbols) is tuple and all(type(s) is str for s in self.symbols))
        check(len(set(self.symbols)) == len(self.symbols))
        check(all(s in SYMBOLS for s in self.symbols), ReadErrorCode.UNSUPPORTED)
        check(self.side in (None, "buy", "sell"), ReadErrorCode.CONFIGURATION)
        for bound in (self.after, self.until):
            if bound is not None:
                utc_time(bound)
        check(self.after is None or self.until is None or self.after < self.until)


@dataclass(frozen=True)
class ReadRequest:
    endpoint: Endpoint
    query: OrdersQuery | None = None
    cursor: str | None = field(default=None, repr=False)
    limit: int = 500
    method: str = "GET"
    activity_after: datetime | None = None
    activity_until: datetime | None = None

    def __post_init__(self) -> None:
        check(type(self.endpoint) is Endpoint and self.method == "GET", ReadErrorCode.FORBIDDEN)
        check(type(self.limit) is int and 1 <= self.limit <= 500, ReadErrorCode.FORBIDDEN)
        if self.endpoint is Endpoint.ACTIVITIES:
            check(
                self.query is None
                and self.activity_after is not None
                and self.activity_until is not None,
                ReadErrorCode.FORBIDDEN,
            )
            check(self.limit <= 100, ReadErrorCode.FORBIDDEN)
            check(
                utc_time(self.activity_after) < utc_time(self.activity_until),
                ReadErrorCode.FORBIDDEN,
            )
            if self.cursor is not None:
                text(self.cursor, maximum=128)
                check(re.fullmatch(r"[A-Za-z0-9:_-]+", self.cursor) is not None)
        elif self.endpoint is Endpoint.ORDERS:
            check(
                self.activity_after is None and self.activity_until is None, ReadErrorCode.FORBIDDEN
            )
            check(type(self.query) is OrdersQuery, ReadErrorCode.FORBIDDEN)
            if self.cursor is not None:
                identity(self.cursor)
        else:
            check(
                self.query is None
                and self.cursor is None
                and self.activity_after is None
                and self.activity_until is None,
                ReadErrorCode.FORBIDDEN,
            )

    def parameters(self) -> dict[str, str]:
        if self.endpoint is Endpoint.ACTIVITIES:
            result = {
                "after": utc_time(self.activity_after).isoformat().replace("+00:00", "Z"),
                "until": utc_time(self.activity_until).isoformat().replace("+00:00", "Z"),
                "direction": "desc",
                "page_size": str(self.limit),
            }
            if self.cursor is not None:
                result["page_token"] = self.cursor
            return result
        if self.endpoint is not Endpoint.ORDERS:
            return {}
        result = {
            "status": self.query.status.value,
            "limit": str(self.limit),
            "direction": "asc",
            "nested": "false",
        }
        if self.query.symbols:
            result["symbols"] = ",".join(self.query.symbols)
        if self.query.side:
            result["side"] = self.query.side
        if self.cursor:
            result["after_order_id"] = self.cursor
        return result


@dataclass(frozen=True, repr=False)
class AccountView:
    account_id: str
    status: str
    currency: str
    cash: Decimal
    buying_power: Decimal
    trading_blocked: bool
    transfers_blocked: bool
    account_blocked: bool
    trade_suspended_by_user: bool
    retrieved_at: datetime
    pending_transfer_in: Decimal | None = None
    pending_transfer_out: Decimal | None = None
    accrued_fees: Decimal | None = None
    pending_reg_taf_fees: Decimal | None = None
    intraday_adjustments: Decimal | None = None
    non_marginable_buying_power: Decimal | None = None
    multiplier: Decimal | None = None

    def __post_init__(self) -> None:
        identity(self.account_id)
        text(self.status)
        check(self.currency == "USD", ReadErrorCode.UNSUPPORTED)
        check(type(self.cash) is Decimal and type(self.buying_power) is Decimal)
        decimal_value(self.cash)
        decimal_value(self.buying_power)
        check(
            all(
                type(v) is bool
                for v in (
                    self.trading_blocked,
                    self.transfers_blocked,
                    self.account_blocked,
                    self.trade_suspended_by_user,
                )
            )
        )
        utc_time(self.retrieved_at)
        for value in (
            self.pending_transfer_in,
            self.pending_transfer_out,
            self.accrued_fees,
            self.pending_reg_taf_fees,
            self.non_marginable_buying_power,
        ):
            if value is not None:
                check(type(value) is Decimal)
                decimal_value(value)
                check(value >= 0)
        if self.intraday_adjustments is not None:
            check(type(self.intraday_adjustments) is Decimal)
            signed_decimal_value(self.intraday_adjustments)
        for value in (self.multiplier,):
            if value is not None:
                check(type(value) is Decimal)
                decimal_value(value)
        if self.multiplier is not None:
            check(self.multiplier in (Decimal(1), Decimal(2), Decimal(4)))

    @property
    def restricted(self) -> bool:
        return self.status != "ACTIVE" or any(
            (self.trading_blocked, self.account_blocked, self.trade_suspended_by_user)
        )


@dataclass(frozen=True, repr=False)
class ActivityView:
    """A historical activity, never proof of pending-liability completeness."""

    activity_id: str
    activity_type: str
    net_amount: Decimal | None
    transaction_time: datetime | None
    activity_date: str | None
    retrieved_at: datetime
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        text(self.activity_id, maximum=128)
        check(re.fullmatch(r"[A-Za-z0-9:_-]+", self.activity_id) is not None)
        text(self.activity_type, maximum=32)
        if self.net_amount is not None:
            check(type(self.net_amount) is Decimal)
            signed_decimal_value(self.net_amount)
        if self.transaction_time is not None:
            utc_time(self.transaction_time)
        if self.activity_date is not None:
            check(type(self.activity_date) is str)
            if len(self.activity_date) == 10:
                check(date.fromisoformat(self.activity_date).isoformat() == self.activity_date)
            else:
                timestamp(self.activity_date)
        check((self.transaction_time is None) != (self.activity_date is None))
        utc_time(self.retrieved_at)
        if self.created_at is not None:
            utc_time(self.created_at)


@dataclass(frozen=True, repr=False)
class OrderView:
    order_id: str
    client_order_id: str
    asset_id: str
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    filled_quantity: Decimal
    status: RemoteOrderStatus
    timestamps: tuple[tuple[str, str | None], ...]
    retrieved_at: datetime
    filled_average_price: Decimal | None = None

    def __post_init__(self) -> None:
        identity(self.order_id)
        identity(self.asset_id)
        text(self.client_order_id)
        check(self.symbol in SYMBOLS and self.side in ("buy", "sell"))
        check(self.order_type in ("market", "limit", "stop", "stop_limit", "trailing_stop"))
        check(type(self.quantity) is Decimal and type(self.filled_quantity) is Decimal)
        decimal_value(self.quantity, positive=True)
        decimal_value(self.filled_quantity)
        check(self.filled_quantity <= self.quantity and type(self.status) is RemoteOrderStatus)
        check(self.status is not RemoteOrderStatus.FILLED or self.filled_quantity == self.quantity)
        check(
            self.filled_quantity < self.quantity
            or self.status in (RemoteOrderStatus.FILLED, RemoteOrderStatus.CALCULATED)
        )
        check(
            self.status is not RemoteOrderStatus.PARTIALLY_FILLED
            or 0 < self.filled_quantity < self.quantity
        )
        check(
            self.status
            not in (
                RemoteOrderStatus.NEW,
                RemoteOrderStatus.ACCEPTED,
                RemoteOrderStatus.PENDING_NEW,
            )
            or self.filled_quantity == 0
        )
        if self.filled_quantity > 0:
            check(type(self.filled_average_price) is Decimal)
            decimal_value(self.filled_average_price, positive=True)
        else:
            if self.filled_average_price is not None:
                check(type(self.filled_average_price) is Decimal)
                decimal_value(self.filled_average_price)
                check(self.filled_average_price == 0)
        check(type(self.timestamps) is tuple and len(self.timestamps) == 8)
        check(tuple(name for name, _ in self.timestamps) == ORDER_TIMESTAMPS)
        dates = {
            name: timestamp_ns(value) if value is not None else None
            for name, value in self.timestamps
        }
        check(dates["filled_at"] is None or self.filled_quantity == self.quantity)
        check(all(dates[name] is not None for name in ORDER_TIMESTAMPS[:3]))
        check(
            dates["created_at"]
            <= dates["submitted_at"]
            <= dates["updated_at"]
            <= timestamp_ns(self.retrieved_at)
        )
        allowed_times = STATUS_TIMESTAMP_FIELDS.get(self.status)
        check(allowed_times is not None, ReadErrorCode.UNSUPPORTED)
        for name in ORDER_TIMESTAMPS[3:]:
            if dates[name] is not None:
                check(name in allowed_times)
                check(dates["submitted_at"] <= dates[name] <= dates["updated_at"])
        utc_time(self.retrieved_at)

    @property
    def submitted_at(self) -> datetime:
        return timestamp(dict(self.timestamps)["submitted_at"])

    @property
    def submitted_ns(self) -> int:
        return timestamp_ns(dict(self.timestamps)["submitted_at"])


@dataclass(frozen=True, repr=False)
class PositionView:
    asset_id: str
    symbol: str
    quantity: Decimal
    average_entry_price: Decimal
    market_value: Decimal
    retrieved_at: datetime

    def __post_init__(self) -> None:
        identity(self.asset_id)
        check(self.symbol in SYMBOLS, ReadErrorCode.UNSUPPORTED)
        for value in (self.quantity, self.average_entry_price, self.market_value):
            check(type(value) is Decimal)
            decimal_value(value, positive=True)
        utc_time(self.retrieved_at)


@dataclass(frozen=True, repr=False)
class Observation[T]:
    records: tuple[T, ...]
    account_id: str
    endpoint: Endpoint
    started_at: datetime
    completed_at: datetime
    page_hashes: tuple[str, ...]
    query: OrdersQuery | None = None
    identity_hashes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        identity(self.account_id)
        check(type(self.endpoint) is Endpoint and type(self.records) is tuple)
        check(utc_time(self.started_at) <= utc_time(self.completed_at), ReadErrorCode.CLOCK)
        check(type(self.page_hashes) is tuple and len(self.page_hashes) > 0)
        check(type(self.identity_hashes) is tuple)
        check(
            all(
                type(h) is str and re.fullmatch(r"[0-9a-f]{64}", h)
                for h in (*self.page_hashes, *self.identity_hashes)
            )
        )

    @property
    def pagination_exhausted(self) -> bool:
        """API traversal completed; neither atomicity nor market truth is certified."""
        return True

    @property
    def reconciled(self) -> bool:
        return False

    @property
    def atomic(self) -> bool:
        return False
