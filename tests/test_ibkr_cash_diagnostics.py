"""Synthetic offline evidence only; pinned SDK verifier denies every socket event."""

import importlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from alphaforge.ibkr.callback_bridge import _encode
from alphaforge.ibkr.cash_diagnostics import CashEvidenceBinding, analyze_cash_evidence
from alphaforge.ibkr.paper_buy_financial import TAGS
from alphaforge.ibkr.paper_buy_runtime import _CaptureSession
from alphaforge.ibkr.wire import _WireBoundary
from alphaforge.ibkr.wire_transport import WireRecord

ACCOUNT = "DU0000001"  # Fictional; no real identifiers, amounts or timestamps.
START = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("run the pinned SDK offline lifecycle verifier")


def fixture(sdk, *, protobuf=True, missing=(), mode="", fragment=4096, version=226):
    """Official protobuf classes plus explicitly synthetic classic wire fields."""
    binding = CashEvidenceBinding(
        ACCOUNT, 77, "synthetic-session", 1, 0, 1_000, START, START + timedelta(seconds=1)
    )
    records = []

    def add(direction, operation, data, written=None):
        records.append(
            WireRecord(
                len(records) + 1,
                direction,
                operation,
                len(records) + 1,
                START.isoformat(),
                data,
                written,
            )
        )

    def write(operation, data):
        add("write_begin", operation, b"")
        add("outbound", operation, data, len(data))

    def classic(code, *fields):
        payload = "".join(str(field) + "\0" for field in fields)
        return sdk.comm.make_msg(code, version >= 201, payload)

    def frame(name, code, fields, **values):
        if not protobuf:
            return classic(code, *fields)
        module = importlib.import_module("ibapi.protobuf." + name + "_pb2")
        return sdk.comm.make_msg_proto(
            code + 200, getattr(module, name)(**values).SerializeToString()
        )

    write("api_hello", b"API\0" + sdk.comm.make_initial_msg("v100..226"))
    handshake = sdk.comm.make_initial_msg(f"{version}\0synthetic-time\0")
    add("inbound", "raw_receive", handshake)
    if protobuf:
        start = sdk.client.startApi.__globals__["createStartApiRequestProto"](77, "")
        summary = sdk.client.reqAccountSummary.__globals__["createAccountSummaryRequestProto"](
            9001, "All", ",".join(TAGS)
        )
        write("startApi", sdk.comm.make_msg_proto(271, start.SerializeToString()))
        write("reqAccountSummary", sdk.comm.make_msg_proto(262, summary.SerializeToString()))
    else:
        write("startApi", classic(71, 2, 77, ""))
        write("reqAccountSummary", classic(62, 1, 9001, "All", ",".join(TAGS)))
    app = [
        frame("ManagedAccounts", 15, (1, ACCOUNT), accountsList=ACCOUNT),
        frame("NextValidId", 9, (1, 300), orderId=300),
    ]
    tags = [tag for tag in TAGS if tag not in missing]
    if mode == "duplicate":
        tags.append("SettledCash")
    for tag in tags:
        account = "DU0000002" if mode == "account" else ACCOUNT
        currency = "EUR" if mode == "currency" else "USD"
        req_id = 9009 if mode == "request" else 9001
        value = {"negative": "-1", "nonfinite": "NaN"}.get(mode, "1234.50")
        app.append(
            frame(
                "AccountSummary",
                63,
                (1, req_id, account, tag, value, currency),
                reqId=req_id,
                account=account,
                tag=tag,
                value=value,
                currency=currency,
            )
        )
    if mode != "no_end":
        app.append(frame("AccountSummaryEnd", 64, (1, 9001), reqId=9001))
    if mode == "duplicate_end":
        app.append(app[-1])
    if mode == "after_end":
        app.append(app[-2])
    blob = b"".join(app)
    for offset in range(0, len(blob), fragment):
        add("inbound", "raw_receive", blob[offset : offset + fragment])

    # Capture with the existing BUY callback source encoder, independent of the
    # diagnostic sink. Projection is intentionally bypassed for malformed cases.
    capture = _CaptureSession(sdk, SimpleNamespace(account=ACCOUNT), clock=lambda: 900)
    capture._project = lambda name, args: None
    wrapper = capture.wrapper()
    owner = SimpleNamespace(sdk=sdk)
    decoder = _WireBoundary._decoder_factory(owner, wrapper, version)
    for index, framed in enumerate(app, 1):
        body = framed[4:]
        if version >= 201:
            code, payload = int.from_bytes(body[:4], "big"), body[4:]
        else:
            raw_code, payload = body.split(b"\0", 1)
            code = int(raw_code)
        capture.packet_id, capture.message_id = index, code
        if code > 200:
            decoder.processProtoBuf(payload, code - 200)
        else:
            decoder.interpret(sdk.comm.read_fields(payload), code)
    return dict(
        sdk=sdk,
        records=tuple(records),
        captures=tuple(capture.captures),
        binding=binding,
        expected=binding,
        now=START + timedelta(seconds=2),
    )


