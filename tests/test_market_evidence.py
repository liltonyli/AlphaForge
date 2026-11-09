"""Authored market observations; real network, credentials, storage and execution trapped."""

import hashlib
import http.client
import json
import socket
import sqlite3
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import test_alpaca_readonly as raw
import test_readiness as readiness

from alphaforge.paper import get_compatibility as checker
from alphaforge.paper.alpaca_readonly import AlpacaPaperReadOnly, PaperHTTPTransport, _get_https
from alphaforge.paper.codec import dumps
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.evidence_bridge import bridge_paper_observations
from alphaforge.paper.fake_execution import FakeExecutionAdapter
from alphaforge.paper.market_evidence import (
    DATA_HOST,
    MarketDataHTTP,
    MarketEvidenceClient,
    MarketRequest,
    PaperEvidenceHTTP,
)
from alphaforge.paper.market_evidence import (
    MarketEndpoint as E,
)
from alphaforge.paper.market_evidence import (
    QuoteFeed as F,
)
from alphaforge.paper.order_http import PaperOrderHTTPTransport
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.readiness_models import SessionClockBasis as Clock
from alphaforge.paper.readonly_models import (
    PaperReadConfig,
    ReadOnlyError,
    timestamp_ns,
)
from alphaforge.paper.readonly_models import (
    ReadErrorCode as C,
)

AT = datetime(2026, 11, 10, 16, tzinfo=UTC)
ASSET = "00000000-0000-0000-0000-000000000003"
QUOTE_TIME = "2026-11-10T15:59:59.123456789Z"
CONFIG = PaperReadConfig(enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT)


def forbidden(*args, **kwargs):
    pytest.fail("real network, private files, storage or execution touched")


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    for obj, name in (
        (socket, "create_connection"),
        (socket.socket, "connect"),
        (socket.socket, "connect_ex"),
        (http.client, "HTTPSConnection"),
        (sqlite3, "connect"),
        (DurablePaperCore, "open"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "set_kill_switch"),
        (PaperOrderHTTPTransport, "exchange"),
        (checker, "load_credentials"),
        (checker, "load_identity"),
    ):
        monkeypatch.setattr(obj, name, forbidden)
    original = Path.open

    def safe_open(path, *args, **kwargs):
        if path.name.startswith(".env") or ".paper-identity" in str(path):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", safe_open)


def asset(**changes):
    return {
        "symbol": "SPY",
        "id": ASSET,
        "class": "us_equity",
        "status": "active",
        "tradable": True,
        "currency": "USD",
        "price_increment": "0.01",
        **changes,
    }


def quote(**changes):
    return {
        "symbol": "SPY",
        "quote": {"bp": "99.123456", "ap": "99.123457", "t": QUOTE_TIME},
        **changes,
    }


def session(**changes):
    return {
        "timestamp": "2026-11-10T16:00:00Z",
        "is_open": True,
        "next_open": "2026-11-11T14:30:00Z",
        "next_close": "2026-11-10T21:00:00Z",
        **changes,
    }


class FakeGET:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, request, config):
        request.__post_init__()
        self.calls.append(request)
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value if type(value) is tuple else (200, json.dumps(value).encode())


def client(*responses, feed=F.SIP, basis=Clock.ACQUISITION_UTC, clock=lambda: AT):
    fake = FakeGET(*responses)
    return MarketEvidenceClient(
        "SPY",
        feed,
        CONFIG,
        paper_transport=fake,
        quote_transport=fake,
        clock_basis=basis,
        clock=clock,
    ), fake


def check_public(report):
    encoded = json.dumps(report)
    for secret in (
        raw.ACCOUNT,
        ASSET,
        raw.CREDS.key,
        raw.CREDS.secret,
        "PRIVATE",
        "2000.01",
        QUOTE_TIME,
    ):
        assert secret not in encoded
    assert report["trading_authorized"] is False
    assert report["reconciled"] is False and report["atomic"] is False


