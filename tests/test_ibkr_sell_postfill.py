"""Fictional first SELL, missing-primary echo, retained ingress and detached Flex report."""

import fcntl
import hashlib
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Event
from zoneinfo import ZoneInfo

import pytest
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_sell import LINK, P, xml
from test_ibkr_paper_sell_wire import harness as harness
from test_ibkr_sell_recovery import execute
from test_ibkr_sell_recovery import original as original

import alphaforge.ibkr.paper_sell_postfill as postfill
import alphaforge.ibkr.paper_sell_runtime as runtime
from alphaforge.ibkr.paper_sell import _read_sell_snapshot

AT = datetime(2026, 11, 27, 15, 1, 0, 400000, tzinfo=UTC)


def statement(ref, at=AT):
    ny = at.astimezone(ZoneInfo("America/New_York"))
    return (
        xml(ref=ref)
        .replace(b'="BUY"', b'="SELL"')
        .replace(b"718.33", b"723.66")
        .replace(b"SMART", b"NYSE")
        .replace(b"fictional", b"other")
        .replace(b"131225", ny.strftime("%H%M%S").encode())
        .replace(b"20261124", ny.strftime("%Y%m%d").encode())
    )


def test_report_preserves_fee_sign_and_broker_namespace():
    result = postfill._trade(statement(P.key), P, LINK, AT)
    assert result["commission"] == "-1.01"
    assert result["broker_exec_id"] == "other.execution.01"
    assert (
        result["statement_order_id"] == "other-order"
        and result["brokerage_order_id"] == "other-broker"
    )
    assert result["trade_utc"] == "2026-11-27T15:01:00+00:00"
    assert (
        postfill._trade(statement(P.key).replace(b'quantity="1"', b'quantity="-1"'), P, LINK, AT)[
            "quantity"
        ]
        == "-1"
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"SELL", b"BUY"),
        (b"SPY", b"QQQ"),
        (b"756733", b"123456"),
        (b'quantity="1"', b'quantity="2"'),
        (b"723.66", b"723.65"),
        (b"NYSE", b"SMART"),
        (b"USD", b"CAD"),
        (b'.01"', b'.02"'),
        (b"other.execution", b"fictional.execution"),
        (b"other-order", b"fictional-order"),
        (b"other-broker", b"fictional-broker"),
        (P.account.encode(), b"DU999999"),
        (P.key.encode(), LINK.order_ref.encode()),
        (b"100100", b"100059"),
        (b"100100", b"130000"),
        (b'-1.01"', b'0.99"'),
        (b'-1.01"', b'-5.01"'),
        (b'-1.01"', b'NaN"'),
        (b'count="1"', b'count="2"'),
        (b"<TradeConfirms>", b"<TradeConfirms><TradeConfirm/>"),
    ],
)
def test_conflicting_external_record_is_blocked(old, new):
    data = statement(P.key)
    assert old in data
    with pytest.raises(ValueError):
        postfill._trade(data.replace(old, new), P, LINK, AT)


def test_trade_below_reviewed_limit_is_blocked():
    with pytest.raises(ValueError):
        postfill._trade(statement(P.key), replace(P, limit=Decimal("724")), LINK, AT)


def incident_messages(payload):
    from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
    from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
    from ibapi.protobuf.PlaceOrderRequest_pb2 import PlaceOrderRequest
    from ibapi.protobuf.Position_pb2 import Position

    write = PlaceOrderRequest.FromString(payload)
    opened = OpenOrder(orderId=write.orderId, contract=write.contract, order=write.order)
    opened.contract.ClearField("primaryExch")
    opened.contract.strike = 0
    opened.contract.localSymbol = opened.contract.tradingClass = "SPY"
    opened.order.orderId = write.orderId
    opened.order.filledQuantity = "0"
    opened.orderState.status = "PreSubmitted"
    opened.order.permId, opened.order.parentId = 98765, 0
    status = OrderStatus(
        orderId=write.orderId,
        clientId=write.order.clientId,
        permId=98765,
        status="PreSubmitted",
        filled="0",
        remaining="1",
        avgFillPrice=0,
        lastFillPrice=0,
        parentId=0,
        mktCapPrice=0,
    )
    flat = Position(account=write.order.account, position="0", avgCost=0, contract=opened.contract)
    flat.contract.exchange = "ARCA"
    return opened, status, flat


def record_incident(sdk, pins, peer, monkeypatch):
    previous = peer.reply
    drained = Event()

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        opened, status, flat = incident_messages(peer.frames[-1][1])
        group = sdk.comm.make_msg_proto(205, opened.SerializeToString()) + sdk.comm.make_msg_proto(
            203, status.SerializeToString()
        )
        peer.fragment = len(group)
        return group + group + sdk.comm.make_msg_proto(261, flat.SerializeToString())

    peer.reply = reply
    recv = peer.recv

    def receive(size):
        data = recv(size)
        if int.from_bytes(data[4:8], "big") == 261 and peer.frames[-1][0] == 203:
            drained.set()
        return data

    peer.recv = receive
    pump = runtime._pump

    def process(boundary, capture):
        if capture.sent:
            assert drained.wait(timeout=1)
        return pump(boundary, capture)

    monkeypatch.setattr(runtime, "_pump", process)
    # Preserve the original issuer's post-send failure for the detached verifier.
    current = runtime._SellCapture._bootstrap_fields

    def legacy_fields(self, name, source, cls):
        if self.sent:
            return runtime._CaptureSession._bootstrap_fields(name, source, cls)
        return current(self, name, source, cls)

    with monkeypatch.context() as legacy:
        legacy.setattr(runtime._SellCapture, "_bootstrap_fields", legacy_fields)
        with pytest.raises(ValueError, match="^bootstrap_missing_field$"):
            execute(sdk, pins)


