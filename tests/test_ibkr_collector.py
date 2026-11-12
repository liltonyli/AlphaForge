"""Independent synthetic TWS request/callback scenarios; no real SDK/client I/O."""

import hashlib
import inspect
import json
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from decimal import Decimal
from types import SimpleNamespace as Record

import pytest

from alphaforge.ibkr import observations as obs
from alphaforge.ibkr.callback_bridge import Limits, _decode
from alphaforge.ibkr.collector import (
    CollectorConfig,
    PaperEndpoint,
    PaperReadOnlyCollector,
    SyntheticTransport,
)

PIN = "DU1234567"  # Fictional identity, never an account lookup.
OTHER = "DU7654321"
D = Decimal
ENDPOINT = PaperEndpoint("127.0.0.1", 7497, "paper_tws")
CONFIG = CollectorConfig(ENDPOINT, PIN, 5, 41, (5,))


class Clock:
    value = 100

    def __call__(self):
        return self.value


def make(config=CONFIG, *, transport=None):
    clock = Clock()
    selected = SyntheticTransport() if transport is None else transport
    collector = PaperReadOnlyCollector(config, transport=selected, clock=clock)
    return collector, selected, clock


def source(account=PIN):
    contract = Record(
        conId=756733,
        symbol="SPY",
        secType="STK",
        currency="USD",
        exchange="SMART",
        primaryExchange="ARCA",
        localSymbol="SPY",
    )
    order = Record(
        orderId=12,
        clientId=5,
        permId=998877,
        account=account,
        totalQuantity=D("3"),
        parentId=0,
        action="BUY",
        orderType="LMT",
        lmtPrice=410.125,
    )
    state = Record(status="Submitted", warningText="Synthetic original SDK warning")
    return [
        ("connectAck", ()),
        ("nextValidId", (300,)),
        ("managedAccounts", (account,)),
        ("accountSummary", (41, account, "NetLiquidation", "2000.125", "USD")),
        ("accountSummaryEnd", (41,)),
        ("position", (account, contract, D("1.25"), 410.125)),
        ("positionEnd", ()),
        ("openOrder", (12, contract, order, state)),
        ("orderStatus", (12, "Submitted", D("0"), D("3"), 0.0, 998877, 0, 0.0, 5, "", 0.0)),
        ("openOrderEnd", ()),
    ]


def deliver(collector, callbacks):
    for name, args in callbacks:
        collector.callbacks.emit(name, *args)


def operations(transport):
    return [r.operation for r in transport.requests]


def invalid(collector, code=None):
    report = collector.poll()
    assert report.status == "INCOMPLETE"
    assert report.stage == "invalid"
    assert report.summary_rows is report.order_rows is report.position_rows is None
    if code:
        assert code in report.problems
    return report


@pytest.mark.parametrize("pin", ["DU1234567", "DUR1234567"])
def test_default_constructor_start_and_each_callback_prepare_only_synthetic_requests(pin):
    collector, transport, _ = make(replace(CONFIG, account=pin))
    assert collector.poll().status == "INCOMPLETE" and transport.requests == ()
    collector.start()
    assert operations(transport) == ["connect"]
    assert transport.requests[0].args == ("127.0.0.1", 7497, 5)
    callbacks = source(pin)
    deliver(collector, callbacks[:2])
    assert operations(transport) == ["connect"]  # nextValidId is not authorization.
    deliver(collector, callbacks[2:3])
    assert operations(transport) == ["connect", "reqAccountSummary"]
    assert transport.requests[1].args == (41, "All", "NetLiquidation")
    deliver(collector, callbacks[3:5])
    assert operations(transport)[-1] == "reqPositions"
    assert transport.requests[2].args == ()
    deliver(collector, callbacks[5:7])
    assert operations(transport)[-1] == "reqAllOpenOrders"
    assert transport.requests[3].args == ()
    deliver(collector, callbacks[7:])
    report = collector.poll()
    assert report.status == "COMPLETE" and report.stage == "complete"
    assert report.problems == ()
    assert (report.summary_rows, report.order_rows, report.position_rows) == (1, 1, 1)
    assert report.capture_count == 10 and report.evidence_kind == "synthetic"
    assert report.order_scope == "api_all" and report.runtime_verified is False
    assert [r.sequence for r in report.requests] == [1, 2, 3, 4]
    assert [r.after_callback for r in report.requests] == [0, 3, 5, 7]
    assert all(r.generation == collector.callbacks.generation for r in report.requests)
    assert len(report.evidence_sha256) == 64
    # The unchanged audited reducer is an independent consistency oracle.
    raw = collector._bridge.observation()
    assert raw.snapshot == obs.replay(raw.policy, raw.events)
    assert raw.snapshot.orders[0].permId == 998877
    assert raw.snapshot.orders[0].clientId == 5
    assert raw.snapshot.orders[0].contract.conId == 756733
    assert raw.snapshot.policy.account == raw.snapshot.orders[0].account == pin
    assert raw.snapshot.summaries[0].account == raw.snapshot.positions[0].account == pin


