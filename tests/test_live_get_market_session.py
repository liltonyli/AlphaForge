"""Synthetic owned market captures, replay, and Bridge consumption."""

import hashlib
import http.client
import json
import os
import socket
import sqlite3
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
import test_alpaca_readonly as raw
import test_market_evidence as market_fixtures
import test_readiness as plans
from test_get_compatibility import success_responses
from test_live_get_session import Clock

from alphaforge.paper import get_compatibility as cli
from alphaforge.paper import live_get_session as module
from alphaforge.paper.alpaca_readonly import MAX_RESPONSE_BYTES, PaperHTTPTransport
from alphaforge.paper.evidence_bridge import bridge_paper_observations
from alphaforge.paper.market_evidence import MarketDataHTTP, PaperEvidenceHTTP, QuoteFeed
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.readonly_models import PaperReadConfig, ReadOnlyError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("no real network, credentials, or storage"))
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(http.client, "HTTPSConnection", forbidden)
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    monkeypatch.setattr(cli, "load_credentials", forbidden)
    monkeypatch.setattr(cli, "load_identity", forbidden)


def setup(monkeypatch, *, feed=QuoteFeed.IEX, market_responses=None, paper_responses=None):
    request, _, policy = plans.inputs.__wrapped__()
    clock = Clock()
    monkeypatch.setattr(module, "_utc_now", clock.utc)
    monkeypatch.setattr(module, "monotonic_ns", clock.mono)
    paper = raw.FakeTransport(
        *(success_responses() if paper_responses is None else paper_responses)
    )
    market = market_fixtures.FakeGET(
        *(
            (market_fixtures.asset(), market_fixtures.quote(), market_fixtures.session())
            if market_responses is None
            else market_responses
        )
    )
    monkeypatch.setattr(PaperHTTPTransport, "get", lambda self, req, cfg: paper.get(req, cfg))
    monkeypatch.setattr(PaperEvidenceHTTP, "get", lambda self, req, cfg: market.get(req, cfg))
    monkeypatch.setattr(MarketDataHTTP, "get", lambda self, req, cfg: market.get(req, cfg))
    config = PaperReadConfig(enabled=True, credentials=raw.CREDS, account_id=raw.ACCOUNT)
    session = module.SingleMacPaperGETSession(
        config, request, policy, allow_paper_get=True, market_feed=feed
    )
    return session, paper, market, clock, request, policy


def test_six_scopes_share_one_owned_handle_and_existing_bridge(monkeypatch):
    session, paper, market, _, request, policy = setup(monkeypatch)
    seen = []

    def bridge(*args, **kwargs):
        seen.append(args)
        return bridge_paper_observations(*args, **kwargs)

    monkeypatch.setattr(module, "bridge_paper_observations", bridge)
    handle = session.collect()
    assert len(paper.calls) == 7 and len(market.calls) == 3 and not seen
    assert [r.host for r in market.calls] == [
        "paper-api.alpaca.markets",
        "data.alpaca.markets",
        "paper-api.alpaca.markets",
    ]
    assert market.calls[1].parameters() == {"feed": "iex", "currency": "USD"}
    result = session.consume(handle)
    assert len(paper.calls) == 7 and len(market.calls) == 3 and len(seen) == 1
    assert seen[0][0] == request and seen[0][2] == policy
    inputs = seen[0][1]
    assert inputs.asset == session._market_captures[0].evidence
    assert inputs.quotation == session._market_captures[1].evidence
    assert inputs.session == session._market_captures[2].evidence
    assert inputs.quotation.feed == "iex"
    assert inputs.quotation.quoted_at is None  # Broker clock domain remains unverified.
    assert inputs.source.kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert (inputs.fees, inputs.funds, inputs.local) == (None, None, None)
    assert result.outcome.value == "BLOCKED" and result.trading_authorized is False
    assert session._market_receipts[1].body == json.dumps(market_fixtures.quote()).encode()
    assert (
        inputs.quotation.stamp.artifact_sha256
        == hashlib.sha256(session._market_receipts[1].body).hexdigest()
    )


@pytest.mark.parametrize("change", ["body", "request", "utc", "monotonic", "capture", "tick"])
def test_market_receipt_or_projection_replacement_fails_closed(monkeypatch, change):
    session, _, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    receipt = session._market_receipts[1]
    if change == "body":
        session._market_receipts[1] = replace(receipt, body=b"{}")
    elif change == "request":
        session._market_receipts[1] = replace(
            receipt, request=replace(receipt.request, feed=QuoteFeed.SIP)
        )
    elif change == "utc":
        session._market_receipts[1] = replace(
            receipt, completed_at=receipt.completed_at + timedelta(microseconds=1)
        )
    elif change == "monotonic":
        session._market_receipts[1] = replace(receipt, completed_ns=receipt.completed_ns + 1)
    elif change == "capture":
        session._market_captures = (
            session._market_captures[0],
            replace(session._market_captures[1], original_timestamps=(("t", None),)),
            session._market_captures[2],
        )
    else:
        session._market_ticks.append(session._market_ticks[-1])
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked and session._handle is None


