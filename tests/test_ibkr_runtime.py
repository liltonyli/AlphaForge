"""Synthetic SDK request serialization and callback/cleanup adversaries."""

import json
import socket
import sys
from dataclasses import asdict, replace
from decimal import Decimal
from enum import IntEnum
from types import SimpleNamespace as Record

import pytest
from test_ibkr_callback_bridge import EWrapper
from test_ibkr_collector import source

from alphaforge.ibkr import observations as obs
from alphaforge.ibkr import runtime_lease as leases
from alphaforge.ibkr.callback_bridge import Limits, _decode
from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
from alphaforge.ibkr.runtime import ReadOnlyRuntimeAdapter

PIN = "DU1234567"  # Fictional identity; no real account or runtime.
CONFIG = CollectorConfig(PaperEndpoint("127.0.0.1", 7497, "paper_tws"), PIN, 5, 41, (5,))


class EClient:
    """Independent SDK-shaped double; encoding semantics are separately checked
    against real official sources by the opt-in verification tool.
    """

    FAULT = ""
    INTERRUPT = False
    WRONG_WIRE = False
    SWALLOW = False
    SPURIOUS = ""

    def __init__(self, wrapper):
        self.wrapper = wrapper
        self.conn = None
        self.clientId = None
        self.serverVersion_ = None

    def _emit(self, name, code, body):
        if self.FAULT == name:
            if self.INTERRUPT:
                raise KeyboardInterrupt("synthetic interruption")
            raise ValueError("synthetic SDK failure")
        if self.SPURIOUS == name:
            self.wrapper.positionEnd()
        if self.WRONG_WIRE and name == "reqAccountSummary":
            try:
                self.sendMsg(3, "synthetic forbidden order frame")
            except obs.ObservationError:
                if not self.SWALLOW:
                    raise
        else:
            self.sendMsg(code, body)

    def startApi(self):
        self._emit("startApi", 71, f"2\0{self.clientId}\0")

    def reqAccountSummary(self, reqId, groupName, tags):
        self._emit("reqAccountSummary", 62, f"1\0{reqId}\0{groupName}\0{tags}\0")

    def reqPositions(self):
        self._emit("reqPositions", 61, "1\0")

    def reqAllOpenOrders(self):
        self._emit("reqAllOpenOrders", 16, "1\0")

    def cancelAccountSummary(self, reqId):
        self._emit("cancelAccountSummary", 63, f"1\0{reqId}\0")

    def cancelPositions(self):
        self._emit("cancelPositions", 64, "1\0")

    def disconnect(self):
        self.conn = None

    def connect(self, host, port, clientId):
        pytest.fail("SDK socket connect must never execute")

    def run(self):
        pytest.fail("SDK socket reader loop must never execute")

    def placeOrder(self, *args):
        pytest.fail("Order SDK method must never execute")

    def cancelOrder(self, *args):
        pytest.fail("Order cancellation SDK method must never execute")

    def reqGlobalCancel(self, *args):
        pytest.fail("Global cancellation must never execute")

    def reqOpenOrders(self):
        pytest.fail("Binding-capable SDK method must never execute")

    def reqAutoOpenOrders(self, *args):
        pytest.fail("Automatic binding must never execute")


class Clock:
    value = 100
    broken = False

    def __call__(self):
        if self.broken:
            raise ValueError("synthetic clock failure")
        return self.value


@pytest.fixture(autouse=True)
def private_leases(tmp_path, monkeypatch):
    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")


def make(config=CONFIG, client=EClient):
    clock = Clock()
    adapter = ReadOnlyRuntimeAdapter(
        config,
        sdk_client_type=client,
        sdk_wrapper_type=EWrapper,
        clock=clock,
    )
    return adapter, clock


def deliver(adapter, callbacks):
    for name, args in callbacks:
        getattr(adapter._wrapper, name)(*args)


def operations(adapter):
    return [r.operation for r in adapter.poll().dispatches]


def variant(**changes):
    return type("EClient", (EClient,), changes)


