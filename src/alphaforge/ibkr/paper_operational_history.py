"""Read-only SDK replay of the first BUY before admitting its retained reservations."""

from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from types import SimpleNamespace

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import QuoteObservation, digest
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE, FUNCTIONAL_TAGS
from alphaforge.ibkr.paper_buy_presend_evidence import (
    proposal_from_content,
    verified_acquisition_wire,
    verify_legacy_failure,
)
from alphaforge.ibkr.paper_buy_runtime import _CaptureSession, _request_window, _sdk_order
from alphaforge.ibkr.paper_sell import SellProposal
from alphaforge.ibkr.paper_sell_postfill import _verify_acquisition_writes
from alphaforge.ibkr.paper_sell_runtime import _SellCapture
from alphaforge.ibkr.wire import _WireBoundary
from alphaforge.paper.codec import dumps


def verify_buy(sdk, header, entries, state):
    from ibapi.client_utils import (
        createCancelAccountSummaryRequestProto,
        createCancelMarketDataProto,
        createCancelPositionsRequestProto,
    )

    require(
        [k for k, _ in entries] == ["BROKER"] + ["RECOVERY"] * 8
        and [e["event"] for _, e in entries[1:]]
        == ["close_local_presend", "successor_start"] + ["successor_core"] * 6,
        "legacy_buy_lifecycle",
    )
    through = verify_legacy_failure(header, entries[:1], sdk)
    require(through <= state["resolution"]["closed_at"], "legacy_buy_retirement")
    original = {k: v for k, v in entries[0][1].items() if k != "_state_changes"}
    require(
        entries[0][1]["_state_changes"]
        == dict(status="CONFLICT", broker_acknowledged=False, evidence=(digest(original),)),
        "legacy_buy_first_evidence",
    )
    core = [e["payload"] for _, e in entries[3:]]
    admission, prepared, declared, returned, final, native = core
    shapes = (
        {"admission_callbacks"},
        {"review", "approval"},
        {"event", "review"},
        {"event"},
        {"callbacks", "wire", "capture_failed", "problems"},
        {"native", "problems"},
    )
    require(
        [e["kind"] for _, e in entries[3:]] == ["BROKER", "PREPARED"] + ["BROKER"] * 4
        and all(
            set(row) == shape | {"_state_changes"} for row, shape in zip(core, shapes, strict=True)
        )
        and declared["event"] == "send_declaration"
        and returned["event"] == "socket_returned"
        and not native["problems"]
        and native["native"] == "NO_CONFIRMED_PERMID",
        "legacy_buy_core_events",
    )
    review = prepared["review"]
    evidence = ()
    for row in (admission, final, native):
        evidence += (digest({k: v for k, v in row.items() if k != "_state_changes"}),)
        require(
            row["_state_changes"]
            == dict(evidence=evidence, broker_acknowledged=False, status="UNKNOWN"),
            "legacy_buy_evidence_projection",
        )
    require(
        prepared["_state_changes"] == {"order_id": review["order_id"]}
        and declared["_state_changes"]
        == dict(approval_consumed=True, status="UNKNOWN", transmission="POTENTIALLY_SENT")
        and returned["_state_changes"] == {},
        "legacy_buy_state_changes",
    )
    p = proposal_from_content(review["proposal"])
    oid = review["order_id"]
    wire, callbacks = final["wire"], final["callbacks"]
    # The consumed issuer canceled all three subscriptions, then sent one order.
    # Its journal retained no incoming bytes after that acquisition prefix.
    tail = wire[-8:]
    expected = {}
    for name, code, msg in (
        ("cancelAccountSummary", 263, createCancelAccountSummaryRequestProto(9001)),
        ("cancelPositions", 264, createCancelPositionsRequestProto()),
        ("cancelMktData", 202, createCancelMarketDataProto(9003)),
    ):
        expected[name] = sdk.comm.make_msg_proto(code, msg.SerializeToString())
    encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
    expected["placeOrder"] = sdk.comm.make_msg_proto(
        203, encode(oid, *_sdk_order(p, oid)).SerializeToString()
    )
    _verify_acquisition_writes(tail, expected)
    require(
        len(tail) == 8
        and all(r["sequence"] == i for i, r in enumerate(wire, 1))
        and all(
            a["acquired_ns"] <= b["acquired_ns"]
            and datetime.fromisoformat(a["acquired_utc"])
            <= datetime.fromisoformat(b["acquired_utc"])
            for a, b in zip(wire, wire[1:], strict=False)
        ),
        "legacy_buy_wire_order",
    )
    initial = state["successor_attempt"]["header"]["initial_state"]
    capture = _CaptureSession(sdk, p, clock=lambda: 0, financial_profile=FUNCTIONAL_PROFILE)
    sampled = admission["admission_callbacks"]
    snapshot = _replay_snapshot(
        sdk,
        capture,
        wire[:-8],
        callbacks,
        initial["created_at"],
        FUNCTIONAL_TAGS,
        sample_length=len(sampled),
        close=True,
    )
    _verify_buy_review(
        review,
        prepared["approval"],
        p,
        snapshot,
        initial["created_at"],
        datetime.fromisoformat(wire[-1]["acquired_utc"]),
    )
    require(
        sampled
        and sampled == callbacks[: len(sampled)]
        and capture.next_id == oid
        and not capture.positions
        and not capture.open_orders
        and not capture.perm_id
        and not capture.statuses,
        "legacy_buy_native_conflict",
    )


