"""Offline replay of the sealed V1.0 SPY position failure on the official SDK."""

import re
from dataclasses import asdict
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import RuntimeBinding
from alphaforge.ibkr.paper_buy_presend_evidence import verified_acquisition_wire
from alphaforge.ibkr.paper_buy_runtime import _CaptureSession, _request_window
from alphaforge.ibkr.paper_sell import PREMISES, PROFILE, SellProposal
from alphaforge.ibkr.paper_sell_history import HISTORY
from alphaforge.ibkr.paper_sell_runtime import _SellCapture
from alphaforge.ibkr.wire import _WireBoundary
from alphaforge.paper.codec import dumps
from alphaforge.paper.models import utc

ORIGINAL_SOURCE = "2da0034e95181ce73ecdc87db3b86f7c2c00a1024dee352b00da2246a70ff4ad"


class _LegacyCapture(_SellCapture):
    def _project(self, name, args):
        if name == "error":
            require(args[0] == -1 and not args[4], "sell_legacy_unsolicited_error")
        super()._project(name, args)

    def _bootstrap_fields(self, name, source, cls):
        # First prove that V1.1 accepts exactly the scoped missing-primary shape.
        fields = super()._bootstrap_fields(name, source, cls)
        if name == "positionProtoBuf":
            require(self.expected_position_source is not None, "sell_expected_omission")
            return _CaptureSession._bootstrap_fields(name, source, cls)
        return fields


