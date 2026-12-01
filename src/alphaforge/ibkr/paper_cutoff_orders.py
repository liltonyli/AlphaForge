"""Project an empty, API-visible open-order response from a retained T0 wire capture."""

import hashlib
import inspect
import json
from dataclasses import dataclass
from datetime import datetime

from alphaforge.ibkr.activation_gate import _pairs
from alphaforge.ibkr.active_order_observer import HELLO, QUERY, ObserverScope
from alphaforge.ibkr.bootstrap import PAIRS, ProtobufEvidence, bootstrap_fields, bootstrap_types
from alphaforge.ibkr.cash_diagnostics import _frames
from alphaforge.ibkr.observations import integer, require
from alphaforge.ibkr.paper_pilot_evidence import _hex, _nanoseconds, _shape, _timestamp, _zero
from alphaforge.ibkr.sdk_source import SOURCE_HASH
from alphaforge.ibkr.wire import SDKBindings
from alphaforge.ibkr.wire_transport import WireRecord


@dataclass(frozen=True, slots=True, repr=False)
class ScopedOrders:
    account: str
    client_id: int
    source_sha256: str
    raw_sha256: str
    started_at: datetime
    started_ns: int
    query_started_at: datetime
    query_started_ns: int
    completed_at: datetime
    completed_ns: int
    working_count: int = 0
    grade: str = "UNVERIFIED"


def _wire(rows):
    require(type(rows) is list and 0 < len(rows) <= 2048, "cutoff_orders_wire_size")
    records = []
    timestamps = []
    total = 0
    for sequence, row in enumerate(rows, 1):
        _shape(
            row, "sequence direction operation acquired_ns acquired_utc data written_bytes complete"
        )
        require(
            type(row["sequence"]) is int
            and row["sequence"] == sequence
            and type(row["acquired_ns"]) is int
            and row["acquired_ns"] >= 0
            and row["complete"] is True
            and type(row["data"]) is str
            and len(row["data"]) <= 8192,
            "cutoff_orders_wire_record",
        )
        data = bytes.fromhex(row["data"])
        require(data.hex() == row["data"], "cutoff_orders_wire_hex")
        record = WireRecord(**(row | {"data": data}))
        at = _timestamp(record.acquired_utc)
        if records:
            ns = record.acquired_ns - records[0].acquired_ns
            require(
                record.acquired_ns >= records[-1].acquired_ns
                and at >= timestamps[-1]
                and ns < 5_000_000_000
                and abs(ns - _nanoseconds(at - timestamps[0])) <= 1_000_000_000,
                "cutoff_orders_clock",
            )
        if record.direction == "inbound":
            require(
                record.operation == "raw_receive" and data and record.written_bytes is None,
                "cutoff_orders_receive",
            )
        total += len(data)
        require(total <= 1_048_576, "cutoff_orders_wire_size")
        records.append(record)
        timestamps.append(at)
    return tuple(records), timestamps


