"""Fictional native evidence; no SDK dependency, broker, database or authority."""

import json
import socket
import sqlite3
from dataclasses import replace
from decimal import Decimal as D
from types import SimpleNamespace as R

import pytest

from alphaforge.ibkr import observations as o
from alphaforge.ibkr.callback_bridge import CallbackBridge, Limits, _decode

IDENTITY = o.NativeOrderIdentity("DU1234567", 5, 12, 998877, 756733, "SPY")
POLICY = o.Policy(IDENTITY.account, 7, 41, (5,), native_orders=(IDENTITY,))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("native evidence attempted external I/O or execution")

    from alphaforge.paper.durable_execution import DurableExecutionCore
    from alphaforge.paper.fake_execution import FakeExecutionAdapter

    for obj, name in (
        (socket, "socket"),
        (socket, "create_connection"),
        (sqlite3, "connect"),
        (DurableExecutionCore, "open"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "set_kill_switch"),
    ):
        monkeypatch.setattr(obj, name, forbidden)


def make(*, policy=POLICY, **kwargs):
    bridge = CallbackBridge(policy, client_id=5, clock=lambda: 100, **kwargs)
    bridge.receive(7, "connectAck")
    bridge.receive(7, "managedAccounts", IDENTITY.account)
    return bridge


def execution(**changes):
    values = dict(
        orderId=12,
        clientId=5,
        permId=998877,
        execId="fictional.fill.01",
        time="20260102 15:00:00 US/Eastern",
        acctNumber=IDENTITY.account,
        exchange="NYSE",
        side="BOT",
        shares=D("1.000"),
        price=99.125,
        cumQty=D("1.000"),
        avgPrice=99.125,
        orderRef="fictional-intent",
        liquidation=0,
        evRule="",
        evMultiplier=0.0,
        modelCode="",
        lastLiquidity=1,
        pendingPriceRevision=False,
        submitter="",
        optExerciseOrLapseType=R(
            type_name="ibapi.execution.OptionExerciseType", name="NoneItem", value=(-1, "None")
        ),
    )
    values.update(changes)
    return R(**values)


def contract(**changes):
    values = dict(
        conId=756733,
        symbol="SPY",
        secType="STK",
        currency="USD",
        exchange="SMART",
        lastTradeDateOrContractMonth="",
        right="",
        strike=0.0,
        multiplier="",
        comboLegs=None,
        deltaNeutralContract=None,
    )
    values.update(changes)
    return R(**values)


def send(bridge, name, *args, validated=True):
    code = {
        "execDetails": 11,
        "commissionAndFeesReport": 59,
        "execDetailsEnd": 55,
        "orderStatus": 3,
    }[name]
    bridge._begin_packet(code)
    bridge.receive(7, name, *args)
    bridge._end_packet(validated=validated)


def fill(bridge, req_id=-1, **changes):
    send(bridge, "execDetails", req_id, contract(), execution(**changes))


def fee(bridge, exec_id="fictional.fill.01", value=0.12, currency="USD"):
    send(
        bridge,
        "commissionAndFeesReport",
        R(execId=exec_id, commissionAndFees=value, currency=currency),
    )


def test_missing_delayed_and_explicit_zero_fees():
    bridge = make()
    fill(bridge)
    before = bridge.native_observation()
    assert before.status == "INCOMPLETE" and before.fee_for("fictional.fill.01") is None
    assert before.missing_commissions == ("fictional.fill.01",)
    fee(bridge, value=0.0)
    after = bridge.native_observation()
    assert after.status == "CONSISTENT_UNVERIFIED"
    assert after.fee_for("fictional.fill.01").commissionAndFees == 0.0
    assert before.fee_for("fictional.fill.01") is None
    assert not after.execution_authorized and not after.stream_complete
    assert after.observation.status == "INCOMPLETE"
    with pytest.raises(TypeError):
        bool(after)
    public = after.to_json()
    assert json.loads(public)["execution_authorized"] is False
    assert IDENTITY.account not in public and "fictional" not in public


