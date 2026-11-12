"""Independent, explicitly synthetic SDK-shaped callback arrival scenarios."""

import inspect
import socket
import sys
from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace as Record

import pytest

from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS, CallbackBridge, Limits
from alphaforge.ibkr.observations import ObservationError, Policy, replay

D = Decimal
PIN = "DU1234567"  # Fictional Paper-shaped identity, never an account lookup.
POLICY = Policy(PIN, 7, 41, (5,))


class EWrapper:
    """Synthetic interface written independently from bridge FIELDS."""

    def connectAck(self): ...
    def nextValidId(self, orderId): ...
    def managedAccounts(self, accountsList): ...
    def accountSummary(self, reqId, account, tag, value, currency): ...
    def accountSummaryEnd(self, reqId): ...
    def openOrder(self, orderId, contract, order, orderState): ...
    def orderStatus(
        self,
        orderId,
        status,
        filled,
        remaining,
        avgFillPrice,
        permId,
        parentId,
        lastFillPrice,
        clientId,
        whyHeld,
        mktCapPrice,
    ): ...
    def openOrderEnd(self): ...
    def position(self, account, contract, position, avgCost): ...
    def positionEnd(self): ...
    def error(self, reqId, errorTime, errorCode, errorString, advancedOrderRejectJson=""): ...
    def connectionClosed(self): ...
    def updateAccountValue(self, key, val, currency, accountName): ...
    def positionMulti(self, reqId, account, modelCode, contract, pos, avgCost): ...
    def completedOrder(self, contract, order, orderState): ...
    def accountSummaryProtoBuf(self, accountSummaryProto): ...


class Clock:
    value = 100

    def __call__(self):
        return self.value


def make(*, policy=POLICY, limits=DEFAULT_LIMITS, scope="api_client"):
    clock = Clock()
    bridge = CallbackBridge(policy, client_id=5, order_scope=scope, limits=limits, clock=clock)
    return bridge, bridge.wrapper(EWrapper), clock


def payload(account=PIN):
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
    state = Record(status="Submitted", warningText="Synthetic original warning")
    return contract, order, state


def calls(account=PIN):
    contract, order, state = payload(account)
    return [
        ("connectAck", ()),
        ("nextValidId", (300,)),
        ("managedAccounts", (account,)),
        ("accountSummary", (41, account, "NetLiquidation", "2000.125", "USD")),
        ("openOrder", (12, contract, order, state)),
        ("orderStatus", (12, "Submitted", D("0"), D("3"), 0.0, 998877, 0, 0.0, 5, "", 0.0)),
        ("position", (account, contract, D("1.25"), 410.125)),
        ("accountSummaryEnd", (41,)),
        ("openOrderEnd", ()),
        ("positionEnd", ()),
    ]


def deliver(wrapper, source):
    for name, args in source:
        getattr(wrapper, name)(*args)


def incomplete(bridge, code):
    report = bridge.observation()
    assert report.status == "INCOMPLETE"
    assert report.snapshot is None
    assert code in report.problems
    return report


