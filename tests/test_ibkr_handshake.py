"""Synthetic admission and Collector-stage tests; no SDK or Socket required."""

import socket
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from test_ibkr_collector import CONFIG, Clock, source

from alphaforge.ibkr.collector import PaperReadOnlyCollector
from alphaforge.ibkr.handshake import (
    OperatorPreflight,
    PaperHandshakeOnlyAdapter,
    _controlled_handshake_approval,
)
from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.wire_transport import _controlled_activation, _scope


def preflight(config=CONFIG, **changes):
    return replace(
        OperatorPreflight(
            _scope(config),
            "a" * 64,
            datetime.now(UTC),
            "Synthetic TWS build",
            "OPERATOR_ATTESTED",
            "OPERATOR_ATTESTED",
            True,
            True,
            True,
        ),
        **changes,
    )


@pytest.mark.parametrize("pin", ["DU1234567", "DUR1234567"])
def test_default_public_paths_remain_disabled_without_sdk_or_socket(monkeypatch, pin):
    def denied(*args, **kwargs):
        pytest.fail("Default handshake adapter attempted a real socket or DNS")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, denied)
    config = replace(CONFIG, account=pin)
    adapter = PaperHandshakeOnlyAdapter(config, clock=Clock())
    report = adapter.poll()
    assert report.status == "DISABLED" and report.connect_attempts == 0
    for action in (adapter.connect, adapter.start_offline, adapter.__enter__):
        with pytest.raises(ObservationError):
            action()
    with pytest.raises(ObservationError, match="operator_approval_required"):
        adapter._start_with_activation(_controlled_activation(config, lambda: None))
    for approval in (None, True, {"approved": True}):
        with pytest.raises(ObservationError, match="handshake_approval_required"):
            adapter._start_with_approval(approval)
    assert adapter.poll() == report
    assert report.paper_identity == report.readonly_api == "UNKNOWN"
    assert not report.execution_authorized


@pytest.mark.parametrize("pin", ["DU1234567", "DUR1234567"])
@pytest.mark.parametrize("order", [(0, 1, 2), (0, 2, 1)])
def test_handshake_collector_never_prepares_queries_or_complete_snapshot(order, pin):
    collector = PaperReadOnlyCollector(
        replace(CONFIG, account=pin), clock=Clock(), handshake_only=True
    )
    collector.start()
    for index in order:
        name, args = source(pin)[index]
        collector.callbacks.emit(name, *args)
    report = collector.poll()
    assert report.stage == "handshake_ready"
    assert [r.operation for r in report.requests] == ["connect"]
    assert report.status == "INCOMPLETE" and report.summary_rows is None
    assert report.position_rows is report.order_rows is None


@pytest.mark.parametrize("index", range(3, 10))
def test_handshake_collector_retains_unexpected_data_callbacks_without_requests(index):
    collector = PaperReadOnlyCollector(CONFIG, clock=Clock(), handshake_only=True)
    collector.start()
    for name, args in source()[:3]:
        collector.callbacks.emit(name, *args)
    name, args = source()[index]
    collector.callbacks.emit(name, *args)
    report = collector.poll()
    assert report.status == "INCOMPLETE" and report.stage == "invalid"
    assert all(r.operation in {"connect", "disconnect"} for r in report.requests)
    assert collector._bridge.observation().captures[-1].name == name


@pytest.mark.parametrize("operation", ["reqAccountSummary", "reqPositions", "reqAllOpenOrders"])
def test_collector_rejects_application_query_even_without_runtime(operation):
    collector = PaperReadOnlyCollector(CONFIG, clock=Clock(), handshake_only=True)
    collector.start()
    with pytest.raises(ObservationError, match="handshake_query_forbidden"):
        collector._send(operation, collector._bridge.observation())
    report = collector.poll()
    assert report.stage == "invalid" and report.status == "INCOMPLETE"
    assert [r.operation for r in report.requests] == ["connect", "disconnect"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("paper_session", "UNKNOWN"),
        ("paper_session", "BLOCKED"),
        ("readonly_api", "UNKNOWN"),
        ("readonly_api", "BLOCKED"),
        ("readonly_api", False),
        ("readonly_api", True),
        ("endpoint_confirmed", False),
        ("automatic_binding_disabled", False),
        ("client_id_checked", False),
        ("evidence_sha256", ""),
        ("tws_build", ""),
        ("config_sha256", "f" * 64),
    ],
)
def test_incomplete_preflight_cannot_issue_even_test_approval(field, value):
    adapter = PaperHandshakeOnlyAdapter(CONFIG, clock=Clock())
    with pytest.raises(ObservationError):
        _controlled_handshake_approval(
            adapter,
            preflight(**{field: value}),
            operator_approved=True,
            socket_factory=lambda: pytest.fail("Admission opened a socket"),
        )
    assert adapter.poll().status == "DISABLED"


