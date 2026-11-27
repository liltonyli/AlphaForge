"""Read-only correlation of the independently inspected, consumed first SELL successor."""

import hashlib
import os
import re
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from alphaforge.ibkr.callback_bridge import _encode
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import RuntimeBinding, digest
from alphaforge.ibkr.paper_buy_presend_evidence import _expected_writes
from alphaforge.ibkr.paper_buy_runtime import _sdk_limit_order
from alphaforge.ibkr.paper_buy_workflow import _read_original
from alphaforge.ibkr.paper_functional_acceptance import rth_close
from alphaforge.ibkr.paper_sell import (
    PREMISES,
    SellProposal,
    Snapshot,
    _order_write,
    assess,
    locked_sell_bytes,
)
from alphaforge.ibkr.paper_sell_history import (
    HISTORY,
    BuyLink,
    read_snapshot,
    single_trade_confirmation,
)
from alphaforge.ibkr.paper_sell_recovery import POLICY, PROFILE
from alphaforge.paper.codec import dumps
from alphaforge.paper.storage import _digest

PROBLEMS = ("buy_receive_validation_failed", "wire_pending_ingress_at_close", "capture_failed")
TERMS = {"action": "SELL", "orderType": "LMT", "tif": "DAY", "outsideRth": False, "transmit": True}
ISSUER_SOURCE = "1f3d0704f578e9949658629e8e6db198224a4db13a405ae726692e75f64b6e62"


def _verify_acquisition_writes(records, expected):
    writes = [r for r in records if r["direction"] != "inbound"]
    require(len(writes) == 2 * len(expected), "postfill_acquisition_writes")
    for (name, data), begin, end in zip(expected.items(), writes[::2], writes[1::2], strict=True):
        require(
            begin["operation"] == end["operation"] == name
            and begin["direction"] == "write_begin"
            and begin["data"] == ""
            and begin["written_bytes"] is None
            and end["direction"] == "outbound"
            and end["complete"] is True
            and end["data"] == data.hex()
            and end["written_bytes"] == len(data),
            "postfill_acquisition_writes",
        )


