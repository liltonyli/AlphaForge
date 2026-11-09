"""Disabled-by-construction Paper wire implementation, exercised only with synthetic HTTP.

No public network-enable flag, credential loader, CLI, permit issuer or durable
integration. The private wire routine is audited/tested with a mocked HTTPSConnection;
calling private functions/monkeypatching trusted Python is outside the safety boundary.
"""

import hashlib
import http.client
import ssl
from collections import deque
from collections.abc import Callable
from datetime import datetime
from threading import RLock

from alphaforge.paper.alpaca_readonly import MAX_RESPONSE_BYTES, PAPER_HOST, _json, _order
from alphaforge.paper.order_http_models import (
    HTTPCode,
    HTTPDisposition,
    HTTPFault,
    HTTPOutcome,
    HTTPReply,
    Operation,
    OrderHTTPConfig,
    OrderHTTPError,
    OrderHTTPEvidence,
    OrderHTTPRequest,
    OrderHTTPResult,
    PaperOrder,
    observation_time,
    require,
)
from alphaforge.paper.readonly_models import (
    ReadErrorCode,
    ReadOnlyError,
    RemoteOrderStatus,
    decimal_value,
    identity,
    timestamp_ns,
)
from alphaforge.paper.reconciliation import _hash
from alphaforge.verification.alpaca import VerificationError


class PaperOrderHTTPTransport:
    """Production access is unconditionally disabled, including GET. No enable switch."""

    def exchange(self, request: OrderHTTPRequest, config: OrderHTTPConfig) -> HTTPReply:
        raise OrderHTTPError(HTTPCode.DISABLED)


def _validate(request: OrderHTTPRequest, config: OrderHTTPConfig) -> None:
    require(type(request) is OrderHTTPRequest and type(config) is OrderHTTPConfig)
    request.__post_init__()
    config.__post_init__()
    require(request.order.account_id == config.account_id, HTTPCode.CONFLICT)
    require(config.credentials is not None)
    # An order ID/symbol must not accidentally serialize credential material.
    config.credentials.guard_artifact(request.body or request.target.encode("ascii"))


def _wire_exchange(request: OrderHTTPRequest, config: OrderHTTPConfig) -> HTTPReply | HTTPFault:
    """Dormant fixed TLS wire primitive. No caller in runtime code; mock-only tests.

    This function is NOT an authorization boundary or public network entry point.
    A future reviewed coordinator must own the last-chance handoff gate before use.
    """
    _validate(request, config)
    connection = None
    sent = False
    try:
        connection = http.client.HTTPSConnection(
            PAPER_HOST,
            port=443,
            timeout=config.connect_timeout,
            context=ssl.create_default_context(),
        )
        connection.connect()  # Direct stdlib TLS, no proxy/environment opener or redirects.
        connection.sock.settimeout(config.read_timeout)
        # Mark uncertainty BEFORE request(): it may write bytes and then raise.
        sent = True
        connection.request(
            request.method,
            request.target,
            body=request.body,
            headers={
                "APCA-API-KEY-ID": config.credentials.key,
                "APCA-API-SECRET-KEY": config.credentials.secret,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Accept-Encoding": "identity",
            },
        )
        response = connection.getresponse()
        # Never retain provider error bodies, redirect locations or private diagnostics.
        if response.status != 200:
            return HTTPReply(response.status, b"")
        length = response.getheader("Content-Length")
        if length is not None:
            require(
                length.isascii() and length.isdecimal() and int(length) <= MAX_RESPONSE_BYTES,
                HTTPCode.MALFORMED,
            )
        body = response.read(MAX_RESPONSE_BYTES + 1)
        require(len(body) <= MAX_RESPONSE_BYTES, HTTPCode.MALFORMED)
        require(length is None or len(body) == int(length), HTTPCode.MALFORMED)
        return HTTPReply(response.status, body)
    except TimeoutError:
        return HTTPFault(HTTPCode.TIMEOUT, sent)
    except ssl.SSLError:
        return HTTPFault(HTTPCode.TLS, sent)
    except (OSError, http.client.HTTPException):
        return HTTPFault(HTTPCode.CONNECTION, sent)
    except Exception:
        # No exception body, SQL, URL, credentials or provider payload in diagnostics.
        raise OrderHTTPError(HTTPCode.MALFORMED) from None
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass  # Cleanup must not overwrite a safe result or expose an exception body.


