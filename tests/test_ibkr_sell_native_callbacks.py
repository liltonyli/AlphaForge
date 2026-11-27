"""SDK 1052.1 replay of the synthetic post-send stream from PR #89."""

from decimal import Decimal
from threading import Timer

import pytest
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_sell_wire import harness as harness
from test_ibkr_sell_postfill import incident_messages
from test_ibkr_sell_recovery import execute
from test_ibkr_sell_recovery import original as original

from alphaforge.ibkr import paper_sell_runtime as runtime
from alphaforge.ibkr.callback_bridge import _encode


def frames(sdk, messages):
    return [
        sdk.comm.make_msg_proto(code, msg.SerializeToString())
        for code, msg in zip((205, 203, 261), messages, strict=True)
    ]


def broker_echo(opened):
    # The archived LMT echo includes inactive broker fields omitted by the
    # request encoder. All identifiers and metadata here are fictional.
    terms = opened.order
    issued = {
        k: getattr(terms, k)
        for k in (
            "orderId",
            "clientId",
            "permId",
            "parentId",
            "account",
            "orderRef",
            "orderType",
            "action",
            "totalQuantity",
            "filledQuantity",
            "lmtPrice",
            "tif",
        )
    }
    opened.order.CopyFrom(
        type(terms)(
            **issued,
            auxPrice=0,
            clearingIntent="IB",
            trailStopPrice=issued["lmtPrice"] - 1,
            ocaType=3,
            triggerMethod=0,
            volatilityType=0,
            referencePriceType=0,
            deltaNeutralOrderType="None",
            deltaNeutralShortSaleSlot=0,
            origin=0,
            shortSaleSlot=0,
            exemptCode=-1,
            adjustedOrderType="None",
            adjustableTrailingUnit=0,
            dontUseAutoPriceForHedge=True,
            shareholder="F" * 41,
            routeMarketableToBbo=0,
            usePriceMgmtAlgo=0,
            submitter="fictional",
            seekPriceImprovement=0,
        )
    )