def test_historical_failure_to_detached_match(sdk, original, harness, monkeypatch):
    from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
    from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
    from ibapi.protobuf.Position_pb2 import Position

    root, _, _, _, _, _, pins = original
    pins["source_sha256"] = postfill.ISSUER_SOURCE
    _, peer, _ = harness("lost")
    record_incident(sdk, pins, peer, monkeypatch)
    path = root / "sell.sqlite3"
    before = path.read_bytes()
    pin = hashlib.sha256(before).hexdigest()
    enrollment_path = root.parent / "PaperSellV12Enrollment" / "claim"
    enrollment = enrollment_path.read_bytes()
    report = postfill.inspect_postfill(root, sdk, pin)
    assert report["broker_correlation"] == "AWAITING_CONFIRMATION"
    assert report["wire_perm_id"] == 98765 and report["local_status"] == "CONFLICT"

    file = root.parent / "PaperSellPostFill" / "AlphaForge_First_Paper_SELL.xml"
    file.parent.mkdir(mode=0o700)
    file.touch(mode=0o600)
    begin = datetime.fromisoformat(report["write_begin_utc"])
    file.write_bytes(statement(report["order_reference"], begin))
    xml_pin = hashlib.sha256(file.read_bytes()).hexdigest()
    # Synthetic issuer fixtures may run on any calendar date and at any time.
    monkeypatch.setattr(postfill, "rth_close", lambda t: t + timedelta(hours=1))
    matched = postfill.inspect_postfill(root, sdk, pin, xml_pin)
    assert matched["broker_correlation"] == "MATCHED" and matched["confirmation_sha256"] == xml_pin
    assert matched["trade_authorized"] is matched["retry_authorized"] is False
    assert matched["local_status"] == "CONFLICT" and not (root / "native.sqlite3").exists()
    assert path.read_bytes() == before and enrollment_path.read_bytes() == enrollment
    assert postfill.inspect_postfill(root, sdk, pin, xml_pin) == matched
    file.write_bytes(file.read_bytes().replace(b'-1.01"', b'-1.12"'))
    fee_review = postfill.inspect_postfill(
        root, sdk, pin, hashlib.sha256(file.read_bytes()).hexdigest()
    )
    assert (
        fee_review["broker_correlation"] == "REVIEW_COMMISSION"
        and fee_review["commission"] == "-1.12"
    )

    with pytest.raises(ValueError, match="inspected_journal_pin"):
        postfill.inspect_postfill(root, sdk, "0" * 64)
    with pytest.raises(ValueError, match="confirmation_pin"):
        postfill.inspect_postfill(root, sdk, pin, "0" * 64)
    with (root / "sell.sqlite3.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match="active_slot"):
            postfill.inspect_postfill(root, sdk, pin)
    snapshot = _read_sell_snapshot(root)
    for field, value in (("complete", False), ("written_bytes", 1), ("data", "00")):
        damaged = deepcopy(snapshot)
        wire = damaged[1][-2][1]["payload"]["wire"]
        receipt = next(
            r for r in wire if r["operation"] == "placeOrder" and r["direction"] == "outbound"
        )
        receipt[field] = value
        with pytest.raises(ValueError):
            postfill._written_successor(sdk, damaged, enrollment)
    with pytest.raises(ValueError, match="binding"):
        postfill._written_successor(sdk, snapshot, b"0" * 64)
    for index, key, value in (
        (2, "approved_at", snapshot[1][2][1]["review"]["expires_at"]),
        (4, "reserved", Decimal(1)),
    ):
        damaged = deepcopy(snapshot)
        event = damaged[1][index][1]
        (event["payload"] if index == 4 else event)[key] = value
        with pytest.raises(ValueError, match="binding"):
            postfill._written_successor(sdk, damaged, enrollment)
    damaged = deepcopy(snapshot)
    approved = damaged[1][6][1]["payload"]["approval"]
    approved["expires_at"] = approved["approved_at"] + timedelta(seconds=11)
    with pytest.raises(ValueError, match="send_window"):
        postfill._written_successor(sdk, damaged, enrollment)
    # Alter retained ingress without changing the captured first callback or approval.
    for field in ("status_perm", "unknown_field", "contract", "flat_cost"):
        damaged = deepcopy(snapshot)
        reads = damaged[1][-2][1]["payload"]["wire"][-3:]
        i = 2 if field == "flat_cost" else 1
        _, first, rest = sdk.comm.read_msg(bytes.fromhex(reads[i]["data"]))
        if field == "flat_cost":
            row = Position.FromString(first[4:])
            row.avgCost = 99
            data = sdk.comm.make_msg_proto(261, row.SerializeToString())
        elif field == "status_perm":
            _, status, _ = sdk.comm.read_msg(rest)
            row = OrderStatus.FromString(status[4:])
            row.permId += 1
            data = sdk.comm.make_msg_proto(205, first[4:]) + sdk.comm.make_msg_proto(
                203, row.SerializeToString()
            )
        else:
            row = OpenOrder.FromString(first[4:])
            if field == "contract":
                row.contract.localSymbol = "QQQ"
            payload = row.SerializeToString() + (
                bytes.fromhex("a00601") if field == "unknown_field" else b""
            )
            data = sdk.comm.make_msg_proto(205, payload) + rest
        reads[i]["data"] = data.hex()
        with pytest.raises(ValueError):
            postfill._written_successor(sdk, damaged, enrollment)