def evaluate(market, *, at=AT, monkeypatch=None):
    request, _, policy = readiness.inputs.__wrapped__()
    broker, _ = raw.client(
        raw.account(), raw.account(), [], raw.account(), raw.account(), [], raw.account()
    )
    report = checker.check_compatibility(broker, request, policy, clock=lambda: at, market=market)
    check_public(report)
    return report


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "HEAD", "get"])
@pytest.mark.parametrize("endpoint", list(E))
def test_only_get(method, endpoint):
    with pytest.raises(ReadOnlyError):
        MarketRequest(endpoint, "SPY", F.SIP if endpoint is E.QUOTATION else None, method)


@pytest.mark.parametrize(
    "symbol",
    ["SPY/../account", "https://evil.invalid", "//evil", "SPY?x=y", "spy", "BTCUSD", "", None],
)
def test_symbol_allowlist(symbol):
    with pytest.raises(ReadOnlyError):
        MarketEvidenceClient(symbol, F.SIP)


@pytest.mark.parametrize("feed", [None, "sip", "SIP", "sip&redirect=evil", "boats", True])
def test_feed_must_be_explicit_and_typed(feed):
    with pytest.raises(ReadOnlyError):
        MarketEvidenceClient("SPY", feed)


@pytest.mark.parametrize("read", ["read_asset", "read_quotation", "read_session"])
def test_default_client_never_connects(read):
    c = MarketEvidenceClient("SPY", F.SIP)
    with pytest.raises(ReadOnlyError) as caught:
        getattr(c, read)()
    assert caught.value.code is C.OFFLINE


def test_transport_origin_separation_and_request_immutability():
    for transport, req in (
        (PaperEvidenceHTTP(), MarketRequest(E.QUOTATION, "SPY", F.SIP)),
        (MarketDataHTTP(), MarketRequest(E.ASSET, "SPY")),
        (MarketDataHTTP(), MarketRequest(E.SESSION, "SPY")),
    ):
        with pytest.raises(ReadOnlyError):
            transport.get(req, CONFIG)
    req = MarketRequest(E.ASSET, "SPY")
    with pytest.raises(FrozenInstanceError):
        req.symbol = "NVDA"
    object.__setattr__(req, "symbol", "SPY?x=y")
    with pytest.raises(ReadOnlyError):
        PaperEvidenceHTTP().get(req, CONFIG)


@pytest.mark.parametrize(
    "host,path",
    [
        ("api.alpaca.markets", "/v2/clock"),
        ("paper-api.alpaca.markets.evil", "/v2/clock"),
        ("https://paper-api.alpaca.markets", "/v2/clock"),
        ("paper-api.alpaca.markets", "//evil/v2/clock"),
        ("data.alpaca.markets", "/v2/account"),
        ("paper-api.alpaca.markets", "/v2/stocks/SPY/quotes/latest"),
        ("paper-api.alpaca.markets", "/v2/clock#x"),
    ],
)
def test_private_tls_host_and_path_guard(host, path):
    with pytest.raises(ReadOnlyError):
        _get_https(host, path, CONFIG)


def test_asset_exact_mapping_no_currency_or_tick_inference():
    c, fake = client(asset())
    capture = c.read_asset()
    assert capture.evidence.asset_id == ASSET and capture.evidence.price_increment == D(".01")
    assert capture.evidence.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert capture.evidence.stamp.reference == "https://paper-api.alpaca.markets/v2/assets/SPY"
    assert (
        capture.evidence.stamp.artifact_sha256
        == hashlib.sha256(json.dumps(asset()).encode()).hexdigest()
    )
    assert fake.calls == [MarketRequest(E.ASSET, "SPY")]
    missing = asset()
    for field in ("id", "class", "currency", "status", "tradable", "price_increment"):
        del missing[field]
    c, _ = client(missing)
    value = c.read_asset().evidence
    assert all(
        getattr(value, f) is None
        for f in ("asset_id", "asset_class", "currency", "status", "tradable", "price_increment")
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"symbol": "QQQ"},
        {"symbol": None},
        {"id": "bad"},
        {"id": "00000000-0000-0000-0000-000000000000"},
        {"class": "crypto"},
        {"tradable": "true"},
        {"price_increment": "0"},
        {"price_increment": "-0.01"},
        {"price_increment": "0.0000001"},
    ],
)
def test_invalid_or_unsupported_asset(changes):
    c, _ = client(asset(**changes))
    with pytest.raises(ReadOnlyError):
        c.read_asset()


