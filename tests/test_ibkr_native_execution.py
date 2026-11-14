"""Fictional native evidence; no SDK dependency, broker, database or authority."""

import json
import socket
import sqlite3
from dataclasses import replace
from decimal import Decimal as D
from types import SimpleNamespace as R

import pytest

from alphaforge.ibkr import observations as o
from alphaforge.ibkr.bootstrap import validate_native_classic_fields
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
        lastTradeDate="",
        right="",
        strike=0.0,
        multiplier="",
        primaryExchange="",
        localSymbol="SPY",
        tradingClass="SPY",
        includeExpired=False,
        secIdType="",
        secId="",
        description="",
        issuerId="",
        comboLegsDescrip="",
        comboLegs=[],
        deltaNeutralContract=None,
    )
    values.update(changes)
    return R(**values)


def raw_fields(name, args):
    """Fictional wire tokens, independent of the production presence tables."""
    if name == "execDetails":
        req, c, x = args
        values = (
            req,
            x.orderId,
            c.conId,
            c.symbol,
            c.secType,
            c.lastTradeDateOrContractMonth,
            c.strike,
            c.right,
            c.multiplier,
            c.exchange,
            c.currency,
            c.localSymbol,
            c.tradingClass,
            x.execId,
            x.time,
            x.acctNumber,
            x.exchange,
            x.side,
            x.shares,
            x.price,
            x.permId,
            x.clientId,
            x.liquidation,
            x.cumQty,
            x.avgPrice,
            x.orderRef,
            x.evRule,
            x.evMultiplier,
            x.modelCode,
            x.lastLiquidity,
            int(x.pendingPriceRevision),
            x.submitter,
        )
    elif name == "commissionAndFeesReport":
        fee = args[0]
        values = (1, fee.execId, fee.commissionAndFees, fee.currency, 0, 0, 0)
    elif name == "execDetailsEnd":
        values = (1, args[0])
    else:
        values = args
    return tuple(str(value).encode("ascii") for value in values)


def send(bridge, name, *args, validated=True):
    code = {
        "execDetails": 11,
        "commissionAndFeesReport": 59,
        "execDetailsEnd": 55,
        "orderStatus": 3,
    }[name]
    bridge._begin_packet(code)
    if bridge._native:
        bridge._native_classic_fields(code, raw_fields(name, args), 226)
    bridge.receive(7, name, *args)
    bridge._end_packet(validated=validated)


def fill(bridge, req_id=-1, **changes):
    send(bridge, "execDetails", req_id, contract(), execution(**changes))