@pytest.mark.parametrize("pin", ["DU1234567", "DUR1234567"])
def test_complete_pinned_snapshot_exact_native_identity_and_full_source(pin):
    policy = replace(POLICY, account=pin)
    bridge, wrapper, _ = make(policy=policy)
    source = calls(pin)
    deliver(wrapper, source)
    report = bridge.observation()
    assert report.status == "COMPLETE" and report.problems == ()
    assert report.snapshot == replay(policy, report.events)
    assert report.snapshot.orders[0].account == pin
    assert report.snapshot.summaries[0].account == report.snapshot.positions[0].account == pin
    assert source[4][1][2].account == pin  # SDK-shaped input remains unchanged.
    assert bridge.observation() == report  # Deterministic replay preserves raw captures.
    assert report.snapshot.orders[0].orderId == 12
    assert report.snapshot.orders[0].clientId == 5
    assert report.snapshot.orders[0].permId == 998877
    assert report.snapshot.orders[0].contract.conId == 756733
    assert report.snapshot.summaries[0].reqId == 41
    assert report.snapshot.positions[0].position == D("1.25")
    assert report.snapshot.orders[0].totalQuantity == D("3")
    assert [c.name for c in report.captures] == [c[0] for c in source]
    assert [c.sequence for c in report.captures] == list(range(1, 11))
    assert all(c.generation == 7 and c.received_ns == 100 for c in report.captures)
    assert b"Synthetic original warning" in report.captures[4].source
    assert b"lmtPrice" in report.captures[4].source
    assert b"localSymbol" in report.captures[4].source
    assert report.started_ns == report.observed_ns == 100
    assert report.deadline_ns == 10_000_000_100
    assert len(report.events) == 9  # nextValidId is source-only, never authority.


@pytest.mark.parametrize("pin", ["DU1234567", "DUR1234567"])
@pytest.mark.parametrize("index", [2, 3, 4, 6])
@pytest.mark.parametrize("account", ["DU7654321", "DUR7654321", "U1234567", "DU1234567,DUR1234567"])
def test_all_native_account_bearers_require_exact_pin(pin, index, account):
    bridge, wrapper, _ = make(policy=replace(POLICY, account=pin))
    source = calls(pin)
    name, args = source[index]
    args = list(args)
    if index == 4:
        args[2].account = account
    else:
        args[1 if index == 3 else 0] = account
    source[index] = name, tuple(args)
    deliver(wrapper, source)
    report = bridge.observation()
    assert report.status == "INCOMPLETE" and report.snapshot is None
    assert report.captures[index].source
    assert any(p.startswith("reducer:") for p in report.problems)


@pytest.mark.parametrize("account", ["U1234567", "LIVE", "DUSYNTHETIC", "DU1234567,DU7654321"])
def test_invalid_policy_cannot_be_echoed_into_admission(account):
    with pytest.raises(ObservationError, match="invalid_account"):
        make(policy=replace(POLICY, account=account))


def test_identical_status_duplicate_is_preserved_and_reducer_idempotent():
    bridge, wrapper, _ = make()
    source = calls()
    source.insert(6, source[5])
    deliver(wrapper, source)
    report = bridge.observation()
    assert report.status == "COMPLETE"
    assert len(report.snapshot.statuses) == 1
    assert len(report.captures) == 11 and len(report.events) == 10
    assert report.captures[5].source == report.captures[6].source


@pytest.mark.parametrize(
    "index,code",
    [
        (2, "duplicate_accounts"),
        (3, "duplicate_summary"),
        (4, "duplicate_order_identity"),
        (6, "duplicate_position"),
        (7, "summary_end_identity"),
        (8, "incomplete_orders"),
        (9, "duplicate_position_end"),
    ],
)
def test_unreviewed_duplicates_are_retained_as_unsupported_native_patterns(index, code):
    bridge, wrapper, _ = make()
    source = calls()
    source.insert(index + 1, source[index])
    deliver(wrapper, source)
    report = incomplete(bridge, "reducer:" + code)
    assert report.captures[index].source == report.captures[index + 1].source


@pytest.mark.parametrize(
    "left,right,code",
    [
        (4, 5, "unknown_or_conflicting_order"),
        (2, 3, "missing_managed_accounts"),
        (3, 7, "incomplete_summary"),
        (6, 9, "position_identity"),
    ],
)
def test_out_of_order_stream_not_reordered_or_repaired(left, right, code):
    bridge, wrapper, _ = make()
    source = calls()
    source[left], source[right] = source[right], source[left]
    deliver(wrapper, source)
    report = incomplete(bridge, "reducer:" + code)
    assert [c.name for c in report.captures] == [c[0] for c in source]


