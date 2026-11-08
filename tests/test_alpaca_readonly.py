"""Synthetic GET responses only. Socket connections are forbidden throughout this module."""

import hashlib
import json
import socket
import ssl
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from alphaforge.paper.alpaca_readonly import AlpacaPaperReadOnly, PaperHTTPTransport
from alphaforge.paper.readonly_models import (
    Endpoint,
    OrderSelection,
    OrdersQuery,
    PaperReadConfig,
    ReadErrorCode,
    ReadOnlyError,
    ReadRequest,
    RemoteOrderStatus,
    decimal_value,
    timestamp_ns,
)
from alphaforge.verification.alpaca import Credentials

AT = datetime(2026, 11, 10, 16, tzinfo=UTC)  # Authored observation time, not market evidence.
STAMP = "2026-11-10T15:00:00.123456789Z"
ACCOUNT = "00000000-0000-0000-0000-000000000001"
ASSET = "00000000-0000-0000-0000-000000000002"
CREDS = Credentials("SYNTHETIC-PAPER-KEY", "SYNTHETIC-PAPER-SECRET")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("real network connection forbidden")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


def account(**changes):
    return {
        "id": ACCOUNT,
        "status": "ACTIVE",
        "currency": "USD",
        "cash": "2000.01",
        "buying_power": "1999.99",
        "trading_blocked": False,
        "transfers_blocked": False,
        "account_blocked": False,
        "trade_suspended_by_user": False,
        **changes,
    }


def order(n=10, **changes):
    return {
        "id": str(UUID(int=n)),
        "client_order_id": f"synthetic-{n}",
        "asset_id": ASSET,
        "asset_class": "us_equity",
        "symbol": "SPY",
        "side": "buy",
        "type": "limit",
        "order_class": "simple",
        "qty": "6.25",
        "filled_qty": "0",
        "status": "new",
        "limit_price": "100.005",
        "filled_avg_price": None,
        "created_at": STAMP,
        "submitted_at": STAMP,
        "updated_at": STAMP,
        "filled_at": None,
        "canceled_at": None,
        "expired_at": None,
        "failed_at": None,
        "replaced_at": None,
        **changes,
    }


def position(**changes):
    return {
        "asset_id": ASSET,
        "asset_class": "us_equity",
        "symbol": "SPY",
        "side": "long",
        "qty": "2.5",
        "avg_entry_price": "99.005",
        "market_value": "250.125",
        **changes,
    }


def encoded(data):
    return json.dumps(data).encode()


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, request, config):
        self.calls.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, tuple):
            return response
        return 200, encoded(response)


def client(*responses, **config_changes):
    transport = FakeTransport(*responses)
    config = PaperReadConfig(enabled=True, credentials=CREDS, account_id=ACCOUNT, **config_changes)
    return AlpacaPaperReadOnly(config, transport=transport, clock=lambda: AT), transport


def test_default_is_offline_and_has_no_execution_surface():
    c = AlpacaPaperReadOnly()
    for method in (c.read_account, c.read_orders, c.read_positions):
        with pytest.raises(ReadOnlyError) as caught:
            method()
        assert caught.value.code is ReadErrorCode.OFFLINE
    for name in ("submit", "cancel", "liquidate", "post", "delete", "request"):
        assert not hasattr(c, name)


@pytest.mark.parametrize(
    "config",
    [
        PaperReadConfig(enabled=True),
        PaperReadConfig(enabled=True, credentials=CREDS),
        PaperReadConfig(enabled=True, account_id=ACCOUNT),
    ],
)
def test_explicit_credentials_and_expected_account_required(config):
    fake = FakeTransport()
    with pytest.raises(ReadOnlyError) as caught:
        AlpacaPaperReadOnly(config, transport=fake).read_account()
    assert caught.value.code is ReadErrorCode.CREDENTIALS and fake.calls == []