@pytest.mark.parametrize(
    "field,value", [("status", "inactive"), ("tradable", False), ("currency", "EUR")]
)
def test_known_asset_restrictions_reach_readiness(field, value):
    c, _ = client(asset(**{field: value}), quote(), session())
    report = evaluate(c)
    assert report["readiness"] == "BLOCKED"
    assert "account_or_asset_restricted" in report["findings"]


@pytest.mark.parametrize(
    "feed,expected", [(F.SIP, "INDETERMINATE"), (F.IEX, "BLOCKED"), (F.DELAYED_SIP, "BLOCKED")]
)
def test_feed_is_never_upgraded(feed, expected):
    c, fake = client(asset(), quote(), session(), feed=feed)
    report = evaluate(c)
    assert report["readiness"] == expected
    assert fake.calls[1].parameters() == {"feed": feed.value, "currency": "USD"}


def test_quote_exact_decimal_and_original_nanoseconds():
    c, _ = client(quote())
    with localcontext() as ctx:
        ctx.prec = 2
        capture = c.read_quotation()
    value = capture.evidence
    assert value.bid == D("99.123456") and value.ask == D("99.123457")
    assert dict(capture.original_timestamps)["t"] == QUOTE_TIME
    assert capture.timestamp_ns("t") == timestamp_ns("2026-11-10T15:59:59Z") + 123456789
    assert value.quoted_at.microsecond == 123456
    assert value.stamp.started_at == value.stamp.completed_at == AT
    assert capture.request.parameters() == {"feed": "sip", "currency": "USD"}


@pytest.mark.parametrize("side", ["bp", "ap"])
@pytest.mark.parametrize("bad", ["0", "-1", "NaN", "Infinity", "1e999999", "0.0000001", True])
def test_quote_invalid_financial_values(side, bad):
    data = quote()
    data["quote"][side] = bad
    c, _ = client(data)
    with pytest.raises(ReadOnlyError):
        c.read_quotation()


@pytest.mark.parametrize("side", ["bp", "ap", "t"])
def test_missing_quote_fields_are_not_filled(side):
    data = quote()
    del data["quote"][side]
    c, _ = client(asset(), data, session())
    report = evaluate(c)
    assert report["readiness"] == "INDETERMINATE" and "quotation" in report["missing_evidence"]


@pytest.mark.parametrize(
    "changes",
    [
        {"symbol": "QQQ"},
        {"feed": "iex"},
        {"currency": "EUR"},
        {"quote": {"bp": "100", "ap": "99", "t": QUOTE_TIME}},
        {"quote": {"bp": "99", "ap": "100", "t": "2026-11-10T16:00:00+00:60"}},
    ],
)
def test_quote_conflicting_identity_or_data(changes):
    c, _ = client(quote(**changes))
    with pytest.raises(ReadOnlyError):
        c.read_quotation()


def test_unverified_and_future_quote_times_remain_unverified():
    c, _ = client(quote(), basis=Clock.UNVERIFIED)
    capture = c.read_quotation()
    assert capture.clock_basis is Clock.UNVERIFIED
    assert capture.evidence.quoted_at is None and capture.timestamp_ns("t") is not None
    future = quote(quote={"bp": "99", "ap": "100", "t": "2026-11-10T16:00:00.000000001Z"})
    c, _ = client(future)
    capture = c.read_quotation()
    assert capture.clock_basis is Clock.ACQUISITION_UTC
    assert capture.evidence.quoted_at is None
    assert capture.timestamp_ns("t") == timestamp_ns(AT) + 1


def test_stale_quote_is_blocked_by_existing_readiness():
    data = quote(quote={"bp": "99", "ap": "100", "t": "2026-11-10T15:59:40Z"})
    c, _ = client(asset(), data, session())
    report = evaluate(c)
    assert report["readiness"] == "BLOCKED" and "stale_evidence" in report["findings"]