def test_fee_first_and_exact_duplicates_do_not_duplicate_events():
    bridge = make()
    fee(bridge)
    assert bridge.native_observation().orphan_commissions == ("fictional.fill.01",)
    assert bridge.native_observation().fee_for("fictional.fill.01") is None
    fill(bridge)
    fill(bridge, req_id=41)
    fee(bridge)
    snapshot = bridge.native_observation().observation.snapshot
    assert len(snapshot.executions) == len(snapshot.commissions) == 1
    assert len(snapshot.events) == 6  # Source/event arrival retention is not booking.
    assert o.replay(POLICY, snapshot.events, complete=False) == snapshot
    state = o.Snapshot(POLICY)
    for event in snapshot.events:
        state = o.reduce(state, event)
    assert state == snapshot


@pytest.mark.parametrize(
    "field,value",
    [
        ("orderId", 13),
        ("clientId", 6),
        ("permId", 998878),
        ("acctNumber", "DU7654321"),
        ("clientId", True),
        ("permId", True),
    ],
)
def test_conflicting_order_identity(field, value):
    bridge = make()
    fill(bridge, **{field: value})
    result = bridge.native_observation()
    assert result.status == "QUARANTINED" and result.observation.snapshot is None
    assert len(result.observation.captures) == 3


@pytest.mark.parametrize(
    "field,value",
    [
        ("shares", D(2)),
        ("price", 100.0),
        ("orderRef", "changed"),
        ("time", "changed"),
        ("side", "SLD"),
    ],
)
def test_conflicting_duplicate_execution(field, value):
    bridge = make()
    fill(bridge)
    fill(bridge, **{field: value})
    assert bridge.native_observation().status == "QUARANTINED"


def test_conflicting_duplicate_fee_never_overwrites_original_source():
    bridge = make()
    fill(bridge)
    fee(bridge)
    first = bridge.native_observation().observation.captures[-1].source
    fee(bridge, value=0.13)
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    assert result.observation.captures[-2].source == first


@pytest.mark.parametrize(
    "exec_id", ["fictional.fill.02", "unknown-format", "fictional.fill.00", "fictional.fill.bad"]
)
def test_corrections_and_uncertain_relationships_quarantined(exec_id):
    bridge = make()
    fill(bridge, execId=exec_id)
    fee(bridge, exec_id=exec_id)
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    assert result.observation.snapshot.native_quarantine
    assert len(result.observation.snapshot.executions) == 1


def test_correction_never_adds_or_replaces_financial_totals():
    bridge = make()
    fill(bridge)
    fill(bridge, execId="fictional.fill.02", price=98.0)
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    assert len(result.observation.snapshot.executions) == 2
    assert not hasattr(result.observation.snapshot, "filled_notional")


def test_out_of_order_distinct_executions_and_end_do_not_invent_completeness():
    bridge = make()
    fill(bridge, execId="fictional.second.01", cumQty=D(2))
    send(bridge, "execDetailsEnd", 41)
    fill(bridge, execId="fictional.first.01", cumQty=D(1))
    fee(bridge, "fictional.first.01")
    fee(bridge, "fictional.second.01")
    result = bridge.native_observation()
    assert result.status == "CONSISTENT_UNVERIFIED" and not result.stream_complete
    assert [x.execId for x in result.observation.snapshot.executions] == [
        "fictional.second.01",
        "fictional.first.01",
    ]
    send(bridge, "execDetailsEnd", 41)
    assert bridge.native_observation().observation.snapshot.execution_ends == (41,)


@pytest.mark.parametrize(
    "field,value",
    [
        ("pendingPriceRevision", True),
        ("modelCode", "model"),
        ("liquidation", 1),
        ("evMultiplier", 1.0),
        ("lastLiquidity", 4),
        ("unknown", 1),
        ("shares", D("NaN")),
        ("price", float("inf")),
    ],
)
def test_unsupported_execution_fields_and_numbers(field, value):
    bridge = make()
    fill(bridge, **{field: value})
    assert bridge.native_observation().status == "QUARANTINED"


@pytest.mark.parametrize(
    "value,currency",
    [(-0.1, "USD"), (float("nan"), "USD"), (float("inf"), "USD"), (1.0, "EUR"), (0, "USD")],
)
def test_unsupported_commissions(value, currency):
    bridge = make()
    fill(bridge)
    fee(bridge, value=value, currency=currency)
    assert bridge.native_observation().status == "QUARANTINED"