@pytest.mark.parametrize("protobuf,version", [(True, 226), (False, 226), (False, 200)])
@pytest.mark.parametrize("fragment", [4096, 7])
def test_complete_native_replay_is_diagnostic_only(sdk, protobuf, version, fragment):
    evidence = fixture(sdk, protobuf=protobuf, version=version, fragment=fragment)
    result = analyze_cash_evidence(**evidence)
    assert result.status == "DIAGNOSTIC_READY"
    assert result.findings == ("CASH_FIELDS_OBSERVED_ONLY",)
    assert not result.missing_tags
    assert not result.execution_authorized and not result.funding_admitted
    assert not result.authenticated
    assert result.upstream_cause == "UPSTREAM_INDETERMINATE"
    for private in (ACCOUNT, "1234.50", "synthetic-session", "9001"):
        assert private not in result.to_json()
    with pytest.raises(TypeError):
        bool(result)
    for field in ("execution_authorized", "funding_admitted", "authenticated"):
        with pytest.raises(TypeError):
            replace(result, **{field: True})


@pytest.mark.parametrize("protobuf", [True, False])
def test_missing_settled_cash_shape_is_preserved_without_substitution(sdk, protobuf):
    result = analyze_cash_evidence(**fixture(sdk, protobuf=protobuf, missing=("SettledCash",)))
    assert result.status == "DIAGNOSTIC_READY"
    assert result.findings == ("REQUIRED_CASH_MISSING",)
    assert result.missing_tags == ("SettledCash",)
    assert result.upstream_cause == "UPSTREAM_INDETERMINATE"


@pytest.mark.parametrize(
    "mode",
    [
        "duplicate",
        "account",
        "currency",
        "request",
        "negative",
        "nonfinite",
        "duplicate_end",
        "after_end",
    ],
)
@pytest.mark.parametrize("protobuf", [True, False])
def test_cash_conflicts_block_usable_cash_conclusion(sdk, mode, protobuf):
    result = analyze_cash_evidence(**fixture(sdk, mode=mode, protobuf=protobuf))
    assert "CASH_SCOPE_OR_ORDER_CONFLICT" in result.findings
    assert "CASH_FIELDS_OBSERVED_ONLY" not in result.findings
    assert not result.execution_authorized


def test_missing_end_and_historical_age_are_independent_findings(sdk):
    evidence = fixture(sdk, mode="no_end", missing=("SettledCash",))
    evidence["now"] += timedelta(days=1)
    result = analyze_cash_evidence(**evidence)
    assert result.findings == (
        "EVIDENCE_STALE_OR_FUTURE",
        "REQUIRED_CASH_MISSING",
        "SUMMARY_END_MISSING",
    )