@pytest.mark.parametrize(
    "changes",
    [
        {"timestamp": "not-a-time"},
        {"next_open": "2026-11-11T14:30:00+01:99"},
        {"is_open": "true"},
        {"is_open": False},
        {"next_open": "2026-11-10T14:30:00Z"},
        {"next_close": "2026-11-10T20:00:00Z"},
    ],
)
def test_clock_contradictions_are_not_repaired(changes):
    c, _ = client(session(**changes))
    with pytest.raises(ReadOnlyError):
        c.read_session()


@pytest.mark.parametrize("field", ["timestamp", "next_open", "next_close", "is_open"])
def test_missing_clock_values_are_explicit(field):
    data = session()
    del data[field]
    c, _ = client(asset(), quote(), data)
    report = evaluate(c)
    assert report["readiness"] == "INDETERMINATE" and "session" in report["missing_evidence"]


@pytest.mark.parametrize("basis", [Clock.UNVERIFIED, Clock.ACQUISITION_UTC])
def test_clock_skew_does_not_become_verified(basis):
    c, _ = client(session(timestamp="2026-11-10T15:59:59Z"), basis=basis)
    value = c.read_session().evidence
    assert value.clock_basis is Clock.UNVERIFIED and value.observed_at is None


@pytest.mark.parametrize(
    "point,opened,opening,closing,next_open,next_close",
    [
        (
            "2026-10-30T16:00:00Z",
            True,
            "2026-10-30T13:30:00Z",
            "2026-10-30T20:00:00Z",
            "2026-11-02T14:30:00Z",
            "2026-10-30T20:00:00Z",
        ),
        (
            "2026-11-02T16:00:00Z",
            True,
            "2026-11-02T14:30:00Z",
            "2026-11-02T21:00:00Z",
            "2026-11-03T14:30:00Z",
            "2026-11-02T21:00:00Z",
        ),
        ("2026-11-07T16:00:00Z", False, None, None, "2026-11-09T14:30:00Z", "2026-11-09T21:00:00Z"),
        ("2026-11-26T16:00:00Z", False, None, None, "2026-11-27T14:30:00Z", "2026-11-27T18:00:00Z"),
        (
            "2026-11-27T16:00:00Z",
            True,
            "2026-11-27T14:30:00Z",
            "2026-11-27T18:00:00Z",
            "2026-11-30T14:30:00Z",
            "2026-11-27T18:00:00Z",
        ),
        (
            "2026-11-27T18:00:01Z",
            False,
            "2026-11-27T14:30:00Z",
            "2026-11-27T18:00:00Z",
            "2026-11-30T14:30:00Z",
            "2026-11-30T21:00:00Z",
        ),
    ],
)
def test_authored_calendar_examples(point, opened, opening, closing, next_open, next_close):
    at = datetime.fromisoformat(point)
    data = session(timestamp=point, is_open=opened, next_open=next_open, next_close=next_close)
    c, _ = client(data, clock=lambda: at)
    capture = c.read_session()
    value = capture.evidence
    assert value.market_open is opened and value.observed_at == at
    assert value.opens_at == (None if opening is None else datetime.fromisoformat(opening))
    assert value.closes_at == (None if closing is None else datetime.fromisoformat(closing))
    assert dict(capture.original_timestamps) == {
        k: data[k] for k in ("timestamp", "next_open", "next_close")
    }


@pytest.mark.parametrize("status", [301, 302, 307, 401, 403, 404, 429, 500])
@pytest.mark.parametrize("read", ["read_asset", "read_quotation", "read_session"])
def test_http_failures_no_retry_or_feed_fallback(status, read):
    c, fake = client((status, b"PRIVATE " + raw.CREDS.secret.encode()))
    with pytest.raises(ReadOnlyError) as caught:
        getattr(c, read)()
    assert raw.CREDS.secret not in str(caught.value)
    assert "PRIVATE" not in str(caught.value) and len(fake.calls) == 1


