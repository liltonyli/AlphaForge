"""Synthetic wire exchanges; real sockets, credential loading and TLS IO are trapped."""

import hashlib
import http.client
import json
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path
from unittest.mock import Mock

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper.coordination_models import CoordinationApproval
from alphaforge.paper.models import OrderIntent
from alphaforge.paper.order_http import (
    PaperOrderHTTPClient,
    PaperOrderHTTPTransport,
    SyntheticOrderHTTP,
    _wire_exchange,
)
from alphaforge.paper.order_http_models import (
    HTTPCode as C,
)
from alphaforge.paper.order_http_models import (
    HTTPDisposition as W,
)
from alphaforge.paper.order_http_models import (
    HTTPFault,
    HTTPReply,
    Operation,
    OrderHTTPConfig,
    OrderHTTPError,
    OrderHTTPRequest,
    PaperOrder,
)
from alphaforge.paper.order_http_models import (
    HTTPOutcome as O,
)
from alphaforge.paper.readonly_models import RemoteOrderStatus
from alphaforge.verification import alpaca
from alphaforge.verification.alpaca import Credentials

T = datetime(2026, 11, 12, 16, tzinfo=UTC)
ACCOUNT = "10000000-0000-0000-0000-000000000001"
ASSET = "20000000-0000-0000-0000-000000000002"
BROKER = "30000000-0000-0000-0000-000000000003"
CREDS = Credentials("DUMMY-PAPER-KEY-ONLY", "DUMMY-PAPER-SECRET-ONLY")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbid(*args, **kwargs):
        pytest.fail("network or credential access is forbidden")

    monkeypatch.setattr(socket, "create_connection", forbid)
    monkeypatch.setattr(socket.socket, "connect", forbid)
    monkeypatch.setattr(socket.socket, "connect_ex", forbid)
    monkeypatch.setattr(http.client, "HTTPSConnection", forbid)
    monkeypatch.setattr(alpaca, "load_credentials", forbid)
    original = Path.read_text

    def read(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbid()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)


def order():
    return PaperOrder(
        ACCOUNT,
        ASSET,
        "af-offline-wire-test",
        OrderIntent(OrderRequest("SPY", Side.BUY, 3), D("87.50"), D("1.25")),
    )


def config(**changes):
    return replace(
        OrderHTTPConfig(ACCOUNT, timedelta(seconds=20), timedelta(seconds=3), CREDS), **changes
    )


def response(**changes):
    return {
        "id": BROKER,
        "client_order_id": "af-offline-wire-test",
        "asset_id": ASSET,
        "asset_class": "us_equity",
        "symbol": "SPY",
        "side": "buy",
        "type": "limit",
        "time_in_force": "day",
        "extended_hours": False,
        "order_class": "simple",
        "qty": "3",
        "filled_qty": "0",
        "filled_avg_price": None,
        "limit_price": "87.50",
        "status": "accepted",
        "created_at": "2026-11-12T15:59:59.123456789Z",
        "submitted_at": "2026-11-12T15:59:59.123456789Z",
        "updated_at": "2026-11-12T15:59:59.123456789Z",
        "filled_at": None,
        "canceled_at": None,
        "expired_at": None,
        "failed_at": None,
        "replaced_at": None,
        **changes,
    }


def reply(**changes):
    return HTTPReply(200, json.dumps(response(**changes)).encode())


def client(replies=(), **changes):
    transport = SyntheticOrderHTTP(tuple(replies))
    return PaperOrderHTTPClient(
        config(), clock=lambda: T, transport=transport, **changes
    ), transport


def test_default_disabled_even_with_explicit_credentials():
    for cfg in (config(), config(credentials=None)):
        c = PaperOrderHTTPClient(cfg, clock=lambda: T)
        for value in (c.submit(order()), c.lookup(order())):
            assert value.outcome is O.DISABLED and value.disposition is W.NOT_SENT
            assert not value.trading_authorized and not value.durably_confirmed
    with pytest.raises(OrderHTTPError) as e:
        PaperOrderHTTPTransport().exchange(None, None)
    assert e.value.code is C.DISABLED