class SyntheticOrderHTTP:
    """Exact concrete offline seam. No callback, URL, connection factory or credential IO."""

    def __init__(self, replies: tuple[HTTPReply | HTTPFault, ...]):
        require(type(replies) is tuple)
        require(all(type(r) in (HTTPReply, HTTPFault) for r in replies))
        self._replies = deque(replies)
        self._requests: list[OrderHTTPRequest] = []
        self._lock = RLock()

    @property
    def requests(self) -> tuple[OrderHTTPRequest, ...]:
        with self._lock:
            return tuple(self._requests)

    def exchange(self, request: OrderHTTPRequest, config: OrderHTTPConfig) -> HTTPReply | HTTPFault:
        with self._lock:
            _validate(request, config)
            self._requests.append(request)
            require(bool(self._replies), HTTPCode.MALFORMED)
            return self._replies.popleft()


class PaperOrderHTTPClient:
    """Offline protocol client; duplicate cache is local, volatile and never a permit.

    Order payloads may be assessed in isolation but cannot reach a real transport.
    Neither READY, MATCHED nor FakePermit is accepted by this contract. Existing
    coordinators continue rejecting this backend by their exact-type restrictions.
    """

    def __init__(
        self,
        config: OrderHTTPConfig,
        *,
        clock: Callable[[], datetime],
        transport: SyntheticOrderHTTP | PaperOrderHTTPTransport | None = None,
    ):
        require(type(config) is OrderHTTPConfig and callable(clock))
        config.__post_init__()
        transport = transport if transport is not None else PaperOrderHTTPTransport()
        require(type(transport) in (SyntheticOrderHTTP, PaperOrderHTTPTransport))
        self._config, self._clock, self._transport = config, clock, transport
        self._attempts: dict[str, PaperOrder] = {}
        self._broker_ids: dict[str, str] = {}
        self._lock = RLock()

    def submit(self, order: PaperOrder) -> OrderHTTPResult:
        return self._exchange(Operation.SUBMIT, order, None)

    def lookup(
        self, order: PaperOrder, *, expected_broker_id: str | None = None
    ) -> OrderHTTPResult:
        return self._exchange(Operation.LOOKUP, order, expected_broker_id)

    def _exchange(self, operation, order, expected_broker_id):
        with self._lock:
            disposition = HTTPDisposition.NOT_SENT
            status = None
            try:
                # No credential access or connection attempt in default operation.
                if type(self._transport) is PaperOrderHTTPTransport:
                    raise OrderHTTPError(HTTPCode.DISABLED)
                request = OrderHTTPRequest(operation, order)
                _validate(request, self._config)
                if expected_broker_id is not None:
                    identity(expected_broker_id)
                old = self._attempts.get(order.client_order_id)
                require(old is None or old == order, HTTPCode.CONFLICT)
                if operation is Operation.SUBMIT:
                    require(old is None, HTTPCode.DUPLICATE)
                # A recovery query (including 404/failure) is never permission to
                # submit this ID. Only a future durable recovery contract can decide.
                self._attempts[order.client_order_id] = order
                started = observation_time(self._clock())
                disposition = HTTPDisposition.POTENTIALLY_SENT
                reply = self._transport.exchange(request, self._config)
                if type(reply) is HTTPFault:
                    reply.__post_init__()
                    if not reply.potentially_sent:
                        disposition = HTTPDisposition.NOT_SENT
                    outcome = (
                        HTTPOutcome.TIMEOUT
                        if reply.code is HTTPCode.TIMEOUT
                        else HTTPOutcome.CONNECTION_LOST
                    )
                    return OrderHTTPResult(operation, outcome, reply.code, disposition)
                require(type(reply) is HTTPReply, HTTPCode.MALFORMED)
                require(
                    type(reply.status) is int and 100 <= reply.status <= 599, HTTPCode.MALFORMED
                )
                status, disposition = reply.status, HTTPDisposition.RESPONSE_RECEIVED
                if status == 404 and operation is Operation.LOOKUP:
                    return OrderHTTPResult(
                        operation, HTTPOutcome.NOT_FOUND, HTTPCode.NOT_FOUND, disposition, 404
                    )
                if status != 200:
                    code = {
                        401: HTTPCode.AUTHENTICATION,
                        403: HTTPCode.AUTHORIZATION,
                        429: HTTPCode.RATE_LIMIT,
                    }.get(status, HTTPCode.HTTP)
                    if 300 <= status < 400:
                        code = HTTPCode.REDIRECT
                    elif status >= 500:
                        code = HTTPCode.SERVER
                    # Even 422 may indicate an existing client ID. No negative existence proof.
                    return OrderHTTPResult(
                        operation, HTTPOutcome.UNCERTAIN, code, disposition, status
                    )
                completed = observation_time(self._clock())
                require(
                    started <= completed
                    and completed - started <= self._config.max_collection_span,
                    HTTPCode.STALE,
                )
                data = _json(reply.body, self._config.credentials)
                require(type(data) is dict, HTTPCode.MALFORMED)
                if "account_id" in data:
                    require(data["account_id"] == order.account_id, HTTPCode.CONFLICT)
                view = _order(data, completed)  # Reuse audited lifecycle/Decimal/nanosecond checks.
                require(
                    view.client_order_id == order.client_order_id
                    and view.asset_id == order.asset_id
                    and view.symbol == order.intent.request.symbol
                    and view.side == "buy"
                    and view.order_type == "limit"
                    and view.quantity == order.intent.request.quantity
                    and view.quantity == view.quantity.to_integral_value()
                    and view.filled_quantity == view.filled_quantity.to_integral_value()
                    and decimal_value(data["limit_price"], positive=True)
                    == order.intent.limit_price
                    and data["time_in_force"] == "day"
                    and data["extended_hours"] is False
                    and data.get("replaces") is None
                    and data.get("replaced_by") is None,
                    HTTPCode.CONFLICT,
                )
                require(
                    view.status
                    in {
                        RemoteOrderStatus.ACCEPTED,
                        RemoteOrderStatus.NEW,
                        RemoteOrderStatus.PENDING_NEW,
                        RemoteOrderStatus.PARTIALLY_FILLED,
                        RemoteOrderStatus.FILLED,
                        RemoteOrderStatus.PENDING_CANCEL,
                        RemoteOrderStatus.CANCELED,
                        RemoteOrderStatus.EXPIRED,
                        RemoteOrderStatus.REJECTED,
                    },
                    HTTPCode.UNSUPPORTED,
                )
                updated = timestamp_ns(dict(view.timestamps)["updated_at"])
                require(
                    timestamp_ns(completed) - updated
                    <= self._config.max_observation_age // datetime.resolution * 1000,
                    HTTPCode.STALE,
                )
                # Conservative: old unchanged orders are not certified current by a new GET.
                if view.filled_average_price is not None:
                    require(
                        view.filled_average_price <= order.intent.limit_price, HTTPCode.CONFLICT
                    )
                prior = self._broker_ids.get(order.client_order_id)
                require(
                    (prior is None or prior == view.order_id)
                    and (expected_broker_id is None or expected_broker_id == view.order_id)
                    and all(
                        key == order.client_order_id or value != view.order_id
                        for key, value in self._broker_ids.items()
                    ),
                    HTTPCode.CONFLICT,
                )
                self._broker_ids[order.client_order_id] = view.order_id
                # A query also pins the payload: a later conflicting submit is never allowed.
                self._attempts[order.client_order_id] = order
                evidence = OrderHTTPEvidence(
                    view,
                    order.account_id,
                    started,
                    completed,
                    hashlib.sha256(reply.body).hexdigest(),
                    _hash((request, view)),
                )
                outcome = (
                    HTTPOutcome.ACCEPTED if operation is Operation.SUBMIT else HTTPOutcome.OBSERVED
                )
                code = HTTPCode.OBSERVED
                if view.status is RemoteOrderStatus.REJECTED:
                    outcome, code = HTTPOutcome.REJECTED, HTTPCode.REJECTED
                return OrderHTTPResult(operation, outcome, code, disposition, status, evidence)
            except OrderHTTPError as error:
                code = error.code
            except ReadOnlyError as error:
                code = (
                    HTTPCode.UNSUPPORTED
                    if error.code is ReadErrorCode.UNSUPPORTED
                    else HTTPCode.MALFORMED
                )
            except VerificationError:
                code = HTTPCode.MALFORMED
            except Exception:
                code = HTTPCode.MALFORMED
            outcome = HTTPOutcome.MALFORMED
            if code is HTTPCode.DISABLED:
                outcome = HTTPOutcome.DISABLED
            elif disposition is HTTPDisposition.NOT_SENT:
                outcome = HTTPOutcome.BLOCKED
            elif code in (HTTPCode.STALE, HTTPCode.CONFLICT, HTTPCode.UNSUPPORTED):
                outcome = HTTPOutcome.UNCERTAIN
            return OrderHTTPResult(operation, outcome, code, disposition, status)