@pytest.mark.parametrize(
    "delivery", ("coalesced", "fragmented", "delayed", "field_order", "broker_enriched")
)
def test_full_successor_replay(sdk, harness, original, delivery):
    root, *_, pins = original
    _, peer, _ = harness("lost")
    previous = peer.reply
    packets = []
    expected = []

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        messages = incident_messages(peer.frames[-1][1])
        if delivery == "broker_enriched":
            broker_echo(messages[0])
        opened, status, flat = frames(sdk, messages)
        if delivery == "field_order":
            # The wire need not use deterministic field order. Move the account
            # field to the end, preserving its presence and the actual bytes.
            message = messages[2]
            account = type(message)(account=message.account).SerializeToString()
            body = message.SerializeToString()
            reordered = body.removeprefix(account) + account
            assert body.startswith(account) and body != reordered
            flat = sdk.comm.make_msg_proto(261, reordered)
        packets.extend([opened, status, opened, status, flat])
        group = opened + status
        for i in (0, 1, 0, 1, 2):
            expected.append(_encode(((messages[i],), {}), 262144, native=True).hex())
        if delivery == "delayed":
            Timer(0.04, peer.push, args=(group + flat,)).start()
            return group
        peer.fragment = 17 if delivery == "fragmented" else len(group)
        return group * 2 + flat

    peer.reply = reply
    result = execute(sdk, pins)
    assert result["phase"] == "DECLARED" and result["status"] == "UNKNOWN"
    assert result["broker_acknowledged"] and result["approval_consumed"]
    assert result["transmission"] == "POTENTIALLY_SENT" and not result["retry_authorized"]
    assert result["reserved_shares"] == 1 and result["reserved_fees"] == 5
    assert (root / "native.sqlite3").is_file()
    _, entries, _ = read_slot(root / "sell.sqlite3")
    payloads = [e["payload"] for _, e in entries if "successor_event" in e]
    final = next(e for e in payloads if e.get("stage") == "native_observation")
    assert not final["problems"] and final["exception_type"] is None
    recorded = [e for e in payloads if e.get("event") == "native_packet"]
    assert [e["bytes"] for e in recorded] == [f[4:].hex() for f in packets]
    if delivery == "coalesced":
        assert [(e["first_record"], e["last_record"]) for e in recorded[:2]] == [
            (recorded[0]["first_record"], recorded[0]["first_record"])
        ] * 2
    elif delivery == "fragmented":
        assert all(e["first_record"] < e["last_record"] for e in recorded)
    cbs = final["callbacks"]
    projected = cbs[-11:-1]
    assert cbs[-1]["name"] == "connectionClosed"
    assert [c["name"] for c in projected] == [
        "openOrderProtoBuf",
        "openOrder",
        "orderStatusProtoBuf",
        "orderStatus",
    ] * 2 + ["positionProtoBuf", "position"]
    assert [c["source"] for c in projected[::2]] == expected
    _, receipts, _ = read_slot(root / "native.sqlite3")
    persisted = receipts[-1][1]["source"]["captures"]
    assert [(c["name"], c["packet_id"], c["source"]) for c in persisted[-10:]] == [
        (c["name"], c["packet_id"], c["source"]) for c in projected
    ]
    assert len({c["packet_id"] for c in projected}) == 5
    for proto, classic in zip(projected[::2], projected[1::2], strict=True):
        assert (proto["packet_id"], proto["message_id"]) == (
            classic["packet_id"],
            classic["message_id"],
        )
    assert not any(c["name"] in ("execDetails", "commissionAndFeesReport") for c in cbs)
    with pytest.raises(ValueError):
        execute(sdk, pins)
    assert sum(code == 203 for code, _ in peer.frames) == 1


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        ("order.account", "DU000000"),
        ("order.clientId", 1234),
        ("orderId", 1234),
        ("order.orderId", 1234),
        ("order.permId", 0),
        ("order.orderRef", "f" * 32),
        ("order.action", "BUY"),
        ("order.totalQuantity", "2"),
        ("order.lmtPrice", 99),
        ("order.orderType", "MKT"),
        ("order.tif", "GTC"),
        ("order.outsideRth", True),
        ("order.whatIf", True),
        ("order.algoStrategy", "Adaptive"),
        ("order.cashQty", 100),
        ("order.ocaGroup", "different-orders"),
        ("order.filledQuantity", None),
        ("contract.conId", 1234),
        ("contract.exchange", "NYSE"),
        ("contract.secType", "OPT"),
        ("contract.tradingClass", "QQQ"),
        ("status.permId", 1234),
        ("status.avgFillPrice", 101),
        ("status.filled", "1"),
        ("status.remaining", "2"),
        ("status.parentId", None),
        ("status.status", "Filled"),
        ("position.account", "DU000000"),
        ("position.position", "-1"),
        ("position.avgCost", 100),
        ("position.contract.exchange", "SMART"),
        ("position.contract.localSymbol", "QQQ"),
    ],
)
def test_conflicting_wire_evidence(sdk, harness, path, replacement):
    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        opened, status, flat = incident_messages(peer.frames[-1][1])
        fields = path.split(".")
        obj = opened
        if fields[0] in ("status", "position"):
            obj = {"status": status, "position": flat}[fields.pop(0)]
        for field in fields[:-1]:
            obj = getattr(obj, field)
        if replacement is None:
            obj.ClearField(fields[-1])
        else:
            setattr(obj, fields[-1], replacement)
        return b"".join(frames(sdk, (opened, status, flat)))

    peer.reply = reply
    assert_receive_failure(run, root, peer)