def verify_failure(sdk, header, entries, state, link, deployment, *, buy_at, as_of):
    content = header["proposal"]
    p = SellProposal(
        **{k: content[k] for k in ("account", "client_id", "session", "key", "limit", "fee_budget")}
    )
    p.validate(link)
    binding = RuntimeBinding(**header["binding"])
    binding.validate(p)
    require(
        type(binding.client_id) is int
        and all(
            re.fullmatch("[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", identity)
            for identity in (binding.lease_epoch, p.session, p.key)
        )
        and binding.source_sha256 == ORIGINAL_SOURCE
        and binding.deployment_sha256 == deployment
        and dumps(header)
        == dumps(
            {
                "profile": PROFILE,
                "proposal": asdict(p),
                "binding": asdict(binding),
                "buy_link": asdict(link),
                **HISTORY,
            }
        ),
        "sell_legacy_binding",
    )
    at = state["created_at"]
    utc(at)
    expected = {
        "orders": (),
        "created_at": at,
        "phase": "CLAIMED",
        "status": "NOT_SENT",
        "transmission": "NOT_SENT",
        "approval_consumed": False,
        "reserved_shares": 1,
        "reserved_fees": p.fee_budget,
        "broker_acknowledged": False,
        "retry_authorized": False,
    }
    require(dumps(state) == dumps(expected), "sell_legacy_checkpoint")
    require(tuple(k for k, _ in entries) == ("START", "BROKER"), "sell_legacy_journal")
    start, end = (value for _, value in entries)
    consent = start["at"]
    utc(consent)
    require(
        dumps(start) == dumps({"at": consent, "premises": PREMISES, "reserved": start["reserved"]})
        and type(start["reserved"]) is Decimal
        and start["reserved"] == 0
        and buy_at <= consent <= at < consent + timedelta(seconds=60),
        "sell_legacy_start",
    )
    require(
        set(end) == {"stage", "exception_type", "problems", "wire", "callbacks"}
        and end["stage"] == "acquisition"
        and end["exception_type"] == "BuyStopped"
        and end["problems"]
        == ("buy_receive_validation_failed", "wire_pending_ingress_at_close", "capture_failed"),
        "sell_legacy_teardown",
    )
    wire, callbacks = end["wire"], end["callbacks"]
    packets, writes, version, last_ns, last_at = verified_acquisition_wire(
        sdk, p, wire, callbacks, at, tags=("AvailableFunds",)
    )
    require(
        version == 226
        and len(wire) == 21
        and len(callbacks) == 27
        and len(packets) == 14
        and writes["reqPositions"][0].completed_record == 11
        and callbacks[-2]["name"] == "positionProtoBuf",
        "sell_legacy_inventory",
    )
    # The failed reader left one complete empty protobuf PositionEnd in the same read.
    pos, residual = packets[-2:]
    require(
        residual.data == (262).to_bytes(4, "big")
        and pos.data[:4] == (261).to_bytes(4, "big")
        and pos.first_record
        == pos.last_record
        == residual.first_record
        == residual.last_record
        == 21
        and len(pos.data) + 4 == 77
        and len(bytes.fromhex(wire[-1]["data"])) == 85,
        "sell_legacy_residual",
    )
    first = wire[0]
    # The negotiated handshake is complete before startApi begins. The bounded
    # connect uses the same clock as the physical trace. Compare both clocks
    # at the last handshake read, before the negotiated session takes over.
    handshake_end = writes["startApi"][0].begin_record - 2
    handshake = wire[handshake_end]
    market_request = wire[writes["reqMktData"][0].completed_record - 1]
    require(
        handshake["acquired_ns"] - first["acquired_ns"] < 2_000_000_000
        and datetime.fromisoformat(handshake["acquired_utc"])
        - datetime.fromisoformat(first["acquired_utc"])
        < timedelta(seconds=2),
        "sell_legacy_connect_deadline",
    )
    capture = _LegacyCapture(sdk, p)
    stamps = [row["received_ns"] for row in callbacks]
    require(
        all(type(t) is int for t in stamps)
        and stamps == sorted(stamps)
        and 0 <= stamps[-1] - last_ns <= 60_000_000_000
        and max(last_ns, stamps[-2]) - first["acquired_ns"] < 55_000_000_000
        and stamps[-2] - market_request["acquired_ns"] < 15_000_000_000
        and last_at < consent + timedelta(seconds=55)
        and last_at + timedelta(microseconds=(stamps[-1] - last_ns + 999) // 1000) <= as_of,
        "sell_legacy_clocks",
    )
    capture.clock = iter(stamps).__next__
    capture.receive("connectAck", (), {})
    receipts = {name: receipt for name, (receipt, _) in writes.items()}
    require(
        stamps[0] >= wire[receipts["startApi"].completed_record - 1]["acquired_ns"],
        "sell_legacy_ack",
    )
    replay = SimpleNamespace(
        sdk=sdk,
        negotiated_version=version,
        _decoding=False,
        connection=SimpleNamespace(writes=receipts),
    )
    replay._message = lambda packet: _WireBoundary._message(replay, packet)
    replay._client = SimpleNamespace(
        decoder=_WireBoundary._decoder_factory(replay, capture.wrapper(), version)
    )
    summary_packets = [
        packet for packet in packets if replay._message(packet)[0] in (63, 64, 263, 264)
    ]
    require(
        len(summary_packets) == 2
        and all(
            19 <= packet.first_record <= packet.last_record <= 20 for packet in summary_packets
        ),
        "sell_legacy_summary_window",
    )
    initialized = False
    for packet in packets[:-1]:
        capture.packet_id += 1
        code = capture.message_id = replay._message(packet)[0]
        # Pre-send responses to the bounded acquisition plus farm notifications.
        # Position is admitted only at the documented failure packet.
        message = code - 200 if code > 200 else code
        require(
            (code == 261 and packet is pos)
            or message in {1, 2, 4, 9, 10, 15, 45, 46, 52, 53, 57, 58, 63, 64, 81},
            "sell_legacy_unexpected_ingress",
        )
        _request_window(replay, capture, packet)
        index = len(capture.captures)
        if packet is pos:
            require(
                capture.accounts == p.account
                and capture.next_id
                and "summary" in capture.ends
                and set(capture.summaries) == {"AvailableFunds"},
                "sell_legacy_incomplete",
            )
            try:
                _WireBoundary.decode(replay, packet)
            except ValueError as error:
                require(
                    error.args == ("bootstrap_missing_field",)
                    and capture.expected_position_source
                    and capture.failed,
                    "sell_legacy_failure",
                )
            else:
                raise ValueError("sell_missing_legacy_failure")
        else:
            _WireBoundary.decode(replay, packet)
            require(capture.pending is None, "sell_legacy_callback_pair")
            capture.message_id = None
        observed = capture.captures[index:]
        require(
            observed
            and all(c.received_ns >= wire[packet.last_record - 1]["acquired_ns"] for c in observed),
            "sell_legacy_callback_window",
        )
        if not initialized:
            require(
                observed[-1].received_ns
                <= wire[receipts["reqAccountSummary"].begin_record - 1]["acquired_ns"],
                "sell_legacy_initialization",
            )
            initialized = capture.accounts is not None and capture.next_id is not None
        else:
            require(
                observed[0].received_ns
                >= wire[receipts["reqMktData"].completed_record - 1]["acquired_ns"],
                "sell_legacy_acquisition_window",
            )
    capture.receive("connectionClosed", (), {})
    actual = tuple(asdict(c) | {"source": c.source.hex()} for c in capture.captures)
    require(dumps(actual) == dumps(callbacks), "sell_legacy_callback_correspondence")
    return p
