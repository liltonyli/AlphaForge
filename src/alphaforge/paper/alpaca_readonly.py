"""Fixed-origin GET observations. No execution interface, implicit credentials or IO on import."""

import hashlib
import http.client
import json
import re
import ssl
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit

from alphaforge.paper.readonly_models import (
    ORDER_TIMESTAMPS,
    SYMBOLS,
    AccountView,
    ActivityView,
    Endpoint,
    Observation,
    OrderSelection,
    OrdersQuery,
    OrderView,
    PaperDiscoveryConfig,
    PaperReadConfig,
    PositionView,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
    RemoteOrderStatus,
    account_number,
    check,
    decimal_value,
    identity,
    signed_decimal_value,
    text,
    timestamp,
    timestamp_ns,
    utc_time,
)
from alphaforge.verification.alpaca import Credentials, VerificationError

PAPER_HOST = "paper-api.alpaca.markets"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
ACCOUNT_STATUSES = frozenset(
    {
        "ACTIVE",
        "ACCOUNT_CLOSED",
        "ACCOUNT_CLOSED_PENDING",
        "ACCOUNT_UPDATED",
        "ACTION_REQUIRED",
        "APPROVAL_PENDING",
        "APPROVED",
        "INACTIVE",
        "LIMITED",
        "ONBOARDING",
        "PAPER_ONLY",
        "REJECTED",
        "SUBMISSION_FAILED",
        "SUBMITTED",
    }
)
# Terminal lifecycle states only; done_for_day/suspended/stopped may resume.
CLOSED_STATUSES = frozenset({"filled", "canceled", "expired", "replaced", "rejected"})


class ReadTransport(Protocol):
    """Trusted injection seam for offline tests; implementations must not log secrets."""

    def get(self, request: ReadRequest, config: PaperReadConfig) -> tuple[int, bytes]: ...


def _authorize(config: PaperReadConfig) -> None:
    check(type(config) is PaperReadConfig, ReadErrorCode.CONFIGURATION)
    check(config.enabled, ReadErrorCode.OFFLINE)
    check(
        config.credentials is not None and config.account_id is not None, ReadErrorCode.CREDENTIALS
    )


class PaperHTTPTransport:
    """Stdlib TLS with separate connect/read timeouts; no proxies, redirects or retries."""

    def get(
        self, request: ReadRequest, config: PaperReadConfig | PaperDiscoveryConfig
    ) -> tuple[int, bytes]:
        check(type(request) is ReadRequest, ReadErrorCode.FORBIDDEN)
        request.__post_init__()  # Validate again immediately before credentials can leave memory.
        if type(config) is PaperDiscoveryConfig:
            config.__post_init__()
            check(config.enabled, ReadErrorCode.OFFLINE)
            check(config.credentials is not None, ReadErrorCode.CREDENTIALS)
            account_number(config.expected_account_number)
            check(request.endpoint is Endpoint.ACCOUNT, ReadErrorCode.FORBIDDEN)
        else:
            _authorize(config)
        params = request.parameters()
        path = request.endpoint.value + ("?" + urlencode(params) if params else "")
        return _get_https(PAPER_HOST, path, config)