def test_exact_payload_and_lookup_contract():
    request = OrderHTTPRequest(Operation.SUBMIT, order())
    assert request.method == "POST" and request.target == "/v2/orders"
    assert json.loads(request.body) == {
        "symbol": "SPY",
        "side": "buy",
        "qty": "3",
        "type": "limit",
        "limit_price": "87.50",
        "time_in_force": "day",
        "order_class": "simple",
        "extended_hours": False,
        "client_order_id": "af-offline-wire-test",
    }
    lookup = OrderHTTPRequest(Operation.LOOKUP, order())
    assert lookup.method == "GET" and lookup.body is None
    assert lookup.target == "/v2/orders:by_client_order_id?client_order_id=af-offline-wire-test"


@pytest.mark.parametrize(
    "origin",
    [
        "http://paper-api.alpaca.markets",
        "https://api.alpaca.markets",
        "https://paper-api.alpaca.markets:443",
        "https://paper-api.alpaca.markets/",
        "https://paper-api.alpaca.markets@evil.example",
        "https://evil.example",
        "//paper-api.alpaca.markets",
        "https://paper-api.alpaca.markets\r\nHost:evil",
    ],
)
def test_host_and_protocol_injection_rejected(origin):
    with pytest.raises(ValueError):
        OrderHTTPRequest(Operation.SUBMIT, order(), origin)


@pytest.mark.parametrize(
    "method", ["GET", "POST", "PATCH", "PUT", "DELETE", "/v2/account", "https://evil.example", None]
)
def test_no_arbitrary_method_or_target(method):
    with pytest.raises(ValueError):
        OrderHTTPRequest(method, order())


@pytest.mark.parametrize(
    "value", ["a/b", "a?query=x", "../order", "a%0d%0a", "a\r\nX:Y", "x" * 65, "", "Ü", None]
)
def test_client_id_is_narrow_and_safe(value):
    with pytest.raises(ValueError):
        replace(order(), client_order_id=value)


@pytest.mark.parametrize(
    "price",
    [
        D("NaN"),
        D("Infinity"),
        D("-1"),
        D(0),
        D("87.501"),
        D(".00001"),
        D("1e99999"),
        D("1e-99999"),
        87.5,
        True,
    ],
)
def test_invalid_prices_are_not_rounded(price):
    with pytest.raises(ValueError):
        replace(order(), intent=replace(order().intent, limit_price=price))


@pytest.mark.parametrize("price", [D("87.5000"), D(".1234"), D("1.00"), D("99999999999999.99")])
def test_valid_prices_keep_exact_numeric_value(price):
    with localcontext() as ctx:
        ctx.prec = 2
        request = OrderHTTPRequest(
            Operation.SUBMIT, replace(order(), intent=replace(order().intent, limit_price=price))
        )
        assert D(json.loads(request.body)["limit_price"]) == price


@pytest.mark.parametrize("qty", [0, -1, True, D(1), 1.5, 1000000001])
def test_whole_positive_share_contract(qty):
    with pytest.raises(ValueError):
        OrderRequest("SPY", Side.BUY, qty)


def test_accepted_is_scoped_evidence_not_authorization_or_durable_confirmation():
    c, transport = client([reply()])
    result = c.submit(order())
    assert result.outcome is O.ACCEPTED and result.disposition is W.RESPONSE_RECEIVED
    assert result.evidence.order.quantity == D(3)
    assert result.evidence.raw_sha256 == hashlib.sha256(reply().body).hexdigest()
    assert result.evidence.simulation_only
    assert not result.trading_authorized and not result.durably_confirmed
    assert len(transport.requests) == 1
    with pytest.raises(TypeError):
        bool(result)
    with pytest.raises(FrozenInstanceError):
        result.status = 500
    for sensitive in (ACCOUNT, ASSET, BROKER, CREDS.key, CREDS.secret, order().client_order_id):
        assert sensitive not in repr(result) + result.to_json()


def test_duplicate_concurrent_submits_and_conflicting_payload_do_not_retry():
    c, transport = client([reply()])
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: c.submit(order()), range(12)))
    assert sum(r.outcome is O.ACCEPTED for r in results) == 1 and len(transport.requests) == 1
    changed = replace(order(), intent=replace(order().intent, limit_price=D(87)))
    assert c.submit(changed).code is C.CONFLICT
    assert len(transport.requests) == 1


