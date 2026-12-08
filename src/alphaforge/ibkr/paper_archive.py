"""Version-one evidence stored inside the register DONE row. No transport or source DB I/O."""

import base64
import hashlib
import struct
from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.execution_evidence import Provenance, SourceKind
from alphaforge.ibkr.native_persistence import (
    NativeEvidenceJournal,
    NativeReceipt,
    _receipt_data,
    native_source_sha256,
)
from alphaforge.ibkr.native_reconciliation import _project
from alphaforge.ibkr.paper_buy import RuntimeBinding, digest
from alphaforge.ibkr.paper_buy_presend_evidence import (
    proposal_from_content,
    verified_acquisition_wire,
)
from alphaforge.ibkr.paper_buy_runtime import (
    BUY_LIMITS,
    _native_captures,
    _native_registration,
    _request_window,
    _sdk_limit_order,
)
from alphaforge.ibkr.paper_execution_register import CAP, OPERATIONAL
from alphaforge.ibkr.paper_sell import _order_write
from alphaforge.ibkr.paper_sell_history import read_snapshot
from alphaforge.ibkr.sdk_source import archive_sdk
from alphaforge.paper.codec import dumps

# Base64 plus the small DONE envelope fits the existing 16M character journal codec.
IMAGE_LIMIT = 11_000_000
PREFIX = struct.Struct(">III")


def pack_snapshot(attempt: bytes, native: bytes, declaration: bytes) -> dict:
    sizes = (len(attempt), len(native), len(declaration))
    o.require(sum(sizes) + PREFIX.size <= IMAGE_LIMIT, "archive_size")
    body = PREFIX.pack(*sizes) + attempt + native + declaration
    return dict(
        snapshot_version=1,
        snapshot_length=len(body),
        snapshot_sha256=hashlib.sha256(body).hexdigest(),
        snapshot=base64.b64encode(body).decode("ascii"),
    )


