"""Cross-check an Owner-pinned, quiescent BUY database copy and original Flex TCF.

Only private copies enter this module. SQLite operates on the supplied bytes in RAM.
Statement orderID and brokerageOrderID are Broker identifiers in separate namespaces.
"""

import hashlib
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import RuntimeBinding, digest, replay_slot
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE
from alphaforge.ibkr.paper_buy_presend_evidence import proposal_from_content
from alphaforge.ibkr.paper_buy_runtime import _sdk_order
from alphaforge.ibkr.paper_buy_workflow import _read_original
from alphaforge.paper.models import utc
from alphaforge.paper.storage import read_rows, validate_rows

FIRST_TRADE_DATE = "20261124"
SPY = NativeContract(756733, "SPY", "STK", "USD", "SMART", "ARCA", "")
HISTORY = {
    "broker_execution": "BROKER_EXECUTION_CONFIRMED",
    "local_reconciliation": "LOCAL_NATIVE_RECONCILIATION_INCOMPLETE",
    "sell_authorized": False,
}


@dataclass(frozen=True)
class BuyLink:
    account: str
    client_id: int
    session: str
    order_ref: str
    api_order_id: int
    cash_held: Decimal
    fees_held: Decimal
    xml_sha256: str
    slot_sha256: str
    buy_source_sha256: str
    broker_exec_id: str
    broker_order_id: str
    brokerage_order_id: str
    commission: Decimal


def single_trade_confirmation(raw: bytes) -> tuple[dict[str, str], dict[str, str]]:
    # This profile admits the one original, unambiguous trade-level report only.
    require(0 < len(raw) <= 65_536 and b"<!" not in raw and b"\x00" not in raw, "sell_xml_shape")
    root = ElementTree.fromstring(raw.decode("utf-8"))
    chain = (
        "FlexQueryResponse",
        "FlexStatements",
        "FlexStatement",
        "TradeConfirms",
        "TradeConfirm",
    )
    require(
        tuple(e.tag for e in root.iter()) == chain and root.get("type") == "TCF", "sell_xml_scope"
    )
    group = root[0]
    statement = group[0]
    row = statement[0][0].attrib
    fields = {
        "accountId",
        "currency",
        "symbol",
        "conid",
        "orderID",
        "execID",
        "brokerageOrderID",
        "orderReference",
        "dateTime",
        "tradeDate",
        "exchange",
        "buySell",
        "quantity",
        "price",
        "commission",
        "commissionCurrency",
        "isAPIOrder",
    }
    require(set(row) == fields and group.get("count") == "1", "sell_xml_fields")
    return statement.attrib, row


def confirmation(raw: bytes) -> dict[str, str]:
    statement, row = single_trade_confirmation(raw)
    require(
        all(
            row.get(k) == v
            for k, v in {
                "buySell": "BUY",
                "isAPIOrder": "Y",
                "currency": "USD",
                "commissionCurrency": "USD",
                "symbol": "SPY",
                "conid": "756733",
                "tradeDate": FIRST_TRADE_DATE,
            }.items()
        )
        and statement.get("accountId") == row["accountId"]
        and statement.get("fromDate") == statement.get("toDate") == row["tradeDate"]
        and re.fullmatch(r"DU(?:R)?[0-9]+", row["accountId"])
        and re.fullmatch(r"[0-9a-f]{32}", row["orderReference"])
        and re.fullmatch(r"[A-Za-z0-9.-]{1,100}\.01", row["execID"])
        and all(
            re.fullmatch(r"[A-Za-z0-9.-]{1,100}", row[k])
            for k in ("orderID", "brokerageOrderID", "exchange")
        )
        and Decimal(row["quantity"]) == 1
        and Decimal(row["price"]) == Decimal("718.33")
        and Decimal(row["commission"]).is_finite()
        and Decimal(row["commission"]) <= 0,
        "sell_xml_identity_or_terms",
    )
    trade = datetime.strptime(row["dateTime"], "%Y%m%d;%H%M%S")
    require(trade.strftime("%Y%m%d") == row["tradeDate"], "sell_xml_date")
    return dict(row)


def require_quiescent(path: Path) -> None:
    require(
        not any(os.path.lexists(str(path) + ext) for ext in ("-wal", "-journal", "-shm")),
        "sell_snapshot_not_quiescent",
    )


def pinned_materials(root: Path, xml_pin: str, slot_pin: str) -> tuple[bytes, bytes]:
    # Fixed distinct filenames. Neither path is the BUY Slot's execution filename.
    xml = _read_original(root / "AlphaForge_First_Paper_BUY.xml")
    path = root / "preserved-buy.sqlite3"
    require_quiescent(path)
    raw = _read_original(path, max_bytes=32 * 1024 * 1024)
    require(
        hashlib.sha256(xml).hexdigest() == xml_pin and hashlib.sha256(raw).hexdigest() == slot_pin,
        "sell_owner_evidence_pin",
    )
    require_quiescent(path)
    return xml, raw


