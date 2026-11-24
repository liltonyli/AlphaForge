"""Pinned 1052.1 + FakeSocket only. The verifier installs socket audit denial."""

import time
from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from test_ibkr_paper_buy_financial import sample

from alphaforge.ibkr.paper_buy_runtime import (
    _BuyActivation,
    _BuyBoundary,
    _CaptureSession,
    _Config,
    _pump,
    _sdk_order,
)
from alphaforge.ibkr.runtime_lease import LocalClientLease


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("use tools/verify_ibkr_supervised_lifecycle.py with pinned SDK and FakeSocket")


@pytest.fixture
def wire(sdk, request, tmp_path, monkeypatch):
    import alphaforge.ibkr.runtime_lease as leases

    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")
    fake_type = request.getfixturevalue("readiness_fake_socket")
    p = sample()[0]

    def reply(peer, code):
        if code in {71, 271}:
            return peer.classic(9, 1, 300) + peer.classic(15, 1, p.account)
        assert code in {3, 203, 9, 209, 1, 201, 62, 262, 61, 261, 16, 216, 63, 263, 64, 264, 2, 202}
        return b""

    peer = fake_type(version=226, account=p.account, reply=reply)
    lease = LocalClientLease(p.client_id)
    capture = _CaptureSession(sdk, p)
    boundary = _BuyBoundary(
        sdk,
        capture.wrapper(),
        lease,
        config=_Config(p.account, p.client_id),
        activation=_BuyActivation(lambda: None, test_factory=lambda: peer),
        deadline_ns=time.monotonic_ns() + 30_000_000_000,
        clock=time.monotonic_ns,
    )
    boundary.invoke("startApi")
    until = time.monotonic() + 2
    while capture.next_id is None or capture.accounts is None:
        assert time.monotonic() < until
        if not _pump(boundary, capture):
            time.sleep(0.001)
    yield p, capture, boundary, peer
    boundary.close()
    lease.close()


def prepare(sdk, wire):
    p, capture, boundary, peer = wire
    contract, order = _sdk_order(p, capture.next_id)
    args = capture.next_id, contract, order
    boundary.order_args = args
    encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
    boundary.order_payload = encode(*args).SerializeToString()
    return args


def test_official_sdk_sends_one_exact_buy_frame(wire, sdk):
    from ibapi.protobuf.PlaceOrderRequest_pb2 import PlaceOrderRequest

    p, capture, boundary, peer = wire
    args = prepare(sdk, wire)
    boundary.invoke("placeOrder", args)
    orders = [payload for code, payload in peer.frames if code == 203]
    assert len(orders) == 1
    message = PlaceOrderRequest.FromString(orders[0])
    assert message.orderId == 300 and message.contract.conId == p.contract.con_id
    assert message.order.account == p.account and message.order.action == "BUY"
    assert message.order.orderType == "LMT" and message.order.tif == "DAY"
    assert message.order.totalQuantity == "1" and message.order.lmtPrice == 100
    assert message.order.outsideRth is False and message.order.transmit is True
    with pytest.raises(ValueError):
        boundary.invoke("placeOrder", args)
    assert len([1 for code, _ in peer.frames if code == 203]) == 1


@pytest.mark.parametrize("mutation", ["sell", "outside", "account", "price", "conid"])
def test_changed_sdk_objects_never_reach_fake_socket(wire, sdk, mutation):
    _, _, boundary, peer = wire
    args = prepare(sdk, wire)
    _, contract, order = args
    if mutation == "sell":
        order.action = "SELL"
    elif mutation == "outside":
        order.outsideRth = True
    elif mutation == "account":
        order.account = "U123456"
    elif mutation == "price":
        order.lmtPrice = 101
    else:
        contract.conId += 1
    with pytest.raises(ValueError):
        boundary.invoke("placeOrder", args)
    assert not [1 for code, _ in peer.frames if code == 203]


def test_readonly_original_boundary_remains_closed(sdk, wire):
    from alphaforge.ibkr.sdk_boundary import MESSAGE_IDS, SIGNATURES

    assert "placeOrder" not in MESSAGE_IDS and "placeOrder" not in SIGNATURES