def test_independent_streams_and_next_valid_id_can_interleave():
    bridge, wrapper, _ = make()
    source = calls()
    deliver(wrapper, [source[i] for i in [0, 2, 4, 5, 8, 6, 9, 3, 7, 1]])
    assert bridge.observation().status == "COMPLETE"


@pytest.mark.parametrize("index", [1, 7, 8, 9])
def test_missing_handshake_or_completion_is_incomplete(index):
    bridge, wrapper, _ = make()
    source = calls()
    source.pop(index)
    deliver(wrapper, source)
    assert bridge.observation().status == "INCOMPLETE"
    assert bridge.observation().snapshot is None


def test_open_order_without_status_is_legitimate_but_not_reducer_complete():
    bridge, wrapper, _ = make()
    source = calls()
    source.pop(5)
    deliver(wrapper, source)
    report = incomplete(bridge, "reducer:incomplete_orders")
    assert [c.name for c in report.captures].count("openOrder") == 1
    assert not any(c.name == "orderStatus" for c in report.captures)
    assert not any(type(e.callback).__name__ == "OrderStatus" for e in report.events)


def test_empty_supported_snapshot_has_explicit_end_markers():
    bridge, wrapper, _ = make()
    deliver(wrapper, [c for c in calls() if c[0] not in {"openOrder", "orderStatus", "position"}])
    report = bridge.observation()
    assert report.status == "COMPLETE"
    assert report.snapshot.orders == report.snapshot.positions == ()
    assert report.order_scope == "api_client"
    assert not hasattr(report, "account_wide_exposure")


@pytest.mark.parametrize("delay", [9, 10, 11])
def test_marker_request_deadline_and_late_arrivals(delay):
    bridge, wrapper, clock = make(limits=Limits(timeout_ns=10))
    deliver(wrapper, calls()[:-1])
    clock.value += delay
    wrapper.positionEnd()
    report = bridge.observation()
    assert report.captures[-1].received_ns == 100 + delay
    assert report.status == ("COMPLETE" if delay < 10 else "INCOMPLETE")
    if delay >= 10:
        incomplete(bridge, "deadline")
        clock.value = 101
        incomplete(bridge, "deadline")  # Expiry never recovers after clock rollback.


def test_complete_prefix_expires_and_disconnect_invalidates_future_reports():
    bridge, wrapper, clock = make(limits=Limits(timeout_ns=10))
    deliver(wrapper, calls())
    original = bridge.observation()
    clock.value += 10
    incomplete(bridge, "deadline")
    assert original.status == "COMPLETE"
    wrapper.connectionClosed()
    wrapper.position(PIN, payload()[0], D("2"), 410.125)
    report = incomplete(bridge, "reducer:disconnected")
    assert report.captures[-2].name == "connectionClosed"
    assert report.captures[-1].name == "position"
    assert len(original.captures) == 10


def test_disconnect_without_timeout_and_pre_ack_failure():
    bridge, wrapper, _ = make()
    wrapper.connectionClosed()
    deliver(wrapper, calls())
    incomplete(bridge, "reducer:duplicate_connection")
    bridge, wrapper, _ = make()
    deliver(wrapper, calls())
    wrapper.connectionClosed()
    incomplete(bridge, "reducer:incomplete_stream")


def test_reused_request_id_after_end_cannot_start_another_snapshot():
    bridge, wrapper, _ = make()
    deliver(wrapper, calls())
    wrapper.accountSummary(41, PIN, "NetLiquidation", "3000", "USD")
    report = incomplete(bridge, "reducer:summary_after_end")
    assert len(report.captures) == 11
    assert not hasattr(bridge, "reset")


@pytest.mark.parametrize("request_id", [40, 42])
def test_wrong_summary_request_or_marker(request_id):
    bridge, wrapper, _ = make()
    source = calls()
    source[7] = "accountSummaryEnd", (request_id,)
    deliver(wrapper, source)
    incomplete(bridge, "reducer:summary_end_identity")