def _written_successor(sdk, snapshot, enrollment):
    header, entries, state, _ = snapshot
    # Only the independently inspected V1.2 close, transfer and interrupted observation.
    require(
        tuple(k for k, _ in entries) == ("START", "BROKER") + ("RECOVERY",) * 9
        and state["phase"] == "CLOSED_NOT_SENT"
        and state["reserved_shares"] == 0
        and state["retry_authorized"] is False,
        "postfill_original",
    )
    close = entries[2][1]
    events = [e for _, e in entries[3:]]
    require(
        [e["successor_event"] for e in events]
        == ["CLAIM", "START", "BROKER", "PREPARED", "BROKER", "BROKER", "BROKER", "BROKER"],
        "postfill_successor_events",
    )
    claim, start, sources, prepared, declared, packet, final, native = [
        e["payload"] for e in events
    ]
    review = prepared["review"]
    transfer = close["review"]
    receipt = digest(transfer)
    original_head = digest(header)
    for sequence, (kind, event) in enumerate(entries[:2], 1):
        original_head = _digest(original_head, sequence, kind, dumps(event))
    proposal = claim["proposal"]
    p = SellProposal(
        **{
            k: proposal[k]
            for k in ("account", "client_id", "session", "key", "limit", "fee_budget")
        }
    )
    link = BuyLink(**header["buy_link"])
    p.validate(link)
    RuntimeBinding(**claim["binding"]).validate(p)
    require(
        close["event"] == "close_and_transfer"
        and re.fullmatch(r"DU(?:R)?[0-9]+", p.account)
        and type(claim["binding"]["client_id"]) is int
        and transfer["policy"] == POLICY
        and transfer["original_head"] == original_head
        and transfer["retained_old_sell_fees"]
        == header["proposal"]["fee_budget"]
        == state["reserved_fees"]
        == review["retained_old_sell_fees"]
        and state["approval_consumed"] is False
        and state["transmission"] == "NOT_SENT"
        and state["status"] == "NOT_SENT"
        and state["broker_acknowledged"] is False
        and state["orders"] == ()
        and state["successor"]["orders"] == ()
        and transfer["source_sha256"] == ISSUER_SOURCE
        and transfer["issued_at"] <= close["approved_at"] < transfer["expires_at"]
        and transfer["expires_at"] == transfer["issued_at"] + timedelta(seconds=60)
        and close["approved_at"] <= start["at"] == review["premises_at"]
        and start["premises"] == review["premises"] == (*PREMISES, POLICY)
        and type(start["reserved"]) is Decimal
        and start["reserved"] == 0
        and review["history"] == HISTORY
        and transfer["profile"] == claim["profile"] == review["profile"] == PROFILE
        and transfer["unused_shares_to_transfer"] == 1
        and transfer["original_proposal"] == header["proposal"]
        and transfer["original_binding"] == header["binding"]
        and transfer["buy_link"] == review["buy_link"] == header["buy_link"]
        and receipt
        == close["owner_approval"]
        == claim["closure_sha256"]
        == review["closure_sha256"]
        and receipt.encode("ascii") == enrollment
        and (p.session, p.key)
        == (transfer["session"], transfer["order_reference"])
        == (state["successor_session"], state["successor_order_ref"])
        and len(
            {
                p.session,
                p.key,
                header["proposal"]["session"],
                header["proposal"]["key"],
                link.session,
                link.order_ref,
            }
        )
        == 6
        and dumps(asdict(p)) == dumps(proposal) == dumps(review["proposal"])
        and dumps(claim["binding"]) == dumps(review["binding"])
        and all(claim["binding"][k] == transfer[k] for k in ("source_sha256", "deployment_sha256")),
        "postfill_successor_binding",
    )
    s = state["successor"]
    require(
        s["phase"] == "DECLARED"
        and s["transmission"] == "POTENTIALLY_SENT"
        and s["status"] == "CONFLICT"
        and s["approval_consumed"] is True
        and s["broker_acknowledged"] is False
        and s["retry_authorized"] is False
        and s["reserved_shares"] == 1
        and s["reserved_fees"] == p.fee_budget
        and native["native"] == "NO_CONFIRMED_PERMID"
        and native["lifecycle"] == {"status": "CONFLICT", "broker_acknowledged": False}
        and native["problems"] == PROBLEMS + ("interrupted",)
        and final["stage"] == "native_observation"
        and final["exception_type"] == "ObservationError"
        and final["problems"] == PROBLEMS,
        "postfill_checkpoint",
    )
    oid = review["order_id"]
    approval = prepared["approval"]
    risk = assess(
        p,
        link,
        Snapshot(**review["snapshot"]),
        start["reserved"],
        approval["approved_at"],
        held_fees=state["reserved_fees"],
    )
    require(
        type(oid) is int
        and oid > link.api_order_id
        and review["order_terms"] == TERMS
        and review["risk"] == risk
        and declared["event"] == "send_declaration"
        and declared["approved_review"] == digest(review) == approval["content_sha256"]
        and sources["event"] == "admission_sources"
        and review["admission_sources_sha256"]
        == digest({k: sources[k] for k in ("wire", "callbacks")})
        and all(final[k][: len(sources[k])] == sources[k] for k in ("wire", "callbacks")),
        "postfill_approval",
    )
    contract, order = _sdk_limit_order(p, oid, "SELL")
    encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
    body = encode(oid, contract, order).SerializeToString()
    wire = final["wire"]
    expected = _expected_writes(sdk, p, 226, tags=("AvailableFunds",))
    _verify_acquisition_writes(entries[1][1]["wire"], expected)
    from ibapi.client_utils import (
        createCancelAccountSummaryRequestProto,
        createCancelMarketDataProto,
    )

    expected["cancelMktData"] = sdk.comm.make_msg_proto(
        202, createCancelMarketDataProto(9003).SerializeToString()
    )
    expected["cancelAccountSummary"] = sdk.comm.make_msg_proto(
        263, createCancelAccountSummaryRequestProto(9001).SerializeToString()
    )
    _verify_acquisition_writes(sources["wire"], expected)
    written = _order_write(wire, sdk.comm.make_msg_proto(203, body))
    n = len(sources["wire"])
    require(
        body.hex() == review["order_payload_hex"]
        and written
        and written["complete"]
        and all(r["sequence"] == i for i, r in enumerate(wire, 1))
        and wire[n]["operation"] == "placeOrder"
        and written == wire[n + 1],
        "postfill_physical_write",
    )
    begin, end = (datetime.fromisoformat(r["acquired_utc"]) for r in wire[n : n + 2])
    require(
        start["at"]
        <= approval["approved_at"]
        <= begin
        <= end
        < approval["expires_at"]
        <= review["expires_at"]
        <= start["at"] + timedelta(seconds=60)
        and approval["expires_at"] <= approval["approved_at"] + timedelta(seconds=10),
        "postfill_send_window",
    )
    tail = final["callbacks"][len(sources["callbacks"]) :]
    previous = sources["callbacks"][-1]
    require(
        len(tail) == 2
        and all(
            c["sequence"] == previous["sequence"] + i
            and c["packet_id"] == previous["packet_id"] + 1
            for i, c in enumerate(tail, 1)
        )
        and tail[0]["received_ns"] >= wire[n + 2]["acquired_ns"]
        and tail[1]["received_ns"] >= tail[0]["received_ns"],
        "postfill_callback_window",
    )
    perm_id = _retained_ingress(sdk, p, oid, wire[n + 2 :], packet, tail, end)
    return p, link, oid, perm_id, begin, bytes.fromhex(written["data"])