@pytest.mark.parametrize("code", [C.TIMEOUT, C.CONNECTION, C.TLS])
@pytest.mark.parametrize("sent", [False, True])
def test_connection_failure_has_no_retry_or_confirmation(code, sent):
    c, transport = client([HTTPFault(code, sent), reply()])
    result = c.submit(order())
    assert result.outcome in (O.TIMEOUT, O.CONNECTION_LOST)
    assert result.disposition is (W.POTENTIALLY_SENT if sent else W.NOT_SENT)
    assert result.evidence is None
    assert c.submit(order()).code is C.DUPLICATE and len(transport.requests) == 1


def test_lost_response_then_query_does_not_resubmit():
    c, transport = client([HTTPFault(C.TIMEOUT, True), reply()])
    assert c.submit(order()).outcome is O.TIMEOUT
    assert c.lookup(order()).outcome is O.OBSERVED
    assert c.submit(order()).code is C.DUPLICATE
    assert [r.method for r in transport.requests] == ["POST", "GET"]


@pytest.mark.parametrize("prior", [False, True])
def test_404_never_allows_resubmission_even_without_in_memory_prior_attempt(prior):
    replies = ([HTTPFault(C.TIMEOUT, True)] if prior else []) + [HTTPReply(404, b"private error")]
    c, transport = client(replies)
    if prior:
        c.submit(order())
    result = c.lookup(order())
    assert result.outcome is O.NOT_FOUND and not result.durably_confirmed
    assert c.submit(order()).code is C.DUPLICATE
    assert len(transport.requests) == len(replies)


@pytest.mark.parametrize(
    "status", [201, 204, 301, 302, 307, 308, 400, 401, 403, 404, 409, 422, 429, 500, 502, 503]
)
def test_http_error_is_not_negative_existence_or_trusted_broker_rejection(status):
    c, transport = client([HTTPReply(status, CREDS.secret.encode())])
    result = c.submit(order())
    assert result.outcome is O.UNCERTAIN and result.status == status and result.evidence is None
    assert CREDS.secret not in result.to_json()
    assert c.submit(order()).code is C.DUPLICATE and len(transport.requests) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "invalid"},
        {"account_id": ASSET},
        {"client_order_id": "other"},
        {"asset_id": ACCOUNT},
        {"qty": "2"},
        {"filled_qty": "4"},
        {"limit_price": "87.51"},
        {"symbol": "QQQ"},
        {"side": "sell"},
        {"type": "market"},
        {"time_in_force": "gtc"},
        {"extended_hours": True},
        {"extended_hours": "false"},
        {"replaces": ACCOUNT},
        {"replaced_by": ACCOUNT},
        {"status": "future_state"},
        {"status": "pending_replace"},
        {"status": "replaced"},
        {"filled_qty": "NaN"},
        {"qty": "1e99999999999"},
        {"qty": True},
        {"filled_qty": "1", "status": "partially_filled", "filled_avg_price": "87.51"},
        {"canceled_at": "2026-11-12T15:59:59.123456789Z"},
    ],
)
def test_invalid_or_inconsistent_fields_never_confirm(changes):
    c, _ = client([reply(**changes)])
    result = c.submit(order())
    assert result.outcome in (O.MALFORMED, O.UNCERTAIN) and result.evidence is None


@pytest.mark.parametrize(
    "status,qty,avg",
    [
        ("accepted", "0", None),
        ("new", "0", "0"),
        ("pending_new", "0", None),
        ("partially_filled", "1", "87.25"),
        ("filled", "3", "87.49"),
        ("pending_cancel", "1", "87.25"),
        ("canceled", "1", "87.25"),
        ("expired", "0", None),
        ("rejected", "0", None),
    ],
)
def test_supported_lifecycle_uses_existing_order_model(status, qty, avg):
    c, _ = client([reply(status=status, filled_qty=qty, filled_avg_price=avg)])
    result = c.submit(order())
    assert result.outcome is (O.REJECTED if status == "rejected" else O.ACCEPTED)
    assert result.evidence.order.status is RemoteOrderStatus(status)
    # No fee amount or fill notional is fabricated from rounded average prices.
    assert not hasattr(result.evidence, "fees") and not hasattr(result.evidence, "filled_notional")


def test_broker_id_pinned_for_queries_and_not_reusable_for_other_client():
    c, transport = client([reply(), reply(id=ASSET), reply(client_order_id="different")])
    assert c.submit(order()).outcome is O.ACCEPTED
    assert c.lookup(order()).code is C.CONFLICT
    assert c.lookup(replace(order(), client_order_id="different")).code is C.CONFLICT
    assert len(transport.requests) == 3


