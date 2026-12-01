"""Read a supported Expanded TWS Audit Trail as locally observed, limited-scope activity."""

import hashlib
import json
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from alphaforge.ibkr.observations import require

# The supervised selection is a local reporting day on this California Mac.
# The FIX SendingTime and TransactTime strings in the supported exports use UTC.
_REPORT_ZONE = ZoneInfo("America/Los_Angeles")
_MAX_BYTES = 32 * 1024 * 1024
_HEADINGS = {"Acknowledged", "Filled", "PlaceOrder"}
_REQUIRED = {"MsgType", "SendingTime", "ClientOrderID", "Symbol", "OrderQty", "Side", "TimeInForce"}
_EXEC_FIELDS = {
    "ExecID",
    "ExecType",
    "ExecTransType",
    "OrdStatus",
    "LastShares",
    "LastPx",
    "CumQty",
    "LeavesQty",
    "AvgPx",
    "OrderID",
    "OrderType",
    "TransactTime",
}
_FIELDS = (
    _REQUIRED
    | _EXEC_FIELDS
    | set(
        "Account AlertActionOnTrigger CheckSum ClrIntent ContractID ContractMultiplier Currency "
        "DdeId EOrder ExDestination Exchange ExchangeExecID ExchangeOrderID FirstExecReceiveTime "
        "IBLocalSymbol LastLiquidityInd LastMarket LastRecvExecTime LmtPrice OnlyRTH OptionAcct "
        "OrderReceiptTime OrderReference ParentAlertId PossResend SecondaryOrderID "
        "SecurityExchange SecurityType ServerId TWSTickerExchange TriggerMethod".split()
    )
)
# PDFKit returns the text layer, preserving page order. No file paths, UI or
# broker session are used. Reject raster-only/empty pages and oversized output.
_PDFKIT = """
ObjC.import('PDFKit');
function run() {
    const data = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
    const doc = $.PDFDocument.alloc.initWithData(data);
    const title = ObjC.unwrap(doc.documentAttributes.objectForKey($.PDFDocumentTitleAttribute));
    if (!doc || doc.isLocked || doc.pageCount < 1 || doc.pageCount > 160 ||
        title !== 'Audit Trail')
        throw Error('unsupported PDF');
    const pages = [];
    let length = 0;
    for (let i = 0; i < doc.pageCount; ++i) {
        const pdfPage = doc.pageAtIndex(i);
        if (Number(pdfPage.annotations.count) !== 0) throw Error('annotated page');
        const page = ObjC.unwrap(pdfPage.string);
        if (typeof page !== 'string' || !page.trim() || (length += page.length) > 2*1024*1024)
            throw Error('unreadable page');
        pages.push(page);
    }
    return JSON.stringify(pages);
}
"""


@dataclass(frozen=True, slots=True)
class CutoffActivity:
    raw_sha256: str
    selected_day: date
    window_start: datetime
    window_end: datetime
    page_count: int
    total_messages: int
    total_new_executions: int
    status_reports: int
    account_tagged_messages: int
    window_messages: int
    window_new_executions: int
    window_other_activity: int
    first_event_at: datetime
    last_event_at: datetime


def _pages(raw: bytes) -> list[str]:
    require(
        isinstance(raw, bytes)
        and 0 < len(raw) <= _MAX_BYTES
        and raw.startswith(b"%PDF-")
        and raw.rstrip().endswith(b"%%EOF"),
        "cutoff_activity_pdf",
    )
    proc = subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", "-e", _PDFKIT],
        input=raw,
        capture_output=True,
        timeout=12,
        cwd="/",
        env={"LC_ALL": "C"},
    )
    require(proc.returncode == 0, "cutoff_activity_pdf")
    return json.loads(proc.stdout)


def _utc(value: str) -> datetime:
    require(re.fullmatch(r"[0-9]{8}-[0-9]{2}:[0-9]{2}:[0-9]{2}", value), "cutoff_activity_time")
    return datetime.strptime(value, "%Y%m%d-%H:%M:%S").replace(tzinfo=UTC)


def _messages(pages: list[str]):
    heading = previous = ""
    fields: dict[str, str] = {}
    for line in "\n".join(pages).splitlines():
        line = line.strip()
        if not line:
            continue
        if line in _HEADINGS:
            if heading:
                yield heading, fields
            heading, previous, fields = line, "", {}
            continue
        require(heading, "cutoff_activity_heading")
        key, _, value = line.partition(" ")
        # The known HTML print layout can wrap this secondary display ID.
        if previous == "SecondaryOrderID" and re.fullmatch(r"-[0-9]+@[0-9.]+\([0-9]+\)", line):
            previous = ""
            continue
        require(
            key in _FIELDS
            and (fields or key == "MsgType")
            and key not in fields
            and (bool(value.strip()) or key in {"ParentAlertId", "AlertActionOnTrigger"}),
            "cutoff_activity_field",
        )
        fields[key] = value.strip()
        previous = key
    require(heading, "cutoff_activity_empty_or_unreadable")
    yield heading, fields


def _quantity(value: str) -> Decimal:
    require(re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,10})?", value), "cutoff_activity_quantity")
    return Decimal(value)