@pytest.mark.parametrize("approved", [False, None, 1, "yes"])
def test_explicit_operator_approval_is_required_but_never_proof(approved):
    with pytest.raises(ObservationError, match="explicit_operator_approval_required"):
        _controlled_handshake_approval(
            PaperHandshakeOnlyAdapter(CONFIG),
            preflight(),
            operator_approved=approved,
            socket_factory=lambda: None,
        )


@pytest.mark.parametrize(
    "observed",
    [
        datetime(2020, 1, 1, tzinfo=UTC),
        datetime(2099, 1, 1, tzinfo=UTC),
        datetime(2026, 1, 1),
    ],
)
def test_stale_future_and_naive_operator_evidence_rejected(observed):
    with pytest.raises(ObservationError):
        preflight(observed_at=observed)._validate(CONFIG, datetime.now(UTC))


def test_approval_is_bound_to_config_generation_pid_and_single_claim():
    first = PaperHandshakeOnlyAdapter(CONFIG, clock=Clock())
    second = PaperHandshakeOnlyAdapter(CONFIG, clock=Clock())
    approval = _controlled_handshake_approval(
        first,
        preflight(),
        operator_approved=True,
        socket_factory=lambda: None,
    )
    with pytest.raises(ObservationError, match="approval_owner"):
        approval._claim(CONFIG, second.generation, 100)
    with pytest.raises(ObservationError, match="approval_reused"):
        approval._claim(CONFIG, first.generation, 100)
    approval = _controlled_handshake_approval(
        first,
        preflight(),
        operator_approved=True,
        socket_factory=lambda: None,
    )
    approval._pid += 1
    with pytest.raises(ObservationError, match="approval_owner"):
        approval._claim(CONFIG, first.generation, 100)


def test_handshake_activation_cannot_be_claimed_for_snapshot_or_another_generation():
    adapter = PaperHandshakeOnlyAdapter(CONFIG, clock=Clock())
    approval = _controlled_handshake_approval(
        adapter,
        preflight(),
        operator_approved=True,
        socket_factory=lambda: None,
    )
    activation = approval._activation
    with pytest.raises(ObservationError, match="scope_or_reuse"):
        activation.claim(CONFIG)
    with pytest.raises(ObservationError, match="scope_or_reuse"):
        activation.claim(CONFIG, purpose="handshake_only", generation=adapter.generation + 1)
    activation.claim(CONFIG, purpose="handshake_only", generation=adapter.generation)


@pytest.mark.parametrize("delta", [-1, CONFIG.limits.timeout_ns])
def test_expired_or_backward_approval_clock_cannot_start(delta):
    clock = Clock()
    adapter = PaperHandshakeOnlyAdapter(CONFIG, clock=clock)
    approval = _controlled_handshake_approval(
        adapter,
        preflight(),
        operator_approved=True,
        socket_factory=lambda: None,
    )
    clock.value += delta
    with pytest.raises(ObservationError, match="expired_or_clock"):
        adapter._start_with_approval(approval)
    assert adapter._lease is None
    assert approval._used


def test_preflight_freshness_is_rechecked_at_claim():
    adapter = PaperHandshakeOnlyAdapter(CONFIG, clock=Clock())
    approval = _controlled_handshake_approval(
        adapter,
        preflight(),
        operator_approved=True,
        socket_factory=lambda: None,
    )
    approval._preflight = replace(
        approval._preflight, observed_at=datetime.now(UTC) - timedelta(minutes=6)
    )
    with pytest.raises(ObservationError, match="preflight_not_fresh"):
        adapter._start_with_approval(approval)
    assert adapter._lease is None
