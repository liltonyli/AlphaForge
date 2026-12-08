"""Offline, deliberately narrow replay of a legacy pre-send acquisition failure.

The trusted caller supplies the pinned SDK. No client connects, reader starts,
transport is constructed, or missing callback is invented during replay.
"""

import inspect
from dataclasses import asdict
from datetime import datetime, timedelta
from types import SimpleNamespace

from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy_financial import TAGS, BuyProposal
from alphaforge.ibkr.paper_buy_runtime import _CaptureSession, _request_window, _sdk_order
from alphaforge.ibkr.wire import SDKBindings, _bound, _WireBoundary
from alphaforge.ibkr.wire_transport import Packet, WriteReceipt
from alphaforge.paper.codec import dumps
from alphaforge.paper.models import utc


def proposal_from_content(content: dict) -> BuyProposal:
    proposal = BuyProposal(**(content | {"contract": NativeContract(**content["contract"])}))
    proposal.validate()
    return proposal


def _expected_writes(
    sdk: SDKBindings, proposal: BuyProposal, version: int, *, tags=TAGS
) -> dict[str, bytes]:
    """Run official encoders into a memory sink; never instantiate a transport."""
    frames = []

    def capture(_client, message_id, payload):
        frames.append(sdk.comm.make_msg(message_id, version >= 201, payload))

    def capture_proto(_client, message_id, payload):
        frames.append(sdk.comm.make_msg_proto(message_id, payload))

    methods = {
        name: _bound(method) for name, method in inspect.getmembers(sdk.client, inspect.isfunction)
    }
    methods.update(
        isConnected=lambda _: True,
        sendMsg=capture,
        sendMsgProtoBuf=capture_proto,
        logRequest=lambda *_args, **_kwargs: None,
    )
    client = type("PresendMemoryEncoder", (sdk.client,), methods)(sdk.wrapper())
    require(client.conn is None, "presend_encoder_transport")
    client.serverVersion_ = version
    client.clientId = proposal.client_id
    contract, _ = _sdk_order(proposal, 1)
    result = {"api_hello": b"API\0" + sdk.comm.make_initial_msg("v100..226")}
    for name, args in (
        ("startApi", ()),
        ("reqAccountSummary", (9001, "All", ",".join(tags))),
        ("reqPositions", ()),
        ("reqAllOpenOrders", ()),
        ("reqContractDetails", (9002, contract)),
        ("reqMktData", (9003, contract, "", False, False, [])),
    ):
        before = len(frames)
        getattr(client, name)(*args)
        require(len(frames) == before + 1, "presend_encoder_frame")
        result[name] = frames[-1]
    return result