def _message(cls, frame):
    message = cls.FromString(frame[4:])
    original = message.SerializeToString(deterministic=True)
    message.DiscardUnknownFields()
    require(original == message.SerializeToString(deterministic=True), "postfill_unknown_fields")
    return message


def _spy_contract(contract, exchange):
    require(
        {field.name for field, _ in contract.ListFields()}
        == {
            "conId",
            "symbol",
            "secType",
            "currency",
            "exchange",
            "strike",
            "localSymbol",
            "tradingClass",
        }
        and (
            contract.conId,
            contract.symbol,
            contract.secType,
            contract.currency,
            contract.exchange,
        )
        == (756733, "SPY", "STK", "USD", exchange)
        and contract.strike == 0
        and contract.localSymbol == contract.tradingClass == "SPY",
        "postfill_contract",
    )


def _retained_ingress(sdk, p, oid, reads, packet, callbacks, completed):
    from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
    from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
    from ibapi.protobuf.Position_pb2 import Position

    # Only this incident's complete, coalesced echoes and flat-position advisory.
    require(len(reads) == 3, "postfill_ingress_inventory")
    rows = []
    for read in reads:
        at = datetime.fromisoformat(read["acquired_utc"])
        require(
            read["direction"] == "inbound"
            and read["operation"] == "raw_receive"
            and read["complete"] is True
            and read["written_bytes"] is None
            and at >= completed,
            "postfill_ingress",
        )
        completed = at
        data = bytes.fromhex(read["data"])
        require(0 < len(data) <= 4096, "postfill_read_size")
        group = []
        while data:
            size, frame, rest = sdk.comm.read_msg(data)
            require(4 <= size == len(frame) and len(rest) < len(data), "postfill_incomplete_frame")
            group.append(frame)
            data = rest
        rows.append(group)
    require(
        [[int.from_bytes(frame[:4], "big") for frame in group] for group in rows]
        == [[205, 203], [205, 203], [261]]
        and packet
        == {
            "event": "native_packet",
            "bytes": rows[0][0].hex(),
            "first_record": reads[0]["sequence"],
            "last_record": reads[0]["sequence"],
        }
        and [c["name"] for c in callbacks] == ["openOrderProtoBuf", "connectionClosed"]
        and callbacks[1]["source"] == _encode(((), {}), 262144, native=True).hex()
        and all(
            c["message_id"] == 205 and c["packet_id"] == callbacks[0]["packet_id"]
            for c in callbacks
        ),
        "postfill_packet_inventory",
    )
    first = _message(OpenOrder, rows[0][0])
    require(
        callbacks[0]["source"] == _encode(((first,), {}), 262144, native=True).hex(),
        "postfill_callback_source",
    )
    perm_id = first.order.permId
    for opened, status in rows[:2]:
        m = _message(OpenOrder, opened)
        _spy_contract(m.contract, "SMART")
        o = m.order
        require(
            m.HasField("orderId")
            and m.orderId == oid
            and o.HasField("orderId")
            and o.orderId == oid
            and o.clientId == p.client_id
            and o.account == p.account
            and o.orderRef == p.key
            and o.permId == perm_id > 0
            and o.HasField("parentId")
            and o.parentId == 0
            and o.action == "SELL"
            and o.orderType == "LMT"
            and o.tif == "DAY"
            and not o.outsideRth
            and Decimal(o.totalQuantity) == 1
            and Decimal(str(o.lmtPrice)) == p.limit
            and o.HasField("filledQuantity")
            and Decimal(o.filledQuantity) == 0
            and not o.whatIf
            and m.orderState.status == "PreSubmitted",
            "postfill_open_order_echo",
        )
        s = _message(OrderStatus, status)
        require(
            (s.orderId, s.clientId, s.permId) == (oid, p.client_id, perm_id)
            and s.status == "PreSubmitted"
            and Decimal(s.filled) == 0
            and Decimal(s.remaining) == 1
            and all(
                s.HasField(k) and getattr(s, k) == 0
                for k in ("avgFillPrice", "lastFillPrice", "parentId", "mktCapPrice")
            )
            and not s.HasField("whyHeld"),
            "postfill_status_echo",
        )
    flat = _message(Position, rows[2][0])
    _spy_contract(flat.contract, "ARCA")
    require(
        flat.account == p.account
        and Decimal(flat.position) == 0
        and flat.HasField("avgCost")
        and flat.avgCost == 0,
        "postfill_position_advisory",
    )
    return perm_id