@pytest.mark.parametrize(
    "response",
    [
        TimeoutError("PRIVATE"),
        ConnectionResetError("PRIVATE"),
        (200, b'{"symbol":"SPY","symbol":"QQQ"}'),
        (200, b'{"x":"\\ud800"}'),
        (200, b"{}"),
        (200, b"{"),
        (200, json.dumps({"x": raw.CREDS.secret}).encode()),
    ],
)
def test_malformed_failures_have_fixed_diagnostics(response):
    c, _ = client(response)
    with pytest.raises(ReadOnlyError) as caught:
        c.read_quotation()
    assert "PRIVATE" not in str(caught.value) and raw.CREDS.secret not in repr(caught.value)


def test_compatibility_mapping_retains_missing_fees_funds_local(monkeypatch):
    captures = []

    def inspect(request, inputs, policy, **kwargs):
        captures.append(inputs)
        return bridge_paper_observations(request, inputs, policy, **kwargs)

    monkeypatch.setattr(checker, "bridge_paper_observations", inspect)
    c, _ = client(asset(), quote(), session())
    result = evaluate(c)
    assert result["market_checks"] == {"asset": "PASS", "quotation": "PASS", "session": "PASS"}
    assert result["missing_evidence"] == ["fees", "funds", "local"]
    assert result["readiness"] == "INDETERMINATE" and result["bridge_mapping"] == "PASS"
    inputs = captures[0]
    assert inputs.asset.asset_id == ASSET and inputs.quotation.feed == "sip"
    assert inputs.session.opens_at == datetime(2026, 11, 10, 14, 30, tzinfo=UTC)
    assert inputs.fees is inputs.funds is inputs.local is None
    assert all(
        getattr(inputs, field).stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
        for field in ("asset", "quotation", "session")
    )


def test_failed_market_read_is_not_missing_evidence_success():
    c, fake = client(asset(), (403, b"PRIVATE"))
    report = evaluate(c)
    assert report["status"] == "FAILED" and report["readiness"] == "ERROR"
    assert report["market_checks"] == {"asset": "PASS", "quotation": "FAIL", "session": "NOT_RUN"}
    assert report["failure_category"] == "authorization_failed" and len(fake.calls) == 2