@pytest.mark.parametrize("handshake", [(0, 1, 2), (0, 2, 1), (1, 0, 2)])
def test_supported_handshake_interleavings_and_duplicate_next_id(handshake):
    collector, transport, _ = make()
    collector.start()
    callbacks = source()
    deliver(collector, [callbacks[i] for i in handshake])
    collector.callbacks.emit("nextValidId", 300)
    assert operations(transport) == ["connect", "reqAccountSummary"]
    deliver(collector, callbacks[3:])
    assert collector.poll().status == "COMPLETE"


@pytest.mark.parametrize("account", [OTHER, "U1234567", PIN + "," + OTHER, PIN + ","])
def test_foreign_or_additional_managed_accounts_never_issue_data_requests(account):
    collector, transport, _ = make()
    collector.start()
    deliver(collector, source()[:2])
    collector.callbacks.emit("managedAccounts", account)
    invalid(collector, "reducer:foreign_or_ambiguous_account")
    assert operations(transport) == ["connect", "disconnect"]


@pytest.mark.parametrize("index", [3, 5, 7])
def test_foreign_account_in_every_data_stream_invalidates_collection(index):
    collector, transport, _ = make()
    collector.start()
    callbacks = source()
    if index == 7:
        callbacks[index][1][2].account = OTHER
    else:
        name, args = callbacks[index]
        args = list(args)
        args[1 if index == 3 else 0] = OTHER
        callbacks[index] = name, tuple(args)
    deliver(collector, callbacks)
    invalid(collector)
    assert operations(transport).count("disconnect") == 1


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"host": "localhost"}, "invalid_localhost"),
        ({"host": "192.168.1.1"}, "invalid_localhost"),
        ({"host": "127.0.0.1.evil"}, "invalid_localhost"),
        ({"port": 7496}, "unsupported_paper_port"),
        ({"port": 4001}, "unsupported_paper_port"),
        ({"port": 4002}, "unsupported_paper_port"),
        ({"port": True}, "unsupported_paper_port"),
        ({"profile": "live_tws"}, "invalid_paper_profile"),
        ({"profile": "paper_gateway"}, "invalid_paper_profile"),
        ({"read_only_api_required": False}, "read_only_api_required"),
        ({"automatic_binding": True}, "binding_forbidden"),
    ],
)
def test_endpoint_configuration_rejects_live_remote_ambiguous_and_binding_modes(changes, code):
    with pytest.raises(obs.ObservationError, match=code):
        replace(ENDPOINT, **changes)


@pytest.mark.parametrize("client_id", [0, -1, True, 2**31 - 1, 5.0])
def test_client_zero_and_unbounded_or_coerced_ids_rejected(client_id):
    with pytest.raises(obs.ObservationError, match="invalid_integer"):
        replace(CONFIG, client_id=client_id)


@pytest.mark.parametrize("account", ["LIVE", "U1234567", "DUSYNTHETIC", "DU"])
def test_live_or_invalid_policy_pin_cannot_be_echoed_into_admission(account):
    with pytest.raises(obs.ObservationError, match="invalid_account"):
        replace(CONFIG, account=account)


@pytest.mark.parametrize("missing", [0, 1, 2])
def test_missing_handshake_component_never_issues_account_request(missing):
    collector, transport, clock = make()
    collector.start()
    deliver(collector, [c for i, c in enumerate(source()[:3]) if i != missing])
    assert "reqAccountSummary" not in operations(transport)
    clock.value += CONFIG.limits.timeout_ns
    invalid(collector, "deadline")
    assert operations(transport) == ["connect", "disconnect"]


