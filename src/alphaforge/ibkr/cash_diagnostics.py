"""Offline native cash diagnostics; supplied evidence is never acquisition authority.

Accept immutable in-memory evidence only. No file, Slot, lease, client, socket,
CashObservation, approval or execution capability is constructed here.
"""

import inspect
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from alphaforge.ibkr.callback_bridge import Capture, _arguments, _encode
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy_financial import TAGS
from alphaforge.ibkr.wire import SDKBindings, _WireBoundary
from alphaforge.ibkr.wire_transport import Packet, WireRecord


@dataclass(frozen=True, slots=True, repr=False)
class CashEvidenceBinding:
    """Caller-supplied provenance to compare with independently selected scope.

    Equality detects local mismatches; it cannot authenticate caller-created data.
    Monotonic times belong to the retained process, never the analyzing process.
    """

    account: str
    client_id: int
    session: str
    generation: int
    started_ns: int
    completed_ns: int
    started_at: datetime
    completed_at: datetime
    request_id: int = 9001


@dataclass(frozen=True, slots=True)
class CashDiagnosticReport:
    status: str
    findings: tuple[str, ...]
    missing_tags: tuple[str, ...] = ()

    @property
    def upstream_cause(self) -> str:
        return "UPSTREAM_INDETERMINATE"

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def funding_admitted(self) -> bool:
        return False

    @property
    def authenticated(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("cash diagnostics are not authorization")

    def to_json(self) -> str:
        return json.dumps(
            {
                "schema_version": 1,
                "status": self.status,
                "findings": self.findings,
                "missing_tags": self.missing_tags,
                "upstream_cause": self.upstream_cause,
                "execution_authorized": False,
                "funding_admitted": False,
                "authenticated": False,
            },
            sort_keys=True,
        )


class _ReplayDecoder:
    """Reuse the owned quiet official decoder, without initializing a transport."""

    _message = _WireBoundary._message
    decode = _WireBoundary.decode

    def __init__(self, sdk: SDKBindings, wrapper: object, version: int) -> None:
        self.sdk = sdk
        self.negotiated_version = version
        self._decoding = False
        self._client = SimpleNamespace(
            decoder=_WireBoundary._decoder_factory(self, wrapper, version)
        )


class _Callbacks:
    def __init__(self, sdk: SDKBindings) -> None:
        self.rows: list[tuple[int, int, str, bytes]] = []
        self.packet_id = 0
        self.message_id = 0
        self.total = 0

        def forward(name):
            return lambda _, *args, **kwargs: self.receive(name, args, kwargs)

        methods = {
            name: forward(name)
            for name, method in inspect.getmembers(sdk.wrapper, inspect.isfunction)
            if not name.startswith("_")
        }
        methods["__init__"] = lambda _: None
        methods["_native_classic_fields"] = lambda _, message_id, fields, version: self.receive(
            "nativeClassicFields", (version, fields), {}
        )
        self.wrapper = type("OfflineCashCallbacks", (sdk.wrapper,), methods)()

    def receive(self, name: str, args: tuple, kwargs: dict) -> None:
        source = _encode((args, kwargs), 262_144, native=True)
        self.total += len(source)
        require(len(self.rows) < 512 and self.total <= 4_000_000, "replay_bound")
        self.rows.append((self.packet_id, self.message_id, name, source))


def _frames(records: tuple[WireRecord, ...]) -> tuple[Packet, ...]:
    """Reconstruct every inbound frame, preserving earliest raw-receive order."""
    buffer = bytearray()
    marks: list[int] = []
    packets = []
    for record in records:
        if record.direction != "inbound":
            continue
        require(record.operation == "raw_receive", "inbound_operation")
        buffer.extend(record.data)
        marks.extend([record.sequence] * len(record.data))
        while len(buffer) >= 4:
            size = int.from_bytes(buffer[:4], "big")
            require(0 < size <= 65_536, "frame_length")
            if len(buffer) < size + 4:
                break
            packets.append(Packet(bytes(buffer[4 : size + 4]), marks[0], marks[size + 3]))
            del buffer[: size + 4]
            del marks[: size + 4]
            require(len(packets) <= 512, "packet_bound")
    require(not buffer and bool(packets), "incomplete_frames")
    return tuple(packets)


def _validate_context(binding: CashEvidenceBinding, expected: CashEvidenceBinding) -> None:
    require(
        type(binding) is CashEvidenceBinding
        and type(expected) is CashEvidenceBinding
        and binding == expected,
        "binding",
    )
    require(
        type(binding.account) is str
        and binding.account.startswith(("DU", "DUR"))
        and binding.account.isalnum()
        and len(binding.account) <= 32
        and type(binding.session) is str
        and 0 < len(binding.session) <= 64,
        "binding",
    )
    for value in (binding.client_id, binding.generation, binding.request_id):
        require(type(value) is int and 0 < value < 2**31, "binding")
    require(
        type(binding.started_ns) is int
        and type(binding.completed_ns) is int
        and 0 <= binding.started_ns <= binding.completed_ns,
        "binding",
    )
    for value in (binding.started_at, binding.completed_at):
        require(type(value) is datetime and value.tzinfo is UTC, "binding")
    require(binding.started_at <= binding.completed_at, "binding")


def _validate_records(
    records: tuple[WireRecord, ...], binding: CashEvidenceBinding, *, account_updates: bool = False
) -> dict:
    require(type(records) is tuple and 0 < len(records) <= 2048, "wire_bound")
    total, previous = 0, binding.started_ns
    begun, writes = {}, {}
    allowed = {
        "api_hello",
        "startApi",
        "reqAccountSummary",
        "reqPositions",
        "reqAllOpenOrders",
        "reqContractDetails",
        "reqMktData",
        "cancelMktData",
        "cancelAccountSummary",
        "cancelPositions",
    }
    if account_updates:
        allowed = {"api_hello", "startApi", "reqAccountUpdates", "unsubscribeAccountUpdates"}
    for number, record in enumerate(records, 1):
        require(
            type(record) is WireRecord
            and type(record.sequence) is int
            and record.sequence == number,
            "wire_sequence",
        )
        require(
            type(record.acquired_ns) is int
            and previous <= record.acquired_ns <= binding.completed_ns
            and type(record.data) is bytes
            and record.complete is True,
            "wire_metadata",
        )
        previous = record.acquired_ns
        acquired = datetime.fromisoformat(record.acquired_utc)
        require(
            acquired.tzinfo is not None
            and acquired.utcoffset().total_seconds() == 0
            and binding.started_at <= acquired <= binding.completed_at,
            "wire_time",
        )
        total += len(record.data)
        require(total <= 1_048_576, "wire_bound")
        if record.direction == "write_begin":
            require(record.operation in allowed and record.operation not in begun, "write_begin")
            require(record.data == b"" and record.written_bytes is None, "write_begin")
            begun[record.operation] = record.sequence
        elif record.direction == "outbound":
            require(
                record.operation in begun
                and record.operation not in writes
                and type(record.written_bytes) is int
                and record.written_bytes == len(record.data)
                and bool(record.data),
                "incomplete_write",
            )
            writes[record.operation] = record
        elif record.direction == "inbound":
            require(record.written_bytes is None and 0 < len(record.data) <= 4096, "inbound")
        else:
            # BUY's WireTrace contains I/O only, not arbitrary lifecycle records.
            require(False, "wire_direction")
    require(set(begun) == set(writes), "incomplete_write")
    request = "reqAccountUpdates" if account_updates else "reqAccountSummary"
    require({"api_hello", "startApi", request} <= set(writes), "missing_request")
    return writes


def _requests(sdk: SDKBindings, version: int, writes: dict, binding: CashEvidenceBinding) -> None:
    hello, start, summary = (writes[n] for n in ("api_hello", "startApi", "reqAccountSummary"))
    require(hello.sequence < start.sequence < summary.sequence, "request_order")
    require(hello.data == b"API\0" + sdk.comm.make_initial_msg("v100..226"), "hello")
    codes = {
        "startApi": 71,
        "reqAccountSummary": 62,
        "reqPositions": 61,
        "reqAllOpenOrders": 16,
        "reqContractDetails": 9,
        "reqMktData": 1,
        "cancelMktData": 2,
        "cancelAccountSummary": 63,
        "cancelPositions": 64,
    }
    for operation, record in writes.items():
        if operation == "api_hello":
            continue
        require(
            len(record.data) >= 5
            and int.from_bytes(record.data[:4], "big") == len(record.data) - 4,
            "outbound_frame",
        )
        body = record.data[4:]
        if version >= 201:
            require(len(body) >= 4, "outbound_message")
            message_id = int.from_bytes(body[:4], "big")
        else:
            head, separator, _ = body.partition(b"\0")
            require(bool(separator) and head.isdigit(), "outbound_message")
            message_id = int(head)
        require(message_id in {codes[operation], codes[operation] + 200}, "outbound_operation")
    for record, method, builder, code, args, classic in (
        (
            start,
            "startApi",
            "createStartApiRequestProto",
            71,
            (binding.client_id, ""),
            f"2\0{binding.client_id}\0\0",
        ),
        (
            summary,
            "reqAccountSummary",
            "createAccountSummaryRequestProto",
            62,
            (binding.request_id, "All", ",".join(TAGS)),
            f"1\0{binding.request_id}\0All\0{','.join(TAGS)}\0",
        ),
    ):
        proto = getattr(sdk.client, method).__globals__[builder](*args).SerializeToString()
        expected = {
            sdk.comm.make_msg_proto(code + 200, proto),
            sdk.comm.make_msg(code, version >= 201, classic),
        }
        require(record.data in expected, "request_parameters")


def _replay(
    sdk: SDKBindings,
    packets: tuple[Packet, ...],
    captures: tuple[Capture, ...],
    binding: CashEvidenceBinding,
    writes: dict,
    records: tuple[WireRecord, ...],
    *,
    account_updates: bool = False,
) -> tuple[list[tuple[int, int, str, bytes]], dict[int, Packet]]:
    handshake = packets[0].data.split(b"\0")
    require(
        len(handshake) == 3
        and handshake[-1] == b""
        and handshake[0].isdigit()
        and 0 < len(handshake[1]) <= 128,
        "handshake",
    )
    version = int(handshake[0])
    require(sdk.minimum_version <= version <= sdk.maximum_version, "server_version")
    require(
        packets[0].first_record > writes["api_hello"].sequence
        and packets[0].last_record < writes["startApi"].sequence,
        "handshake_window",
    )
    if account_updates:
        from alphaforge.ibkr.account_updates_diagnostics import _updates_requests

        _updates_requests(sdk, version, writes, binding)
    else:
        _requests(sdk, version, writes, binding)
    sink = _Callbacks(sdk)
    decoder = _ReplayDecoder(sdk, sink.wrapper, version)
    packet_map = {}
    for index, packet in enumerate(packets[1:], 1):
        message_id, _ = decoder._message(packet)
        table = (
            decoder._client.decoder.msgId2handleInfoProtoBuf
            if message_id > 200
            else decoder._client.decoder.msgId2handleInfo
        )
        require((message_id - 200 if message_id > 200 else message_id) in table, "unknown_message")
        sink.packet_id, sink.message_id = index, message_id
        packet_map[index] = packet
        before = len(sink.rows)
        decoder.decode(packet)
        require(len(sink.rows) > before, "undecoded_packet")
    require(type(captures) is tuple and len(captures) <= 512, "capture_bound")
    retained = []
    lifecycle: set[str] = set()
    previous, total = binding.started_ns, 0
    for number, capture in enumerate(captures, 1):
        require(
            type(capture) is Capture
            and type(capture.sequence) is int
            and type(capture.generation) is int
            and capture.sequence == number
            and capture.generation == binding.generation
            and capture.problem is None
            and type(capture.received_ns) is int
            and previous <= capture.received_ns <= binding.completed_ns
            and type(capture.source) is bytes,
            "capture_metadata",
        )
        previous = capture.received_ns
        total += len(capture.source)
        require(total <= 4_000_000, "capture_bound")
        if capture.name in {"connectAck", "connectionClosed"}:
            require(
                capture.name not in lifecycle
                and _arguments(capture.source) == ((), {})
                and (capture.name != "connectAck" or not retained),
                "lifecycle_callback",
            )
            lifecycle.add(capture.name)
            continue
        require(
            "connectionClosed" not in lifecycle
            and type(capture.packet_id) is int
            and type(capture.message_id) is int
            and capture.packet_id in packet_map,
            "capture_packet",
        )
        packet = packet_map[capture.packet_id]
        # A decoder callback cannot predate its complete retained raw packet.
        require(capture.received_ns >= records[packet.last_record - 1].acquired_ns, "capture_time")
        retained.append((capture.packet_id, capture.message_id, capture.name, capture.source))
    require(retained == sink.rows, "callback_mismatch")
    return sink.rows, packet_map


def analyze_cash_evidence(
    *,
    sdk: SDKBindings,
    records: tuple[WireRecord, ...],
    captures: tuple[Capture, ...],
    binding: CashEvidenceBinding,
    expected: CashEvidenceBinding,
    now: datetime,
) -> CashDiagnosticReport:
    """Replay all supplied bytes and return only fixed, redacted conclusions.

    SDKBindings must come from the existing integrity-pinned stage_sdk context.
    Callers own protected-copy acquisition and independent binding selection.
    This API neither opens evidence paths nor authenticates local provenance.
    """
    try:
        _validate_context(binding, expected)
        require(type(now) is datetime and now.tzinfo is UTC, "analysis_time")
        writes = _validate_records(records, binding)
        packets = _frames(records)
        rows, packet_map = _replay(sdk, packets, captures, binding, writes, records)
    except Exception:
        return CashDiagnosticReport("EVIDENCE_REJECTED", ("NATIVE_EVIDENCE_INVALID",))

    findings: set[str] = set()
    values: dict[str, Decimal] = {}
    ended = False
    accounts = 0
    for packet_id, _, name, source in rows:
        try:
            args, kwargs = _arguments(source)
            if name == "managedAccounts":
                require(
                    args == (binding.account,)
                    and not kwargs
                    and packet_map[packet_id].first_record > writes["startApi"].sequence,
                    "account",
                )
                accounts += 1
            if name not in {"accountSummary", "accountSummaryEnd"}:
                if name == "error":
                    findings.add("BROKER_ERROR_OBSERVED")
                continue
            require(
                packet_map[packet_id].first_record > writes["reqAccountSummary"].sequence,
                "request_window",
            )
            require(not kwargs and not ended, "summary_order")
            if name == "accountSummaryEnd":
                require(args == (binding.request_id,), "summary_end")
                ended = True
                continue
            req_id, account, tag, value, currency = args
            require(
                req_id == binding.request_id
                and account == binding.account
                and tag in TAGS
                and tag not in values
                and currency == "USD",
                "summary_scope",
            )
            require(type(value) is str, "amount_type")
            number = Decimal(value)
            require(number.is_finite() and number >= 0, "amount")
            values[tag] = number
        except Exception:
            findings.add("CASH_SCOPE_OR_ORDER_CONFLICT")
    if accounts != 1:
        findings.add("ACCOUNT_BINDING_CONFLICT")
    if not ended:
        findings.add("SUMMARY_END_MISSING")
    missing = tuple(tag for tag in TAGS if tag not in values)
    if missing:
        findings.add("REQUIRED_CASH_MISSING")
    age = (now - binding.started_at).total_seconds()
    if (
        not 0 <= age < 60
        or now < binding.completed_at
        or binding.completed_ns - binding.started_ns > 60_000_000_000
    ):
        findings.add("EVIDENCE_STALE_OR_FUTURE")
    if not findings:
        findings.add("CASH_FIELDS_OBSERVED_ONLY")
    return CashDiagnosticReport("DIAGNOSTIC_READY", tuple(sorted(findings)), missing)