@pytest.mark.parametrize(
    "mutation",
    [
        "callback",
        "drop_callback",
        "reorder_callback",
        "truncated",
        "unknown_message",
        "request_tags",
        "client",
        "partial_write",
        "begin_missing",
        "write_duplicate",
        "generation",
        "session",
        "account",
        "timestamp",
        "sequence",
        "capture_time",
        "preloaded",
    ],
)
def test_untrusted_or_inconsistent_native_evidence_is_rejected(sdk, mutation):
    evidence = fixture(sdk)
    records, captures = list(evidence["records"]), list(evidence["captures"])
    if mutation == "callback":
        captures[-1] = replace(captures[-1], source=_encode(((9999,), {}), 65536))
    elif mutation == "drop_callback":
        captures.pop()
    elif mutation == "reorder_callback":
        captures[-1], captures[-2] = captures[-2], captures[-1]
    elif mutation == "truncated":
        records[-1] = replace(records[-1], data=records[-1].data[:-1])
    elif mutation == "unknown_message":
        records[-1] = replace(records[-1], data=records[-1].data + b"\0\0\0\4\0\0\3\xe7")
    elif mutation in {"request_tags", "client"}:
        index = 6 if mutation == "request_tags" else 4
        original = records[index]
        data = original.data.replace(b"SettledCash", b"MissingCash") if index == 6 else b"bad"
        records[index] = replace(original, data=data, written_bytes=len(data))
    elif mutation == "partial_write":
        records[6] = replace(records[6], written_bytes=1, complete=False)
    elif mutation == "begin_missing":
        records[5] = replace(records[5], operation="cancelPositions")
    elif mutation == "write_duplicate":
        records[6] = replace(records[6], operation="startApi")
    elif mutation == "generation":
        captures[0] = replace(captures[0], generation=2)
    elif mutation in {"session", "account"}:
        evidence["expected"] = replace(evidence["expected"], **{mutation: "different"})
    elif mutation == "timestamp":
        records[-1] = replace(records[-1], acquired_utc="2020-01-01T00:00:00+00:00")
    elif mutation == "sequence":
        records[-1] = replace(records[-1], sequence=999)
    elif mutation == "capture_time":
        captures[-1] = replace(captures[-1], received_ns=1001)
    elif mutation == "preloaded":
        # This retains matching native callbacks but acquisition precedes request completion.
        records.insert(5, records.pop())
        records = [replace(r, sequence=i, acquired_ns=i) for i, r in enumerate(records, 1)]
    evidence.update(records=tuple(records), captures=tuple(captures))
    result = analyze_cash_evidence(**evidence)
    if mutation == "preloaded":
        assert "CASH_SCOPE_OR_ORDER_CONFLICT" in result.findings
    else:
        assert result.status == "EVIDENCE_REJECTED"
        assert result.findings == ("NATIVE_EVIDENCE_INVALID",)
    assert not result.execution_authorized


def test_all_inbound_callbacks_must_match_not_only_cash(sdk):
    evidence = fixture(sdk)
    captures = list(evidence["captures"])
    next_valid = next(i for i, c in enumerate(captures) if c.name == "nextValidId")
    captures[next_valid] = replace(captures[next_valid], source=_encode(((999,), {}), 65536))
    evidence["captures"] = tuple(captures)
    assert analyze_cash_evidence(**evidence).status == "EVIDENCE_REJECTED"


def test_outbound_operation_labels_cannot_hide_an_order_message(sdk):
    evidence = fixture(sdk)
    records = list(evidence["records"])
    code = sdk.comm.make_msg_proto(203, b"synthetic-only")
    sequence = len(records) + 1
    records.extend(
        [
            WireRecord(sequence, "write_begin", "reqPositions", sequence, START.isoformat(), b""),
            WireRecord(
                sequence + 1,
                "outbound",
                "reqPositions",
                sequence + 1,
                START.isoformat(),
                code,
                len(code),
            ),
        ]
    )
    evidence["records"] = tuple(records)
    assert analyze_cash_evidence(**evidence).status == "EVIDENCE_REJECTED"


def test_callback_before_its_last_raw_fragment_is_rejected(sdk):
    evidence = fixture(sdk, fragment=7)
    evidence["captures"] = tuple(replace(c, received_ns=8) for c in evidence["captures"])
    assert analyze_cash_evidence(**evidence).status == "EVIDENCE_REJECTED"


def test_handshake_before_hello_write_completion_is_rejected(sdk):
    evidence = fixture(sdk)
    records = list(evidence["records"])
    records.insert(1, records.pop(2))
    evidence["records"] = tuple(
        replace(r, sequence=i, acquired_ns=i) for i, r in enumerate(records, 1)
    )
    assert analyze_cash_evidence(**evidence).status == "EVIDENCE_REJECTED"


@pytest.mark.parametrize(
    "elapsed_microseconds,expired",
    [(59_999_999, False), (60_000_000, True), (60_000_001, True)],
)
def test_receipt_freshness_matches_strict_financial_expiry(sdk, elapsed_microseconds, expired):
    evidence = fixture(sdk)
    evidence["now"] = START + timedelta(microseconds=elapsed_microseconds)
    result = analyze_cash_evidence(**evidence)
    assert ("EVIDENCE_STALE_OR_FUTURE" in result.findings) is expired
    assert ("CASH_FIELDS_OBSERVED_ONLY" in result.findings) is not expired
    assert not result.execution_authorized and not result.funding_admitted