def test_data_before_next_valid_id_is_retained_but_invalid_and_never_requested():
    collector, transport, _ = make()
    collector.start()
    deliver(collector, [source()[0], source()[2], source()[3]])
    invalid(collector, "callback_outside_request")
    assert operations(transport) == ["connect", "disconnect"]
    assert collector._bridge.observation().captures[-1].name == "accountSummary"


@pytest.mark.parametrize("index", [3, 4])
@pytest.mark.parametrize("request_id", [40, 42, True])
def test_wrong_or_coerced_summary_request_id_cannot_advance(index, request_id):
    collector, transport, _ = make()
    collector.start()
    callbacks = source()
    name, args = callbacks[index]
    args = (request_id, *args[1:])
    callbacks[index] = name, args
    deliver(collector, callbacks)
    invalid(collector)
    assert operations(transport) == ["connect", "reqAccountSummary", "disconnect"]


def test_one_request_id_per_generation_without_restart_reuse_or_overlapping_queries():
    collector, transport, _ = make()
    collector.start()
    with pytest.raises(obs.ObservationError, match="collection_already_used"):
        collector.start()
    deliver(collector, source())
    collector.callbacks.emit("accountSummary", 41, PIN, "NetLiquidation", "2001", "USD")
    invalid(collector, "reducer:summary_after_end")
    assert operations(transport).count("reqAccountSummary") == 1
    assert operations(transport).count("reqPositions") == 1
    assert operations(transport).count("reqAllOpenOrders") == 1
    assert len(transport.requests) == 5
    assert not hasattr(collector, "reset") and not hasattr(collector, "reconnect")


@pytest.mark.parametrize(
    "name,args,stop",
    [
        ("positionEnd", (), 3),
        ("openOrderEnd", (), 5),
        ("accountSummaryEnd", (41,), 3),
    ],
)
def test_uncorrelated_or_premature_end_marker_cannot_advance_request(name, args, stop):
    collector, transport, _ = make()
    collector.start()
    deliver(collector, source()[:stop])
    before = len(transport.requests)
    collector.callbacks.emit(name, *args)
    invalid(collector)
    assert len(transport.requests) == before + 1
    assert operations(transport)[-1] == "disconnect"


@pytest.mark.parametrize("index", [0, 2, 3, 4, 5, 6, 7, 9])
def test_duplicate_non_idempotent_callbacks_are_not_silently_dropped(index):
    collector, transport, _ = make()
    collector.start()
    callbacks = source()
    callbacks.insert(index + 1, callbacks[index])
    deliver(collector, callbacks)
    report = invalid(collector)
    assert report.capture_count == 11
    raw = collector._bridge.observation()
    assert raw.captures[index].source == raw.captures[index + 1].source
    assert operations(transport).count("disconnect") == 1


def test_duplicate_order_status_preserves_all_source_without_duplicate_requests():
    collector, transport, _ = make()
    collector.start()
    callbacks = source()
    callbacks.insert(9, callbacks[8])
    deliver(collector, callbacks)
    report = collector.poll()
    assert report.status == "COMPLETE" and report.capture_count == 11
    assert report.order_rows == 1 and len(transport.requests) == 4


@pytest.mark.parametrize("left,right", [(3, 4), (5, 7), (7, 8), (2, 0)])
def test_out_of_order_arrivals_are_preserved_without_repair(left, right):
    collector, _, _ = make()
    collector.start()
    callbacks = source()
    callbacks[left], callbacks[right] = callbacks[right], callbacks[left]
    deliver(collector, callbacks)
    invalid(collector)
    assert [c.name for c in collector._bridge.observation().captures] == [c[0] for c in callbacks]


@pytest.mark.parametrize("index", [4, 6, 9])
def test_missing_end_marker_never_starts_next_query_and_expires(index):
    collector, transport, clock = make()
    collector.start()
    deliver(collector, source()[:index])
    pending = collector.poll()
    assert pending.status == "INCOMPLETE"
    before = operations(transport)
    clock.value += CONFIG.limits.timeout_ns
    invalid(collector, "deadline")
    deliver(collector, source()[index:])
    invalid(collector, "deadline")
    assert operations(transport) == before + ["disconnect"]