def _get_https(host: str, path: str, config: PaperReadConfig | PaperDiscoveryConfig):
    """Shared bounded TLS GET primitive; callers validate exact query contracts first."""
    check(
        type(host) is str
        and type(path) is str
        and path.isascii()
        and all(33 <= ord(c) <= 126 for c in path),
        ReadErrorCode.FORBIDDEN,
    )
    parsed = urlsplit(path)
    check(not (parsed.scheme or parsed.netloc or parsed.fragment), ReadErrorCode.FORBIDDEN)
    symbols = "(?:" + "|".join(SYMBOLS) + ")"
    allowed = (
        host == PAPER_HOST
        and (
            parsed.path
            in {"/v2/account", "/v2/account/activities", "/v2/orders", "/v2/positions", "/v2/clock"}
            or re.fullmatch("/v2/assets/" + symbols, parsed.path) is not None
        )
    ) or (
        host == "data.alpaca.markets"
        and re.fullmatch("/v2/stocks/" + symbols + "/quotes/latest", parsed.path) is not None
    )
    check(allowed, ReadErrorCode.FORBIDDEN)
    try:
        pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True)
        params = dict(pairs)
        check(len(params) == len(pairs), ReadErrorCode.FORBIDDEN)
        if host == "data.alpaca.markets":
            check(
                set(params) == {"feed", "currency"}
                and params["feed"] in {"sip", "iex", "delayed_sip"}
                and params["currency"] == "USD",
                ReadErrorCode.FORBIDDEN,
            )
        elif parsed.path == "/v2/orders":
            query = OrdersQuery(
                OrderSelection(params["status"]),
                tuple(params["symbols"].split(",")) if "symbols" in params else (),
                params.get("side"),
            )
            canonical = ReadRequest(
                Endpoint.ORDERS, query, params.get("after_order_id"), int(params["limit"])
            ).parameters()
            check(params == canonical, ReadErrorCode.FORBIDDEN)
        elif parsed.path == "/v2/account/activities":
            canonical = ReadRequest(
                Endpoint.ACTIVITIES,
                cursor=params.get("page_token"),
                limit=int(params["page_size"]),
                activity_after=timestamp(params["after"]),
                activity_until=timestamp(params["until"]),
            ).parameters()
            check(params == canonical, ReadErrorCode.FORBIDDEN)
        else:
            check(not params, ReadErrorCode.FORBIDDEN)
    except (ValueError, KeyError):
        raise ReadOnlyError(ReadErrorCode.FORBIDDEN) from None
    connection = http.client.HTTPSConnection(
        host, timeout=config.connect_timeout, context=ssl.create_default_context()
    )
    try:
        connection.connect()
        connection.sock.settimeout(config.read_timeout)
        connection.request(
            "GET",
            path,
            headers={
                "APCA-API-KEY-ID": config.credentials.key,
                "APCA-API-SECRET-KEY": config.credentials.secret,
                "Accept": "application/json",
                "Accept-Encoding": "identity",
            },
        )
        response = connection.getresponse()
        # Discard error bodies/redirect locations; they can contain private identifiers.
        if response.status != 200:
            return response.status, b""
        length = response.getheader("Content-Length")
        if length is not None:
            check(length.isascii() and length.isdecimal() and int(length) <= MAX_RESPONSE_BYTES)
        body = response.read(MAX_RESPONSE_BYTES + 1)
        check(len(body) <= MAX_RESPONSE_BYTES)
        if length is not None:
            check(len(body) == int(length))
        return response.status, body
    except ReadOnlyError:
        raise
    except TimeoutError:
        raise ReadOnlyError(ReadErrorCode.TIMEOUT) from None
    except ssl.SSLError:
        raise ReadOnlyError(ReadErrorCode.TLS) from None
    except (OSError, http.client.HTTPException):
        raise ReadOnlyError(ReadErrorCode.CONNECTION) from None
    finally:
        connection.close()


def _json(body: bytes, credentials: Credentials) -> object:
    check(type(body) is bytes and len(body) <= MAX_RESPONSE_BYTES, ReadErrorCode.JSON)
    try:
        # Reuse the audited mixed-escape/duplicate-key credential guard, without its file loader.
        credentials.guard_artifact(body)

        def pairs(items):
            result = {}
            for name, value in items:
                check(name not in result, ReadErrorCode.JSON)
                result[name] = value
            return result

        def number(value):
            check(len(value) <= 80, ReadErrorCode.JSON)
            result = Decimal(value)
            check(result.is_finite(), ReadErrorCode.JSON)
            return result

        decoded = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_int=number,
            parse_float=number,
            parse_constant=number,
        )
        # Reject invalid Unicode anywhere, including unknown fields.
        json.dumps(decoded, ensure_ascii=False, default=str, allow_nan=False).encode("utf-8")
        return decoded
    except VerificationError:
        raise ReadOnlyError(ReadErrorCode.SENSITIVE) from None
    except ReadOnlyError:
        raise
    except (ValueError, UnicodeError, RecursionError, ArithmeticError):
        raise ReadOnlyError(ReadErrorCode.JSON) from None