def read_snapshot(raw: bytes):
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(raw)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)], "sell_buy_snapshot")
        return validate_rows(read_rows(db, 2))
    finally:
        db.close()


def load_link(root: Path, sdk, xml_pin: str, slot_pin: str) -> BuyLink:
    link, _ = load_buy_history(root, sdk, xml_pin, slot_pin)
    return link


def load_buy_history(root: Path, sdk, xml_pin: str, slot_pin: str) -> tuple[BuyLink, datetime]:
    xml, raw = pinned_materials(root, xml_pin, slot_pin)
    row = confirmation(xml)
    header, entries, state, _ = read_snapshot(raw)
    replay_slot(header, entries, state)
    attempt = state["successor_attempt"]
    h, s = attempt["header"], attempt["state"]
    p = proposal_from_content(h["proposal"])
    binding = RuntimeBinding(**h["binding"])
    binding.validate(p)
    require(
        h.get("financial_profile") == FUNCTIONAL_PROFILE
        and p.contract == SPY
        and (p.account, p.key) == (row["accountId"], row["orderReference"])
        and p.quantity == 1
        and p.limit >= Decimal(row["price"])
        and s["approval_consumed"] is True
        and s["transmission"] == "POTENTIALLY_SENT"
        and s["status"] == "UNKNOWN"
        and not s["orders"]
        and s["reserved_cash"] == p.limit
        and s["reserved_fees"] == p.fee_budget,
        "sell_buy_link",
    )
    core = [e["payload"] for k, e in entries if k == "RECOVERY" and e["event"] == "successor_core"]
    evidence = [e for e in core if "wire" in e]
    require(
        len(evidence) == 1
        and evidence[0]["capture_failed"] is False
        and not evidence[0]["problems"]
        and not any(
            c["name"]
            in {
                "execDetails",
                "executionDetailsProtoBuf",
                "commissionReport",
                "commissionAndFeesReport",
                "commissionAndFeesReportProtoBuf",
                "openOrder",
                "orderStatus",
            }
            for c in evidence[0]["callbacks"]
        )
        and [e.get("native") for e in core if "native" in e] == ["NO_CONFIRMED_PERMID"]
        and not any("reconciliation" in e for e in core),
        "sell_buy_native_evidence_changed",
    )
    [prepared] = [e for e in core if "approval" in e]
    [declared] = [e for e in core if e.get("event") == "send_declaration"]
    review = declared["review"]
    order_id = s["order_id"]
    require(
        review == prepared["review"]
        and prepared["approval"]["content_sha256"] == digest(review)
        and review["proposal"] == h["proposal"]
        and review["binding"] == h["binding"]
        and review["order_id"] == order_id
        and type(order_id) is int
        and order_id > 0
        and review["order_terms"]
        == {
            "action": "BUY",
            "orderType": "LMT",
            "tif": "DAY",
            "outsideRth": False,
            "transmit": True,
        },
        "sell_buy_approval",
    )
    writes = [r for e in core for r in e.get("wire", ()) if r["operation"] == "placeOrder"]
    require(len(writes) == 2 and writes[0]["direction"] == "write_begin", "sell_buy_wire")
    write = writes[1]
    contract, order = _sdk_order(p, order_id)
    encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
    payload = encode(order_id, contract, order).SerializeToString()
    packet = sdk.comm.make_msg_proto(203, payload)
    require(
        write["direction"] == "outbound"
        and write["complete"] is True
        and write["written_bytes"] == len(packet)
        and write["data"] == packet.hex(),
        "sell_buy_wire",
    )
    begin = datetime.fromisoformat(writes[0]["acquired_utc"])
    completed = datetime.fromisoformat(write["acquired_utc"])
    utc(begin)
    utc(completed)
    eastern = ZoneInfo("America/New_York")
    trade = datetime.strptime(row["dateTime"], "%Y%m%d;%H%M%S").replace(tzinfo=eastern)
    # Flex reports whole seconds. The execution can precede the local send return.
    require(
        prepared["approval"]["approved_at"] <= begin < prepared["approval"]["expires_at"]
        and begin <= completed
        and begin < trade + timedelta(seconds=1)
        and begin.astimezone(eastern).date() == trade.date(),
        "sell_buy_trade_window",
    )
    link = BuyLink(
        p.account,
        p.client_id,
        p.session,
        p.key,
        order_id,
        p.limit,
        p.fee_budget,
        xml_pin,
        slot_pin,
        binding.source_sha256,
        row["execID"],
        row["orderID"],
        row["brokerageOrderID"],
        Decimal(row["commission"]),
    )
    return link, max(completed, trade)