def test_actual_dispatch_boundary_cleanup_order_and_historical_snapshot():
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source())
    report = adapter.poll()
    assert report.status == "COMPLETE" and report.finished
    assert report.initial_snapshot.status == "COMPLETE"
    assert report.current.status == "INCOMPLETE"  # Closed session, not current readiness.
    assert report.current.stage == "invalid"
    assert operations(adapter) == [
        "startApi",
        "reqAccountSummary",
        "cancelAccountSummary",
        "reqPositions",
        "cancelPositions",
        "reqAllOpenOrders",
        "disconnect",
    ]
    assert [f.message_id for f in adapter._port.frames] == [71, 62, 63, 61, 64, 16]
    assert adapter._port.frames[1].payload == b"1\x0041\x00All\x00NetLiquidation\x00"
    assert report.problems == ()
    assert not any(
        (
            report.session_open,
            report.network_enabled,
            report.paper_verified,
            report.readonly_verified,
        )
    )
    assert adapter._port.closed and adapter._lease._fd is None
    raw = adapter._collector._bridge.observation()
    assert [c.name for c in raw.captures] == [name for name, _ in source()]
    assert not any(type(e.callback) is obs.ConnectionClosed for e in raw.events)
    # Native evidence itself remains independently replayable, not fabricated.
    assert obs.replay(raw.policy, raw.events).orders[0].account == PIN


@pytest.mark.parametrize("account", ["DU7654321", "U1234567", PIN + ",DU7654321"])
def test_wrong_or_additional_identity_never_dispatches_summary(account):
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source()[:2])
    adapter._wrapper.managedAccounts(account)
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.initial_snapshot is None
    assert "reqAccountSummary" not in operations(adapter)
    assert adapter._port.closed and adapter._lease._fd is None


@pytest.mark.parametrize("missing", [0, 1, 2])
def test_missing_handshake_expires_without_queries(missing):
    adapter, clock = make()
    adapter.start_offline()
    deliver(adapter, [c for i, c in enumerate(source()[:3]) if i != missing])
    clock.value += CONFIG.limits.timeout_ns
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.finished
    assert "reqAccountSummary" not in operations(adapter)
    assert adapter._lease._fd is None


@pytest.mark.parametrize("index", [3, 4])
def test_wrong_request_id_stops_dispatch_and_attempts_cleanup(index):
    adapter, _ = make()
    adapter.start_offline()
    callbacks = source()
    name, args = callbacks[index]
    callbacks[index] = name, (42, *args[1:])
    deliver(adapter, callbacks[: index + 1])
    assert adapter.poll().status == "INCOMPLETE"
    assert "cancelAccountSummary" in operations(adapter)
    assert "reqPositions" not in operations(adapter)


def test_duplicate_next_id_and_status_are_inert_but_not_request_reuse():
    adapter, _ = make()
    adapter.start_offline()
    callbacks = source()
    callbacks.insert(2, callbacks[1])
    callbacks.insert(10, callbacks[9])
    deliver(adapter, callbacks)
    assert adapter.poll().status == "COMPLETE"
    assert operations(adapter).count("reqAccountSummary") == 1
    with pytest.raises(obs.ObservationError, match="runtime_already_used"):
        adapter.start_offline()


@pytest.mark.parametrize("left,right", [(3, 4), (5, 7), (7, 8)])
def test_out_of_order_callbacks_are_not_repaired(left, right):
    adapter, _ = make()
    adapter.start_offline()
    callbacks = source()
    callbacks[left], callbacks[right] = callbacks[right], callbacks[left]
    deliver(adapter, callbacks)
    assert adapter.poll().status == "INCOMPLETE"
    assert [c.name for c in adapter._collector._bridge.observation().captures] == [
        c[0] for c in callbacks
    ]


def test_callback_cannot_certify_prepared_but_unissued_request():
    adapter, _ = make(client=variant(SPURIOUS="reqPositions"))
    adapter.start_offline()
    deliver(adapter, source()[:5])
    report = adapter.poll()
    assert report.status == "INCOMPLETE"
    assert "callback_before_sdk_dispatch" in report.problems
    assert "reqAllOpenOrders" not in operations(adapter)


@pytest.mark.parametrize("name", ["accountSummaryProtoBuf", "positionMulti", "completedOrder"])
def test_unsupported_account_callbacks_retained_and_cleaned_up(name):
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source()[:3])
    # EWrapper inventory differs by name; generic ingress retains unknown future hooks too.
    adapter.receive(adapter.generation, name, Record(account="DU7654321"))
    assert adapter.poll().status == "INCOMPLETE"
    assert b"DU7654321" in adapter._collector._bridge.observation().captures[-1].source
    assert "cancelAccountSummary" in operations(adapter)