def _response(status: int, body: bytes, credentials: Credentials) -> object:
    """Shared fixed HTTP diagnostics and guarded exact JSON decoding."""
    check(type(status) is int, ReadErrorCode.HTTP)
    if status != 200:
        code = {
            401: ReadErrorCode.AUTHENTICATION,
            403: ReadErrorCode.AUTHORIZATION,
            429: ReadErrorCode.RATE_LIMIT,
        }.get(status, ReadErrorCode.HTTP)
        if 300 <= status < 400:
            code = ReadErrorCode.REDIRECT
        if 500 <= status < 600:
            code = ReadErrorCode.SERVER
        raise ReadOnlyError(code)
    return _json(body, credentials)


def _asset(data: dict) -> None:
    check(
        data["asset_class"] == "us_equity" and data["symbol"] in SYMBOLS, ReadErrorCode.UNSUPPORTED
    )
    identity(data["asset_id"])


def _account(data: object, at: datetime, expected: str) -> AccountView:
    check(type(data) is dict)
    account_id = identity(data["id"])
    check(account_id == expected, ReadErrorCode.IDENTITY)
    check(data["status"] in ACCOUNT_STATUSES, ReadErrorCode.UNSUPPORTED)
    check(data["currency"] == "USD", ReadErrorCode.UNSUPPORTED)
    flags = tuple(
        data[k]
        for k in (
            "trading_blocked",
            "transfers_blocked",
            "account_blocked",
            "trade_suspended_by_user",
        )
    )
    check(all(type(flag) is bool for flag in flags))

    def optional_amount(name: str) -> Decimal | None:
        return decimal_value(data[name]) if name in data and data[name] is not None else None

    return AccountView(
        account_id,
        data["status"],
        "USD",
        decimal_value(data["cash"]),
        decimal_value(data["buying_power"]),
        *flags,
        at,
        optional_amount("pending_transfer_in"),
        optional_amount("pending_transfer_out"),
        optional_amount("accrued_fees"),
        optional_amount("pending_reg_taf_fees"),
        signed_decimal_value(data["intraday_adjustments"])
        if data.get("intraday_adjustments") is not None
        else None,
        optional_amount("non_marginable_buying_power"),
        optional_amount("multiplier"),
    )


def _activity(data: object, at: datetime) -> ActivityView:
    check(type(data) is dict)
    return ActivityView(
        data["id"],
        data["activity_type"],
        signed_decimal_value(data["net_amount"]) if data.get("net_amount") is not None else None,
        timestamp(data["transaction_time"]) if data.get("transaction_time") is not None else None,
        data.get("date"),
        at,
        timestamp(data["created_at"]) if data.get("created_at") is not None else None,
    )


def _order(data: object, at: datetime) -> OrderView:
    check(type(data) is dict)
    _asset(data)
    check(data["side"] in ("buy", "sell"), ReadErrorCode.UNSUPPORTED)
    order_type = data["type"]
    check(
        order_type in ("market", "limit", "stop", "stop_limit", "trailing_stop"),
        ReadErrorCode.UNSUPPORTED,
    )
    check(data["order_class"] in ("", "simple") and not data.get("legs"), ReadErrorCode.UNSUPPORTED)
    check(data.get("notional") is None, ReadErrorCode.UNSUPPORTED)
    for kind in ("limit_price", "stop_price"):
        required = (kind == "limit_price" and order_type in ("limit", "stop_limit")) or (
            kind == "stop_price" and order_type in ("stop", "stop_limit")
        )
        if required or data.get(kind) is not None:
            decimal_value(data[kind], positive=True)
    if order_type == "trailing_stop":
        check((data.get("trail_price") is None) != (data.get("trail_percent") is None))
        decimal_value(data.get("trail_price") or data.get("trail_percent"), positive=True)
    try:
        status = RemoteOrderStatus(data["status"])
    except (ValueError, TypeError):
        raise ReadOnlyError(ReadErrorCode.UNSUPPORTED) from None
    qty = decimal_value(data["qty"], positive=True)
    filled = decimal_value(data["filled_qty"])
    avg = data["filled_avg_price"]
    average_price = decimal_value(avg, positive=filled > 0) if avg is not None else None
    return OrderView(
        identity(data["id"]),
        text(data["client_order_id"]),
        identity(data["asset_id"]),
        data["symbol"],
        data["side"],
        order_type,
        qty,
        filled,
        status,
        tuple((name, data[name]) for name in ORDER_TIMESTAMPS),
        at,
        average_price,
    )