@decimal_math
def _verify_buy_review(review, approval, p, snapshot, created, written):
    funds, prices, source = snapshot
    quote = QuoteObservation(**review["quote"])
    approved_at = approval["approved_at"]
    quote.validate(p, approved_at)
    financial = review["financial"]
    capacity = min(p.maximum_risk, Decimal(2000), *funds.values()).quantize(
        Decimal(".01"), rounding=ROUND_FLOOR
    )
    debit = (p.limit + p.fee_budget).quantize(Decimal(".01"), rounding=ROUND_CEILING)
    require(
        quote.source_sha256 == source
        and prices == {1: quote.bid, 2: quote.ask}
        and review["native_funds"] == tuple((tag, "USD", funds[tag]) for tag in FUNCTIONAL_TAGS)
        and created <= quote.observed_at <= approved_at <= written < approval["expires_at"]
        and approval["expires_at"]
        <= min(
            approved_at + timedelta(seconds=15),
            quote.observed_at + timedelta(seconds=30),
            financial["expires_at"],
        )
        and financial["outcome"] == "ELIGIBLE_UNDER_FUNCTIONAL_PAPER_PREMISES"
        and financial["retained_reservations"] == 0
        and financial["observed_capacity"] == capacity
        and financial["planned_debit"] == debit <= capacity
        and review["d2_proof"] == review["d4_proof"] == "INDETERMINATE",
        "legacy_buy_approved_snapshot",
    )


def verify_sell_snapshot(sdk, entries):
    claim, _, admission, prepared = [event["payload"] for _, event in entries[3:7]]
    content = claim["proposal"]
    p = SellProposal(
        **{k: content[k] for k in ("account", "client_id", "session", "key", "limit", "fee_budget")}
    )
    capture = _SellCapture(sdk, p)
    wire = admission["wire"]
    # The two canceled subscriptions are checked byte-for-byte by the post-fill verifier.
    require(
        len(wire) >= 4
        and [r["operation"] for r in wire[-4:]]
        == ["cancelMktData"] * 2 + ["cancelAccountSummary"] * 2,
        "legacy_sell_cancellations",
    )
    # The retained closure belongs to a later packet. Use its real lifecycle event only
    # for the wire validator's completeness check. Replay the pre-order prefix separately.
    final = entries[-2][1]["payload"]
    callbacks = admission["callbacks"] + (final["callbacks"][-1],)
    review = prepared["review"]
    _, _, source = _replay_snapshot(
        sdk,
        capture,
        wire[:-4],
        callbacks,
        entries[4][1]["payload"]["at"],
        ("AvailableFunds",),
        sample_length=len(admission["callbacks"]),
        close=False,
    )
    snap = review["snapshot"]
    require(
        snap["source_sha256"] == source
        and capture.next_id == review["order_id"]
        and capture.positions == [1]
        and not capture.open_orders
        and capture.summaries["AvailableFunds"] == snap["available_funds"]
        and capture.prices == {1: snap["bid"], 2: snap["ask"]},
        "legacy_sell_snapshot",
    )


def _replay_snapshot(sdk, capture, wire, callbacks, start, tags, *, sample_length, close):
    packets, writes, version, _, _ = verified_acquisition_wire(
        sdk, capture.proposal, wire, callbacks, start, tags=tags
    )
    require(version == 226, "legacy_sdk_version")
    capture.clock = iter(c["received_ns"] for c in callbacks).__next__
    capture.receive("connectAck", (), {})
    replay = SimpleNamespace(
        sdk=sdk,
        negotiated_version=version,
        _decoding=False,
        connection=SimpleNamespace(writes={name: r[0] for name, r in writes.items()}),
    )
    replay._message = lambda packet: _WireBoundary._message(replay, packet)
    replay._client = SimpleNamespace(
        decoder=_WireBoundary._decoder_factory(replay, capture.wrapper(), version)
    )
    snapshot = None
    for packet in packets:
        capture.packet_id += 1
        capture.message_id = replay._message(packet)[0]
        _request_window(replay, capture, packet)
        before = len(capture.captures)
        _WireBoundary.decode(replay, packet)
        require(
            capture.pending is None
            and len(capture.captures) > before
            and all(
                c.received_ns >= wire[packet.last_record - 1]["acquired_ns"]
                for c in capture.captures[before:]
            ),
            "legacy_packet_projection",
        )
        capture.message_id = None
        if len(capture.captures) == sample_length:
            require(capture.ready() and not capture.open_orders, "incomplete_historical_snapshot")
            snapshot = capture.summaries.copy(), capture.prices.copy(), capture.source_hash()
    require(snapshot is not None, "missing_historical_snapshot")
    if close:
        capture.receive("connectionClosed", (), {})
    replayed = tuple(asdict(c) | {"source": c.source.hex()} for c in capture.captures)
    require(
        dumps(replayed) == dumps(callbacks if close else callbacks[:-1]) and capture.ready(),
        "legacy_snapshot_projection",
    )
    return snapshot