def test_missing_status_is_not_fabricated():
    adapter, _ = make()
    adapter.start_offline()
    callbacks = source()
    callbacks.pop(8)
    deliver(adapter, callbacks)
    assert adapter.poll().status == "INCOMPLETE"
    raw = adapter._collector._bridge.observation()
    assert "reducer:incomplete_orders" in raw.problems
    assert not any(type(e.callback) is obs.OrderStatus for e in raw.events)


@pytest.mark.parametrize("prefix", [3, 5, 7, 9])
@pytest.mark.parametrize("failure", ["timeout", "disconnect", 1100, 1101, 1102])
def test_failure_cleanup_at_every_request_window(prefix, failure):
    adapter, clock = make()
    adapter.start_offline()
    deliver(adapter, source()[:prefix])
    if failure == "timeout":
        clock.value += CONFIG.limits.timeout_ns
    elif failure == "disconnect":
        adapter._wrapper.connectionClosed()
    else:
        adapter._wrapper.error(-1, 1794430000000, failure, "Synthetic interruption")
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.finished
    assert report.initial_snapshot is None and adapter._lease._fd is None
    assert operations(adapter).count("disconnect") == 1
    if prefix == 3:
        assert "cancelAccountSummary" in operations(adapter)
    if prefix == 5:
        assert "cancelPositions" in operations(adapter)
    deliver(adapter, source()[prefix:])
    assert adapter.poll().status == "INCOMPLETE"


@pytest.mark.parametrize(
    "prefix,name,args",
    [
        (5, "accountSummary", (41, PIN, "NetLiquidation", "2001", "USD")),
        (7, "position", (PIN, Record(), Decimal("2"), 410.125)),
    ],
)
def test_updates_after_cancellation_are_preserved_not_assumed_drained(prefix, name, args):
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source()[:prefix])
    adapter.receive(adapter.generation, name, *args)
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.finished
    assert adapter._collector._bridge.observation().captures[-1].name == name


@pytest.mark.parametrize(
    "operation",
    [
        "reqAccountSummary",
        "cancelAccountSummary",
        "reqPositions",
        "cancelPositions",
        "reqAllOpenOrders",
    ],
)
def test_sdk_failures_never_publish_complete_and_release_fenced_lease(operation):
    adapter, _ = make(client=variant(FAULT=operation))
    adapter.start_offline()
    deliver(adapter, source())
    assert adapter.poll().status == "INCOMPLETE"
    assert adapter._port.closed and adapter._lease._fd is None
    assert any(
        d.operation == operation and d.outcome == "failed" for d in adapter.poll().dispatches
    )


def test_keyboard_interruption_attempts_cleanup_then_reraises():
    adapter, _ = make(client=variant(FAULT="reqPositions", INTERRUPT=True))
    adapter.start_offline()
    with pytest.raises(KeyboardInterrupt):
        deliver(adapter, source()[:5])
    assert adapter._port.closed and adapter._lease._fd is None
    assert adapter.poll().status == "INCOMPLETE"


def test_broken_clock_during_cleanup_cannot_leave_an_unfenced_port_or_lease():
    adapter, clock = make()
    adapter.start_offline()
    deliver(adapter, source()[:3])
    clock.broken = True
    adapter.close()
    assert adapter._port.closed and adapter._lease._fd is None
    clock.broken = False
    assert adapter.poll().status == "INCOMPLETE"


@pytest.mark.parametrize("swallow", [False, True])
def test_outbound_order_frame_denied_even_if_sdk_swallows_exception(swallow):
    adapter, _ = make(client=variant(WRONG_WIRE=True, SWALLOW=swallow))
    adapter.start_offline()
    deliver(adapter, source()[:3])
    assert adapter.poll().status == "INCOMPLETE"
    assert all(f.message_id != 3 for f in adapter._port.frames)
    assert adapter._port.closed and adapter._lease._fd is None


@pytest.mark.parametrize(
    "operation",
    [
        "placeOrder",
        "cancelOrder",
        "reqGlobalCancel",
        "reqOpenOrders",
        "reqAutoOpenOrders",
        "connect",
        "run",
    ],
)
def test_prohibited_sdk_method_body_never_runs(operation):
    adapter, _ = make()
    adapter.start_offline()
    with pytest.raises(obs.ObservationError, match="sdk_method_forbidden"):
        getattr(adapter._port._client, operation)()
    adapter.close()
    assert adapter._port.closed and adapter._lease._fd is None