def test_stale_generation_retained_and_old_wrapper_cannot_feed_new_bridge():
    old, old_wrapper, _ = make()
    new, new_wrapper, _ = make(policy=replace(POLICY, generation=8))
    deliver(new_wrapper, calls())
    deliver(old_wrapper, calls()[:3])
    assert len(new.observation().captures) == 10
    assert len(old.observation().captures) == 3
    new.receive(7, "managedAccounts", PIN)
    report = incomplete(new, "stale_generation")
    assert report.captures[-1].generation == 7  # Never relabel stale evidence.
    assert len(report.events) == 9


@pytest.mark.parametrize(
    "field,value",
    [
        ("totalQuantity", D("NaN")),
        ("totalQuantity", D("Infinity")),
        ("totalQuantity", None),
        ("totalQuantity", 3),
        ("totalQuantity", D("-0")),
        ("totalQuantity", D("1E999")),
        ("permId", 0),
        ("orderId", 13),
    ],
)
def test_invalid_numbers_or_source_order_identity_are_never_filled(field, value):
    bridge, wrapper, _ = make()
    source = calls()
    setattr(source[4][1][2], field, value)
    deliver(wrapper, source)
    report = bridge.observation()
    assert report.status == "INCOMPLETE" and report.snapshot is None
    assert report.captures[4].source


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1.0, None, 410, D("410")])
def test_native_float_cost_validation(value):
    bridge, wrapper, _ = make()
    source = calls()
    source[6] = "position", (PIN, payload()[0], D("1"), value)
    deliver(wrapper, source)
    assert bridge.observation().status == "INCOMPLETE"


def test_missing_source_field_is_not_defaulted_and_contract_conflict_is_detected():
    bridge, wrapper, _ = make()
    source = calls()
    del source[4][1][2].parentId
    deliver(wrapper, source)
    incomplete(bridge, "missing_or_invalid_fields")
    bridge, wrapper, _ = make()
    source = calls()
    source[6] = "position", (PIN, payload()[0], D("1"), 410.125)
    source[6][1][1].symbol = "QQQ"  # Same conId, conflicting economic identity.
    deliver(wrapper, source)
    incomplete(bridge, "reducer:contract_conflict")


def test_status_conflicting_perm_id_is_not_rebound():
    bridge, wrapper, _ = make()
    source = calls()
    name, args = source[5]
    args = list(args)
    args[5] = 998878
    source[5] = name, tuple(args)
    deliver(wrapper, source)
    incomplete(bridge, "reducer:unknown_or_conflicting_order")


@pytest.mark.parametrize(
    "name,args",
    [
        ("updateAccountValue", ("CashBalance", "2000", "USD", "U1234567")),
        ("positionMulti", (42, "DU7654321", "", Record(), D("1"), 410.125)),
        ("completedOrder", (Record(), Record(account="U1234567"), Record())),
        ("accountSummaryProtoBuf", (Record(account=PIN, reqId=41),)),
    ],
)
def test_every_unsupported_wrapper_callback_blocks_complete_and_retains_accounts(name, args):
    bridge, wrapper, _ = make()
    deliver(wrapper, calls())
    getattr(wrapper, name)(*args)
    report = incomplete(bridge, "unsupported_callback")
    assert report.captures[-1].name == name
    assert b"U1234567" in report.captures[-1].source or b"DU" in report.captures[-1].source


def test_error_native_timestamp_informational_and_fatal_messages():
    bridge, wrapper, _ = make()
    deliver(wrapper, calls()[:2])
    wrapper.error(-1, 1794412345678, 2104, "Synthetic farm connected")
    deliver(wrapper, calls()[2:])
    report = bridge.observation()
    assert report.status == "COMPLETE"
    assert report.snapshot.errors[0].errorTime == 1794412345678
    wrapper.error(41, 1794412345679, 321, "Synthetic request failure", "{}")
    incomplete(bridge, "reducer:incomplete_stream")


