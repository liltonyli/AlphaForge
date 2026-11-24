"""Synthetic SDK 1052.1 Position replay. No socket, lease, terminal or slot."""

from types import SimpleNamespace

import pytest
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_sell import P

from alphaforge.ibkr.paper_buy_runtime import _CaptureSession, _pump
from alphaforge.ibkr.paper_sell_runtime import _SellBoundary, _SellCapture
from alphaforge.ibkr.wire_transport import Packet, WriteReceipt


@pytest.mark.parametrize(
    "mutation,reason",
    [
        ("buy", "bootstrap_missing_field"),
        ("after_send", "bootstrap_missing_field"),
        ("open_order", "bootstrap_missing_field"),
        ("account", "sell_position_omission_scope"),
        ("id", "sell_position_omission_scope"),
        ("qty", "sell_position_omission_scope"),
        ("exchange", "sell_position_omission_scope"),
        ("primary", "sell_native_position"),
        ("missing_classic", "sell_position_callback_pair"),
        ("classic_first", "sell_position_omission_scope"),
        ("before_receipt", "buy_response_before_request"),
        ("after_end", "sell_position_omission_scope"),
        ("classic_qty", "buy_proto_correspondence"),
        ("classic_primary", "buy_proto_correspondence"),
        ("classic_local_symbol", "sell_position_sdk_correspondence"),
        ("classic_substitute", "sell_position_sdk_correspondence"),
        ("classic_extra", "sell_position_sdk_correspondence"),
    ],
)
def test_position_failure_fences_capture(sdk, mutation, reason):
    from ibapi.decoder_utils import decodeContract
    from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
    from ibapi.protobuf.Position_pb2 import Position

    row = Position(account=P.account, position="1", avgCost=100)
    c = row.contract
    c.conId, c.symbol, c.secType, c.currency, c.exchange = 756733, "SPY", "STK", "USD", "ARCA"
    if mutation == "id":
        c.conId += 1
    if mutation == "account":
        row.account = "DU000000"
    if mutation == "qty":
        row.position = "0.5"
    if mutation == "exchange":
        c.exchange = "SMART"
    if mutation == "primary":
        c.primaryExch = "NASDAQ"
    capture = (_CaptureSession if mutation == "buy" else _SellCapture)(sdk, P)
    capture.sent = mutation == "after_send"
    if mutation == "after_end":
        capture.ends.add("positions")
    wrapper = capture.wrapper()
    original = wrapper.position

    def classic(account, contract, quantity, cost):
        if mutation == "missing_classic":
            return
        if mutation == "classic_qty":
            quantity += 1
        if mutation == "classic_primary":
            contract.primaryExchange = "ARCA"
        if mutation == "classic_local_symbol":
            contract.localSymbol = "QQQ"
        if mutation == "classic_extra":
            contract.extra = 5
        if mutation == "classic_substitute":
            contract = SimpleNamespace(**vars(contract))
        original(account, contract, quantity, cost)

    wrapper.position = classic
    if mutation == "classic_first":
        first = wrapper.positionProtoBuf

        def reverse(message):
            from decimal import Decimal

            original(
                message.account,
                decodeContract(message.contract),
                Decimal(message.position),
                message.avgCost,
            )
            first(message)

        wrapper.positionProtoBuf = reverse
    mid, op, msg = 261, "reqPositions", row
    if mutation == "open_order":
        mid, op, msg = 205, "reqAllOpenOrders", OpenOrder(orderId=19, contract=c)
    body = mid.to_bytes(4, "big") + msg.SerializeToString()
    b = object.__new__(_SellBoundary)
    b.sdk, b.capture, b.negotiated_version = sdk, capture, 226
    b.slot = SimpleNamespace(state={"approval_consumed": False})
    b._decoding = b._violation = False
    b.problems = set()
    b.connection = SimpleNamespace(
        writes={op: WriteReceipt(10, 21 if mutation == "before_receipt" else 11)}
    )
    b._client = SimpleNamespace(decoder=b._decoder_factory(wrapper, 226))
    b.queue = SimpleNamespace(take=lambda: Packet(body, 21, 21))
    with pytest.raises(ValueError, match=reason):
        _pump(b, capture)
    assert capture.failed and b.violated and b.problems == {"buy_receive_validation_failed"}
    if mutation == "buy":
        assert [c.name for c in capture.captures] == ["positionProtoBuf"]
        assert capture.pending is None
