"""Synthetic HTTP only; independent public-output and request-parameter assertions."""

import hashlib
import http.client
import json
import socket
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import test_alpaca_readonly as raw
import test_readiness as context

from alphaforge.paper import get_compatibility as checker
from alphaforge.paper.alpaca_readonly import AlpacaPaperReadOnly, PaperHTTPTransport
from alphaforge.paper.codec import dumps
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.evidence_bridge import bridge_paper_observations
from alphaforge.paper.fake_execution import FakeExecutionAdapter
from alphaforge.paper.order_http import PaperOrderHTTPTransport
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.readonly_models import (
    Endpoint,
    OrderSelection,
)


def forbidden(*args, **kwargs):
    pytest.fail("network, credentials, storage or execution accessed")


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    for obj, name in (
        (socket, "create_connection"),
        (socket.socket, "connect"),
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
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", safe_open)


@pytest.fixture
def plan():
    request, _, policy = context.inputs.__wrapped__()
    return request, policy


def exercise(plan, *responses, at=raw.AT, page_size=500, max_pages=10):
    client, transport = raw.client(*responses, page_size=page_size, max_pages=max_pages)
    report = checker.check_compatibility(client, *plan, clock=lambda: at)
    # Independent output oracle: no sensitive input or arbitrary provider text.
    public = json.dumps(report)
    for value in (raw.ACCOUNT, raw.ASSET, raw.CREDS.key, raw.CREDS.secret, "2000.01", "PRIVATE"):
        assert value not in public
    assert report["trading_authorized"] is False and report["reconciled"] is False
    assert report["atomic"] is False
    return report, transport


def success_responses():
    return (raw.account(), raw.account(), [], raw.account(), raw.account(), [], raw.account())


@pytest.mark.parametrize("args", [[], ["--paper-host", "evil"], ["--assessment-file", ".env"]])
def test_default_offline_loads_no_identity_context_credentials_or_client(monkeypatch, capsys, args):
    monkeypatch.setattr(checker, "_assessment", forbidden)
    monkeypatch.setattr(checker, "AlpacaPaperReadOnly", forbidden)
    assert checker.main(args) == 0
    value = json.loads(capsys.readouterr().out)
    assert value["mode"] == "OFFLINE" and value["status"] == "DRY_RUN"
    assert value["account_identity"] == "NOT_RUN"


@pytest.mark.parametrize(
    "args",
    [
        ["--allow-paper-get"],
        ["--allow-paper-get", "--paper-host", "evil", "--assessment-file", "plan.json"],
        ["--allow-paper-get", "--paper-host", "https://paper-api.alpaca.markets"],
        ["--allow-paper-get", "--paper-host", "api.alpaca.markets"],
        ["--allow-paper-get", "--paper-host", "paper-api.alpaca.markets"],
    ],
)
def test_incomplete_or_hostile_opt_in_never_loads_credentials(capsys, args):
    assert checker.main(args) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED"


@pytest.mark.parametrize("arg", ["--expected-account-id=PRIVATE", "--secret=PRIVATE", "--allow"])
def test_no_identity_or_credentials_arguments(capsys, arg):
    with pytest.raises(SystemExit) as caught:
        checker.main([arg])
    assert caught.value.code == 2
    assert capsys.readouterr().err == "invalid_smoke_arguments; use --help\n"


def test_exact_open_wire_scope_and_missing_evidence(plan, monkeypatch):
    seen = []

    def bridge(request, inputs, policy, **kwargs):
        seen.append(inputs)
        return bridge_paper_observations(request, inputs, policy, **kwargs)

    monkeypatch.setattr(checker, "bridge_paper_observations", bridge)
    report, transport = exercise(plan, *success_responses())
    assert report["status"] == "COMPATIBILITY_CHECKED"
    assert report["readiness"] == "INDETERMINATE"
    assert report["bridge_mapping"] == "PASS"
    assert set(report["missing_evidence"]) == {
        "asset",
        "quotation",
        "session",
        "fees",
        "funds",
        "local",
    }
    assert len(transport.calls) == 7
    assert all(r.method == "GET" and r.endpoint in set(Endpoint) for r in transport.calls)
    orders = [r for r in transport.calls if r.endpoint is Endpoint.ORDERS]
    assert orders[0].parameters() == {
        "status": "open",
        "limit": "500",
        "direction": "asc",
        "nested": "false",
    }
    inputs = seen[0]
    assert inputs.source.kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert inputs.remote.orders_complete is True
    assert inputs.remote.orders.query.status is OrderSelection.OPEN
    assert inputs.remote.account.started_at == inputs.remote.account.completed_at == raw.AT
    assert (
        inputs.remote.account.page_hashes[0]
        == hashlib.sha256(raw.encoded(raw.account())).hexdigest()
    )
    assert inputs.remote.account.records[0].cash.as_tuple().exponent == -2
    assert all(getattr(inputs, name) is None for name in checker.MISSING)


def test_paginated_open_orders_exhaustion_and_existing_activity_blocks(plan):
    report, transport = exercise(
        plan,
        raw.account(),
        raw.account(),
        [raw.order(10)],
        [raw.order(11)],
        [],
        raw.account(),
        raw.account(),
        [],
        raw.account(),
        page_size=1,
    )
    queries = [r.parameters() for r in transport.calls if r.endpoint is Endpoint.ORDERS]
    assert [q.get("after_order_id") for q in queries] == [
        None,
        raw.order(10)["id"],
        raw.order(11)["id"],
    ]
    assert all(
        q["status"] == "open" and not {"after", "until", "side", "symbols"} & q.keys()
        for q in queries
    )
    assert report["orders_pagination"] == "PASS" and report["readiness"] == "BLOCKED"
    assert "existing_or_unresolved_activity" in report["findings"]


@pytest.mark.parametrize(
    "response",
    [
        (401, b"PRIVATE"),
        (403, b"PRIVATE"),
        (429, b"PRIVATE"),
        (500, b"PRIVATE"),
        (302, b"PRIVATE"),
        (200, b"["),
        TimeoutError("PRIVATE"),
        OSError("PRIVATE"),
        [raw.order(10)],  # Duplicate of page one.
        [raw.order(11, client_order_id=raw.order(10)["client_order_id"])],
    ],
)
def test_page_two_failure_never_becomes_complete(plan, response):
    report, transport = exercise(
        plan, raw.account(), raw.account(), [raw.order()], response, page_size=1
    )
    assert report["status"] == "FAILED" and report["orders_pagination"] == "INCOMPLETE"
    assert report["readiness"] == "ERROR" and report["bridge_mapping"] == "FAIL"
    assert report["positions_request"] == "NOT_RUN"
    assert len(transport.calls) == 4


def test_page_limit_is_not_completion(plan):
    report, _ = exercise(
        plan, raw.account(), raw.account(), [raw.order()], page_size=1, max_pages=1
    )
    assert report["orders_pagination"] == "INCOMPLETE"


@pytest.mark.parametrize(
    "response",
    [
        raw.account(id=raw.ASSET),
        raw.account(cash="NaN"),
        (200, b"{}"),
        (200, b'{"id":"\\ud800"}'),
        (200, b'{"id":1,"id":2}'),
        (200, raw.encoded({"secret": raw.CREDS.secret})),
    ],
)
def test_invalid_account_stops_all_following_reads(plan, response):
    report, transport = exercise(plan, response)
    assert report["account_request"] == "FAIL" and len(transport.calls) == 1
    assert report["readiness"] == "ERROR"


def test_account_identity_mismatch_explicit(plan):
    report, _ = exercise(plan, raw.account(id=raw.ASSET))
    assert report["account_identity"] == "FAIL"


@pytest.mark.parametrize(
    "positions,expected",
    [
        ([raw.position()], "BLOCKED"),
        ([raw.position(side="short")], "ERROR"),
        ([raw.position(symbol="UNKNOWN")], "ERROR"),
        ([raw.position(), raw.position()], "ERROR"),
    ],
)
def test_present_or_unsupported_positions_fail_closed(plan, positions, expected):
    responses = list(success_responses())
    responses[5] = positions
    report, _ = exercise(plan, *responses)
    assert report["readiness"] == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "mystery"},
        {"filled_qty": "-1"},
        {"status": "filled", "filled_qty": "0"},
        {"updated_at": "2026-11-10T14:00:00Z"},
        {"symbol": "UNKNOWN"},
    ],
)
def test_invalid_orders_are_not_empty_success(plan, changes):
    report, _ = exercise(plan, raw.account(), raw.account(), [raw.order(**changes)])
    assert report["readiness"] == "ERROR" and report["orders_pagination"] == "INCOMPLETE"