def assert_receive_failure(run, root, peer):
    with pytest.raises(ValueError):
        run()
    _, entries, state = read_slot(root / "sell.sqlite3")
    assert state["status"] == "CONFLICT" and state["approval_consumed"]
    assert state["reserved_shares"] == 1 and not state["retry_authorized"]
    assert any("capture_failed" in e.get("problems", ()) for _, e in entries)
    with pytest.raises(ValueError, match="existing_attempt"):
        run()
    assert sum(code == 203 for code, _ in peer.frames) == 1


@pytest.mark.parametrize("name", ("openOrder", "orderStatus", "position"))
@pytest.mark.parametrize(
    "mutation", ("missing_proto", "missing_classic", "reversed", "classic_changed", "proto_changed")
)
def test_complete_pairs_bound_to_wire(sdk, harness, monkeypatch, name, mutation):
    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        return b"".join(frames(sdk, incident_messages(peer.frames[-1][1])))

    peer.reply = reply
    original_wrapper = runtime._SellCapture.wrapper

    def faulty_wrapper(self):
        wrapper = original_wrapper(self)
        classic = getattr(wrapper, name)
        proto = getattr(wrapper, name + "ProtoBuf")
        waiting = []

        def first(message):
            if not self.sent:
                return proto(message)
            if mutation == "missing_proto":
                return
            if mutation == "reversed":
                waiting.append(message)
                return
            if mutation == "proto_changed":
                # Both SDK callbacks now agree with each other, but not the wire.
                changes = {
                    "openOrder": (lambda: setattr(message.orderState, "warningText", "extra")),
                    "orderStatus": (lambda: setattr(message, "whyHeld", "")),
                    "position": (lambda: setattr(message, "position", "-0")),
                }
                changes[name]()
            return proto(message)

        def second(*args):
            if not self.sent:
                return classic(*args)
            if mutation == "missing_classic":
                return
            if mutation == "classic_changed":
                if name == "openOrder":
                    args[3].warningText = "extra"
                elif name == "orderStatus":
                    args = (*args[:2], Decimal("0.00"), *args[3:])
                else:
                    args[1].localSymbol = "QQQ"
            classic(*args)
            if waiting:
                proto(waiting.pop())

        setattr(wrapper, name + "ProtoBuf", first)
        setattr(wrapper, name, second)
        return wrapper

    monkeypatch.setattr(runtime._SellCapture, "wrapper", faulty_wrapper)
    assert_receive_failure(run, root, peer)


@pytest.mark.parametrize(
    ("mode", "expected"),
    (
        ("filled", "FILLED_OBSERVED"),
        ("missing_fee", "FILLED_FEES_PENDING"),
        ("wrong_price", "CONFLICT"),
    ),
)
def test_echoes_with_execution_and_fee_evidence(sdk, harness, mode, expected):
    run, peer, root = harness(mode)
    previous = peer.reply

    def reply(peer, code):
        response = previous(peer, code)
        if code != 203:
            return response
        opened, status, flat = incident_messages(peer.frames[-1][1])
        opened.order.permId = status.permId = 123456
        return b"".join(frames(sdk, (opened, status, flat))) + response

    peer.reply = reply
    state = run()
    assert state["status"] == expected and state["approval_consumed"]
    assert not state["retry_authorized"] and state["reserved_shares"] == 1
    assert (root / "native.sqlite3").is_file()


@pytest.mark.parametrize("name", ("openOrderProtoBuf", "orderStatusProtoBuf", "positionProtoBuf"))
def test_buy_bootstrap_stays_strict(sdk, name):
    from test_ibkr_paper_buy_financial import sample

    from alphaforge.ibkr.paper_buy_runtime import _CaptureSession, _sdk_order

    p = sample()[0]
    c, order = _sdk_order(p, 300)
    request = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"](300, c, order)
    messages = incident_messages(request.SerializeToString())
    capture = _CaptureSession(sdk, p)
    capture.sent, capture.next_id, capture.packet_id = True, 300, 1
    index = ("openOrderProtoBuf", "orderStatusProtoBuf", "positionProtoBuf").index(name)
    capture.message_id = (205, 203, 261)[index]
    with pytest.raises(ValueError, match="bootstrap_missing_field"):
        getattr(capture.wrapper(), name)(messages[index])
    assert capture.failed and capture.perm_id is None