def test_default_market_cli_is_offline_and_requires_feed_before_loading(monkeypatch, capsys):
    monkeypatch.setattr(checker, "MarketEvidenceClient", forbidden)
    assert checker.main(["--include-market-evidence", "--quote-feed", "sip"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "OFFLINE"
    assert (
        checker.main(
            [
                "--allow-paper-get",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                "unused.json",
                "--include-market-evidence",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED"


@pytest.mark.parametrize(
    "host,path",
    [
        ("paper-api.alpaca.markets", "/v2/clock?redirect=evil"),
        ("paper-api.alpaca.markets", "/v2/assets/SPY?currency=EUR"),
        (DATA_HOST, "/v2/stocks/SPY/quotes/latest"),
        (DATA_HOST, "/v2/stocks/SPY/quotes/latest?feed=sip&feed=iex&currency=USD"),
        (DATA_HOST, "/v2/stocks/SPY/quotes/latest?feed=sip&currency=USD&proxy=evil"),
        (DATA_HOST, "/v2/stocks/SPY/quotes/latest?feed=boats&currency=USD"),
        (DATA_HOST, "/v2/stocks/SPY/quotes/latest?feed=sip&currency=EUR"),
        (
            "paper-api.alpaca.markets",
            "/v2/orders?status=open&limit=500&direction=asc&nested=false&url=evil",
        ),
    ],
)
def test_unsupported_wire_query_parameters_never_connect(host, path):
    with pytest.raises(ReadOnlyError):
        _get_https(host, path, CONFIG)


@pytest.mark.parametrize("endpoint", list(E))
@pytest.mark.parametrize("status", [200, 302, 403])
def test_real_wire_fixed_hosts_tls_queries_no_proxy_or_redirect(monkeypatch, endpoint, status):
    calls = []
    body = b'{"private":"PRIVATE"}'

    class Connection:
        def __init__(self, host, *, timeout, context):
            assert host == (DATA_HOST if endpoint is E.QUOTATION else "paper-api.alpaca.markets")
            assert context.check_hostname and context.verify_mode.name == "CERT_REQUIRED"
            assert timeout == 3.0
            self.sock = self
            calls.append(("host", host))

        def connect(self):
            pass

        def settimeout(self, value):
            assert value == 10.0

        def request(self, method, path, *, headers):
            assert method == "GET" and headers["APCA-API-KEY-ID"] == raw.CREDS.key
            assert headers["APCA-API-SECRET-KEY"] == raw.CREDS.secret
            parsed = urlsplit(path)
            if endpoint is E.QUOTATION:
                assert parsed.path == "/v2/stocks/SPY/quotes/latest"
                assert parse_qs(parsed.query) == {"feed": ["sip"], "currency": ["USD"]}
            else:
                assert path == ("/v2/clock" if endpoint is E.SESSION else "/v2/assets/SPY")
            calls.append((method, path))

        def getresponse(self):
            return self

        def getheader(self, name):
            if name == "Content-Length":
                return str(len(body))
            return "https://evil.invalid/PRIVATE"

        def read(self, size):
            assert status == 200  # Error/redirect bodies and Location must be discarded.
            return body

        def close(self):
            calls.append(("close",))

    Connection.status = status
    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    monkeypatch.setenv("HTTPS_PROXY", "http://evil.invalid:8080")
    monkeypatch.setenv("ALL_PROXY", "http://evil.invalid:8080")
    request = MarketRequest(endpoint, "SPY", F.SIP if endpoint is E.QUOTATION else None)
    transport = MarketDataHTTP() if endpoint is E.QUOTATION else PaperEvidenceHTTP()
    code, data = transport.get(request, CONFIG)
    assert code == status and data == (body if status == 200 else b"")
    assert len(calls) == 3 and calls[-1] == ("close",)


@pytest.mark.parametrize("clock", [lambda: None, lambda: AT.replace(tzinfo=None)])
def test_missing_or_naive_collection_clock_prevents_get(clock):
    c, fake = client(asset(), clock=clock)
    with pytest.raises(ReadOnlyError) as caught:
        c.read_asset()
    assert caught.value.code is C.CLOCK and fake.calls == []


def test_collection_clock_rollback_is_not_repaired():
    times = iter([AT, AT - timedelta(seconds=1)])
    c, fake = client(quote(), clock=lambda: next(times))
    with pytest.raises(ReadOnlyError) as caught:
        c.read_quotation()
    assert caught.value.code is C.CLOCK and len(fake.calls) == 1


@pytest.mark.parametrize(
    "point,next_open,next_close",
    [
        ("2026-11-10T14:30:00Z", "2026-11-11T14:30:00Z", "2026-11-10T21:00:00Z"),
        ("2026-11-10T20:59:59Z", "2026-11-11T14:30:00Z", "2026-11-10T21:00:00Z"),
        ("2026-11-27T17:59:59Z", "2026-11-30T14:30:00Z", "2026-11-27T18:00:00Z"),
    ],
)
def test_collection_across_session_boundaries_is_not_ready(
    point, next_open, next_close, monkeypatch
):
    t = datetime.fromisoformat(point)
    start, end = t - timedelta(seconds=1), t + timedelta(seconds=2)
    # Six clock samples: asset, quote, clock. Only the session capture straddles its boundary.
    times = iter([start, start, start, start, start, end])
    c, _ = client(
        asset(),
        quote(quote={"bp": "99", "ap": "100", "t": start.isoformat()}),
        session(timestamp=point, next_open=next_open, next_close=next_close),
        clock=lambda: next(times),
    )
    captured = []

    def bridge(request, inputs, policy, **kwargs):
        captured.append(inputs)
        return bridge_paper_observations(request, inputs, policy, **kwargs)

    monkeypatch.setattr(checker, "bridge_paper_observations", bridge)
    request, _, policy = readiness.inputs.__wrapped__()
    request = replace(request, deadline=end + timedelta(seconds=10))
    transport = raw.FakeTransport(
        raw.account(), raw.account(), [], raw.account(), raw.account(), [], raw.account()
    )
    broker = AlpacaPaperReadOnly(CONFIG, transport=transport, clock=lambda: start)
    result = checker.check_compatibility(broker, request, policy, clock=lambda: end, market=c)
    check_public(result)
    assert result["readiness"] in ("BLOCKED", "INDETERMINATE")
    assert "session_observation_time_ambiguous" in result["findings"]
    assert captured[0].session.stamp.started_at == start
    assert captured[0].session.stamp.completed_at == end


@pytest.mark.parametrize(
    "basis,missing",
    [
        ("unverified", {"quotation", "session", "fees", "funds", "local"}),
        ("acquisition_utc", {"fees", "funds", "local"}),
    ],
)
def test_full_cli_with_fake_market_gets_no_real_account_state(
    tmp_path, monkeypatch, capsys, basis, missing
):
    import alphaforge.paper.alpaca_readonly as adapter
    import alphaforge.paper.market_evidence as acquisition

    class FixedDateTime:
        @staticmethod
        def now(tz):
            return AT

    for module in (checker, adapter, acquisition):
        monkeypatch.setattr(module, "datetime", FixedDateTime)
    monkeypatch.setattr(checker, "load_identity", lambda: raw.ACCOUNT)
    monkeypatch.setattr(checker, "load_credentials", lambda: raw.CREDS)
    calls = []

    def fake_get(self, req, config):
        calls.append(req)
        if type(req) is MarketRequest:
            data = {E.ASSET: asset(), E.QUOTATION: quote(), E.SESSION: session()}[req.endpoint]
        else:
            data = raw.account() if req.endpoint.value == "/v2/account" else []
        return 200, json.dumps(data).encode()

    for cls in (PaperHTTPTransport, PaperEvidenceHTTP, MarketDataHTTP):
        monkeypatch.setattr(cls, "get", fake_get)
    request, _, policy = readiness.inputs.__wrapped__()
    path = tmp_path / "context.json"
    path.write_text(dumps((request.intent, request.deadline, policy)))
    assert (
        checker.main(
            [
                "--allow-paper-get",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                str(path),
                "--include-market-evidence",
                "--quote-feed",
                "sip",
                "--market-clock-basis",
                basis,
            ]
        )
        == 0
    )
    output = capsys.readouterr()
    assert output.err == ""
    report = json.loads(output.out)
    check_public(report)
    assert set(report["missing_evidence"]) == missing
    assert report["readiness"] == "INDETERMINATE" and len(calls) == 10


@pytest.mark.parametrize("field", ["currency", "price_increment"])
def test_actual_asset_shape_missing_fields_reaches_readiness(field):
    data = asset()
    del data[field]
    c, _ = client(data, quote(), session())
    result = evaluate(c)
    assert result["readiness"] == "INDETERMINATE" and "asset" in result["missing_evidence"]


@pytest.mark.parametrize(
    "path", ["/v2/clock\n", "/v2/clock\r", "/v2/clock\t", "/v2/clock ", "/v2/clocké"]
)
def test_control_characters_cannot_be_normalized_into_allowed_paths(path):
    with pytest.raises(ReadOnlyError):
        _get_https("paper-api.alpaca.markets", path, CONFIG)


def test_new_request_does_not_extend_legacy_get_allowlist():
    # Existing account/orders/positions clients cannot be given a new request object.
    for endpoint in E:
        req = MarketRequest(endpoint, "SPY", F.SIP if endpoint is E.QUOTATION else None)
        with pytest.raises(ReadOnlyError):
            PaperHTTPTransport().get(req, CONFIG)


def test_captured_objects_do_not_display_sensitive_facts():
    c, _ = client(asset(), quote(), session())
    for capture in (c.read_asset(), c.read_quotation(), c.read_session()):
        for value in (capture, capture.evidence, c, CONFIG):
            for secret in (ASSET, raw.ACCOUNT, raw.CREDS.key, raw.CREDS.secret, QUOTE_TIME):
                assert secret not in repr(value)