@pytest.mark.parametrize("delay,complete", [(9, True), (10, False), (11, False)])
def test_deadline_boundary_and_late_completion(delay, complete):
    collector, _, clock = make(replace(CONFIG, limits=Limits(timeout_ns=10)))
    collector.start()
    deliver(collector, source()[:-1])
    clock.value += delay
    deliver(collector, source()[-1:])
    assert collector.poll().status == ("COMPLETE" if complete else "INCOMPLETE")
    if not complete:
        invalid(collector, "deadline")


def test_idle_expiry_clock_rollback_and_delayed_start_fail_closed():
    collector, transport, clock = make()
    collector.start()
    deliver(collector, source())
    prefix = collector.poll()
    clock.value += CONFIG.limits.timeout_ns
    invalid(collector, "deadline")
    assert prefix.status == "COMPLETE"
    clock.value = 99
    invalid(collector, "invalid_clock")
    assert len(transport.requests) == 5
    unused, transport, clock = make()
    clock.value += CONFIG.limits.timeout_ns
    with pytest.raises(obs.ObservationError, match="collection_invalid"):
        unused.start()
    assert transport.requests == ()


@pytest.mark.parametrize("native", [False, True])
def test_disconnect_invalidates_and_late_callbacks_do_not_restore_trust(native):
    collector, transport, _ = make()
    collector.start()
    deliver(collector, source())
    prefix = collector.poll()
    if native:
        collector.callbacks.emit("connectionClosed")
    else:
        collector.disconnect()
    report = invalid(collector)
    deliver(collector, source()[1:3])
    invalid(collector)
    assert prefix.status == "COMPLETE" and report.status == "INCOMPLETE"
    assert operations(transport).count("disconnect") == 1
    assert operations(transport).count("connect") == 1
    # Local invalidation must not invent a native connectionClosed callback.
    names = [c.name for c in collector._bridge.observation().captures]
    assert ("connectionClosed" in names) is native


@pytest.mark.parametrize("code", [1100, 1101, 1102])
@pytest.mark.parametrize("prefix_length", [0, 3, 10])
def test_connectivity_errors_always_require_fresh_evidence(code, prefix_length):
    collector, transport, _ = make()
    collector.start()
    deliver(collector, source()[:prefix_length])
    collector.callbacks.emit("error", -1, 1794430000000, code, "Synthetic connectivity error")
    invalid(collector, "connectivity_evidence_invalid")
    deliver(collector, source()[prefix_length:])
    invalid(collector)
    assert operations(transport).count("connect") == 1
    assert operations(transport).count("disconnect") == 1


def test_existing_reducer_decides_fatal_versus_informational_errors():
    collector, transport, _ = make()
    collector.start()
    deliver(collector, source()[:3])
    collector.callbacks.emit("error", -1, 1794430000000, 2104, "Synthetic farm available")
    deliver(collector, source()[3:])
    assert collector.poll().status == "COMPLETE"
    collector.callbacks.emit("error", 41, 1794430000001, 321, "Synthetic rejected summary")
    invalid(collector, "observation_faulted")
    assert len(transport.requests) == 5


def test_old_sink_is_owned_forever_and_stale_generation_never_projects_new_facts():
    first, _, _ = make()
    first.start()
    old = first.callbacks
    first.disconnect()
    second, _, _ = make()
    second.start()
    assert old.generation != second.callbacks.generation
    deliver(second, source())
    before = second.poll()
    old.emit("managedAccounts", OTHER)
    assert second.poll() == before
    second.receive(old.generation, "position", OTHER, source()[5][1][1], D("99"), 410.125)
    invalid(second, "stale_generation")
    raw = second._bridge.observation()
    assert raw.captures[-1].generation == old.generation
    assert raw.snapshot is None
    assert not any(
        type(e.callback) is obs.Position and e.callback.position == D("99") for e in raw.events
    )


def test_transport_cannot_be_reused_or_replaced_by_arbitrary_sdk_capable_object():
    shared = SyntheticTransport()
    make(transport=shared)
    with pytest.raises(obs.ObservationError, match="transport_already_owned"):
        make(transport=shared)

    class PretendTransport:
        def connect(self):
            pytest.fail("Transport code must never execute")

    class DerivedTransport(SyntheticTransport):
        pass

    for candidate in [PretendTransport(), DerivedTransport(), lambda: None]:
        with pytest.raises(obs.ObservationError, match="synthetic_transport_required"):
            make(transport=candidate)