def test_expected_broker_id_is_checked_even_on_first_query():
    c, _ = client([reply()])
    assert c.lookup(order(), expected_broker_id=ASSET).code is C.CONFLICT


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        b"null",
        b"[]",
        b"{}",
        b'{"qty":1,"qty":2}',
        b'{"n":NaN}',
        b'{"x":"\\ud800"}',
        b"\xff",
        b'{"x":1e999999999999999999999999}',
    ],
)
def test_ambiguous_json_and_extreme_numbers_are_safe_failures(body):
    c, _ = client([HTTPReply(200, body)])
    result = c.submit(order())
    assert result.outcome is O.MALFORMED and result.evidence is None


@pytest.mark.parametrize("encoding", ["plain", "unicode", "double", "nested_duplicate"])
def test_independent_secret_oracle_on_every_diagnostic(encoding, capsys, caplog):
    secret = CREDS.secret
    escaped = "".join(f"\\u{ord(c):04x}" for c in secret)
    if encoding == "plain":
        body = json.dumps({"bad": secret}).encode()
    elif encoding == "unicode":
        body = ('{"bad":"' + escaped + '"}').encode()
    elif encoding == "double":
        body = json.dumps({"bad": escaped}).encode()
    else:
        body = ('{"bad":{"key":"' + escaped + '","key":"safe"}}').encode()
    # Test-side oracle independently establishes the hostile bytes contain the dummy secret.
    decoded = body.decode()
    for _ in range(3):
        decoded = decoded.encode().decode("unicode_escape")
    assert secret in decoded
    c, _ = client([HTTPReply(200, body)])
    result = c.submit(order())
    assert result.outcome is O.MALFORMED and result.evidence is None
    output = result.to_json() + repr(result) + capsys.readouterr().out + caplog.text
    assert secret not in output and escaped not in output


def test_stale_remote_update_and_slow_or_rolled_back_local_collection():
    c, _ = client(
        [
            reply(
                updated_at="2026-11-12T15:00:00Z",
                created_at="2026-11-12T15:00:00Z",
                submitted_at="2026-11-12T15:00:00Z",
            )
        ]
    )
    assert c.lookup(order()).code is C.STALE
    for end in (T - timedelta(seconds=1), T + timedelta(seconds=4)):
        times = iter((T, end))
        c = PaperOrderHTTPClient(
            config(),
            clock=lambda times=times: next(times),
            transport=SyntheticOrderHTTP((reply(),)),
        )
        result = c.submit(order())
        assert result.code is C.STALE and result.evidence is None


def test_fake_permit_ready_or_matched_values_cannot_become_payloads():
    c, tr = client([reply()])
    approval = CoordinationApproval(
        "dummy", "nonce", "a" * 64, 1, T, T + timedelta(seconds=2), "offline_single_limit_day_buy"
    )
    for value in ("READY_FOR_FUTURE_AUTHORIZATION", "MATCHED", approval):
        assert c.submit(value).disposition is W.NOT_SENT
    assert not tr.requests


def test_hostile_transport_injection_rejected():
    class Subclass(SyntheticOrderHTTP):
        pass

    for backend in (Mock(), Subclass(()), object()):
        with pytest.raises(ValueError):
            PaperOrderHTTPClient(config(), clock=lambda: T, transport=backend)


def wire_connection(monkeypatch, *, stage=None, error=None, status=200, body=None, length=None):
    connection = Mock()
    connection.getresponse.return_value.status = status
    connection.getresponse.return_value.getheader.return_value = length
    connection.getresponse.return_value.read.return_value = reply().body if body is None else body
    if stage:
        getattr(connection, stage).side_effect = error
    constructor = Mock(return_value=connection)
    monkeypatch.setattr(http.client, "HTTPSConnection", constructor)
    return connection, constructor