def test_coordinated_market_response_rewrite_is_not_original_evidence(monkeypatch):
    session, _, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    receipt = session._market_receipts[1]
    altered = market_fixtures.quote()
    altered["quote"]["ap"] = "99.123458"
    session._market_receipts[1] = replace(receipt, body=json.dumps(altered).encode())
    replay = module._Replay(
        tuple(session._market_receipts), tuple(session._market_acquisitions), market=True
    )
    ticks = iter(tuple(session._market_ticks))
    session._market_captures = session._read_market(
        session._market_client(replay, lambda: next(ticks))
    )
    assert session._market_captures[1].evidence.ask == Decimal("99.123458")
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked


def test_coordinated_market_receipt_time_shift_is_not_capture_time(monkeypatch):
    session, _, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    delta = timedelta(microseconds=1)
    session._market_receipts = [
        replace(r, started_at=r.started_at + delta, completed_at=r.completed_at + delta)
        for r in session._market_receipts
    ]
    session._market_acquisitions = [
        (request, (start[0] + delta, *start[1:]), (end[0] + delta, *end[1:]))
        for request, start, end in session._market_acquisitions
    ]
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked


@pytest.mark.parametrize("change", ["status", "host", "path", "query", "monotonic", "stamp"])
def test_market_original_request_and_time_facts_are_checked(monkeypatch, change):
    session, _, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    original = session._market_originals[1]
    receipt = session._market_receipts[1]
    if change == "status":
        session._market_receipts[1] = replace(receipt, status=201)
    elif change == "host":
        changed = replace(original, host="api.alpaca.markets")
    elif change == "path":
        changed = replace(original, path="/v2/stocks/QQQ/quotes/latest")
    elif change == "query":
        changed = replace(original, query=(("feed", "sip"), ("currency", "USD")))
    elif change == "monotonic":
        session._market_receipts[1] = replace(receipt, completed_ns=receipt.completed_ns + 1)
        request, start, end = session._market_acquisitions[1]
        session._market_acquisitions[1] = (request, start, (end[0], end[1], end[2] + 1))
    else:
        capture = session._market_captures[1]
        stamp = replace(
            capture.evidence.stamp,
            started_at=capture.evidence.stamp.started_at + timedelta(microseconds=1),
            completed_at=capture.evidence.stamp.completed_at + timedelta(microseconds=1),
        )
        captures = list(session._market_captures)
        captures[1] = replace(capture, evidence=replace(capture.evidence, stamp=stamp))
        session._market_captures = tuple(captures)
    if change in ("host", "path", "query"):
        originals = list(session._market_originals)
        originals[1] = changed
        session._market_originals = tuple(originals)
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked


def test_combined_publication_rechecks_expiry_after_replay(monkeypatch):
    session, paper, market, clock, _, _ = setup(monkeypatch)
    original_verify = session._verify

    def delayed_verify():
        original_verify()
        clock.advance(timedelta(minutes=3))

    session._verify = delayed_verify
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert len(paper.calls) == 7 and len(market.calls) == 3
    assert session._revoked and session._handle is None


@pytest.mark.parametrize(
    "response",
    [
        (403, b"PRIVATE"),
        TimeoutError("PRIVATE"),
        (200, b"{"),
        market_fixtures.asset(symbol="QQQ"),
    ],
)
def test_failed_market_acquisition_discards_entire_bundle(monkeypatch, response):
    session, paper, market, _, _, _ = setup(monkeypatch, market_responses=(response,))
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert len(paper.calls) == 7 and len(market.calls) == 1
    assert session._revoked and session._handle is None
    assert not session._receipts and not session._market_receipts


def test_market_feed_substitution_and_expiry(monkeypatch):
    session, _, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    session._market_feed = QuoteFeed.SIP
    with pytest.raises(ReadOnlyError):
        session.consume(handle)
    assert session._revoked

    other, _, _, clock, _, _ = setup(monkeypatch)
    other_handle = other.collect()
    clock.advance(timedelta(minutes=3))
    with pytest.raises(ReadOnlyError):
        other.consume(other_handle)


@pytest.mark.parametrize(
    "response",
    [
        (403, b"PRIVATE"),
        TimeoutError("PRIVATE"),
        (200, b"{"),
        (200, b"x" * (MAX_RESPONSE_BYTES + 1)),
    ],
)
def test_quote_failure_never_falls_back_or_publishes(monkeypatch, response):
    session, paper, market, _, _, _ = setup(
        monkeypatch,
        market_responses=(market_fixtures.asset(), response),
    )
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert len(paper.calls) == 7
    assert [request.feed for request in market.calls] == [None, QuoteFeed.IEX]
    assert session._revoked and session._handle is None
    assert not session._receipts and not session._market_receipts