def fee(bridge, exec_id="fictional.fill.01", value=0.12, currency="USD"):
    send(
        bridge,
        "commissionAndFeesReport",
        R(
            execId=exec_id,
            commissionAndFees=value,
            currency=currency,
            realizedPNL=0.0,
            yield_=0.0,
            yieldRedemptionDate=0,
        ),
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
    assert len(result.observation.captures) == 4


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
    assert any(c.source == first for c in result.observation.captures)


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
    assert bridge.native_observation().status == "QUARANTINED"
    assert (
        "reducer:native_duplicate_execution_end" in bridge.native_observation().observation.problems
    )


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


@pytest.mark.parametrize("query_id", [0, 41, 71])
def test_query_owned_details_after_end_cannot_reopen_request(query_id):
    bridge = make(policy=replace(POLICY, reqId=query_id))
    send(bridge, "execDetailsEnd", query_id)
    fill(bridge, req_id=query_id)
    fee(bridge)
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    assert "reducer:native_details_after_request_end" in result.observation.problems
    assert result.fee_for("fictional.fill.01") is None


@pytest.mark.parametrize("query_id", [0, 71])
def test_reducer_rejects_second_semantic_end_without_discarding_captures(query_id):
    policy = replace(POLICY, reqId=query_id)
    bridge = make(policy=policy)
    fill(bridge, req_id=query_id)
    fee(bridge)
    send(bridge, "execDetailsEnd", query_id)
    first = bridge.native_observation()
    assert first.status == "CONSISTENT_UNVERIFIED"
    snapshot = first.observation.snapshot
    duplicate = o.Event(7, len(snapshot.events) + 1, o.NativeExecutionEnd(query_id))
    with pytest.raises(o.ObservationError, match="native_duplicate_execution_end"):
        o.reduce(snapshot, duplicate)
    with pytest.raises(o.ObservationError, match="native_duplicate_execution_end"):
        o.replay(policy, (*snapshot.events, duplicate), complete=False)
    send(bridge, "execDetailsEnd", query_id)
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    ends = [c for c in result.observation.captures if c.name == "execDetailsEnd"]
    assert len(ends) == 2 and ends[0].packet_id != ends[1].packet_id
    assert ends[0].source == ends[1].source
    assert ends[0].message_id == ends[1].message_id == 55
    assert (
        result.observation.captures[: len(first.observation.captures)] == first.observation.captures
    )


def test_delayed_fees_and_async_notifications_after_query_end_remain_supported():
    bridge = make(policy=replace(POLICY, reqId=71))
    fill(bridge, req_id=71)
    send(bridge, "execDetailsEnd", 71)
    assert bridge.native_observation().status == "INCOMPLETE"
    fill(bridge, execId="fictional.async.01", req_id=-1, cumQty=D(2))
    fee(bridge, "fictional.async.01")
    fee(bridge)
    result = bridge.native_observation()
    assert result.status == "CONSISTENT_UNVERIFIED"
    assert result.observation.snapshot.execution_ends == (71,)
    assert len(result.observation.snapshot.executions) == 2


@pytest.mark.parametrize("request_id", [True, 1.0, "1", -1, 2])
def test_end_marker_identity_and_type_are_exact_in_reducer(request_id):
    policy = replace(POLICY, reqId=1)
    events = (
        o.Event(7, 1, o.ConnectAck()),
        o.Event(7, 2, o.ManagedAccounts(IDENTITY.account)),
        o.Event(7, 3, o.NativeExecutionEnd(request_id)),
    )
    with pytest.raises(o.ObservationError, match="native_request_binding"):
        o.replay(policy, events, complete=False)


def test_query_duplicates_after_end_reject_but_async_replays_deduplicate():
    bridge = make()
    fill(bridge, req_id=41)
    send(bridge, "execDetailsEnd", 41)
    fill(bridge, req_id=-1)
    fee(bridge)
    assert len(bridge.native_observation().observation.snapshot.executions) == 1
    fill(bridge, req_id=41)
    assert bridge.native_observation().status == "QUARANTINED"


@pytest.mark.parametrize("kind", ["end", "details", "stale"])
def test_cross_request_or_stale_generation_never_closes_or_reopens(kind):
    bridge = make()
    if kind == "end":
        send(bridge, "execDetailsEnd", 42)
    elif kind == "details":
        fill(bridge, req_id=42)
    else:
        bridge._begin_packet(55)
        bridge._native_classic_fields(55, (b"1", b"41"), 226)
        bridge.receive(6, "execDetailsEnd", 41)
        bridge._end_packet(validated=True)
    assert bridge.native_observation().status == "QUARANTINED"


@pytest.mark.parametrize(
    "name,numeric",
    [
        ("execDetails", (0, 1, 2, 6, 18, 19, 20, 21, 22, 23, 24, 27, 29, 30)),
        ("commissionAndFeesReport", (0, 2, 4, 5, 6)),
        ("execDetailsEnd", (0, 1)),
        ("orderStatus", (0, 2, 3, 4, 5, 6, 7, 8, 10)),
    ],
)
def test_every_classic_numeric_requires_original_presence(name, numeric):
    samples = {
        "execDetails": (-1, contract(), execution()),
        "commissionAndFeesReport": (
            R(execId="fictional.fill.01", commissionAndFees=0.0, currency="USD"),
        ),
        "execDetailsEnd": (41,),
        "orderStatus": (12, "Submitted", D(0), D(1), 0.0, 998877, 0, 0.0, 5, "", 0.0),
    }
    code = {
        "execDetails": 11,
        "commissionAndFeesReport": 59,
        "execDetailsEnd": 55,
        "orderStatus": 3,
    }[name]
    fields = raw_fields(name, samples[name])
    validate_native_classic_fields(code, fields, 226)
    for index in numeric:
        changed = list(fields)
        changed[index] = b""
        with pytest.raises(o.ObservationError, match="native_classic_missing_field"):
            validate_native_classic_fields(code, tuple(changed), 226)


@pytest.mark.parametrize("value", [b" ", b"NaN", b"Infinity", b"0x0", b"1e-999", b"1e999"])
def test_unsupported_raw_numeric_representation_is_not_zero(value):
    fields = (b"1", b"fictional.fill.01", value, b"USD", b"0", b"0", b"0")
    with pytest.raises(o.ObservationError, match="native_classic_representation"):
        validate_native_classic_fields(59, fields, 226)


def test_original_blank_and_defaulted_callback_both_survive_quarantine():
    bridge = make()
    fill(bridge)
    raw = (b"1", b"fictional.fill.01", b"", b"USD", b"0", b"0", b"0")
    bridge._begin_packet(59)
    bridge._native_classic_fields(59, raw, 226)
    assert "native_classic_missing_field" in bridge._failures  # Before callback conversion.
    bridge.receive(
        7,
        "commissionAndFeesReport",
        R(execId="fictional.fill.01", commissionAndFees=0.0, currency="USD"),
    )
    bridge._end_packet(validated=True)
    result = bridge.native_observation()
    assert result.status == "QUARANTINED"
    captures = result.observation.captures
    assert _decode(captures[-2].source)[0] == (226, raw)
    assert _decode(captures[-1].source)[0][0].commissionAndFees == 0.0


def test_callback_only_validation_cannot_replace_original_classic_fields():
    bridge = make()
    bridge._begin_packet(11)
    bridge.receive(7, "execDetails", -1, contract(), execution())
    bridge._end_packet(validated=True)
    assert "native_classic_source_missing" in bridge.native_observation().observation.problems


def test_explicit_zero_and_optional_strings_preserved_without_default_inference():
    bridge = make(policy=replace(POLICY, native_orders=(replace(IDENTITY, orderId=0),)))
    fill(bridge, orderId=0, orderRef="")
    fee(bridge, value=0.0)
    result = bridge.native_observation()
    assert result.status == "CONSISTENT_UNVERIFIED"
    assert result.fee_for("fictional.fill.01").commissionAndFees == 0.0
    raw = next(c for c in result.observation.captures if c.name == "nativeClassicFields")
    fields = _decode(raw.source)[0][1]
    assert fields[1] == b"0" and fields[25] == b""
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