def _kind(heading: str, row: dict[str, str], account: str) -> str:
    require(_REQUIRED <= row.keys(), "cutoff_activity_incomplete")
    require("Account" not in row or row["Account"] == account, "cutoff_activity_foreign_account")
    if heading == "PlaceOrder":
        require(
            row["MsgType"] == "NewOrderSingle"
            and row.get("Account") == account
            and not (_EXEC_FIELDS - {"OrderType", "TransactTime"}).intersection(row)
            and row.get("OrderReference")
            and _quantity(row["OrderQty"]) > 0
            and row["Symbol"] != "*"
            and row["ClientOrderID"] != "*",
            "cutoff_activity_order",
        )
        return "order"
    require(
        row["MsgType"] == "ExecutionReport" and _EXEC_FIELDS <= row.keys(),
        "cutoff_activity_incomplete",
    )
    typ, trans = row["ExecType"], row["ExecTransType"]
    require(
        typ == row["OrdStatus"]
        and typ in {"New", "Filled"}
        and trans in {"Status", "New"}
        and heading == ("Filled" if typ == "Filled" else "Acknowledged"),
        "cutoff_activity_unsupported_event",
    )
    qty, last, cumulative, leaves, price, avg = (
        _quantity(row[k])
        for k in ("OrderQty", "LastShares", "CumQty", "LeavesQty", "LastPx", "AvgPx")
    )
    require(row["ExecID"] != "*", "cutoff_activity_execution_id")
    if typ == "New" and trans == "Status":
        require(
            "Account" not in row
            and not row.get("OrderReference")
            and row["Symbol"] == row["ClientOrderID"] == row["OrderID"] == "*"
            and not any((qty, last, cumulative, leaves, price, avg)),
            "cutoff_activity_wildcard_status",
        )
        return "status"
    require(
        row.get("Account") == account
        and "*" not in (row["OrderID"], row["ClientOrderID"], row["Symbol"])
        and row.get("OrderReference")
        and qty > 0,
        "cutoff_activity_unattributed",
    )
    if typ == "New":
        require(leaves == qty and not any((last, cumulative, price, avg)), "cutoff_activity_order")
        return "order"
    require(leaves == 0 and cumulative == qty and avg > 0, "cutoff_activity_fill")
    if trans == "Status":
        require(last == price == 0, "cutoff_activity_status")
        return "status"
    require(0 < last <= cumulative and price > 0, "cutoff_activity_fill")
    return "new_execution"


def read_cutoff_activity(
    raw: bytes, *, account: str, selected_day: date, window_start: datetime, window_end: datetime
) -> CutoffActivity:
    """Count messages in the requested analysis window on the selected day's report.

    The window endpoints are not export times or a guarantee of broker completeness.
    The extracted text describes this one TWS view. The caller must separately verify
    the selected PDF origin, currentness and custody. When account tags are absent,
    only the supervised export context binds this view to the Paper session.
    A nonempty window needs investigation, including wildcard or repeated status messages.
    Dates on the PDF container and a missing message are not scope/freshness evidence.
    """
    require(
        isinstance(account, str)
        and re.fullmatch(r"DUR?[0-9]{1,28}", account)
        and type(selected_day) is date
        and window_start.utcoffset() == window_end.utcoffset() == timedelta(0)
        and window_start <= window_end
        and window_start.astimezone(_REPORT_ZONE).date() == selected_day
        and window_end.astimezone(_REPORT_ZONE).date() == selected_day,
        "cutoff_activity_scope",
    )
    pages = _pages(raw)
    # Include the entire boundary second: these FIX fields have whole-second resolution.
    start = window_start.replace(microsecond=0)
    counts, window = Counter(), Counter()
    sent_times = []
    tagged = 0
    new_execution_ids = set()
    for header, row in _messages(pages):
        kind = _kind(header, row, account)
        sent = _utc(row["SendingTime"])
        transaction = _utc(row["TransactTime"]) if "TransactTime" in row else sent
        require(
            sent.astimezone(_REPORT_ZONE).date() == selected_day and transaction <= sent,
            "cutoff_activity_report_date",
        )
        if kind == "new_execution":
            require(row["ExecID"] not in new_execution_ids, "cutoff_activity_duplicate_execution")
            new_execution_ids.add(row["ExecID"])
        counts[kind] += 1
        tagged += int("Account" in row)
        sent_times.append(sent)
        # Either the send or the transaction may fall inside a retrospectively selected window.
        if start <= sent <= window_end or start <= transaction <= window_end:
            window[kind] += 1
    return CutoffActivity(
        raw_sha256=hashlib.sha256(raw).hexdigest(),
        selected_day=selected_day,
        window_start=window_start,
        window_end=window_end,
        page_count=len(pages),
        total_messages=counts.total(),
        total_new_executions=counts["new_execution"],
        status_reports=counts["status"],
        account_tagged_messages=tagged,
        window_messages=window.total(),
        window_new_executions=window["new_execution"],
        window_other_activity=window.total() - window["new_execution"],
        first_event_at=min(sent_times),
        last_event_at=max(sent_times),
    )