def test_stale_and_changed_capture_blocks(plan):
    report, _ = exercise(plan, *success_responses(), at=raw.AT + timedelta(seconds=31))
    assert report["readiness"] == "BLOCKED" and "stale_evidence" in report["findings"]
    responses = list(success_responses())
    responses[3] = raw.account(cash="1999.00")
    report, _ = exercise(plan, *responses)
    assert report["readiness"] == "BLOCKED"


def test_wrong_returned_scope_is_not_relabelled_open(plan, monkeypatch):
    original = AlpacaPaperReadOnly.read_orders

    def all_orders(self, query):
        return replace(original(self, query), query=replace(query, status=OrderSelection.ALL))

    monkeypatch.setattr(AlpacaPaperReadOnly, "read_orders", all_orders)
    report, _ = exercise(plan, *success_responses())
    assert report["orders_scope"] == "FAIL" and report["readiness"] == "ERROR"


def test_cli_fake_get_only_with_existing_identity_and_canonical_assessment(
    plan, tmp_path, monkeypatch, capsys
):
    request, policy = plan
    path = tmp_path / "assessment.json"
    path.write_text(dumps((request.intent, datetime.now(UTC) + timedelta(minutes=1), policy)))
    monkeypatch.setattr(checker, "load_identity", lambda: raw.ACCOUNT)
    monkeypatch.setattr(checker, "load_credentials", lambda: raw.CREDS)
    fake = raw.FakeTransport(*success_responses())
    monkeypatch.setattr(PaperHTTPTransport, "get", lambda self, req, config: fake.get(req, config))
    assert (
        checker.main(
            [
                "--allow-paper-get",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                str(path),
            ]
        )
        == 0
    )
    output = capsys.readouterr()
    assert raw.ACCOUNT not in output.out and raw.CREDS.secret not in output.out
    report = json.loads(output.out)
    assert report["readiness"] == "INDETERMINATE" and len(fake.calls) == 7