def test_native_cash_capture_requires_exact_scope_and_complete_ends(sdk):
    p = sample()[0]
    c = _CaptureSession(sdk, p)
    for tag in ("SettledCash", "TotalCashValue", "AvailableFunds", "BuyingPower"):
        c.receive("accountSummary", (9001, p.account, tag, "1000", "USD"), {})
    c.receive("accountSummaryEnd", (9001,), {})
    c.receive("positionEnd", (), {})
    c.receive("openOrderEnd", (), {})
    observed = c.financial()
    assert observed.summary_complete and observed.positions_complete and observed.orders_complete
    assert observed.position_count == observed.open_order_count == 0
    assert all(v == D(1000) for _, _, v in observed.summary)
    assert observed.started_at <= datetime.now(UTC)
    with pytest.raises(ValueError):
        c.receive("accountSummary", (9001, p.account, "SettledCash", "2000", "USD"), {})
    assert c.failed


def full_peer(
    sdk,
    fake_type,
    proposal,
    *,
    mode="submitted",
    summary_tags=None,
    cash_values=None,
    cash_currency="USD",
):
    """Synthetic broker packets, encoded by pinned generated protobuf classes."""
    import importlib

    def frame(name, code, **values):
        module = importlib.import_module("ibapi.protobuf." + name + "_pb2")
        return sdk.comm.make_msg_proto(code, getattr(module, name)(**values).SerializeToString())

    def reply(peer, code):
        if code == 271:
            return frame("NextValidId", 209, orderId=300) + frame(
                "ManagedAccounts", 215, accountsList=proposal.account
            )
        if code == 262:
            return b"".join(
                frame(
                    "AccountSummary",
                    263,
                    reqId=9001,
                    account=proposal.account,
                    tag=tag,
                    value=(cash_values or {}).get(tag, "1000"),
                    currency=cash_currency,
                )
                for tag in (
                    summary_tags
                    if summary_tags is not None
                    else ("SettledCash", "TotalCashValue", "AvailableFunds", "BuyingPower")
                )
                if mode != "missing_settled_cash" or tag != "SettledCash"
            ) + frame("AccountSummaryEnd", 264, reqId=9001)
        if code == 261:
            return frame("PositionEnd", 262)
        if code == 216:
            return frame("OpenOrdersEnd", 253)
        if code == 209:
            from ibapi.protobuf.Contract_pb2 import Contract
            from ibapi.protobuf.ContractDetails_pb2 import ContractDetails

            return frame(
                "ContractData",
                210,
                reqId=9002,
                contract=Contract(
                    conId=proposal.contract.con_id,
                    symbol="SPY",
                    secType="STK",
                    currency="USD",
                    exchange="SMART",
                    primaryExch="ARCA",
                ),
                contractDetails=ContractDetails(minTick="0.01"),
            ) + frame("ContractDataEnd", 252, reqId=9002)
        if code == 201:
            return (
                frame("MarketDataType", 258, reqId=9003, marketDataType=1)
                + frame("TickPrice", 201, reqId=9003, tickType=1, price=99, size="10", attrMask=1)
                + frame("TickPrice", 201, reqId=9003, tickType=2, price=100, size="10", attrMask=1)
            )
        if code == 203:
            if mode in {
                "filled",
                "partial",
                "missing_fee",
                "duplicate",
                "fee_conflict",
                "over_fee",
            }:
                from types import SimpleNamespace as R

                from test_ibkr_native_execution import contract, execution, raw_fields

                quantity = D("0.5") if mode == "partial" else D(1)
                x = execution(
                    orderId=300,
                    clientId=proposal.client_id,
                    permId=123456,
                    acctNumber=proposal.account,
                    shares=quantity,
                    cumQty=quantity,
                    price=99.0,
                    avgPrice=99.0,
                    orderRef=proposal.key,
                )
                c = contract(conId=proposal.contract.con_id)

                def classic(number, name, args):
                    return peer.framed(
                        number.to_bytes(4, "big") + b"\0".join(raw_fields(name, args)) + b"\0"
                    )

                fill = classic(11, "execDetails", (-1, c, x))
                commission = R(
                    execId=x.execId,
                    commissionAndFees=6.0 if mode == "over_fee" else 0.12,
                    currency="USD",
                )
                fee = classic(59, "commissionAndFeesReport", (commission,))
                if mode == "duplicate":
                    return fill + fee + fill + fee
                if mode == "fee_conflict":
                    commission.commissionAndFees = 0.13
                    return fill + fee + classic(59, "commissionAndFeesReport", (commission,))
                return fill + (b"" if mode == "missing_fee" else fee)
            if mode == "lost":
                return b""
            status_frame = frame(
                "OrderStatus",
                203,
                orderId=300,
                status="Cancelled" if mode == "cancelled" else "Submitted",
                filled="0",
                remaining="1",
                avgFillPrice=0,
                permId=123456,
                parentId=0,
                lastFillPrice=0,
                clientId=proposal.client_id,
                whyHeld="",
                mktCapPrice=0,
            )
            if mode == "cancelled":
                submitted = frame(
                    "OrderStatus",
                    203,
                    orderId=300,
                    status="Submitted",
                    filled="0",
                    remaining="1",
                    avgFillPrice=0,
                    permId=123456,
                    parentId=0,
                    lastFillPrice=0,
                    clientId=proposal.client_id,
                    whyHeld="",
                    mktCapPrice=0,
                )
                return submitted + status_frame
            return status_frame
        assert code in {263, 264, 202}
        return b""

    return fake_type(version=226, account=proposal.account, reply=reply)


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("submitted", "OPEN/PENDING"),
        ("lost", "UNKNOWN"),
        ("cancelled", "REJECTED_OR_CANCELLED"),
        ("filled", "FILLED_OBSERVED"),
        ("partial", "PARTIAL"),
        ("missing_fee", "FILLED_FEES_PENDING"),
        ("duplicate", "FILLED_OBSERVED"),
        ("fee_conflict", "CONFLICT"),
        ("over_fee", "CONFLICT"),
        ("close_fault", "CONFLICT"),
        ("late_position", "DENIED"),
        ("approval_denied", "DENIED"),
        ("approval_timeout", "DENIED"),
        ("missing_settled_cash", "DENIED"),
    ],
)
def test_full_orchestration_native_journal_and_recovery(
    sdk, request, tmp_path, monkeypatch, mode, expected
):
    """Runs actual orchestration with synthetic TTY and FakeSocket, no real socket."""
    import alphaforge.ibkr.paper_buy_runtime as runtime
    import alphaforge.ibkr.runtime_lease as leases
    from alphaforge.ibkr.activation_io import OperatorTerminal
    from alphaforge.ibkr.paper_buy import recover_slot
    from alphaforge.paper.codec import loads

    p = sample()[0]
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")
    peer = full_peer(sdk, request.getfixturevalue("readiness_fake_socket"), p, mode=mode)
    if mode == "close_fault":
        old_close = runtime._BuyBoundary.close

        def close(self):
            old_close(self)
            self.fail("synthetic_tail_fault")

        monkeypatch.setattr(runtime._BuyBoundary, "close", close)
    old_init = runtime._BuyActivation.__init__

    def initialize(self, check, **kwargs):
        old_init(self, check, test_factory=lambda: peer)

    monkeypatch.setattr(runtime._BuyActivation, "__init__", initialize)
    terminal = OperatorTerminal.__new__(OperatorTerminal)

    def read(self, prompt, **kwargs):
        if "CONNECT PAPER" in prompt:
            return "CONNECT PAPER " + p.account
        if "ACCEPT PAPER PREMISES" in prompt:
            return "ACCEPT PAPER PREMISES"
        if mode == "approval_denied":
            return "synthetic denial"
        if mode == "approval_timeout":
            raise ValueError("operator_approval_expired")
        if mode == "late_position":
            from ibapi.protobuf.Contract_pb2 import Contract
            from ibapi.protobuf.Position_pb2 import Position

            message = Position(
                account=p.account,
                position="1",
                avgCost=100,
                contract=Contract(
                    conId=p.contract.con_id,
                    symbol="SPY",
                    secType="STK",
                    currency="USD",
                    exchange="SMART",
                    primaryExch="ARCA",
                ),
            )
            peer.push(sdk.comm.make_msg_proto(261, message.SerializeToString()))
            time.sleep(0.02)  # Let the fake reader queue the late external activity.
        return prompt.split("Type exactly: ")[1].strip()

    monkeypatch.setattr(OperatorTerminal, "read", read)

    def run():
        return runtime.run_once(
            p,
            sdk,
            root=root,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
        )

    if expected == "DENIED":
        from alphaforge.ibkr.paper_buy_diagnostics import BuyStage, BuyStopped

        stage, code = {
            "late_position": (BuyStage.DISPATCH, "buy_readiness_changed"),
            "approval_denied": (BuyStage.FINAL_APPROVAL, "buy_owner_denied"),
            "approval_timeout": (BuyStage.FINAL_APPROVAL, "operator_approval_expired"),
            "missing_settled_cash": (BuyStage.ACQUISITION, "buy_summary_end"),
        }[mode]
        with pytest.raises(BuyStopped) as caught:
            run()
        assert (caught.value.stage, caught.value.code) == (stage, code)
        assert not [1 for code, _ in peer.frames if code == 203]
        recovered = recover_slot(root / "slot.sqlite3")
        assert recovered["transmission"] == "NOT_SENT" and recovered["recovery_only"]
        assert not recovered["execution_authorized"]
        assert recovered["reserved_cash"] == D(100) and recovered["reserved_fees"] == D(5)
        # Revalidation fails before the durable send declaration consumes approval.
        assert not recovered["approval_consumed"]
        if mode == "missing_settled_cash":
            assert recovered["status"] == "CONFLICT"
        return
    result = run()
    assert result["status"] == expected
    assert result["transmission"] == "POTENTIALLY_SENT"
    assert result["reserved_cash"] == D(100) and result["reserved_fees"] == D(5)
    assert (root / "native.sqlite3").exists() == (mode != "lost")
    recovered = recover_slot(root / "slot.sqlite3")
    assert recovered["status"] == expected and recovered["recovery_only"]
    assert len([1 for code, _ in peer.frames if code == 203]) == 1
    import sqlite3

    with sqlite3.connect(root / "slot.sqlite3") as db:
        payloads = [loads(row[0]) for row in db.execute("select payload from journal")]
    assert any("callbacks" in item and "problems" in item for item in payloads)
    if mode != "lost":
        report = next(item["reconciliation"] for item in payloads if "reconciliation" in item)
        assert "deadline" not in report