def test_protobuf_and_unknown_account_bearing_callbacks_remain_incomplete():
    collector, transport, _ = make()
    collector.start()
    deliver(collector, source())
    collector.callbacks.emit("accountSummaryProtoBuf", Record(reqId=41, account=OTHER))
    report = invalid(collector, "unsupported_callback")
    assert report.capture_count == 11 and len(transport.requests) == 5
    assert OTHER.encode() in collector._bridge.observation().captures[-1].source
    collector.callbacks.emit("updateAccountValue", "CashBalance", "2", "USD", OTHER)
    invalid(collector)
    assert len(transport.requests) == 5


def test_legitimate_open_order_without_status_remains_incomplete_not_fabricated():
    collector, _, _ = make()
    collector.start()
    callbacks = source()
    callbacks.pop(8)
    deliver(collector, callbacks)
    invalid(collector, "reducer:incomplete_orders")
    raw = collector._bridge.observation()
    assert not any(type(e.callback) is obs.OrderStatus for e in raw.events)


def test_redacted_reports_config_reprs_and_logs_never_expose_any_account(caplog, capsys):
    collector, _, _ = make()
    collector.start()
    deliver(collector, source())
    public = collector.poll()
    collector.callbacks.emit("error", -1, 1794430000000, 1100, PIN + " " + OTHER)
    diagnostic = collector.poll()
    output = repr(CONFIG) + repr(public) + repr(diagnostic)
    output += json.dumps(asdict(public)) + json.dumps(asdict(diagnostic))
    captured = capsys.readouterr()
    output += caplog.text + captured.out + captured.err
    assert PIN not in output and OTHER not in output
    assert "captures" not in asdict(public) and "snapshot" not in asdict(public)
    assert "account" not in asdict(public)


def test_native_fields_unchanged_and_complete_replay_is_deterministic():
    collector, _, _ = make()
    collector.start()
    callbacks = source()
    deliver(collector, callbacks)
    original = collector.poll()
    raw = collector._bridge.observation()
    independent = obs.replay(raw.policy, raw.events)
    assert raw.snapshot == independent
    assert raw.snapshot.orders[0].account == PIN
    assert PIN.encode() in raw.captures[7].source
    original_sources = tuple(c.source for c in raw.captures)
    original_hashes = tuple(hashlib.sha256(body).hexdigest() for body in original_sources)
    assert collector.poll() == original
    assert obs.replay(raw.policy, iter(raw.events)) == independent
    callbacks[7][1][2].account = OTHER
    callbacks[7][1][1].symbol = "QQQ"
    callbacks[7][1][3].warningText = "Mutated caller source"
    assert collector.poll() == original
    assert tuple(c.source for c in collector._bridge.observation().captures) == original_sources
    assert tuple(hashlib.sha256(body).hexdigest() for body in original_sources) == original_hashes
    # Replay original frozen callback bodies through a fresh owned collector,
    # including its handshake gates and request scheduling, not just the reducer.
    replayed, transport, _ = make()
    replayed.start()
    for capture in raw.captures:
        args, kwargs = _decode(capture.source)
        replayed.callbacks.emit(capture.name, *args, **kwargs)
    replayed_raw = replayed._bridge.observation()
    assert replayed.poll().status == "COMPLETE"
    assert replayed.callbacks.generation != collector.callbacks.generation
    adjusted_events = tuple(
        replace(event, generation=replayed.callbacks.generation) for event in raw.events
    )
    adjusted_policy = replace(raw.policy, generation=replayed.callbacks.generation)
    assert replayed_raw.snapshot == obs.replay(adjusted_policy, adjusted_events)
    assert tuple(c.source for c in replayed_raw.captures) == original_sources
    assert [(r.operation, r.args, r.after_callback, r.recorded_ns) for r in transport.requests] == [
        (r.operation, r.args, r.after_callback, r.recorded_ns) for r in original.requests
    ]
    assert replayed.poll().evidence_sha256 != original.evidence_sha256  # Generation is bound.