def test_stale_generation_and_old_wrapper_cannot_contaminate_new_owner():
    first, _ = make()
    first.start_offline()
    old_wrapper, old_epoch, old_generation = first._wrapper, first._lease.epoch, first.generation
    first.close()
    second, _ = make()
    second.start_offline()
    assert second._lease.epoch != old_epoch
    before = second.poll()
    old_wrapper.managedAccounts("DU7654321")
    assert second.poll() == before
    first.close()  # An old release must not unlock this lease.
    with pytest.raises(ValueError, match="client_id_already_owned"):
        leases.LocalClientLease(CONFIG.client_id)
    second.receive(old_generation, "managedAccounts", PIN)
    assert second.poll().status == "INCOMPLETE"
    assert second._collector._bridge.observation().captures[-1].generation == old_generation


def test_replay_determinism_original_evidence_and_redacted_public_diagnostics(capsys, caplog):
    first, _ = make()
    first.start_offline()
    callbacks = source()
    deliver(first, callbacks)
    report = first.poll()
    raw = first._collector._bridge.observation()
    bodies = tuple(c.source for c in raw.captures)
    assert report == first.poll()
    callbacks[7][1][2].account = "U1234567"
    assert first.poll() == report
    second, _ = make()
    second.start_offline()
    for capture in raw.captures:
        args, kwargs = _decode(capture.source)
        second.receive(second.generation, capture.name, *args, **kwargs)
    assert second.poll().status == "COMPLETE"
    assert second.poll().outbound_sha256 == report.outbound_sha256
    assert tuple(c.source for c in second._collector._bridge.observation().captures) == bodies
    assert obs.replay(raw.policy, raw.events).orders[0].account == PIN
    captured = capsys.readouterr()
    public = repr(report) + json.dumps(asdict(report)) + captured.out + captured.err + caplog.text
    assert PIN not in public and "U1234567" not in public


def test_late_disconnect_invalidates_report_without_rewriting_historical_prefix():
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source())
    original = adapter.poll()
    adapter._wrapper.connectionClosed()
    now = adapter.poll()
    assert now.status == "INCOMPLETE" and original.status == "COMPLETE"
    assert now.initial_snapshot == original.initial_snapshot
    assert now.current.status == "INCOMPLETE"


def test_default_and_even_explicit_connect_attempts_do_not_create_network_capability(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Offline runtime attempted a socket or DNS operation")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    default = ReadOnlyRuntimeAdapter(CONFIG)
    assert default.poll().status == "INCOMPLETE"
    with pytest.raises(obs.ObservationError, match="real_connection_not_authorized"):
        default.connect()
    with pytest.raises(obs.ObservationError, match="sdk_types_required"):
        default.start_offline()
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source())
    assert adapter.poll().status == "COMPLETE"
    assert "ibapi.client" not in sys.modules


def test_resource_bounds_invalidate_and_cleanup():
    adapter, _ = make(replace(CONFIG, max_events=10))
    adapter.start_offline()
    deliver(adapter, source())
    assert adapter.poll().status == "COMPLETE"
    for _ in range(100):
        adapter._wrapper.nextValidId(300)
    assert adapter.poll().status == "INCOMPLETE"
    assert adapter.poll().current.capture_count == 10
    assert len(adapter.poll().dispatches) <= 7
    adapter, _ = make(replace(CONFIG, limits=Limits(record_bytes=256, total_bytes=512)))
    adapter.start_offline()
    adapter.receive(adapter.generation, "updateAccountValue", "x", "X" * 10000, "USD", PIN)
    assert adapter.poll().status == "INCOMPLETE" and adapter._lease._fd is None


def test_blocked_method_after_last_query_still_prevents_false_completeness():
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source()[:9])
    with pytest.raises(obs.ObservationError, match="sdk_method_forbidden"):
        adapter._port._client.placeOrder()
    deliver(adapter, source()[9:])
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.initial_snapshot is None
    assert "sdk_boundary_violation" in report.problems
    assert adapter._port.closed and adapter._lease._fd is None