@pytest.mark.parametrize("method", ["POST", "PATCH", "PUT", "DELETE", "HEAD", "get", "GET\r\n"])
def test_forbidden_methods(method):
    with pytest.raises(ReadOnlyError):
        ReadRequest(Endpoint.ACCOUNT, method=method)


@pytest.mark.parametrize(
    "path",
    [
        "/v2/account",
        "/v2/orders/abc",
        "/v2/positions/SPY",
        "https://api.alpaca.markets/v2/account",
        "//evil.invalid/v2/account",
        "/../v2/account",
    ],
)
def test_no_arbitrary_paths_or_hosts(path):
    with pytest.raises(ReadOnlyError):
        ReadRequest(path)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(connect_timeout=0),
        dict(read_timeout=float("nan")),
        dict(read_timeout=float("inf")),
        dict(page_size=501),
        dict(max_pages=0),
        dict(enabled="yes"),
    ],
)
def test_configuration_bounds(kwargs):
    with pytest.raises(ReadOnlyError):
        PaperReadConfig(**kwargs)


def test_account_exact_decimal_restrictions_and_metadata():
    c, fake = client(account(trading_blocked=True))
    obs = c.read_account()
    value = obs.records[0]
    assert value.cash == Decimal("2000.01") and value.buying_power == Decimal("1999.99")
    assert value.restricted and value.trading_blocked
    assert obs.account_id == ACCOUNT and obs.started_at == obs.completed_at == AT
    assert obs.page_hashes == (hashlib.sha256(encoded(account(trading_blocked=True))).hexdigest(),)
    assert not obs.atomic and not obs.reconciled
    assert fake.calls == [ReadRequest(Endpoint.ACCOUNT)]
    assert ACCOUNT not in repr(obs) and ACCOUNT not in repr(value)
    assert CREDS.key not in repr(c._config) and CREDS.secret not in repr(c._config)


@pytest.mark.parametrize("flag", ["trading_blocked", "account_blocked", "trade_suspended_by_user"])
def test_restrictions_observed_without_authorizing_orders(flag):
    c, _ = client(account(**{flag: True}))
    assert c.read_account().records[0].restricted


@pytest.mark.parametrize(
    "changes",
    [
        dict(id=str(UUID(int=9))),
        dict(currency="EUR"),
        dict(status="UNKNOWN"),
        dict(trading_blocked="false"),
        dict(cash=None),
        dict(cash="-0.01"),
        dict(buying_power="NaN"),
    ],
)
def test_bad_account_rejected(changes):
    c, _ = client(account(**changes))
    with pytest.raises(ReadOnlyError):
        c.read_account()


@pytest.mark.parametrize("missing", ["cash", "buying_power", "id", "currency", "account_blocked"])
def test_missing_fields_are_not_zero_defaults(missing):
    response = account()
    del response[missing]
    c, _ = client(response)
    with pytest.raises(ReadOnlyError):
        c.read_account()


def test_positions_and_account_identity_bracketing():
    c, fake = client(account(), [position()], account(cash="2001"))
    obs = c.read_positions()
    p = obs.records[0]
    assert (p.quantity, p.average_entry_price, p.market_value) == (
        Decimal("2.5"),
        Decimal("99.005"),
        Decimal("250.125"),
    )
    assert [r.endpoint for r in fake.calls] == [
        Endpoint.ACCOUNT,
        Endpoint.POSITIONS,
        Endpoint.ACCOUNT,
    ]
    assert len(obs.identity_hashes) == 2 and obs.identity_hashes[0] != obs.identity_hashes[1]
    assert not obs.atomic and not obs.reconciled


@pytest.mark.parametrize(
    "changes",
    [
        dict(qty="-1"),
        dict(side="short"),
        dict(asset_class="crypto"),
        dict(symbol="BTC/USD"),
        dict(asset_id="bad-id"),
        dict(avg_entry_price="0"),
        dict(market_value="Infinity"),
    ],
)
def test_invalid_or_unsupported_positions(changes):
    c, _ = client(account(), [position(**changes)])
    with pytest.raises(ReadOnlyError):
        c.read_positions()