@pytest.mark.parametrize(
    "code,operation",
    [
        (263, "reqAccountSummary"),
        (262, "reqPositions"),
        (253, "reqAllOpenOrders"),
        (210, "reqContractDetails"),
        (201, "reqMktData"),
        (203, "placeOrder"),
    ],
)
def test_request_window_rejects_preloaded_and_unrequested_packets(code, operation):
    from types import SimpleNamespace as R

    from alphaforge.ibkr.paper_buy_runtime import _request_window
    from alphaforge.ibkr.wire_transport import Packet, WriteReceipt

    capture = R(message_id=code, sent=True)
    boundary = R(connection=R(writes={}))
    packet = Packet(b"synthetic", 3, 3)
    with pytest.raises(ValueError):
        _request_window(boundary, capture, packet)
    boundary.connection.writes[operation] = WriteReceipt(1, 3)
    with pytest.raises(ValueError):
        _request_window(boundary, capture, packet)
    _request_window(boundary, capture, Packet(b"synthetic", 4, 4))


def test_packet_validation_failure_is_latched(sdk, wire, monkeypatch):
    from alphaforge.ibkr.wire_transport import Packet

    _, capture, boundary, _ = wire
    packet = Packet((263).to_bytes(4, "big") + b"synthetic", 1, 1)
    monkeypatch.setattr(boundary.queue, "take", lambda: packet)
    with pytest.raises(ValueError):
        _pump(boundary, capture)
    assert capture.failed and "buy_receive_validation_failed" in boundary.problems


