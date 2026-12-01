"""Synthetic tests for the observed TWS Expanded Audit Trail dialect."""

import hashlib
import sys
from datetime import UTC, date, datetime, timedelta

import pytest

from alphaforge.ibkr import paper_cutoff_activity as activity

ACCOUNT = "DU111"
DAY = date(2026, 1, 8)
START = datetime(2026, 1, 8, 17, 30, 0, 800000, tzinfo=UTC)
END = START + timedelta(minutes=3)
AT = "20260108-17:31:00"
BEFORE = "20260108-17:01:00"
LATER = "20260108-17:35:00"


def record(heading="Acknowledged", **values):
    row = dict(
        MsgType="ExecutionReport",
        SendingTime=AT,
        ClientOrderID="*",
        ExecID="example",
        ExecType="New",
        ExecTransType="Status",
        OrdStatus="New",
        Symbol="*",
        OrderQty="0",
        LastShares="0",
        LastPx="0.00",
        CumQty="0",
        LeavesQty="0",
        AvgPx="0",
        Side="Buy",
        OrderID="*",
        TransactTime=AT,
        OrderType="Limit",
        TimeInForce="DAY",
    )
    row.update(values)
    return "\n".join([heading, *(f"{k} {v}" for k, v in row.items())])


def filled(trans="New", **values):
    fields = dict(
        ExecType="Filled",
        ExecTransType=trans,
        OrdStatus="Filled",
        Symbol="SPY",
        ClientOrderID="7",
        Account=ACCOUNT,
        OrderReference="synthetic-only",
        OrderQty="1",
        OrderID="1",
        CumQty="1",
        AvgPx="11",
        LastShares="1" if trans == "New" else "0",
        LastPx="11" if trans == "New" else "0",
    )
    return record("Filled", **(fields | values))


def project(monkeypatch, pages, **options):
    monkeypatch.setattr(activity, "_pages", lambda raw: pages)
    kwargs = dict(account=ACCOUNT, selected_day=DAY, window_start=START, window_end=END) | options
    return activity.read_cutoff_activity(b"synthetic source", **kwargs)


def test_quiet_scoped_window_with_paginated_rows(monkeypatch):
    entry = record(SendingTime=BEFORE, TransactTime=BEFORE)
    a, b = entry.split("OrderType ", 1)
    r = project(monkeypatch, [entry + "\n" + a, "OrderType " + b])
    assert r.total_messages == r.status_reports == r.page_count == 2
    assert r.total_new_executions == r.account_tagged_messages == r.window_messages == 0
    assert r.selected_day == DAY and r.window_start == START and r.window_end == END
    assert r.first_event_at == r.last_event_at < START
    assert r.raw_sha256 == hashlib.sha256(b"synthetic source").hexdigest()
    assert not hasattr(r, "broker_through")


def test_scoped_events_remain_distinct(monkeypatch):
    placed = (
        f"PlaceOrder\nMsgType NewOrderSingle\nAccount {ACCOUNT}\nSendingTime {AT}\n"
        "ClientOrderID 7\nOrderQty 1\nSymbol SPY\nSide BUY\nTimeInForce DAY\nOrderReference REF"
    )
    r = project(monkeypatch, [placed, filled(), filled("Status"), record()])
    assert r.total_new_executions == r.window_new_executions == 1
    assert r.window_messages == r.total_messages == 4
    assert r.status_reports == 2 and r.window_other_activity == 3
    assert r.account_tagged_messages == 3


def test_inclusive_boundary_seconds_and_late_delivery(monkeypatch):
    first_second = START.strftime("%Y%m%d-%H:%M:%S")
    r = project(
        monkeypatch,
        [
            record(SendingTime=first_second, TransactTime=first_second),
            filled(SendingTime=LATER, TransactTime=AT),
            record(SendingTime=LATER, TransactTime=LATER),
        ],
    )
    assert r.window_messages == 2 and r.window_new_executions == 1 and r.total_messages == 3


@pytest.mark.parametrize(
    "pages",
    [
        [""],
        ["Account summary"],
        ["Acknowledged"],
        [record().replace("TimeInForce DAY", "")],
        [record().replace("SendingTime ", "UnsupportedDate ")],
        [record() + "\nSendingTime " + AT],
        [record() + "\nPlease log in"],
        [record(ExecType="Cancelled")],
        [record(ExecTransType="Cancel")],
        [record(LastShares="1")],
        [record(OrderID="9")],
        [record(Account="DU999")],
        [filled(Account="DU999")],
        [filled("Status", LastShares="1")],
        [filled(), filled()],
        [filled(SendingTime=BEFORE)],
        [record(SendingTime="17:30")],
        [record(SendingTime="20260107-17:30:00", TransactTime="20260107-17:30:00")],
        [record().replace("Acknowledged\nMsgType", "MsgType")],
        [
            record().replace(
                "MsgType ExecutionReport", "MsgType ExecutionReport\nMsgType ExecutionReport"
            )
        ],
        [filled(OrderReference="")],
        [filled(LastShares="-2")],
    ],
)
def test_incomplete_conflicting_or_unsupported_content_is_rejected(monkeypatch, pages):
    with pytest.raises(ValueError):
        project(monkeypatch, pages)


@pytest.mark.parametrize(
    "overrides",
    [
        {"window_end": START - timedelta(seconds=1)},
        {"window_start": START.replace(tzinfo=None)},
        {"selected_day": date(2026, 1, 7)},
        {"account": "live123"},
    ],
)
def test_invalid_interval_or_paper_scope(monkeypatch, overrides):
    with pytest.raises(ValueError):
        project(monkeypatch, [record()], **overrides)


@pytest.mark.parametrize("value", [b"", b"%PDF-1.4", b"html%%EOF"])
def test_truncated_or_non_pdf_rejected_before_launch(value):
    with pytest.raises(ValueError):
        activity._pages(value)


def synthetic_pdf(lines):
    """Small text-layer PDF with a single synthetic page independent of PDF software."""
    text = "BT /F1 11 Tf 13 TL 35 740 Td " + " T* ".join(f"({line}) Tj" for line in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Title (Audit Trail) >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n{obj}\nendobj\n".encode())
    start = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R /Info 6 0 R >>\n"
            f"startxref\n{start}\n%%EOF\n"
        ).encode()
    )
    return bytes(out)


@pytest.mark.skipif(sys.platform != "darwin", reason="deployment uses macOS PDFKit")
def test_system_pdfkit_reads_private_bytes_without_tws():
    raw = synthetic_pdf(record().splitlines())
    r = activity.read_cutoff_activity(
        raw, account=ACCOUNT, selected_day=DAY, window_start=START, window_end=END
    )
    assert r.total_messages == r.status_reports == r.window_other_activity == 1
    assert r.total_new_executions == 0