def _unpack(event, originals):
    length, text = event["snapshot_length"], event["snapshot"]
    o.require(
        type(event["snapshot_version"]) is int
        and event["snapshot_version"] == 1
        and type(length) is int
        and PREFIX.size < length <= IMAGE_LIMIT
        and type(text) is str
        and len(text) == 4 * ((length + 2) // 3),
        "archive_format",
    )
    body = base64.b64decode(text, validate=True)
    o.require(
        len(body) == length
        and base64.b64encode(body).decode("ascii") == text
        and hashlib.sha256(body).hexdigest() == event["snapshot_sha256"],
        "archive_digest",
    )
    attempt_size, native_size, declaration_size = PREFIX.unpack_from(body)
    o.require(
        PREFIX.size + attempt_size + native_size + declaration_size == length
        and min(attempt_size, native_size) >= 100
        and 0 < declaration_size <= 4096,
        "archive_lengths",
    )
    start = PREFIX.size
    native_start = start + attempt_size
    images = body[start:native_start], body[native_start : native_start + native_size]
    declaration = body[-declaration_size:]
    if originals is not None:
        o.require((*images, declaration) == originals, "archive_writer_revision")
    for image in images:
        page = int.from_bytes(image[16:18], "big")
        o.require(
            len(image) == (65536 if page == 1 else page) * int.from_bytes(image[28:32], "big"),
            "archive_sqlite_length",
        )
    return read_snapshot(images[0]), read_snapshot(images[1]), declaration


def _replay_wire(sdk, proposal, side, state, prepared, admission, closed, packet_events, created):
    from ibapi.client_utils import (
        createCancelAccountSummaryRequestProto,
        createCancelMarketDataProto,
    )

    from alphaforge.ibkr.paper_execution import (
        _BuyCapture,
        _encoded_order,
        _RegisteredBoundary,
        _RegisteredSellCapture,
    )

    review, approval = prepared["review"], prepared["approval"]
    oid = review["order_id"]
    payload = _encoded_order(sdk, (oid, *_sdk_limit_order(proposal, oid, side.name)))
    o.require(payload.hex() == review["order_payload_hex"], "archive_order")
    frame = sdk.comm.make_msg_proto(203, payload)
    wire, callbacks = closed["wire"], closed["callbacks"]
    receipt = _order_write(wire, frame)
    o.require(
        receipt
        and receipt["complete"]
        and closed["finished"] is True
        and not closed["problems"]
        and closed["reader_joined"] is True
        and closed["socket_fenced"] is True,
        "archive_write",
    )
    final_writes = {
        "cancelMktData": sdk.comm.make_msg_proto(
            202, createCancelMarketDataProto(9003).SerializeToString()
        ),
        "cancelAccountSummary": sdk.comm.make_msg_proto(
            263, createCancelAccountSummaryRequestProto(9001).SerializeToString()
        ),
        "placeOrder": frame,
    }
    capture = (
        _BuyCapture(sdk, proposal) if side is Side.BUY else _RegisteredSellCapture(sdk, proposal)
    )
    packets, writes, version, _, _ = verified_acquisition_wire(
        sdk, proposal, wire, callbacks, created, tags=capture.tags, final_writes=final_writes
    )
    sent = writes["placeOrder"][0]
    start = datetime.fromisoformat(wire[sent.begin_record - 1]["acquired_utc"])
    o.require(
        approval["approved_at"]
        <= start
        < approval["expires_at"]
        <= min(review["expires_at"], approval["approved_at"] + timedelta(seconds=10)),
        "archive_approval",
    )
    if review["profile"] == OPERATIONAL:
        write_ns = wire[sent.begin_record - 1]["acquired_ns"]
        o.require(
            type(prepared["accepted_ns"]) is int
            and type(prepared["expires_ns"]) is int
            and prepared["accepted_ns"] <= write_ns < prepared["expires_ns"],
            "archive_approval_clock",
        )
    sources = {k: admission[k] for k in ("callbacks", "wire")}
    o.require(
        digest(sources) == review["admission_sources_sha256"]
        and wire[: len(sources["wire"])] == sources["wire"]
        and callbacks[: len(sources["callbacks"])] == sources["callbacks"],
        "archive_admission",
    )
    wire_cut = len(sources["wire"])
    admission_end = next((p for p in reversed(packets) if p.first_record <= wire_cut), None)
    o.require(
        admission_end is not None and admission_end.last_record <= wire_cut < sent.begin_record,
        "archive_admission_cutoff",
    )
    # Replay the registered decoder and capture without creating a connection.
    capture.clock = iter(c["received_ns"] for c in callbacks).__next__
    capture.approved_payload = payload
    capture.used_perms = {r["perm_id"] for r in state["history"] if "perm_id" in r}
    capture.used_execs = {e for r in state["history"] for e in r.get("exec_ids", ())}
    capture.receive("connectAck", (), {})
    decoder = _RegisteredBoundary.__new__(_RegisteredBoundary)
    decoder.sdk, decoder.capture, decoder.negotiated_version, decoder._decoding = (
        sdk,
        capture,
        version,
        False,
    )
    decoder.connection = SimpleNamespace(writes={name: pair[0] for name, pair in writes.items()})
    decoder._client = SimpleNamespace(decoder=decoder._decoder_factory(capture.wrapper(), version))
    retained = []
    decoder.slot = SimpleNamespace(
        state={"approval_consumed": False}, commit=lambda _, ev: retained.append(ev)
    )
    for packet in packets:
        capture.sent = packet.first_record > sent.completed_record
        decoder.slot.state["approval_consumed"] = capture.sent
        capture.packet_id += 1
        capture.message_id = decoder._message(packet)[0]
        _request_window(decoder, capture, packet)
        decoder.decode(packet)
        o.require(capture.pending is None, "archive_callback_pair")
        if packet is admission_end:
            # summaryEnd proves all requested USD tags for the proposal account were received.
            approved = review.get("native_summary")
            o.require(
                len(capture.captures) == len(sources["callbacks"])
                and "summary" in capture.ends
                and type(approved) is dict
                and all(type(value) is Decimal for value in approved.values())
                and approved == capture.summaries,
                "archive_admission_summary",
            )
        capture.message_id = None
    capture.receive("connectionClosed", (), {})
    observed = tuple(asdict(c) | {"source": c.source.hex()} for c in capture.captures)
    o.require(
        dumps(observed) == dumps(callbacks)
        and tuple(retained) == packet_events
        and capture.next_id == oid
        and not capture.failed
        and capture.last_status
        and capture.last_status[1:4] == ("Filled", Decimal(1), Decimal(0)),
        "archive_callbacks",
    )
    return capture


@decimal_math
def verify_snapshot(root, register, state, event, sdk, *, originals=None):
    attempt, native, declaration = _unpack(event, originals)
    header, entries, checkpoint, _ = attempt
    active = state["active"]
    declared = {k: active[k] for k in ("session", "order_id", "review_sha256")}
    claim = {
        k: v for k, v in active.items() if k not in ("status", "order_id", "review_sha256")
    } | {"phase": "CLAIMED"}
    o.require(
        declaration == dumps(declared).encode("ascii")
        and event["session"] == active["session"]
        and header["claim"] == claim
        and header["profile"] == register["profile"],
        "archive_claim",
    )
    start, admission, prepared, send, *packets, closed, evidence = entries
    o.require(
        (start[0], admission[0], prepared[0], send[0], closed[0], evidence[0])
        == ("START", "BROKER", "PREPARED", "BROKER", "BROKER", "BROKER")
        and (admission[1]["event"], send[1]["event"], closed[1]["event"])
        == ("admission_sources", "send_declaration", "closed")
        and all(k == "BROKER" and e["event"] == "native_packet" for k, e in packets),
        "archive_lifecycle",
    )
    review, approval, evidence = prepared[1]["review"], prepared[1]["approval"], evidence[1]
    p = proposal_from_content(review["proposal"])
    side = Side(active["side"])
    runtime = RuntimeBinding(**header["binding"])
    runtime.validate(p)
    consent = start[1]["consent"]
    o.require(
        all(review[k] == v for k, v in consent.items())
        and consent["binding"] == header["binding"]
        and consent["retained_cash"] == state["retained"]
        and consent["retained_shares"] == register["opening_share_holds"]
        and (consent["side"], consent["profile"]) == (side.name, register["profile"])
        and (
            p.account,
            p.client_id,
            p.session,
            p.key,
            p.limit,
            p.fee_budget,
            p.quantity,
            p.maximum_risk,
        )
        == (
            register["account"],
            register["client_id"],
            active["session"],
            active["key"],
            active["limit"],
            active["fee_budget"],
            1,
            CAP,
        )
        and review["order_id"] == active["order_id"]
        and digest(review)
        == active["review_sha256"]
        == approval["content_sha256"]
        == send[1]["approved_review"],
        "archive_review",
    )
    if register["profile"] == OPERATIONAL:
        o.require(
            runtime.source_sha256 == register["source_sha256"]
            and runtime.deployment_sha256 == register["deployment_sha256"]
            and consent["current_claim"] == claim,
            "archive_deployment",
        )
    created = checkpoint["created_at"]
    expected_checkpoint = dict(
        orders=(),
        created_at=created,
        phase="DECLARED",
        status="FILLED_OBSERVED",
        transmission="POTENTIALLY_SENT",
        approval_consumed=True,
        reserved_cash=active["cash_hold"] - p.fee_budget,
        reserved_shares=active["share_hold"],
        reserved_fees=p.fee_budget,
        broker_acknowledged=True,
        retry_authorized=False,
    )
    o.require(
        dumps(checkpoint) == dumps(expected_checkpoint)
        and created
        <= start[1]["at"]
        <= evidence["native_binding"]["acquisition_started_at"]
        <= datetime.fromisoformat(closed[1]["wire"][0]["acquired_utc"])
        <= approval["approved_at"]
        and datetime.fromisoformat(closed[1]["wire"][-1]["acquired_utc"])
        <= evidence["evaluated_at"]
        and evidence["financial_breach"] is False
        and evidence["lifecycle"] == {"status": "FILLED_OBSERVED", "broker_acknowledged": True},
        "archive_checkpoint",
    )
    with archive_sdk(sdk) as verified:
        capture = _replay_wire(
            verified,
            p,
            side,
            state,
            prepared[1],
            admission[1],
            closed[1],
            tuple(e for _, e in packets),
            created,
        )
        identity = o.NativeOrderIdentity(
            p.account,
            p.client_id,
            capture.next_id,
            capture.perm_id,
            p.contract.con_id,
            p.contract.symbol,
        )
        binding = _native_registration(
            root / p.session,
            p,
            side,
            identity,
            runtime.lease_epoch,
            evidence["native_binding"]["acquisition_started_at"],
            created,
        )
        policy = o.Policy(p.account, 1, 9001, (p.client_id,), native_orders=(identity,))
        o.require(
            dumps(evidence["native_binding"])
            == dumps(
                asdict(binding) | {"prepared": binding.prepared, "reservation": binding.reservation}
            ),
            "archive_native_binding",
        )
        now = evidence["evaluated_at"]
        recovery = NativeEvidenceJournal.replay_sealed(
            binding, policy, BUY_LIMITS, verified.wrapper, native[:3], now
        )
        report = _project(binding, recovery, now, None, BUY_LIMITS, verified.wrapper)
        ((_, receipt),) = native[1]
        o.require(recovery.native is not None, "archive_native_receipt")
        original = Provenance(
            1,
            "native-1",
            SourceKind.BROKER_OBSERVED
            if register["profile"] == OPERATIONAL
            else SourceKind.SYNTHETIC,
            binding.owner,
            "owned-wire",
            evidence["native_source_sha256"],
            "1052.1",
            binding.acquisition_started_at,
            now,
            now + timedelta(seconds=30),
        )
        expected_receipt = _receipt_data(NativeReceipt(1, original, recovery.native), now)
        o.require(
            dumps(receipt) == dumps(expected_receipt)
            and native_source_sha256(recovery.native) == evidence["native_source_sha256"]
            and recovery.native.observation.captures == _native_captures(capture, side is Side.SELL)
            and report.to_json() == evidence["reconciliation"]
            and not recovery.quarantine
            and report.observed_quantity == 1
            and report.missing_fees == report.orphan_fees == 0
            and report.associated_fees > 0
            and report.observed_fee_total is not None
            and report.observed_fee_total <= p.fee_budget
            and not capture.execution_conflict(report),
            "archive_native_receipt",
        )
        fills = report.native.observation.snapshot.executions
        o.require(
            event["perm_id"] == capture.perm_id
            and event["exec_ids"] == tuple(x.execId for x in fills)
            and all(
                (
                    Decimal(str(x.price)) <= p.limit
                    if side is Side.BUY
                    else Decimal(str(x.price)) >= p.limit
                )
                for x in fills
            ),
            "archive_fills",
        )