def test_duplicate_positions_and_wrong_account_at_end_fail():
    for responses in (
        (account(), [position(), position()]),
        (account(), [position()], account(id=str(UUID(int=9)))),
    ):
        c, _ = client(*responses)
        with pytest.raises(ReadOnlyError):
            c.read_positions()


def test_id_pagination_retains_tied_submission_times_and_exact_values():
    c, fake = client(account(), [order(10), order(11)], [order(12)], account(), page_size=2)
    obs = c.read_orders(OrdersQuery(symbols=("SPY",), side="buy"))
    assert [o.client_order_id for o in obs.records] == [
        "synthetic-10",
        "synthetic-11",
        "synthetic-12",
    ]
    assert all(o.quantity == Decimal("6.25") and o.filled_quantity == 0 for o in obs.records)
    assert dict(obs.records[0].timestamps)["submitted_at"] == STAMP  # Nanoseconds preserved.
    requests = [r for r in fake.calls if r.endpoint is Endpoint.ORDERS]
    assert requests[0].cursor is None and requests[1].cursor == str(UUID(int=11))
    assert requests[1].parameters() == {
        "status": "all",
        "limit": "2",
        "direction": "asc",
        "nested": "false",
        "symbols": "SPY",
        "side": "buy",
        "after_order_id": str(UUID(int=11)),
    }
    assert len(obs.page_hashes) == 2 and obs.pagination_exhausted and not obs.atomic


def test_exact_full_page_requires_another_page_even_when_empty():
    c, fake = client(account(), [order(10)], [], account(), page_size=1)
    obs = c.read_orders()
    assert len(obs.records) == 1 and len(obs.page_hashes) == 2 and len(fake.calls) == 4


@pytest.mark.parametrize("status", list(OrderSelection))
def test_empty_lists_are_valid_only_after_successful_requests(status):
    c, _ = client(account(), [], account())
    obs = c.read_orders(OrdersQuery(status=status))
    assert obs.records == () and obs.query.status is status


def test_time_bounds_are_exclusive_local_filters_not_mixed_with_id_cursor():
    old = order(10, created_at="2026-11-10T14:00:00Z", submitted_at="2026-11-10T14:00:00Z")
    c, fake = client(account(), [old, order(11)], [], account(), page_size=2)
    obs = c.read_orders(OrdersQuery(after=datetime(2026, 11, 10, 14, tzinfo=UTC), until=AT))
    assert [o.order_id for o in obs.records] == [str(UUID(int=11))]
    assert all("after" not in r.parameters() and "until" not in r.parameters() for r in fake.calls)


@pytest.mark.parametrize("mode", ["repeat", "client-repeat", "out-of-order", "over-limit"])
def test_broken_pagination(mode):
    second = order(11)
    if mode == "repeat":
        second = order(10)
    if mode == "client-repeat":
        second = order(11, client_order_id="synthetic-10")
    if mode == "out-of-order":
        second = order(11, created_at="2026-11-10T14:00:00Z", submitted_at="2026-11-10T14:00:00Z")
    responses = [account(), [order(10)], [second]]
    if mode == "over-limit":
        responses = [account(), [order(10), second]]
    c, _ = client(*responses, page_size=1)
    with pytest.raises(ReadOnlyError):
        c.read_orders()


def test_page_budget_exhaustion_is_not_complete():
    c, _ = client(account(), [order()], page_size=1, max_pages=1)
    with pytest.raises(ReadOnlyError) as caught:
        c.read_orders()
    assert caught.value.code is ReadErrorCode.PAGINATION and caught.value.completed_pages == 1


