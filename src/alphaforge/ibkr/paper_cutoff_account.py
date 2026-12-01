"""Offline projection of an owner's selected, completed Paper AccountSummary capture."""

import hashlib
import json
import os
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from alphaforge.ibkr.activation_gate import _pairs
from alphaforge.ibkr.activation_io import _private_directory
from alphaforge.ibkr.callback_bridge import Capture, _arguments
from alphaforge.ibkr.cash_diagnostics import CashEvidenceBinding, _frames, analyze_cash_evidence
from alphaforge.ibkr.cash_readonly import PROFILE, REQUEST_ID, CashConfig
from alphaforge.ibkr.live_quote_probe import Endpoint, digest
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_TAGS, TAGS
from alphaforge.ibkr.paper_pilot_evidence import _money, _nanoseconds, _read_at, _timestamp
from alphaforge.ibkr.sdk_source import SOURCE_HASH
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.ibkr.wire_transport import WireRecord, WireTrace

# This reviewed historical producer predates the detailed ingress counters.
# See docs/IBKR_CASH_OMISSION_REPLAY_20261122.md.
_LEGACY_SOURCE = "cef2b32496f38cf795c8e0de6d52d7f648e7a5e169b9c0cc6f83e62f601982e7"


@dataclass(frozen=True, slots=True, repr=False)
class CutoffCash:
    account: str
    available_funds: Decimal
    total_cash_value: Decimal
    started_at: datetime
    completed_at: datetime
    started_ns: int
    completed_ns: int
    raw_sha256: str
    result_sha256: str
    source_sha256: str
    deployment_sha256: str
    intent_sha256: str
    approval_sha256: str
    scope_sha256: str
    cleanup_detail_available: bool
    client_id: int
    session: str
    generation: int