@pytest.mark.parametrize("operation", [Operation.SUBMIT, Operation.LOOKUP])
def test_dormant_wire_fixed_tls_direct_connection(monkeypatch, operation):
    connection, constructor = wire_connection(monkeypatch)
    monkeypatch.setenv("HTTPS_PROXY", "https://evil.example")
    monkeypatch.setenv("HTTP_PROXY", "http://evil.example")
    request = OrderHTTPRequest(operation, order())
    assert _wire_exchange(request, config()).status == 200
    args, kwargs = constructor.call_args
    assert args == ("paper-api.alpaca.markets",) and kwargs["port"] == 443
    assert kwargs["context"].check_hostname and kwargs["context"].verify_mode == ssl.CERT_REQUIRED
    connection.request.assert_called_once()
    assert connection.request.call_args.args == (request.method, request.target)
    assert connection.request.call_args.kwargs["body"] == request.body
    assert connection.request.call_args.kwargs["headers"]["APCA-API-KEY-ID"] == CREDS.key
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    "stage,sent", [("connect", False), ("request", True), ("getresponse", True)]
)
@pytest.mark.parametrize(
    "error,code",
    [
        (TimeoutError("dummy private details"), C.TIMEOUT),
        (OSError("dummy private details"), C.CONNECTION),
        (ssl.SSLError("dummy private details"), C.TLS),
    ],
)
def test_dormant_wire_failure_boundary_no_retry(monkeypatch, stage, sent, error, code):
    connection, _ = wire_connection(monkeypatch, stage=stage, error=error)
    fault = _wire_exchange(OrderHTTPRequest(Operation.SUBMIT, order()), config())
    assert fault == HTTPFault(code, sent)
    assert connection.request.call_count <= 1
    assert "private" not in repr(fault)


@pytest.mark.parametrize("status", [301, 302, 307, 308, 401, 403, 422, 429, 503])
def test_wire_never_reads_error_bodies_or_redirects(monkeypatch, status):
    connection, constructor = wire_connection(
        monkeypatch, status=status, body=CREDS.secret.encode()
    )
    result = _wire_exchange(OrderHTTPRequest(Operation.SUBMIT, order()), config())
    assert result == HTTPReply(status, b"")
    connection.getresponse.return_value.read.assert_not_called()
    assert constructor.call_count == 1 and connection.request.call_count == 1


@pytest.mark.parametrize(
    "length,body",
    [
        ("0", b"abc"),
        ("3", b"ab"),
        ("-1", b""),
        ("2097153", b""),
        ("no", b""),
        (None, b"x" * (2 * 1024 * 1024 + 1)),
    ],
)
def test_response_size_or_truncation_is_rejected(monkeypatch, length, body):
    connection, _ = wire_connection(monkeypatch, body=body, length=length)
    with pytest.raises(OrderHTTPError) as e:
        _wire_exchange(OrderHTTPRequest(Operation.SUBMIT, order()), config())
    assert e.value.code is C.MALFORMED
    connection.close.assert_called_once()


def test_unexpected_exception_payload_never_escapes(monkeypatch, caplog, capsys):
    connection, _ = wire_connection(monkeypatch, stage="request", error=RuntimeError(CREDS.secret))
    with pytest.raises(OrderHTTPError) as e:
        _wire_exchange(OrderHTTPRequest(Operation.SUBMIT, order()), config())
    assert str(e.value) == C.MALFORMED.value and e.value.__suppress_context__
    connection.close.assert_called_once()
    assert CREDS.secret not in caplog.text + capsys.readouterr().out + str(e.value)


def test_http_client_cannot_mutate_or_be_installed_into_durable_coordinator(tmp_path):
    from test_coordination import Setup

    from alphaforge.paper.coordination import PaperCoordinator

    s = Setup(tmp_path / "coord.sqlite3")
    before = s.path.read_bytes()
    c, transport = client([reply()])
    assert c.submit(order()).outcome is O.ACCEPTED
    assert s.core.inspect().kill_switch and not s.core.inspect().prepared
    assert s.path.read_bytes() == before
    assert not s.transport.requests
    s.core.close()
    for backend in (transport, PaperOrderHTTPTransport()):
        with pytest.raises(ValueError):
            PaperCoordinator.open(
                s.path, binding=s.registration, clock=lambda: s.at, transport=backend
            )
        assert s.path.read_bytes() == before


@pytest.mark.parametrize(
    "field",
    [
        "filled_avg_price",
        "client_order_id",
        "extended_hours",
        "time_in_force",
        "qty",
        "submitted_at",
    ],
)
def test_missing_required_fields_remain_missing(field):
    data = response()
    del data[field]
    c, _ = client([HTTPReply(200, json.dumps(data).encode())])
    assert c.submit(order()).evidence is None