def test_deterministic_replay_immutable_evidence_and_keyword_arguments():
    first, one, _ = make()
    second, two, _ = make()
    source = calls()
    deliver(one, source)
    deliver(two, calls())
    before = first.observation()
    assert before == first.observation() == second.observation()
    assert before.snapshot == replay(POLICY, before.events)
    source[4][1][1].symbol = "AMD"
    source[4][1][2].account = "U1234567"
    source[4][1][3].warningText = "Changed caller-owned source"
    assert first.observation() == before
    assert b"Changed" not in before.captures[4].source
    bridge, wrapper, _ = make()
    deliver(wrapper, calls()[:3])
    wrapper.accountSummary(
        reqId=41, account=PIN, tag="NetLiquidation", value="2000.125", currency="USD"
    )
    deliver(wrapper, calls()[4:])
    assert bridge.observation().snapshot == before.snapshot


def test_event_count_and_source_memory_are_bounded_without_evicting_evidence():
    bridge, wrapper, _ = make(policy=replace(POLICY, max_events=10))
    deliver(wrapper, calls())
    before = bridge.observation()
    for _ in range(200):
        wrapper.nextValidId(300)
    after = incomplete(bridge, "event_bound_evidence_loss")
    assert len(after.captures) == 10 and after.captures == before.captures
    limits = Limits(record_bytes=256, total_bytes=512)
    bridge, wrapper, _ = make(limits=limits)
    wrapper.connectAck()
    wrapper.updateAccountValue("x", "X" * 10000, "USD", "U1234567")
    report = incomplete(bridge, "source_bound_or_unsupported_evidence_loss")
    assert report.captures[-1].source == b"" and report.captures[0].source
    assert sum(len(c.source) for c in report.captures) <= limits.total_bytes


def test_total_source_byte_budget_and_cyclic_objects_fail_closed():
    bridge, wrapper, _ = make(limits=Limits(record_bytes=256, total_bytes=256))
    wrapper.connectAck()
    for _ in range(30):
        wrapper.managedAccounts(PIN)
    report = incomplete(bridge, "source_bound_or_unsupported_evidence_loss")
    assert sum(len(c.source) for c in report.captures) <= 256
    bridge, wrapper, _ = make()
    cyclic = Record(account="DU7654321")
    cyclic.self = cyclic
    wrapper.completedOrder(Record(), cyclic, Record())
    incomplete(bridge, "source_bound_or_unsupported_evidence_loss")


@pytest.mark.parametrize("bad_clock", [99, float("nan"), None])
def test_bad_clock_cannot_restore_complete(bad_clock):
    bridge, wrapper, clock = make()
    deliver(wrapper, calls())
    clock.value = bad_clock
    incomplete(bridge, "invalid_clock")
    clock.value = 101
    incomplete(bridge, "invalid_clock")


def test_wrapper_signatures_match_and_no_default_callback_body_runs():
    bridge, wrapper, _ = make()
    for name, method in inspect.getmembers(EWrapper, inspect.isfunction):
        assert inspect.signature(getattr(type(wrapper), name)) == inspect.signature(method)
    assert isinstance(wrapper, EWrapper)

    class BadWrapper:
        pass

    with pytest.raises(ObservationError, match="incompatible_wrapper"):
        bridge.wrapper(BadWrapper)


def test_no_socket_sdk_import_transmission_or_permission_elevation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Offline bridge attempted a socket")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    bridge, wrapper, _ = make()
    deliver(wrapper, calls())
    report = bridge.observation()
    assert report.status == "COMPLETE"
    assert "ibapi.client" not in sys.modules
    for name in [
        "connect",
        "placeOrder",
        "cancelOrder",
        "reqGlobalCancel",
        "reqIds",
        "reqOpenOrders",
        "reqAllOpenOrders",
        "reqAutoOpenOrders",
        "whatIf",
        "execution_permit",
        "authorize",
        "sendMsg",
    ]:
        assert not hasattr(bridge, name)
        assert not hasattr(wrapper, name)
        assert not hasattr(report, name)
    with pytest.raises(ObservationError, match="invalid_integer"):
        CallbackBridge(POLICY, client_id=0)