@pytest.mark.parametrize(
    "status,code",
    [
        (401, ReadErrorCode.AUTHENTICATION),
        (403, ReadErrorCode.AUTHORIZATION),
        (429, ReadErrorCode.RATE_LIMIT),
        (500, ReadErrorCode.SERVER),
        (503, ReadErrorCode.SERVER),
        (302, ReadErrorCode.REDIRECT),
        (307, ReadErrorCode.REDIRECT),
        (404, ReadErrorCode.HTTP),
    ],
)
def test_http_errors_safe_and_never_retry(status, code):
    c, fake = client((status, (CREDS.secret + ACCOUNT).encode()))
    with pytest.raises(ReadOnlyError) as caught:
        c.read_account()
    assert caught.value.code is code and len(fake.calls) == 1
    assert ACCOUNT not in str(caught.value) and CREDS.secret not in repr(caught.value)


@pytest.mark.parametrize(
    "failure,code",
    [
        (TimeoutError("private"), ReadErrorCode.TIMEOUT),
        (ssl.SSLError("private"), ReadErrorCode.TLS),
        (OSError("private"), ReadErrorCode.CONNECTION),
    ],
)
def test_partial_page_failure_is_typed_not_empty(failure, code):
    c, fake = client(account(), [order()], failure, page_size=1)
    with pytest.raises(ReadOnlyError) as caught:
        c.read_orders()
    assert caught.value.code is code and caught.value.completed_pages == 1
    assert "private" not in str(caught.value) and len(fake.calls) == 3


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "future_status"),
        ("qty", "0"),
        ("qty", "NaN"),
        ("filled_qty", "7"),
        ("status", "filled"),
        ("type", "unknown"),
        ("asset_class", "us_option"),
        ("side", "sell_short"),
        ("order_class", "bracket"),
        ("submitted_at", None),
        ("updated_at", "bad-date"),
        ("client_order_id", "bad\nheader"),
        ("limit_price", "-1"),
        ("notional", "100"),
    ],
)
def test_invalid_orders_fail_closed(field, value):
    c, _ = client(account(), [order(**{field: value})])
    with pytest.raises(ReadOnlyError):
        c.read_orders()


def test_filled_order_requires_consistent_time_price_and_quantity():
    good = order(
        qty="6.25", filled_qty="6.25", filled_avg_price="99.005", status="filled", filled_at=STAMP
    )
    c, _ = client(account(), [good], account())
    assert c.read_orders(OrdersQuery(status=OrderSelection.CLOSED)).records[
        0
    ].filled_quantity == Decimal("6.25")
    c, _ = client(account(), [good])
    with pytest.raises(ReadOnlyError):
        c.read_orders(OrdersQuery(status=OrderSelection.OPEN))


@pytest.mark.parametrize(
    "value",
    [
        "NaN",
        "Infinity",
        "-Infinity",
        "1e99999",
        "1e-99999",
        "-0.001",
        True,
        1.25,
        "",
        "1_000",
        "1/2",
        "9" * 100,
    ],
)
def test_numeric_boundaries_without_float_loss(value):
    with pytest.raises(ReadOnlyError):
        decimal_value(value)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{",
        b"null",
        b"[]",
        b'{"id":1,"id":2}',
        b'{"cash":NaN}',
        b'{"value":"\\ud800"}',
        b'{"cash":1e999999999999999999999999999}',
    ],
)
def test_malformed_or_ambiguous_responses(body):
    c, _ = client((200, body))
    with pytest.raises(ReadOnlyError):
        c.read_account()


@pytest.mark.parametrize("form", ["plain", "unicode", "mixed", "double", "key", "overwritten"])
def test_recoverable_synthetic_credentials_never_return_or_persist(tmp_path, form):
    secret = CREDS.secret
    escaped = "".join(f"\\u{ord(c):04x}" for c in secret)
    contents = {
        "plain": encoded({"private": secret}),
        "unicode": ('{"private":"' + escaped + '"}').encode(),
        "mixed": ('{"private":"SYNTHETIC' + escaped[len("SYNTHETIC") * 6 :] + '"}').encode(),
        "double": encoded({"nested": json.dumps({"private": secret})}),
        "key": ('{"' + escaped + '":"value"}').encode(),
        "overwritten": ('{"private":"' + escaped + '","private":"safe"}').encode(),
    }[form]
    # Independent oracle: JSON decoding with retained pairs recovers the dummy material.
    decoded = json.loads(contents, object_pairs_hook=lambda pairs: pairs)
    assert secret in str(decoded)
    c, _ = client((200, contents))
    with pytest.raises(ReadOnlyError) as caught:
        c.read_account()
    assert CREDS.secret not in str(caught.value) and CREDS.key not in repr(caught.value)
    assert list(tmp_path.iterdir()) == []  # This layer has no artifact writer.