def test_source_and_event_limits_bound_evidence_and_disconnect_once():
    collector, transport, _ = make(replace(CONFIG, max_events=10))
    collector.start()
    deliver(collector, source())
    assert collector.poll().status == "COMPLETE"
    for _ in range(100):
        collector.callbacks.emit("nextValidId", 300)
    report = invalid(collector, "event_bound_evidence_loss")
    assert report.capture_count == 10 and len(transport.requests) == 5
    collector, _, _ = make(replace(CONFIG, limits=Limits(record_bytes=256, total_bytes=512)))
    collector.start()
    collector.callbacks.emit("updateAccountValue", "x", "X" * 10000, "USD", OTHER)
    invalid(collector, "source_bound_or_unsupported_evidence_loss")


def test_callback_before_start_is_preserved_and_prevents_later_start():
    collector, transport, _ = make()
    collector.callbacks.emit("connectAck")
    invalid(collector, "callback_before_start")
    with pytest.raises(obs.ObservationError, match="collection_already_used"):
        collector.start()
    assert transport.requests == ()
    assert collector._bridge.observation().captures[0].name == "connectAck"


def test_no_socket_sdk_order_binding_or_permission_capability(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Synthetic collector attempted a network operation")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    collector = PaperReadOnlyCollector(CONFIG, clock=lambda: 100)
    collector.start()
    deliver(collector, source())
    assert collector.poll().status == "COMPLETE"
    assert "ibapi.client" not in sys.modules
    for target in [collector, collector.callbacks, collector.poll(), SyntheticTransport()]:
        for name in [
            "placeOrder",
            "cancelOrder",
            "reqGlobalCancel",
            "reqAutoOpenOrders",
            "reqOpenOrders",
            "reqIds",
            "whatIf",
            "sendMsg",
            "authorize",
            "execution_permit",
            "socket",
            "reconnect",
        ]:
            assert not hasattr(target, name)
    assert not any(
        r.operation in {"reqManagedAccts", "startApi"} for r in collector.poll().requests
    )
    assert (
        set(
            name
            for name, _ in inspect.getmembers(SyntheticTransport, inspect.isfunction)
            if not name.startswith("_")
        )
        == set()
    )


def test_empty_order_and_position_snapshot_requires_both_end_markers():
    collector, _, _ = make()
    collector.start()
    deliver(
        collector, [c for c in source() if c[0] not in {"position", "openOrder", "orderStatus"}]
    )
    report = collector.poll()
    assert report.status == "COMPLETE"
    assert (report.summary_rows, report.order_rows, report.position_rows) == (1, 0, 0)
    assert report.order_scope == "api_all" and report.runtime_verified is False


def test_summary_request_uses_only_explicit_validated_tags():
    config = replace(
        CONFIG, required_summary=(("NetLiquidation", "USD"), ("TotalCashValue", "USD"))
    )
    collector, transport, _ = make(config)
    collector.start()
    deliver(collector, source()[:3])
    assert transport.requests[1].args == (41, "All", "NetLiquidation,TotalCashValue")
    collector.callbacks.emit("accountSummary", 41, PIN, "NetLiquidation", "2000.125", "USD")
    collector.callbacks.emit("accountSummary", 41, PIN, "TotalCashValue", "1900", "USD")
    deliver(collector, source()[4:])
    assert collector.poll().status == "COMPLETE"
    assert collector.poll().summary_rows == 2


def test_concurrent_claim_has_exactly_one_owner_and_no_cross_collector_requests():
    transport = SyntheticTransport()

    def claim(_):
        try:
            return make(transport=transport)[0]
        except obs.ObservationError as exc:
            assert str(exc) == "transport_already_owned"
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(claim, range(16)))
    owners = [c for c in outcomes if c is not None]
    assert len(owners) == 1
    owners[0].start()
    deliver(owners[0], source())
    assert owners[0].poll().status == "COMPLETE" and len(transport.requests) == 4


def test_concurrent_start_prepares_one_handshake_and_no_duplicate_query():
    collector, transport, _ = make()

    def start(_):
        try:
            collector.start()
            return True
        except obs.ObservationError as exc:
            assert str(exc) == "collection_already_used"
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        successes = list(pool.map(start, range(16)))
    assert sum(successes) == 1
    assert operations(transport) == ["connect"]
    deliver(collector, source())
    assert collector.poll().status == "COMPLETE" and len(transport.requests) == 4