def test_all_api_order_scope_is_still_not_an_account_wide_exposure_claim():
    bridge, wrapper, _ = make(scope="api_all")
    deliver(wrapper, calls())
    report = bridge.observation()
    assert report.status == "COMPLETE" and report.order_scope == "api_all"
    with pytest.raises(ObservationError, match="invalid_order_scope"):
        make(scope="account_wide")


@pytest.mark.parametrize("value", ["NaN", "Infinity", "", "1E999", None])
def test_invalid_summary_values_remain_original_evidence(value):
    bridge, wrapper, _ = make()
    source = calls()
    source[3] = "accountSummary", (41, PIN, "NetLiquidation", value, "USD")
    deliver(wrapper, source)
    report = bridge.observation()
    assert report.status == "INCOMPLETE" and report.snapshot is None
    assert report.captures[3].source


def test_duplicate_next_valid_id_is_inert_and_not_an_order_status():
    bridge, wrapper, _ = make()
    deliver(wrapper, calls())
    before = bridge.observation()
    wrapper.nextValidId(300)
    after = bridge.observation()
    assert after.status == "COMPLETE"
    assert after.events == before.events
    assert len(after.captures) == len(before.captures) + 1
    assert after.connection_client_id == 5


def test_native_order_id_is_client_scoped_and_perm_id_remains_distinct():
    policy = replace(POLICY, clientIds=(5, 6))
    bridge, wrapper, _ = make(policy=policy)
    source = calls()
    contract, order, state = payload()
    order.clientId, order.permId = 6, 998878
    extra_status = list(source[5][1])
    extra_status[5], extra_status[8] = 998878, 6
    source.insert(6, ("openOrder", (12, contract, order, state)))
    source.insert(7, ("orderStatus", tuple(extra_status)))
    deliver(wrapper, source)
    report = bridge.observation()
    assert report.status == "COMPLETE"
    assert [(o.clientId, o.orderId, o.permId) for o in report.snapshot.orders] == [
        (5, 12, 998877),
        (6, 12, 998878),
    ]
    bridge, wrapper, _ = make(policy=policy)
    order.permId = 998877  # Same permId cannot identify two different orders.
    deliver(wrapper, source)
    incomplete(bridge, "reducer:duplicate_order_identity")


@pytest.mark.parametrize("generation", [True, "7", 2**100])
def test_invalid_generation_envelope_is_explicit_evidence_loss(generation):
    bridge, wrapper, _ = make()
    deliver(wrapper, calls())
    bridge.receive(generation, "managedAccounts", PIN)
    incomplete(bridge, "invalid_generation_evidence_loss")


@pytest.mark.parametrize("index,field", [(4, "orderId"), (5, "permId")])
def test_malformed_native_identity_types_do_not_coerce(index, field):
    bridge, wrapper, _ = make()
    source = calls()
    if index == 4:
        source[index][1][2].orderId = 12.0
    else:
        name, args = source[index]
        args = list(args)
        args[5] = 998877.0
        source[index] = name, tuple(args)
    deliver(wrapper, source)
    assert bridge.observation().status == "INCOMPLETE"


def test_earlier_timeout_cannot_hide_later_evidence_loss():
    bridge, wrapper, clock = make(policy=replace(POLICY, max_events=10))
    deliver(wrapper, calls())
    clock.value += 60_000_000_000
    wrapper.updateAccountValue("CashBalance", "2000", "USD", "U1234567")
    report = incomplete(bridge, "deadline")
    assert "event_bound_evidence_loss" in report.problems