@pytest.mark.parametrize(
    "mode", ("unbound_status", "unbound_flat", "changed_perm", "unknown_field", "regression")
)
def test_collisions_and_unbound_omissions(sdk, harness, mode):
    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        opened, status, flat = incident_messages(peer.frames[-1][1])
        opening, submitted, position = frames(sdk, (opened, status, flat))
        if mode == "unbound_status":
            return submitted
        if mode == "unbound_flat":
            return position
        if mode == "unknown_field":
            return sdk.comm.make_msg_proto(
                205, opened.SerializeToString() + bytes.fromhex("a00601")
            )
        if mode == "changed_perm":
            opened.order.permId += 1
            return opening + submitted + sdk.comm.make_msg_proto(205, opened.SerializeToString())
        status.status, status.whyHeld = "PendingSubmit", ""
        return opening + submitted + sdk.comm.make_msg_proto(203, status.SerializeToString())

    peer.reply = reply
    assert_receive_failure(run, root, peer)


def test_disconnect_after_partial_callback_freezes_attempt(sdk, harness):
    run, peer, root = harness("lost")
    previous = peer.reply
    recv = peer.recv

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        opened, _, _ = frames(sdk, incident_messages(peer.frames[-1][1]))
        return opened[:-1]

    def receive(size):
        data = recv(size)
        if peer.frames[-1][0] == 203 and not peer.inbound:
            peer.close()
        return data

    peer.reply, peer.recv = reply, receive
    with pytest.raises(ValueError):
        run()
    _, entries, state = read_slot(root / "sell.sqlite3")
    assert any("wire_truncated_frame" in e.get("problems", ()) for _, e in entries)
    assert state["transmission"] == "POTENTIALLY_SENT" and state["approval_consumed"]
    assert state["status"] in ("UNKNOWN", "CONFLICT") and not state["retry_authorized"]
    assert state["reserved_shares"] == 1
    with pytest.raises(ValueError, match="existing_attempt"):
        run()
    assert sum(code == 203 for code, _ in peer.frames) == 1


@pytest.mark.parametrize(
    ("key", "value"),
    (
        ("ocaGroup", "synthetic"),
        ("orderType", "TRAIL"),
        ("trailStopPrice", 125.00),
        ("deltaNeutralOrderType", "MKT"),
        ("adjustedOrderType", "STP"),
        ("shortSaleSlot", 1),
        ("clearingIntent", "Away"),
        ("cashQty", 100),
        ("parentPermId", 9999),
    ),
)
def test_broker_enriched_order_cannot_change_economic_terms(sdk, harness, key, value):
    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        messages = incident_messages(peer.frames[-1][1])
        broker_echo(messages[0])
        setattr(messages[0].order, key, value)
        return b"".join(frames(sdk, messages))

    peer.reply = reply
    assert_receive_failure(run, root, peer)


@pytest.mark.parametrize("mutation", ("same_field_twice", "nested_class"))
def test_collapsed_wire_field_and_replaced_class_fail(sdk, harness, monkeypatch, mutation):
    from types import SimpleNamespace

    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        messages = incident_messages(peer.frames[-1][1])
        opened, status, flat = frames(sdk, messages)
        if mutation == "same_field_twice":
            status_msg = messages[1]
            other = type(status_msg)(permId=status_msg.permId + 1)
            status = sdk.comm.make_msg_proto(
                203, other.SerializeToString() + status_msg.SerializeToString()
            )
        return opened + status + flat

    if mutation == "nested_class":
        original_wrapper = runtime._SellCapture.wrapper

        def wrapper(self):
            sdk_wrapper = original_wrapper(self)
            classic = sdk_wrapper.openOrder

            def replace_tier(oid, contract, order, state):
                order.softDollarTier = SimpleNamespace(**vars(order.softDollarTier))
                classic(oid, contract, order, state)

            sdk_wrapper.openOrder = replace_tier
            return sdk_wrapper

        monkeypatch.setattr(runtime._SellCapture, "wrapper", wrapper)
    peer.reply = reply
    assert_receive_failure(run, root, peer)