@pytest.mark.parametrize("field", ["origin", "operation", "order"])
def test_wire_revalidates_mutated_frozen_request_before_connection(monkeypatch, field):
    request = OrderHTTPRequest(Operation.SUBMIT, order())
    object.__setattr__(request, field, "https://evil.example")
    connection, constructor = wire_connection(monkeypatch)
    with pytest.raises(ValueError):
        _wire_exchange(request, config())
    constructor.assert_not_called()
    connection.request.assert_not_called()


@pytest.mark.parametrize("budget", [D("NaN"), D("Infinity"), D("-0.01"), D(".001"), True])
def test_invalid_fee_budget_cannot_be_encoded(budget):
    with pytest.raises(ValueError):
        replace(order(), intent=replace(order().intent, fee_budget=budget))


def test_wrong_expected_account_blocks_before_exchange():
    tr = SyntheticOrderHTTP((reply(),))
    c = PaperOrderHTTPClient(config(account_id=ASSET), clock=lambda: T, transport=tr)
    assert c.submit(order()).code is C.CONFLICT
    assert not tr.requests


def test_same_account_claim_is_context_only_not_authenticated_identity():
    c, _ = client([reply(account_id=ACCOUNT)])
    result = c.submit(order())
    assert result.evidence.expected_account_id == ACCOUNT
    assert json.loads(result.to_json())["account_identity_verified"] is False
    assert result.operation is Operation.SUBMIT


def test_request_secret_material_never_reaches_synthetic_exchange():
    c, transport = client([reply()])
    result = c.submit(replace(order(), client_order_id=CREDS.secret))
    assert result.disposition is W.NOT_SENT and result.evidence is None
    assert not transport.requests


def test_unknown_status_can_be_queried_without_resend_but_never_authorizes():
    c, transport = client([reply(status="new_unknown_state"), reply()])
    assert c.submit(order()).code is C.UNSUPPORTED
    observation = c.lookup(order())
    assert observation.outcome is O.OBSERVED and not observation.trading_authorized
    assert c.submit(order()).code is C.DUPLICATE
    assert [r.method for r in transport.requests] == ["POST", "GET"]


def test_precision_hash_and_timestamp_retention_are_deterministic():
    a, _ = client([reply()])
    b, _ = client([reply()])
    ea, eb = a.submit(order()).evidence, b.submit(order()).evidence
    assert ea == eb
    assert dict(ea.order.timestamps)["updated_at"].endswith("123456789Z")
    c, _ = client([reply()])
    with localcontext() as ctx:
        ctx.prec = 2
        assert c.submit(order()).evidence == ea


def test_invalid_http_status_type_and_large_body_fail_closed():
    for value in (
        HTTPReply(True, b""),
        HTTPReply(99, b""),
        HTTPReply(200, "not bytes"),
        HTTPReply(200, b"x" * (2 * 1024 * 1024 + 1)),
    ):
        c, _ = client([value])
        assert c.submit(order()).outcome is O.MALFORMED


def test_exchange_crash_is_never_converted_to_success_or_automatic_retry(monkeypatch):
    class Crash(BaseException):
        pass

    c, transport = client([reply()])
    original = SyntheticOrderHTTP.exchange

    def interrupted(self, request, cfg):
        original(self, request, cfg)
        raise Crash()

    monkeypatch.setattr(SyntheticOrderHTTP, "exchange", interrupted)
    with pytest.raises(Crash):
        c.submit(order())
    assert c.submit(order()).code is C.DUPLICATE and len(transport.requests) == 1


def test_client_exception_is_safely_reported_without_private_message(monkeypatch):
    c, _ = client([reply()])

    def fail(*args):
        raise RuntimeError(CREDS.secret)

    monkeypatch.setattr(SyntheticOrderHTTP, "exchange", fail)
    result = c.submit(order())
    assert result.outcome is O.MALFORMED and result.disposition is W.POTENTIALLY_SENT
    assert CREDS.secret not in result.to_json() + repr(result)


@pytest.mark.parametrize("code", ["timeout", "tls_error", C.SERVER, None])
def test_fault_classification_is_typed_and_closed(code):
    with pytest.raises(ValueError):
        HTTPFault(code, True)