def test_clock_rollback_and_naive_clock_rejected():
    c, _ = client(account())
    c._clock = lambda: AT.replace(tzinfo=None)
    with pytest.raises(ReadOnlyError) as caught:
        c.read_account()
    assert caught.value.code is ReadErrorCode.CLOCK
    ticks = iter((AT, AT - timedelta(seconds=1)))
    c._clock = lambda: next(ticks)
    with pytest.raises(ReadOnlyError) as caught:
        c.read_account()
    assert caught.value.code is ReadErrorCode.CLOCK


def test_https_transport_exact_origin_tls_timeouts_and_no_redirect(monkeypatch):
    calls = []

    class Connection:
        def __init__(self, host, *, timeout, context):
            assert host == "paper-api.alpaca.markets" and timeout == 3
            assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
            self.sock = self

        def connect(self):
            calls.append("connect")

        def settimeout(self, timeout):
            assert timeout == 10

        def request(self, method, path, *, headers):
            assert method == "GET" and path == "/v2/account"
            assert set(headers) == {
                "APCA-API-KEY-ID",
                "APCA-API-SECRET-KEY",
                "Accept",
                "Accept-Encoding",
            }
            calls.append("request")

        def getresponse(self):
            return self

        status = 302

        def read(self, *args):
            pytest.fail("redirect body must not be read")

        def close(self):
            calls.append("close")

    monkeypatch.setattr("http.client.HTTPSConnection", Connection)
    config = PaperReadConfig(enabled=True, credentials=CREDS, account_id=ACCOUNT)
    assert PaperHTTPTransport().get(ReadRequest(Endpoint.ACCOUNT), config) == (302, b"")
    assert calls == ["connect", "request", "close"]


def test_remote_observation_cannot_be_used_as_execution_broker():
    from alphaforge.paper import OfflinePaperCore
    from alphaforge.paper.models import PaperError, PaperLimits

    with pytest.raises(PaperError):
        OfflinePaperCore(
            AlpacaPaperReadOnly(),
            PaperLimits(
                Decimal("2000"), Decimal("2000"), Decimal("2000"), ("SPY",), timedelta(seconds=30)
            ),
            session_id="boundary",
            clock=lambda: AT,
        )


def test_direct_models_validate_financial_values():
    c, _ = client(account())
    value = c.read_account().records[0]
    with pytest.raises(ReadOnlyError):
        replace(value, cash=Decimal("NaN"))


def test_nanosecond_filter_boundary_and_lifecycle_ordering_are_exact():
    lower = datetime(2026, 11, 10, 15, 0, 0, 123456, tzinfo=UTC)
    c, _ = client(account(), [order()], account())
    result = c.read_orders(OrdersQuery(after=lower))
    assert len(result.records) == 1  # .123456789 is strictly after .123456000.
    assert result.records[0].submitted_ns % 1_000_000_000 == 123456789
    c, _ = client(account(), [order(updated_at="2026-11-10T15:00:00.123456788Z")])
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize(
    "status,changes",
    [
        ("partially_filled", {"filled_qty": "0.125", "filled_avg_price": "99.005"}),
        ("canceled", {"canceled_at": STAMP}),
        ("expired", {"expired_at": STAMP}),
        ("rejected", {"failed_at": STAMP}),
        ("replaced", {"replaced_at": STAMP}),
        ("pending_cancel", {}),
        ("done_for_day", {}),
        ("held", {}),
    ],
)
def test_known_statuses_are_observations_not_local_lifecycle_events(status, changes):
    c, _ = client(account(), [order(status=status, **changes)], account())
    observed = c.read_orders().records[0]
    assert observed.status.value == status
    assert observed.filled_average_price == (
        Decimal("99.005") if status == "partially_filled" else None
    )