def read_cutoff_cash(sdk: SDKBindings, directory: Path, *, account: str) -> CutoffCash:
    """Use the pinned SDK. The caller independently binds the source, review and freshness."""
    require(directory == directory.resolve(strict=True), "cash_capture_redirected")
    fd = _private_directory(directory)
    try:
        intent_bytes = _read_at(fd, "intent.json", 131_072)
        approval_bytes = _read_at(fd, "approval.json", 131_072)
        raw_bytes = _read_at(fd, "raw.json", 16_777_216)
        result_bytes = _read_at(fd, "result.json", 131_072)
    finally:
        os.close(fd)
    raw = json.loads(raw_bytes, object_pairs_hook=_pairs)
    result = json.loads(result_bytes, object_pairs_hook=_pairs)
    require(
        raw["scope"]["profile"] == result["profile"] == PROFILE
        and result["status"] == "DIAGNOSTIC_READY"
        and result["collection"] == "COMPLETED"
        and result["paper_identity"] == "OPERATOR_ATTESTED_AND_CALLBACK_MATCHED"
        and raw["problems"] == result["problems"] == []
        and all(
            record[key] is True
            for record in (raw, result)
            for key in ("cleanup_complete", "cancel_write_completed", "transport_fenced")
        )
        and result["execution_authorized"] is result["funding_admitted"] is False
        and result["raw_sha256"] == digest(raw),
        "cash_capture_incomplete",
    )
    scope = json.loads(intent_bytes, object_pairs_hook=_pairs)
    approval = json.loads(approval_bytes, object_pairs_hook=_pairs)
    scope_hash = digest(scope)
    require(
        scope_hash == digest(raw["scope"]) == approval["scope_sha256"]
        and approval["paper_identity_and_data_ready"] == "OPERATOR_ATTESTED"
        and approval["execution_authorized"] is False
        and approval["tws_settings"] == scope["tws_settings"] == "UNCHANGED_NOT_READBACK"
        and all(
            re.fullmatch(r"[0-9a-f]{64}", scope[key])
            for key in ("source_sha256", "deployment_sha256")
        )
        and re.fullmatch(r"[0-9a-f]{32}", scope["lease_epoch"]),
        "cash_capture_consent",
    )
    detailed = _cleanup(raw, result, scope)
    lifecycle = [row["operation"] for row in raw["lifecycle"]]
    close = ["physical_close_attempt", "physical_close_confirmed"]
    require(
        lifecycle[:2] == ["connect_attempt", "connect_returned"]
        and len(lifecycle) >= 4
        and lifecycle[2:] == close * ((len(lifecycle) - 2) // 2)
        and all(row["complete"] is True for row in raw["lifecycle"]),
        "cash_capture_close",
    )
    cfg = scope["config"].copy()
    cfg["endpoint"] = Endpoint(**cfg["endpoint"])
    config = CashConfig(**cfg)
    config.validate()
    context = raw["binding"].copy()
    for field in ("started_at", "completed_at"):
        context[field] = _timestamp(context[field])
    binding = CashEvidenceBinding(**context)
    expected = replace(
        binding,
        account=account,
        client_id=config.client_id,
        session=scope["generation"],
        generation=1,
        request_id=REQUEST_ID,
    )
    require(
        config.account == account
        and _timestamp(approval["approved_at_utc"])
        <= binding.started_at
        < _timestamp(approval["approved_at_utc"]) + timedelta(seconds=30)
        and binding.completed_at <= _timestamp(result["finished_at_utc"])
        and scope["python_version"] == "3.12.16"
        and scope["protobuf_version"] == "7.36.2"
        and config.account_updates is scope.get("account_updates", False) is False
        and scope["execution_authorized"] is False
        and scope["sdk_source_sha256"] == SOURCE_HASH
        and scope["sdk_version"] == "1052.1"
        and scope["summary_request_id"] == REQUEST_ID
        and scope["tags"] == list(TAGS)
        and re.fullmatch(r"[0-9a-f]{32}", scope["generation"])
        and abs(
            _nanoseconds(binding.completed_at - binding.started_at)
            - (binding.completed_ns - binding.started_ns)
        )
        <= 1_000_000_000,
        "cash_capture_binding",
    )
    captures = tuple(
        Capture(**(row | {"source": bytes.fromhex(row["source"])})) for row in raw["callbacks"]
    )
    records = tuple(
        WireRecord(**(row | {"data": bytes.fromhex(row["data"])})) for row in raw["wire"]
    )
    utc, ns = binding.started_at, binding.started_ns
    for row in raw["lifecycle"]:
        at = _timestamp(row["acquired_utc"])
        mono = row["acquired_ns"]
        require(
            type(mono) is int
            and ns <= mono <= binding.completed_ns
            and utc <= at <= binding.completed_at
            and abs(_nanoseconds(at - binding.started_at) - (mono - binding.started_ns))
            <= 1_000_000_000,
            "cash_capture_lifecycle_time",
        )
        utc, ns = at, mono
    diagnostic = analyze_cash_evidence(
        sdk=sdk,
        records=records,
        captures=captures,
        binding=binding,
        expected=expected,
        now=binding.completed_at,
    )
    require(
        diagnostic.status == "DIAGNOSTIC_READY"
        and set(diagnostic.findings)
        <= {"BROKER_ERROR_OBSERVED", "REQUIRED_CASH_MISSING", "CASH_FIELDS_OBSERVED_ONLY"}
        and set(diagnostic.missing_tags).isdisjoint(FUNCTIONAL_TAGS)
        and json.loads(diagnostic.to_json()) == result["diagnostic"],
        "cash_capture_replay",
    )
    trace = WireTrace(lambda: 0, max_records=2048, max_bytes=1_048_576)
    trace.records.extend(records)
    require(trace.digest() == result["wire_sha256"], "cash_capture_wire_digest")
    require(
        raw["lifecycle"][1]["acquired_ns"] <= records[0].acquired_ns
        and records[-1].acquired_ns <= raw["lifecycle"][2]["acquired_ns"],
        "cash_capture_wire_lifecycle",
    )
    values, info = _summary_values(sdk, records, captures, binding.client_id)
    require(sorted(info) == result["information_codes"], "cash_capture_information")
    return CutoffCash(
        account,
        values["AvailableFunds"],
        values["TotalCashValue"],
        binding.started_at,
        binding.completed_at,
        binding.started_ns,
        binding.completed_ns,
        hashlib.sha256(raw_bytes).hexdigest(),
        hashlib.sha256(result_bytes).hexdigest(),
        scope["source_sha256"],
        scope["deployment_sha256"],
        hashlib.sha256(intent_bytes).hexdigest(),
        hashlib.sha256(approval_bytes).hexdigest(),
        scope_hash,
        detailed,
        binding.client_id,
        binding.session,
        binding.generation,
    )


def _cleanup(raw, result, scope):
    flags = {"socket_fenced", "reader_joined", "native_close_seen"}
    keys = flags | {"residual_ingress"}
    if not keys.intersection(raw) and not keys.intersection(result):
        require(
            scope["source_sha256"] == _LEGACY_SOURCE
            and "account_updates" not in scope
            and "account_updates" not in scope["config"],
            "cash_capture_missing_cleanup",
        )
        return False
    require(
        result.get("unsubscribe_acknowledged") is False
        and result.get("unsubscribe_write_completed") is False
        and keys <= raw.keys()
        and keys <= result.keys()
        and all(raw[k] is result[k] is True for k in flags),
        "cash_capture_cleanup",
    )
    remainder = {
        "queued_packets",
        "queued_bytes",
        "waiting_packets",
        "waiting_bytes",
        "buffered_bytes",
    }
    for data in (raw, result):
        ingress = data["residual_ingress"]
        require(
            isinstance(ingress, dict)
            and set(ingress)
            == remainder
            | {"rejection_reason", "high_water_packets", "high_water_bytes", "capacity_waits"}
            and ingress["rejection_reason"] is None
            and all(type(ingress[k]) is int and ingress[k] == 0 for k in remainder)
            and all(
                type(ingress[k]) is int and ingress[k] >= 0
                for k in ("high_water_packets", "high_water_bytes", "capacity_waits")
            ),
            "cash_capture_residual",
        )
    require(raw["residual_ingress"] == result["residual_ingress"], "cash_capture_residual")
    return True


def _summary_values(sdk, records, captures, client_id):
    writes = [r for r in records if r.direction == "outbound"]
    require(
        [r.operation for r in writes]
        == ["api_hello", "startApi", "reqAccountSummary", "cancelAccountSummary"],
        "cash_capture_operations",
    )
    packets = _frames(records)
    require(219 <= int(packets[0].data.split(b"\0", 1)[0]) <= 226, "cash_capture_server")
    requests = (
        ("startApi", "createStartApiRequestProto", 271, (client_id, "")),
        (
            "reqAccountSummary",
            "createAccountSummaryRequestProto",
            262,
            (REQUEST_ID, "All", ",".join(TAGS)),
        ),
    )
    for r, (name, builder, message_id, args) in zip(writes[1:3], requests, strict=True):
        payload = getattr(sdk.client, name).__globals__[builder](*args)
        require(
            r.data == sdk.comm.make_msg_proto(message_id, payload.SerializeToString()),
            "cash_capture_protobuf",
        )
    cancel = sdk.client.cancelAccountSummary.__globals__["createCancelAccountSummaryRequestProto"](
        REQUEST_ID
    )
    require(
        writes[-1].data == sdk.comm.make_msg_proto(263, cancel.SerializeToString()),
        "cash_capture_cancel",
    )
    request_begin = next(r for r in records if r.operation == "reqAccountSummary")
    for name in ("managedAccounts", "nextValidId"):
        rows = [c for c in captures if c.name == name]
        require(
            len(rows) == 1
            and writes[1].sequence < packets[rows[0].packet_id].first_record
            and packets[rows[0].packet_id].last_record < request_begin.sequence
            and rows[0].received_ns <= request_begin.acquired_ns,
            "cash_capture_handshake",
        )
        if name == "nextValidId":
            args, kwargs = _arguments(rows[0].source)
            require(
                not kwargs and len(args) == 1 and type(args[0]) is int and args[0] > 0,
                "cash_capture_handshake",
            )
    end = [c for c in captures if c.name == "accountSummaryEnd"]
    require(
        len(end) == 1
        and packets[end[0].packet_id].last_record
        < next(r.sequence for r in records if r.operation == "cancelAccountSummary")
        and captures[0].name == "connectAck"
        and captures[-1].name == "connectionClosed"
        and end[0].received_ns
        <= next(r.acquired_ns for r in records if r.operation == "cancelAccountSummary"),
        "cash_capture_end",
    )
    names = {"nextValidId", "managedAccounts", "accountSummary", "accountSummaryEnd", "error"}
    classic = {(c.packet_id, c.name) for c in captures}
    funds, info = {}, set()
    for c in captures:
        if c.name in {"connectAck", "connectionClosed"}:
            continue
        name = c.name.removesuffix("ProtoBuf")
        require(name in names and (c.packet_id, name) in classic, "cash_capture_callback")
        if c.name == "error":
            args, kwargs = _arguments(c.source)
            require(
                not kwargs and args[0] == -1 and args[2] in {2104, 2106, 2158},
                "cash_capture_broker_error",
            )
            info.add(args[2])
        if c.name == "accountSummary":
            args, _ = _arguments(c.source)
            if args[2] in FUNCTIONAL_TAGS:
                funds[args[2]] = _money(args[3])
    require(set(funds) == set(FUNCTIONAL_TAGS), "cash_capture_required_funds")
    return funds, info