def read_scoped_orders(
    raw: bytes, *, sdk: SDKBindings, account: str, source_sha256: str
) -> ScopedOrders:
    """The caller binds the capture source and actual observation interval to its review.

    T0's timestamps are local acquisition times. Its wire does not certify the login,
    boot UUID, other channels, or events that were never delivered to this request.
    """
    require(type(raw) is bytes and 0 < len(raw) <= 4_194_304, "cutoff_orders_size")
    source = json.loads(raw, object_pairs_hook=_pairs)
    _shape(
        source,
        "schema provider account client_id source_sha256 sdk_source_sha256 server_version "
        "query clock query_started_at query_completed_at query_write_record query_end_record "
        "OBSERVED_ACTIVE_ORDERS ACCOUNT_WIDE_ORDER_COVERAGE wire",
    )
    scope = ObserverScope(account, source["client_id"])
    version = source["server_version"]
    require(
        source["schema"] == "alphaforge-t0-wire-v1"
        and source["provider"] == "IBKR Paper TWS"
        and source["account"] == account
        and source["source_sha256"] == _hex(source_sha256)
        and source["sdk_source_sha256"] == SOURCE_HASH
        and source["query"] == QUERY
        and type(version) is int
        and 219 <= version <= 226
        and source["clock"] == "LOCAL_UTC_AND_MONOTONIC_NS"
        and source["ACCOUNT_WIDE_ORDER_COVERAGE"] == "UNVERIFIED",
        "cutoff_orders_source",
    )
    _zero(source["OBSERVED_ACTIVE_ORDERS"])
    records, times = _wire(source["wire"])
    writes = [r for r in records if r.direction != "inbound"]
    require(len(writes) == 6, "cutoff_orders_writes")
    start_type = (
        inspect.signature(sdk.client.startApiProtoBuf).parameters["startApiRequestProto"].annotation
    )
    start = start_type(clientId=scope.client_id).SerializeToString(deterministic=True)
    expected = (
        ("api_hello", HELLO),
        ("startApi", sdk.comm.make_msg_proto(271, start)),
        (QUERY, sdk.comm.make_msg_proto(216, b"")),
    )
    for (operation, data), begin, end in zip(expected, writes[::2], writes[1::2], strict=True):
        require(
            begin.direction == "write_begin"
            and begin.operation == operation
            and not begin.data
            and begin.written_bytes is None
            and end.direction == "outbound"
            and end.sequence == begin.sequence + 1
            and end.operation == operation
            and end.data == data
            and type(end.written_bytes) is int
            and end.written_bytes == len(data),
            "cutoff_orders_write",
        )
    packets = _frames(records)
    hello, *messages = packets
    handshake = hello.data.split(b"\0")
    require(
        writes[0].sequence == 1
        and writes[1].sequence < hello.first_record <= hello.last_record < writes[2].sequence
        and len(handshake) == 3
        and handshake[0] == str(version).encode("ascii")
        and 0 < len(handshake[1]) <= 128
        and not handshake[2],
        "cutoff_orders_handshake",
    )
    begin, end = writes[-2:]
    names = {
        PAIRS[n][0]: n
        for n in (
            "managedAccountsProtoBuf",
            "nextValidIdProtoBuf",
            "errorProtoBuf",
            "openOrdersEndProtoBuf",
        )
    }
    types = bootstrap_types(sdk.wrapper, snapshot=True)
    managed = finished = False
    next_id = None
    for packet in messages:
        require(
            not finished and len(packet.data) >= 4 and packet.first_record > writes[3].sequence,
            "cutoff_orders_response_order",
        )
        after_query = packet.first_record > end.sequence
        require(
            packet.last_record < begin.sequence or after_query,
            "cutoff_orders_crossed_query",
        )
        if after_query:
            require(managed and next_id is not None, "cutoff_orders_bootstrap")
        code, payload = int.from_bytes(packet.data[:4], "big"), packet.data[4:]
        require(code in names, "cutoff_orders_nonempty_or_unknown")
        name = names[code]
        cls = types[name]
        fields = bootstrap_fields(
            name, ProtobufEvidence(f"{cls.__module__}.{cls.__name__}", payload), cls
        )
        require(
            cls.FromString(payload).SerializeToString(deterministic=True) == payload,
            "cutoff_orders_payload",
        )
        if code == 253:
            require(after_query, "cutoff_orders_response_order")
            finished = True
        elif code == 204:
            require(
                fields["reqId"] == -1
                and fields["errorCode"] in {2104, 2106, 2158}
                and fields["advancedOrderRejectJson"] == "",
                "cutoff_orders_broker_error",
            )
        elif code == 215:
            require(fields["accountsList"] == account, "cutoff_orders_account")
            managed = True
        else:
            value = fields["orderId"]
            integer(value, 1)
            require(next_id in {None, value}, "cutoff_orders_next_id")
            next_id = value
    require(
        finished
        and messages[-1].last_record == len(records)
        and type(source["query_write_record"]) is int
        and source["query_write_record"] == end.sequence
        and type(source["query_end_record"]) is int
        and source["query_end_record"] == len(records)
        and source["query_started_at"] == begin.acquired_utc
        and source["query_completed_at"] == records[-1].acquired_utc,
        "cutoff_orders_end",
    )
    return ScopedOrders(
        account,
        scope.client_id,
        source_sha256,
        hashlib.sha256(raw).hexdigest(),
        times[0],
        records[0].acquired_ns,
        times[begin.sequence - 1],
        begin.acquired_ns,
        times[-1],
        records[-1].acquired_ns,
    )