@pytest.mark.parametrize("payload", ["{}", "[]", "PRIVATE", "{" * 100, "0" * 65_537])
def test_bad_configuration_fails_before_credentials(plan, tmp_path, monkeypatch, capsys, payload):
    path = tmp_path / "plan.json"
    path.write_text(payload)
    monkeypatch.setattr(checker, "load_identity", lambda: raw.ACCOUNT)
    assert (
        checker.main(
            [
                "--allow-paper-get",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                str(path),
            ]
        )
        == 2
    )
    assert "PRIVATE" not in capsys.readouterr().out


def test_loader_and_identity_errors_redacted(plan, tmp_path, monkeypatch, capsys):
    path = tmp_path / "plan.json"
    request, policy = plan
    path.write_text(dumps((request.intent, datetime.now(UTC) + timedelta(minutes=1), policy)))
    args = [
        "--allow-paper-get",
        "--paper-host",
        "paper-api.alpaca.markets",
        "--assessment-file",
        str(path),
    ]

    def fail():
        raise RuntimeError("PRIVATE " + raw.ACCOUNT + raw.CREDS.secret)

    monkeypatch.setattr(checker, "load_identity", fail)
    assert checker.main(args) == 2
    monkeypatch.setattr(checker, "load_identity", lambda: raw.ACCOUNT)
    monkeypatch.setattr(checker, "load_credentials", fail)
    assert checker.main(args) == 1
    out = capsys.readouterr().out
    for secret in ("PRIVATE", raw.ACCOUNT, raw.CREDS.secret):
        assert secret not in out


def test_unexpected_bridge_exception_is_redacted(plan, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE " + raw.CREDS.secret)

    monkeypatch.setattr(checker, "bridge_paper_observations", fail)
    report, _ = exercise(plan, *success_responses())
    assert report["bridge_mapping"] == "FAIL" and report["readiness"] == "ERROR"


@pytest.mark.parametrize("kind", ["symlink", "directory", "duplicate", "expired", "wrong_types"])
def test_unsafe_or_invalid_assessment_never_loads_credentials(
    plan, tmp_path, monkeypatch, capsys, kind
):
    request, policy = plan
    path = tmp_path / "plan.json"
    body = dumps((request.intent, datetime.now(UTC) + timedelta(minutes=1), policy))
    if kind == "directory":
        path.mkdir()
    elif kind == "symlink":
        target = tmp_path / "target.json"
        target.write_text(body)
        path.symlink_to(target)
    else:
        if kind == "duplicate":
            body = '{"tuple":[],"tuple":[]}'
        elif kind == "expired":
            body = dumps((request.intent, datetime.now(UTC) - timedelta(seconds=1), policy))
        else:
            body = dumps((request, datetime.now(UTC) + timedelta(minutes=1), policy))
        path.write_text(body)
    monkeypatch.setattr(checker, "load_identity", lambda: raw.ACCOUNT)
    assert (
        checker.main(
            [
                "--allow-paper-get",
                "--paper-host",
                "paper-api.alpaca.markets",
                "--assessment-file",
                str(path),
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED"


def test_no_missing_evidence_can_be_silently_promoted_to_ready(plan, monkeypatch):
    from types import SimpleNamespace

    from alphaforge.paper.readiness_models import ReadinessOutcome

    def wrong_bridge(*args, **kwargs):
        return SimpleNamespace(
            outcome=ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION,
            evidence=object(),
            readiness=SimpleNamespace(findings=()),
        )

    monkeypatch.setattr(checker, "bridge_paper_observations", wrong_bridge)
    report, _ = exercise(plan, *success_responses())
    assert report["status"] == "FAILED" and report["readiness"] == "ERROR"


def test_account_bracket_identity_failure_stops_positions(plan):
    report, transport = exercise(plan, raw.account(), raw.account(), [], raw.account(id=raw.ASSET))
    assert report["account_identity"] == "FAIL"
    assert report["orders_pagination"] == "INCOMPLETE"
    assert report["positions_request"] == "NOT_RUN" and len(transport.calls) == 4


@pytest.mark.parametrize(
    "response",
    [
        (200, b"["),
        (
            200,
            b"[]",
        ),
        TimeoutError("PRIVATE"),
    ],
)
def test_partial_positions_do_not_hide_previous_success(plan, response):
    # An empty, valid positions list is a successful observation, not absent evidence.
    responses = list(success_responses())
    responses[5] = response
    report, _ = exercise(plan, *responses)
    assert report["account_request"] == "PASS" and report["orders_pagination"] == "PASS"
    assert report["positions_request"] == ("PASS" if response == (200, b"[]") else "FAIL")