def _trade(raw, proposal, link, begin):
    statement, row = single_trade_confirmation(raw)
    require(
        statement.get("accountId") == row["accountId"] == proposal.account
        and row["orderReference"] == proposal.key
        and row["isAPIOrder"] == "Y"
        and row["buySell"] == "SELL"
        and row["symbol"] == "SPY"
        and row["conid"] == "756733"
        and row["currency"] == row["commissionCurrency"] == "USD"
        and row["exchange"] == "NYSE"
        and Decimal(row["quantity"]) in (Decimal("-1"), Decimal("1"))
        and Decimal(row["price"]) == Decimal("723.66") >= proposal.limit
        and re.fullmatch(r"[A-Za-z0-9.-]{1,100}\.01", row["execID"])
        and all(
            re.fullmatch(r"[A-Za-z0-9.-]{1,100}", row[k]) for k in ("orderID", "brokerageOrderID")
        )
        and row["execID"] != link.broker_exec_id
        and row["orderID"] != link.broker_order_id
        and row["brokerageOrderID"] != link.brokerage_order_id,
        "postfill_trade_identity_or_terms",
    )
    fee = Decimal(row["commission"])
    require(fee.is_finite() and -proposal.fee_budget <= fee <= 0, "postfill_trade_commission")
    ny = ZoneInfo("America/New_York")
    trade = datetime.strptime(row["dateTime"], "%Y%m%d;%H%M%S").replace(tzinfo=ny).astimezone(UTC)
    day = begin.astimezone(ny).strftime("%Y%m%d")
    require(
        day == row["tradeDate"] == statement.get("fromDate") == statement.get("toDate")
        and trade.astimezone(ny).strftime("%Y%m%d") == day
        and begin < trade + timedelta(seconds=1)
        and trade < rth_close(begin),
        "postfill_trade_window",
    )
    return {
        "broker_exec_id": row["execID"],
        "statement_order_id": row["orderID"],
        "brokerage_order_id": row["brokerageOrderID"],
        "trade_utc": trade.isoformat(),
        "side": "SELL",
        "symbol": "SPY",
        "exchange": row["exchange"],
        "quantity": row["quantity"],
        "price": row["price"],
        "currency": row["currency"],
        "commission": row["commission"],
        "commission_currency": row["commissionCurrency"],
    }


def inspect_postfill(root: Path, sdk, journal_sha256: str, confirmation_sha256: str | None = None):
    """Pins come from independent custody. Emit a detached finding; never open SQLite on disk."""
    with locked_sell_bytes(root) as raw:
        require(hashlib.sha256(raw).hexdigest() == journal_sha256, "postfill_inspected_journal_pin")
        snapshot = read_snapshot(raw)
        enrollment = _read_original(root.parent / "PaperSellV12Enrollment" / "claim")
        require(
            not any(
                os.path.lexists(str(root / "native.sqlite3") + ext)
                for ext in ("", ".lock", "-wal", "-journal", "-shm")
            ),
            "postfill_native_inventory_changed",
        )
    p, link, oid, perm_id, begin, written = _written_successor(sdk, snapshot, enrollment)
    report = {
        "profile": "paper-sell-postfill-v1",
        "sdk_version": "1052.1",
        "journal_sha256": journal_sha256,
        "journal_head": snapshot[3],
        "enrollment_receipt": enrollment.decode("ascii"),
        "write_sha256": hashlib.sha256(written).hexdigest(),
        "written_bytes": len(written),
        "approved_sell_limit": str(p.limit),
        "session": p.session,
        "order_reference": p.key,
        "api_order_id": oid,
        "wire_perm_id": perm_id,
        "write_begin_utc": begin.isoformat(),
        "local_status": "CONFLICT",
        "retry_authorized": False,
        "trade_authorized": False,
        "broker_correlation": "AWAITING_CONFIRMATION",
    }
    if confirmation_sha256 is not None:
        raw_xml = _read_original(
            root.parent / "PaperSellPostFill" / "AlphaForge_First_Paper_SELL.xml", max_bytes=65_536
        )
        require(
            hashlib.sha256(raw_xml).hexdigest() == confirmation_sha256, "postfill_confirmation_pin"
        )
        trade = _trade(raw_xml, p, link, begin)
        display_fee = abs(Decimal(trade["commission"])).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        report.update(
            confirmation_sha256=confirmation_sha256,
            **trade,
            broker_correlation="MATCHED" if display_fee == Decimal("1.01") else "REVIEW_COMMISSION",
        )
    return report