@pytest.mark.parametrize("change", ("submitter", "shareholder", "shape"))
def test_duplicate_open_must_repeat_entire_bound_echo(sdk, harness, change):
    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        messages = incident_messages(peer.frames[-1][1])
        repeated = type(messages[0])()
        repeated.CopyFrom(messages[0])
        broker_echo(messages[0])
        if change != "shape":
            repeated.CopyFrom(messages[0])
            setattr(repeated.order, change, "X" * len(getattr(repeated.order, change)))
        first, status, _ = frames(sdk, messages)
        return first + status + sdk.comm.make_msg_proto(205, repeated.SerializeToString())

    peer.reply = reply
    assert_receive_failure(run, root, peer)


def test_native_replay_rechecks_duplicate_submitter(sdk, harness, monkeypatch):
    from dataclasses import replace

    from ibapi.decoder_utils import decodeContract, decodeOrder, decodeOrderState

    import alphaforge.ibkr.paper_buy_runtime as shared

    run, peer, _ = harness("lost")
    previous = peer.reply
    capture = {}
    replay = shared.replay_native_captures

    def remember(policy, **kwargs):
        capture.update(policy=policy, **kwargs)
        return replay(policy, **kwargs)

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        messages = incident_messages(peer.frames[-1][1])
        broker_echo(messages[0])
        opened, status, flat = frames(sdk, messages)
        return (opened + status) * 2 + flat

    peer.reply = reply
    monkeypatch.setattr(shared, "replay_native_captures", remember)
    assert run()["status"] == "UNKNOWN"
    records = list(capture["captures"])
    second = [i for i, c in enumerate(records) if c.name == "openOrderProtoBuf"][1]
    opened = incident_messages(peer.frames[-1][1])[0]
    broker_echo(opened)
    opened.order.submitter = "different"
    args = (
        opened.orderId,
        decodeContract(opened.contract),
        decodeOrder(opened.orderId, opened.contract, opened.order),
        decodeOrderState(opened.orderState),
    )
    for i, change in enumerate(((opened,), args), start=second):
        records[i] = replace(records[i], source=_encode((change, {}), 262144, native=True))
    capture["captures"] = tuple(records)
    assert replay(**capture).status == "QUARANTINED"


@pytest.mark.parametrize("placement", ("before", "after"))
def test_verified_flat_preserves_other_position_conflict(sdk, harness, placement):
    run, peer, root = harness("lost")
    previous = peer.reply

    def reply(peer, code):
        if code != 203:
            return previous(peer, code)
        messages = incident_messages(peer.frames[-1][1])
        opened, status, verified = frames(sdk, messages)
        other = messages[2]
        other.contract.primaryExch = "ARCA"
        other.position = "0.5" if placement == "before" else "0"
        other.avgCost = 42.0
        conventional = sdk.comm.make_msg_proto(261, other.SerializeToString())
        updates = conventional + verified if placement == "before" else verified + conventional
        return opened + status + updates

    peer.reply = reply
    state = run()
    assert state["status"] == "CONFLICT"
    assert state["approval_consumed"] and not state["retry_authorized"]
    assert state["reserved_shares"] == 1
    _, entries, _ = read_slot(root / "sell.sqlite3")
    final = next(e for _, e in entries if e.get("stage") == "native_observation")
    assert [c["name"] for c in final["callbacks"][-5:]] == ["positionProtoBuf", "position"] * 2 + [
        "connectionClosed"
    ]