def verify_legacy_failure(header: dict, entries: tuple, sdk: SDKBindings) -> datetime:
    """Require complete v1 final capture, exact writes and SDK callback replay.

    Return the retained last wire UTC time. It is a local acquisition timestamp,
    not an independently authenticated clock or proof of Broker history.
    """
    require(len(entries) == 1, "presend_journal_scope")
    kind, evidence = entries[0]
    require(
        kind == "BROKER"
        and set(evidence) == {"problems", "capture_failed", "callbacks", "wire", "_state_changes"}
        and evidence["problems"] == ("buy_receive_validation_failed",)
        and evidence["capture_failed"] is True,
        "presend_failure_scope",
    )
    proposal = proposal_from_content(header["proposal"])
    wire, callbacks = evidence["wire"], evidence["callbacks"]
    packets, writes, version, previous_ns, previous_utc = verified_acquisition_wire(
        sdk, proposal, wire, callbacks, header["initial_state"]["created_at"], tags=TAGS
    )

    times = iter(c["received_ns"] for c in callbacks)
    # Constructor consumes one clock sample; callbacks consume their exact retained samples.
    capture = _CaptureSession(sdk, proposal, clock=lambda: 0)
    capture.clock = lambda: next(times)
    capture.receive("connectAck", (), {})
    # The pinned SDK completes startApi before invoking connectAck.
    require(
        capture.captures[-1].received_ns
        >= wire[writes["startApi"][0].completed_record - 1]["acquired_ns"],
        "presend_callback_before_packet",
    )
    decoder_owner = SimpleNamespace(sdk=sdk)
    decoder = _WireBoundary._decoder_factory(decoder_owner, capture.wrapper(), version)
    replay = SimpleNamespace(
        sdk=sdk,
        negotiated_version=version,
        _decoding=False,
        _client=SimpleNamespace(decoder=decoder),
        connection=SimpleNamespace(writes={name: value[0] for name, value in writes.items()}),
    )
    replay._message = lambda packet: _WireBoundary._message(replay, packet)
    failed = False
    initialized = False
    for packet in packets:
        require(not failed, "presend_unconsumed_ingress")
        capture.packet_id += 1
        capture.message_id = replay._message(packet)[0]
        require(
            capture.message_id not in {3, 5, 11, 55, 59, 203, 205, 211, 255, 259},
            "presend_order_or_fill",
        )
        _request_window(replay, capture, packet)
        before = len(capture.captures)
        try:
            _WireBoundary.decode(replay, packet)
        except ValueError as error:
            require(error.args == ("buy_summary_end",), "presend_replay_failure")
            failed = True
        require(
            all(
                callback.received_ns >= wire[packet.last_record - 1]["acquired_ns"]
                for callback in capture.captures[before:]
            ),
            "presend_callback_before_packet",
        )
        if not initialized:
            require(
                all(
                    callback.received_ns
                    <= wire[writes["reqAccountSummary"][0].begin_record - 1]["acquired_ns"]
                    for callback in capture.captures[before:]
                ),
                "presend_initialization_window",
            )
            initialized = capture.accounts is not None and capture.next_id is not None
        else:
            require(
                all(
                    callback.received_ns
                    >= wire[writes["reqMktData"][0].completed_record - 1]["acquired_ns"]
                    for callback in capture.captures[before:]
                ),
                "presend_acquisition_window",
            )
        if not failed:
            require(capture.pending is None, "presend_callback_pair")
            capture.message_id = None
    require(
        initialized and failed and capture.failed and "SettledCash" not in capture.summaries,
        "presend_missing_cash_failure",
    )
    require(
        not capture.positions and not capture.open_orders and not capture.sent, "presend_activity"
    )
    capture.receive("connectionClosed", (), {})
    replayed = tuple(asdict(c) | {"source": c.source.hex()} for c in capture.captures)
    require(dumps(replayed) == dumps(callbacks), "presend_callback_correspondence")
    require(all(type(c["received_ns"]) is int for c in callbacks), "presend_callback_clock")
    require(
        all(
            a["received_ns"] <= b["received_ns"]
            for a, b in zip(callbacks, callbacks[1:], strict=False)
        ),
        "presend_callback_clock",
    )
    elapsed_ns = callbacks[-1]["received_ns"] - previous_ns
    require(0 <= elapsed_ns <= 60_000_000_000, "presend_teardown_clock")
    return previous_utc + timedelta(microseconds=(elapsed_ns + 999) // 1000)


def verified_acquisition_wire(
    sdk, proposal, wire, callbacks, created_at, *, tags, final_writes=None
):
    """Reassemble every physical read and compare every outbound byte to the official encoder."""
    require(type(wire) is tuple and 1 <= len(wire) <= 2048, "presend_wire_bound")
    require(type(callbacks) is tuple and 3 <= len(callbacks) <= 512, "presend_callback_bound")
    require(sum(len(row["data"]) for row in wire) <= 2_097_152, "presend_wire_bound")
    require(sum(len(row["source"]) for row in callbacks) <= 8_000_000, "presend_callback_bound")
    require(callbacks[0]["name"] == "connectAck", "presend_connect_callback")
    require(callbacks[-1]["name"] == "connectionClosed", "presend_close_callback")
    require(sum(c["name"] == "connectionClosed" for c in callbacks) == 1, "presend_close_callback")

    packets, buffer, segments = [], b"", []
    writes, pending = {}, None
    previous_ns, previous_utc = -1, created_at
    for sequence, record in enumerate(wire, 1):
        require(
            set(record)
            == {
                "sequence",
                "direction",
                "operation",
                "acquired_ns",
                "acquired_utc",
                "data",
                "written_bytes",
                "complete",
            }
            and type(record["sequence"]) is int
            and record["sequence"] == sequence
            and record["complete"] is True,
            "presend_wire_record",
        )
        ns = record["acquired_ns"]
        at = datetime.fromisoformat(record["acquired_utc"])
        utc(at)
        require(
            type(ns) is int
            and ns >= 0
            and ns >= previous_ns
            and at >= previous_utc
            and at.isoformat() == record["acquired_utc"],
            "presend_wire_clock",
        )
        previous_ns, previous_utc = ns, at
        data = bytes.fromhex(record["data"])
        require(data.hex() == record["data"], "presend_wire_encoding")
        operation, direction = record["operation"], record["direction"]
        if direction == "write_begin":
            require(
                pending is None and not data and record["written_bytes"] is None,
                "presend_write_begin",
            )
            require(operation not in writes, "presend_duplicate_write")
            pending = operation, sequence
        elif direction == "outbound":
            require(pending is not None and pending[0] == operation, "presend_unpaired_write")
            require(
                type(record["written_bytes"]) is int and record["written_bytes"] == len(data) > 0,
                "presend_partial_write",
            )
            writes[operation] = (WriteReceipt(pending[1], sequence), data)
            pending = None
        else:
            require(
                direction == "inbound"
                and operation == "raw_receive"
                and record["written_bytes"] is None
                and 0 < len(data) <= 4096
                and pending is None,
                "presend_wire_direction",
            )
            buffer += data
            segments.extend([sequence] * len(data))
            while len(buffer) >= 4:
                length = int.from_bytes(buffer[:4], "big")
                require(0 < length <= 65_536, "presend_frame_bound")
                if len(buffer) < length + 4:
                    break
                packets.append(Packet(buffer[4 : length + 4], segments[0], segments[length + 3]))
                buffer, segments = buffer[length + 4 :], segments[length + 4 :]
    require(not buffer and pending is None and packets, "presend_incomplete_wire")
    handshake = packets.pop(0)
    fields = handshake.data.split(b"\0")
    require(
        len(fields) == 3
        and fields[-1] == b""
        and fields[0].isdigit()
        and 0 < len(fields[1]) <= 128,
        "presend_handshake",
    )
    version = int(fields[0])
    require(219 <= version <= 226, "presend_server_version")
    expected = _expected_writes(sdk, proposal, version, tags=tags)
    if final_writes is not None:
        expected.update(final_writes)
    require(tuple(writes) == tuple(expected), "presend_write_inventory")
    require(
        all(writes[name][1] == value for name, value in expected.items()), "presend_write_bytes"
    )
    require(
        writes["api_hello"][0].completed_record < handshake.first_record
        and handshake.last_record < writes["startApi"][0].begin_record,
        "presend_handshake_order",
    )

    return packets, writes, version, previous_ns, previous_utc