@pytest.mark.parametrize(
    "kind,changes",
    [
        ("market", {}),
        ("stop", {"stop_price": "101"}),
        ("stop_limit", {"stop_price": "101"}),
        ("trailing_stop", {"trail_percent": "1.5"}),
    ],
)
def test_supported_simple_order_types(kind, changes):
    c, _ = client(account(), [order(type=kind, **changes)], account())
    assert c.read_orders().records[0].order_type == kind


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(status="all"),
        dict(symbols=("SPY", "SPY")),
        dict(symbols=("BTC/USD",)),
        dict(side="sell_short"),
        dict(after=AT.replace(tzinfo=None)),
        dict(after=AT, until=AT),
        dict(symbols=([],)),
    ],
)
def test_invalid_query_never_reaches_transport(kwargs):
    with pytest.raises(ReadOnlyError):
        OrdersQuery(**kwargs)


def test_json_numeric_values_are_exact_and_no_float_is_used_in_normalization():
    c, _ = client(account(cash=2000), [position(qty=0.125)], account())
    assert c.read_positions().records[0].quantity == Decimal("0.125")
    assert decimal_value("1000000000000000000") == Decimal(10**18)
    with pytest.raises(ReadOnlyError):
        decimal_value("1000000000000000001")


@pytest.mark.parametrize(
    "body", [b'{"x":{"a":1,"a":2}}', b'"not an account"', b'{"x":"\\udfff"}', b'{"x":Infinity}']
)
def test_nested_ambiguity_and_invalid_unicode_fail_closed(body):
    c, _ = client((200, body))
    with pytest.raises(ReadOnlyError):
        c.read_account()


@pytest.mark.parametrize("where", ["connect", "request", "getresponse", "read"])
@pytest.mark.parametrize(
    "failure,code",
    [
        (TimeoutError, ReadErrorCode.TIMEOUT),
        (ssl.SSLError, ReadErrorCode.TLS),
        (OSError, ReadErrorCode.CONNECTION),
    ],
)
def test_real_transport_failure_categories_without_a_real_socket(monkeypatch, where, failure, code):
    closed = []

    class Connection:
        def __init__(self, *args, **kwargs):
            self.sock = self

        def check(self, stage):
            if stage == where:
                raise failure("private response must not escape")

        def connect(self):
            self.check("connect")

        def settimeout(self, value):
            pass

        def request(self, *args, **kwargs):
            self.check("request")

        def getresponse(self):
            self.check("getresponse")
            return self

        status = 200

        def getheader(self, name):
            return None

        def read(self, bound):
            self.check("read")
            return encoded(account())

        def close(self):
            closed.append(True)

    monkeypatch.setattr("http.client.HTTPSConnection", Connection)
    config = PaperReadConfig(enabled=True, credentials=CREDS, account_id=ACCOUNT)
    with pytest.raises(ReadOnlyError) as caught:
        PaperHTTPTransport().get(ReadRequest(Endpoint.ACCOUNT), config)
    assert caught.value.code is code and closed == [True]
    assert "private" not in str(caught.value)


@pytest.mark.parametrize(
    "length,body",
    [
        ("-1", b"{}"),
        ("3", b"{}"),
        ("2097153", b"{}"),
        ("not-a-number", b"{}"),
        (None, b"x" * 2097153),
    ],
)
def test_response_limits_and_truncation_fail_closed(monkeypatch, length, body):
    class Connection:
        def __init__(self, *args, **kwargs):
            self.sock = self

        def connect(self):
            pass

        def settimeout(self, value):
            pass

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            return self

        status = 200

        def getheader(self, name):
            return length

        def read(self, bound):
            assert bound == 2097153
            return body

        def close(self):
            pass

    monkeypatch.setattr("http.client.HTTPSConnection", Connection)
    config = PaperReadConfig(enabled=True, credentials=CREDS, account_id=ACCOUNT)
    with pytest.raises(ReadOnlyError):
        PaperHTTPTransport().get(ReadRequest(Endpoint.ACCOUNT), config)