def test_native_intenum_wire_ids_remain_native_and_are_accepted():
    class OUT(IntEnum):
        START_API = 71
        SUMMARY = 62
        POSITIONS = 61
        ORDERS = 16
        CANCEL_SUMMARY = 63
        CANCEL_POSITIONS = 64

    def emit(self, name, code, body):
        self.sendMsg(OUT(code), body)

    adapter, _ = make(client=variant(_emit=emit))
    adapter.start_offline()
    deliver(adapter, source())
    assert adapter.poll().status == "COMPLETE"
    assert all(type(f.message_id) is OUT for f in adapter._port.frames)


@pytest.mark.parametrize("message_id", [71.0, True, "71", None])
def test_non_native_wire_id_types_are_not_coerced(message_id):
    def emit(self, name, code, body):
        self.sendMsg(message_id, body)

    adapter, _ = make(client=variant(_emit=emit))
    adapter.start_offline()
    assert adapter.poll().status == "INCOMPLETE" and adapter._port.closed
    assert adapter._port.frames == ()


def test_lost_inode_before_final_callback_invalidates_even_complete_native_prefix():
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source()[:9])
    path = leases.LEASE_ROOT / "client-5.lock"
    path.rename(leases.LEASE_ROOT / "old-inode.lock")
    path.touch(mode=0o600)
    deliver(adapter, source()[9:])
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.initial_snapshot is None
    assert "lease_lost" in report.problems
    assert adapter._port.closed and adapter._lease._fd is None


def test_context_interruption_cleans_up_active_subscriptions_without_fabricating_callback():
    adapter, _ = make()
    with pytest.raises(KeyboardInterrupt):
        with adapter:
            deliver(adapter, source()[:3])
            raise KeyboardInterrupt("synthetic user interruption")
    assert operations(adapter) == [
        "startApi",
        "reqAccountSummary",
        "cancelAccountSummary",
        "disconnect",
    ]
    assert adapter._port.closed and adapter._lease._fd is None


def test_capture_exception_closes_and_redacts_diagnostics(monkeypatch):
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source()[:3])

    def fail(*args, **kwargs):
        raise ValueError(PIN)

    monkeypatch.setattr(adapter._collector._bridge, "receive", fail)
    with pytest.raises(obs.ObservationError, match="^callback_capture_failed$"):
        adapter.receive(adapter.generation, "accountSummary", 41, PIN, "x", "1", "USD")
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and PIN not in repr(report)
    assert adapter._port.closed and adapter._lease._fd is None


def test_invalid_callback_name_fails_closed_without_an_unhandled_hash_error():
    adapter, _ = make()
    adapter.start_offline()
    adapter.receive(adapter.generation, ["accountSummary"], Record(account=PIN))
    assert adapter.poll().status == "INCOMPLETE"
    assert adapter._port.closed and adapter._lease._fd is None


@pytest.mark.parametrize("expire_inside", ["cancelPositions", "reqAllOpenOrders"])
def test_deadline_crossing_inside_sdk_prevents_next_query_frame(expire_inside):
    adapter, clock = make()

    def emit(self, name, code, body):
        if name == expire_inside:
            clock.value += CONFIG.limits.timeout_ns
        self.sendMsg(code, body)

    adapter._client_type = variant(_emit=emit)
    adapter.start_offline()
    deliver(adapter, source()[:7])
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and report.finished
    assert not any(f.operation == "reqAllOpenOrders" for f in adapter._port.frames)
    assert adapter._port.closed and adapter._lease._fd is None


def test_completed_prefix_does_not_restore_current_complete_after_expiry():
    adapter, clock = make()
    adapter.start_offline()
    deliver(adapter, source())
    original = adapter.poll()
    assert original.status == "COMPLETE"
    clock.value += CONFIG.limits.timeout_ns
    report = adapter.poll()
    assert report.status == "INCOMPLETE"
    assert report.initial_snapshot == original.initial_snapshot
    assert "observation_expired_or_clock_invalid" in report.problems


def test_prohibited_method_after_cleanup_is_still_reported_as_incomplete():
    adapter, _ = make()
    adapter.start_offline()
    deliver(adapter, source())
    original = adapter.poll()
    with pytest.raises(obs.ObservationError, match="sdk_method_forbidden"):
        adapter._port._client.placeOrder()
    report = adapter.poll()
    assert report.status == "INCOMPLETE" and original.status == "COMPLETE"
    assert report.initial_snapshot == original.initial_snapshot
    assert "sdk_boundary_violation" in report.problems