def test_incomplete_open_pages_prevent_market_collection(monkeypatch):
    session, _, market, _, _, _ = setup(
        monkeypatch,
        paper_responses=(raw.account(), raw.account(), [raw.order()], (403, b"PRIVATE")),
    )
    with pytest.raises(ReadOnlyError):
        session.collect()
    assert market.calls == [] and session._revoked


def test_cross_thread_and_forked_session_cannot_consume_market_bundle(monkeypatch):
    session, _, _, _, _, _ = setup(monkeypatch)
    handle = session.collect()
    outcomes = []

    def other_thread():
        try:
            session.consume(handle)
        except ReadOnlyError:
            outcomes.append("DENIED")

    thread = threading.Thread(target=other_thread)
    thread.start()
    thread.join(timeout=3)
    assert not thread.is_alive() and outcomes == ["DENIED"]
    assert session.consume(handle).trading_authorized is False


@pytest.mark.skipif(not hasattr(os, "fork"), reason="os.fork unavailable")
def test_inherited_market_handle_is_not_reused_after_fork(monkeypatch):
    # Use the existing isolated single-thread process helper for the fork probe.
    from test_recovery_get_process import run_probe

    value = run_probe("""
import test_market_evidence as market
import test_get_compatibility as compatibility
from alphaforge.paper import live_get_session as owned
from alphaforge.paper.alpaca_readonly import PaperHTTPTransport
from alphaforge.paper.market_evidence import PaperEvidenceHTTP,MarketDataHTTP,QuoteFeed
from alphaforge.paper.readonly_models import PaperReadConfig,ReadOnlyError
import test_alpaca_readonly as raw
import test_readiness as readiness
owned._utc_now=lambda:raw.AT
owned.monotonic_ns=lambda:1000000000000
paper=raw.FakeTransport(*compatibility.success_responses())
source=market.FakeGET(market.asset(),market.quote(),market.session())
PaperHTTPTransport.get=lambda self,r,c:paper.get(r,c)
PaperEvidenceHTTP.get=lambda self,r,c:source.get(r,c)
MarketDataHTTP.get=lambda self,r,c:source.get(r,c)
request,_,policy=readiness.inputs.__wrapped__()
config=PaperReadConfig(enabled=True,credentials=raw.CREDS,account_id=raw.ACCOUNT)
session=owned.SingleMacPaperGETSession(config,request,policy,allow_paper_get=True,market_feed=QuoteFeed.IEX)
handle=session.collect()
def child_use():
    try:session.consume(handle)
    except ReadOnlyError:denied=True
    else:denied=False
    return {"denied":denied}
child=fork_value(child_use)
print(json.dumps({"child":child,"parent":session.consume(handle).trading_authorized}))
""")
    assert value["child"]["denied"] is True and value["parent"] is False


def test_cli_owned_market_mode_uses_same_session(monkeypatch):
    session, _, _, _, request, policy = setup(monkeypatch)
    config = session._config
    created = Mock(return_value=session)
    monkeypatch.setattr(cli, "SingleMacPaperGETSession", created)
    result = cli._owned_compatibility(config, request, policy, QuoteFeed.IEX)
    assert result["status"] == "COMPATIBILITY_CHECKED"
    assert result["market_checks"] == {
        "asset": "PASS",
        "quotation": "PASS",
        "session": "PASS",
    }
    assert result["trading_authorized"] is False
    assert {"fees", "funds", "local"} <= set(result["missing_evidence"])
    created.assert_called_once_with(
        config, request, policy, allow_paper_get=True, market_feed=QuoteFeed.IEX
    )


def test_cli_opt_in_selects_combined_session_without_feed_fallback(monkeypatch, capsys):
    _, _, _, _, request, policy = setup(monkeypatch)
    request = replace(request, deadline=datetime.now(UTC) + timedelta(minutes=5))
    monkeypatch.setattr(cli, "load_identity", lambda: raw.ACCOUNT)
    monkeypatch.setattr(cli, "_assessment", lambda path, account: (request, policy))
    monkeypatch.setattr(cli, "load_credentials", lambda: raw.CREDS)
    seen = []

    def owned(config, actual_request, actual_policy, feed):
        seen.append((config.account_id, actual_request, actual_policy, feed))
        return {"status": "COMPATIBILITY_CHECKED", "trading_authorized": False}

    monkeypatch.setattr(cli, "_owned_compatibility", owned)
    assert (
        cli.main(
            [
                "--allow-paper-get",
                "--owned-session",
                "--include-market-evidence",
                "--quote-feed",
                "iex",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                "synthetic.json",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["trading_authorized"] is False
    assert seen == [(raw.ACCOUNT, request, policy, QuoteFeed.IEX)]


def test_cli_default_offline_with_combined_flags_loads_nothing(capsys):
    assert cli.main(["--owned-session", "--include-market-evidence", "--quote-feed", "iex"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "OFFLINE" and result["status"] == "DRY_RUN"