def test_real_transport_refuses_offline_or_forged_request_before_connect(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("must reject before constructing HTTP connection")

    monkeypatch.setattr("http.client.HTTPSConnection", forbidden)
    with pytest.raises(ReadOnlyError):
        PaperHTTPTransport().get(ReadRequest(Endpoint.ACCOUNT), PaperReadConfig())
    request = ReadRequest(Endpoint.ACCOUNT)
    object.__setattr__(request, "endpoint", "https://evil.invalid")
    with pytest.raises(ReadOnlyError):
        PaperHTTPTransport().get(
            request, PaperReadConfig(enabled=True, credentials=CREDS, account_id=ACCOUNT)
        )


def test_observation_interval_records_endpoint_changes_without_claiming_atomicity():
    c, _ = client(account(), [], account(buying_power="1900"))
    count = iter(range(20))
    c._clock = lambda: AT + timedelta(seconds=next(count))
    obs = c.read_positions()
    assert obs.started_at == AT and obs.completed_at > obs.started_at
    assert obs.identity_hashes[0] != obs.identity_hashes[1]
    assert obs.records == () and not obs.atomic and not obs.reconciled


@pytest.mark.parametrize(
    "changes",
    [
        dict(status="canceled", filled_qty="6.25", filled_avg_price="99", canceled_at=STAMP),
        dict(status="pending_cancel", filled_qty="6.25", filled_avg_price="99"),
        dict(status="new", filled_at=STAMP),
        dict(status="partially_filled", filled_qty="1", filled_avg_price="99", filled_at=STAMP),
    ],
)
def test_contradictory_terminal_fill_observations_are_rejected(changes):
    c, _ = client(account(), [order(**changes)])
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize("average", [None, "0", 0, "0.000000000"])
def test_unfilled_average_preserves_documented_zero_or_null(average):
    c, _ = client(account(), [order(status="accepted", filled_avg_price=average)], account())
    observed = c.read_orders(OrdersQuery(status=OrderSelection.OPEN)).records[0]
    assert observed.filled_quantity == 0
    assert observed.filled_average_price == (None if average is None else Decimal(str(average)))
    if average == "0.000000000":
        assert observed.filled_average_price.as_tuple().exponent == -9  # No silent coercion.


@pytest.mark.parametrize("average", [None, "0", "-1", "NaN", "Infinity"])
@pytest.mark.parametrize("filled,status", [("1.25", "partially_filled"), ("6.25", "filled")])
def test_actual_fills_require_positive_average(filled, status, average):
    c, _ = client(
        account(),
        [
            order(
                status=status,
                filled_qty=filled,
                filled_avg_price=average,
                filled_at=STAMP if status == "filled" else None,
            )
        ],
    )
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize("missing", ["filled_avg_price", "filled_qty", "canceled_at"])
def test_fill_and_lifecycle_fields_remain_required(missing):
    value = order(status="accepted", filled_avg_price="0")
    del value[missing]
    c, _ = client(account(), [value])
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize(
    "status",
    [
        "new",
        "partially_filled",
        "done_for_day",
        "pending_cancel",
        "pending_replace",
        "accepted",
        "pending_new",
        "accepted_for_bidding",
        "stopped",
        "suspended",
        "held",
        "calculated",
    ],
)
@pytest.mark.parametrize("terminal_time", ["canceled_at", "expired_at", "failed_at", "replaced_at"])
def test_status_cannot_claim_unrelated_terminal_timestamp(status, terminal_time):
    changes = {"status": status, terminal_time: STAMP}
    if status == "partially_filled":
        changes.update(filled_qty="1.25", filled_avg_price="99.005")
    c, _ = client(account(), [order(**changes)], account())
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize(
    "status,own_time",
    [
        ("filled", "filled_at"),
        ("canceled", "canceled_at"),
        ("expired", "expired_at"),
        ("replaced", "replaced_at"),
        ("rejected", "failed_at"),
    ],
)
@pytest.mark.parametrize("value", [None, STAMP])
def test_terminal_event_timestamp_is_nullable_but_field_is_required(status, own_time, value):
    changes = {"status": status, own_time: value}
    if status == "filled":
        changes.update(filled_qty="6.25", filled_avg_price="99.005")
    c, _ = client(account(), [order(**changes)], account())
    observed = c.read_orders(OrdersQuery(status=OrderSelection.CLOSED)).records[0]
    assert dict(observed.timestamps)[own_time] == value
    assert observed.status is RemoteOrderStatus(status)


@pytest.mark.parametrize(
    "status,own_time,other_time",
    [
        ("filled", "filled_at", "canceled_at"),
        ("canceled", "canceled_at", "expired_at"),
        ("expired", "expired_at", "failed_at"),
        ("replaced", "replaced_at", "canceled_at"),
        ("rejected", "failed_at", "replaced_at"),
    ],
)
def test_terminal_status_rejects_conflicting_event_timestamp(status, own_time, other_time):
    changes = {"status": status, own_time: STAMP, other_time: STAMP}
    if status == "filled":
        changes.update(filled_qty="6.25", filled_avg_price="99.005")
    c, _ = client(account(), [order(**changes)], account())
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize(
    "filled,average,event_time", [("0", None, None), ("6.25", "99.005", STAMP)]
)
def test_calculated_can_represent_done_for_day_or_filled(filled, average, event_time):
    c, _ = client(
        account(),
        [
            order(
                status="calculated",
                filled_qty=filled,
                filled_avg_price=average,
                filled_at=event_time,
            )
        ],
        account(),
    )
    observed = c.read_orders().records[0]
    assert observed.status is RemoteOrderStatus.CALCULATED
    assert observed.filled_quantity == Decimal(filled)


@pytest.mark.parametrize("offset", ["+00:60", "+01:99", "-00:60", "+24:00", "-24:00", "+99:00"])
def test_original_offset_must_be_valid_before_normalization(offset):
    value = "2026-11-09T17:00:00" + offset
    c, _ = client(
        account(), [order(created_at=value, submitted_at=value, updated_at=value)], account()
    )
    with pytest.raises(ReadOnlyError):
        c.read_orders()


@pytest.mark.parametrize(
    "offset,seconds",
    [
        ("Z", 0),
        ("+00:00", 0),
        ("-05:00", -18000),
        ("+05:30", 19800),
        ("+14:00", 50400),
        ("-12:00", -43200),
        ("+23:59", 86340),
    ],
)
def test_valid_offsets_keep_exact_nanoseconds(offset, seconds):
    value = "2026-11-09T17:00:00.123456789" + offset
    baseline = timestamp_ns("2026-11-09T17:00:00.123456789Z")
    assert timestamp_ns(value) == baseline - seconds * 1_000_000_000
    assert timestamp_ns(value) % 1_000_000_000 == 123456789


def test_ordering_uses_instants_across_different_valid_offsets():
    first = "2026-11-10T10:00:00.123456788-05:00"
    second = "2026-11-10T20:30:00.123456789+05:30"
    a = order(10, created_at=first, submitted_at=first, updated_at=first)
    b = order(11, created_at=second, submitted_at=second, updated_at=second)
    c, _ = client(account(), [a, b], account())
    result = c.read_orders()
    assert result.records[1].submitted_ns - result.records[0].submitted_ns == 1
    c, _ = client(account(), [b, a])
    with pytest.raises(ReadOnlyError):
        c.read_orders()