@pytest.mark.parametrize(
    "field,value",
    [
        ("conId", 1),
        ("symbol", "QQQ"),
        ("secType", "OPT"),
        ("multiplier", "100"),
        ("currency", "EUR"),
    ],
)
def test_unsupported_or_conflicting_contract(field, value):
    bridge = make()
    send(bridge, "execDetails", -1, contract(**{field: value}), execution())
    assert bridge.native_observation().status == "QUARANTINED"


def test_order_status_never_creates_executions_or_fees():
    bridge = make()
    send(bridge, "orderStatus", 12, "Filled", D(999), D(0), 500.0, 998877, 0, 500.0, 5, "", 0.0)
    result = bridge.native_observation()
    assert result.status == "INCOMPLETE"
    assert result.observation.snapshot.executions == result.observation.snapshot.commissions == ()
    send(bridge, "orderStatus", 12, "Filled", D(999), D(0), 500.0, 42, 0, 500.0, 5, "", 0.0)
    assert bridge.native_observation().status == "QUARANTINED"


def test_source_snapshot_and_native_time_are_not_rewritten():
    bridge = make()
    original = execution()
    send(bridge, "execDetails", -1, contract(), original)
    original.price = 1.0
    result = bridge.native_observation()
    event = result.observation.snapshot.executions[0]
    assert event.price.hex() == (99.125).hex() and event.shares.as_tuple() == D("1.000").as_tuple()
    assert event.time == "20260102 15:00:00 US/Eastern"
    assert _decode(result.observation.captures[-1].source)[0][2].price == 99.125


def test_packet_validation_and_origin_are_required():
    bridge = make()
    bridge._begin_packet(11)
    bridge.receive(7, "execDetails", -1, contract(), execution())
    assert bridge.native_observation().status == "QUARANTINED"
    bridge._end_packet()  # Default cannot certify full packet validation.
    assert bridge.native_observation().status == "QUARANTINED"
    bridge = make()
    bridge.receive(7, "execDetails", -1, contract(), execution())
    assert bridge.native_observation().status == "QUARANTINED"


def test_disconnect_and_evidence_loss_never_become_consistency():
    bridge = make()
    fill(bridge)
    fee(bridge)
    bridge.receive(7, "connectionClosed")
    assert bridge.native_observation().status == "QUARANTINED"


def test_unavailable_snapshot_diagnostics_are_unknown_not_zero():
    bridge = make()
    fill(bridge, permId=123)
    result = bridge.native_observation()
    assert result.missing_commissions is None and result.orphan_commissions is None
    assert result.fee_for("fictional.fill.01") is None
    public = json.loads(result.to_json())
    assert public["executions"] is None and public["commission_observations"] is None
    assert public["missing_commissions"] is None


def test_unknown_commission_fields_are_not_silently_discarded():
    bridge = make()
    fill(bridge)
    send(
        bridge,
        "commissionAndFeesReport",
        R(
            execId="fictional.fill.01",
            commissionAndFees=0.12,
            currency="USD",
            unknown_relationship=True,
        ),
    )
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    assert result.fee_for("fictional.fill.01") is None
    bridge = make(limits=Limits(record_bytes=256, total_bytes=256))
    fill(bridge)
    assert bridge.native_observation().status == "QUARANTINED"


def test_native_mode_is_not_enabled_by_default():
    policy = replace(POLICY, native_orders=())
    bridge = CallbackBridge(policy, client_id=5, clock=lambda: 100)
    bridge.receive(7, "connectAck")
    bridge.receive(7, "managedAccounts", IDENTITY.account)
    send(bridge, "execDetails", -1, contract(), execution())
    assert "unsupported_callback" in bridge.observation().problems
    with pytest.raises(o.ObservationError):
        bridge.native_observation()


@pytest.mark.parametrize(
    "field,value",
    [
        ("clientId", 0),
        ("clientId", True),
        ("permId", 0),
        ("permId", 2**63),
        ("orderId", -1),
        ("conId", 0),
    ],
)
def test_invalid_expected_bindings_rejected(field, value):
    policy = replace(POLICY, native_orders=(replace(IDENTITY, **{field: value}),))
    with pytest.raises(o.ObservationError):
        CallbackBridge(policy, client_id=5)