def test_actual_partial_write_failure_never_retries(wire, sdk, monkeypatch):
    _, _, boundary, peer = wire
    args = prepare(sdk, wire)
    original = peer.send
    count = 0

    def send(data):
        nonlocal count
        count += 1
        if count > 1:
            raise OSError("synthetic partial-write failure")
        return original(data)

    monkeypatch.setattr(peer, "send", send)
    with pytest.raises((ValueError, OSError)):
        boundary.invoke("placeOrder", args)
    assert count == 2
    assert boundary.connection.writes["placeOrder"].completed_record is None
    with pytest.raises(ValueError):
        boundary.invoke("placeOrder", args)
    assert count == 2


def test_actual_socket_guard_expiry_prevents_first_order_byte(wire, sdk):
    _, _, boundary, peer = wire
    args = prepare(sdk, wire)

    def expired():
        raise ValueError("synthetic expired owner approval")

    boundary.activation.check = expired
    with pytest.raises((ValueError, OSError)):
        boundary.invoke("placeOrder", args)
    assert not [1 for code, _ in peer.frames if code == 203]
    assert boundary.connection.writes["placeOrder"].completed_record is None


def test_native_contract_multiplier_is_encoded_exactly(sdk):
    from dataclasses import replace

    p = sample()[0]
    p = replace(p, contract=replace(p.contract, multiplier="1"))
    c, order = _sdk_order(p, 300)
    assert c.multiplier == "1" and c.exchange == p.contract.exchange
    capture = _CaptureSession(sdk, p)
    from types import SimpleNamespace as R

    capture._project("contractDetails", (9002, R(contract=c, minTick=0.01)))
    c.multiplier = ""
    with pytest.raises(ValueError, match="contract_correspondence"):
        capture._project("contractDetails", (9002, R(contract=c, minTick=0.01)))