def _position(data: object, at: datetime) -> PositionView:
    check(type(data) is dict)
    _asset(data)
    check(data["side"] == "long", ReadErrorCode.UNSUPPORTED)
    return PositionView(
        identity(data["asset_id"]),
        data["symbol"],
        decimal_value(data["qty"], positive=True),
        decimal_value(data["avg_entry_price"], positive=True),
        decimal_value(data["market_value"], positive=True),
        at,
    )


class AlpacaPaperReadOnly:
    """Explicitly opt-in observations. No Broker protocol, SQLite imports or write methods."""

    def __init__(
        self,
        config: PaperReadConfig | None = None,
        *,
        transport: ReadTransport | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        config = PaperReadConfig() if config is None else config
        check(type(config) is PaperReadConfig, ReadErrorCode.CONFIGURATION)
        check(callable(clock), ReadErrorCode.CONFIGURATION)
        self._config, self._transport, self._clock = config, transport, clock
        self._last_at: datetime | None = None

    def _now(self) -> datetime:
        try:
            at = utc_time(self._clock())
            check(self._last_at is None or at >= self._last_at, ReadErrorCode.CLOCK)
            self._last_at = at
            return at
        except ReadOnlyError:
            raise
        except Exception:
            raise ReadOnlyError(ReadErrorCode.CLOCK) from None

    def _read(self, request: ReadRequest) -> tuple[object, datetime, str]:
        _authorize(self._config)
        self._now()
        try:
            transport = self._transport if self._transport is not None else PaperHTTPTransport()
            status, body = transport.get(request, self._config)
            data = _response(status, body, self._config.credentials)
            return data, self._now(), hashlib.sha256(body).hexdigest()
        except ReadOnlyError:
            raise
        except TimeoutError:
            raise ReadOnlyError(ReadErrorCode.TIMEOUT) from None
        except ssl.SSLError:
            raise ReadOnlyError(ReadErrorCode.TLS) from None
        except Exception:
            raise ReadOnlyError(ReadErrorCode.CONNECTION) from None

    def _parse(self, parser, data, at):
        try:
            return parser(data, at)
        except ReadOnlyError:
            raise
        except (KeyError, TypeError, ValueError, ArithmeticError, OverflowError):
            raise ReadOnlyError(ReadErrorCode.DATA) from None

    def _account(self) -> tuple[AccountView, str]:
        data, at, digest = self._read(ReadRequest(Endpoint.ACCOUNT))
        value = self._parse(lambda d, t: _account(d, t, self._config.account_id), data, at)
        return value, digest

    def read_account(self) -> Observation[AccountView]:
        _authorize(self._config)
        started = self._now()
        value, digest = self._account()
        return Observation(
            (value,), value.account_id, Endpoint.ACCOUNT, started, self._now(), (digest,)
        )

    def read_activities(
        self, after: datetime, until: datetime | None = None
    ) -> Observation[ActivityView]:
        """Bounded, unfiltered recent history; never complete pending-liability evidence."""
        _authorize(self._config)
        after = utc_time(after)
        started = self._now()
        until = started if until is None else utc_time(until)
        check(after < until <= started, ReadErrorCode.CONFIGURATION)
        _, before = self._account()
        records, hashes, seen = [], [], set()
        cursor, last_created_ns = None, None
        after_ns, until_ns = timestamp_ns(after), timestamp_ns(until)
        try:
            for _ in range(self._config.max_pages):
                data, at, digest = self._read(
                    ReadRequest(
                        Endpoint.ACTIVITIES,
                        cursor=cursor,
                        limit=min(self._config.page_size, 100),
                        activity_after=after,
                        activity_until=until,
                    )
                )
                check(type(data) is list and len(data) <= min(self._config.page_size, 100))
                page = tuple(self._parse(_activity, item, at) for item in data)
                for item, activity in zip(data, page, strict=True):
                    check(activity.activity_id not in seen, ReadErrorCode.PAGINATION)
                    if activity.created_at is not None:
                        created_ns = timestamp_ns(item["created_at"])
                        check(after_ns < created_ns < until_ns, ReadErrorCode.PAGINATION)
                        if last_created_ns is not None:
                            check(created_ns <= last_created_ns, ReadErrorCode.PAGINATION)
                        last_created_ns = created_ns
                    seen.add(activity.activity_id)
                    records.append(activity)
                hashes.append(digest)
                if len(page) < min(self._config.page_size, 100):
                    _, after_hash = self._account()
                    return Observation(
                        tuple(records),
                        self._config.account_id,
                        Endpoint.ACTIVITIES,
                        started,
                        self._now(),
                        tuple(hashes),
                        identity_hashes=(before, after_hash),
                    )
                cursor = page[-1].activity_id
            raise ReadOnlyError(ReadErrorCode.PAGINATION)
        except ReadOnlyError as error:
            raise ReadOnlyError(error.code, completed_pages=len(hashes)) from None

    def read_positions(self) -> Observation[PositionView]:
        _authorize(self._config)
        started = self._now()
        _, before = self._account()  # Verify expected identity, never infer from a label.
        data, at, digest = self._read(ReadRequest(Endpoint.POSITIONS))
        check(type(data) is list)
        records = tuple(self._parse(_position, item, at) for item in data)
        check(len({r.asset_id for r in records}) == len(records))
        check(len({r.symbol for r in records}) == len(records))
        _, after = self._account()
        return Observation(
            records,
            self._config.account_id,
            Endpoint.POSITIONS,
            started,
            self._now(),
            (digest,),
            identity_hashes=(before, after),
        )

    def read_orders(self, query: OrdersQuery | None = None) -> Observation[OrderView]:
        _authorize(self._config)
        query = OrdersQuery() if query is None else query
        check(type(query) is OrdersQuery, ReadErrorCode.CONFIGURATION)
        started = self._now()
        _, before = self._account()
        records, hashes, seen, clients = [], [], set(), set()
        cursor, last_submitted = None, None
        try:
            for _ in range(self._config.max_pages):
                data, at, digest = self._read(
                    ReadRequest(Endpoint.ORDERS, query, cursor, self._config.page_size)
                )
                check(type(data) is list and len(data) <= self._config.page_size)
                page = tuple(self._parse(_order, item, at) for item in data)
                for order in page:
                    check(
                        order.order_id not in seen and order.client_order_id not in clients,
                        ReadErrorCode.PAGINATION,
                    )
                    check(
                        last_submitted is None or order.submitted_ns >= last_submitted,
                        ReadErrorCode.PAGINATION,
                    )
                    check(not query.symbols or order.symbol in query.symbols)
                    check(query.side is None or order.side == query.side)
                    check(
                        query.status is OrderSelection.ALL
                        or (order.status.value in CLOSED_STATUSES)
                        == (query.status is OrderSelection.CLOSED),
                        ReadErrorCode.PAGINATION,
                    )
                    seen.add(order.order_id)
                    clients.add(order.client_order_id)
                    last_submitted = order.submitted_ns
                    if (query.after is None or order.submitted_ns > timestamp_ns(query.after)) and (
                        query.until is None or order.submitted_ns < timestamp_ns(query.until)
                    ):
                        records.append(order)
                hashes.append(digest)
                if len(page) < self._config.page_size:
                    _, after = self._account()
                    return Observation(
                        tuple(records),
                        self._config.account_id,
                        Endpoint.ORDERS,
                        started,
                        self._now(),
                        tuple(hashes),
                        query,
                        (before, after),
                    )
                cursor = page[-1].order_id
            raise ReadOnlyError(ReadErrorCode.PAGINATION)
        except ReadOnlyError as error:
            raise ReadOnlyError(error.code, completed_pages=len(hashes)) from None
