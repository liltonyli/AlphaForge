"""Default-inert Paper wire substrate; explicit operator gates own activation.

Uses official SDK connect/reader/encoders/decoder, with owned bounded I/O.
This raw adapter has no public activation flag or environment switch.
Supplied Python SDK classes are trusted; this is not an OS security sandbox.
"""

import inspect
from collections import deque
from collections.abc import Callable
from contextlib import suppress
from copy import copy
from dataclasses import dataclass
from threading import Condition, Event, RLock
from time import monotonic_ns
from types import FunctionType, MethodType, SimpleNamespace
from typing import Literal

from alphaforge.ibkr.bootstrap import PAIRS
from alphaforge.ibkr.collector import CollectorConfig, CollectorReport
from alphaforge.ibkr.observations import ObservationError, require
from alphaforge.ibkr.runtime import Dispatch, ReadOnlyRuntimeAdapter
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_boundary import OfflineSDKBoundary
from alphaforge.ibkr.wire_transport import (
    FramedConnection,
    Packet,
    WireTrace,
    _Activation,
)


class _QuietLogger:
    def __getattr__(self, name: str) -> Callable:
        return lambda *args, **kwargs: None


def _bound(function: Callable, **overrides: object) -> Callable:
    """Keep official bytecode; substitute local factories/log sink, not globals."""
    result = FunctionType(
        function.__code__,
        {**function.__globals__, "logger": _QuietLogger(), **overrides},
        function.__name__,
        function.__defaults__,
        function.__closure__,
    )
    result.__kwdefaults__ = function.__kwdefaults__
    return result


def _consuming_process(original: Callable) -> Callable:
    """Reuse SDK parsing, but require exhaustion of its actual field iterator."""

    def checked(decoder, fields):
        fields = iter(fields)
        original(decoder, fields)
        end = object()
        require(next(fields, end) is end, "wire_classic_trailing_fields")

    return checked


def _native_classic_interpret(original: Callable, guard: Callable) -> Callable:
    """Give the native bridge original tokens before any SDK default conversion."""

    def checked(decoder, fields, message_id):
        if message_id in {3, 11, 55, 59}:
            # comm.read_fields already supplies the bounded packet's tuple.
            # Retain it in full, including unsupported trailing fields.
            require(type(fields) is tuple, "native_classic_source_type")
            guard(message_id, fields, decoder.serverVersion)
        return original(decoder, fields, message_id)

    return checked


@dataclass(frozen=True, slots=True)
class SDKBindings:
    """Explicit, externally integrity-verified official 1052.1 components."""

    client: type
    wrapper: type
    reader: type
    decoder: type
    comm: object
    minimum_version: int
    maximum_version: int

    def __post_init__(self) -> None:
        require(
            self.client.__name__ == "EClient"
            and self.reader.__name__ == "EReader"
            and self.decoder.__name__ == "Decoder",
            "wire_sdk_types",
        )
        require((self.minimum_version, self.maximum_version) == (100, 226), "wire_sdk_version")
        require(
            tuple(inspect.signature(self.client.connect).parameters)
            == ("self", "host", "port", "clientId"),
            "wire_connect_signature",
        )


class _PacketQueue:
    """Bounded EReader sink with deadline-limited producer backpressure.

    One already acquired packet may wait outside the queue. Its source remains
    retained on failure/close; neither saturation nor shutdown evicts evidence.
    """

    def __init__(self, owner: "_WireBoundary") -> None:
        self.owner = owner
        self._packets: deque[Packet] = deque()
        self._bytes = 0
        self._condition = Condition(RLock())
        self._waiting: Packet | None = None
        self._last_source: Packet | None = None
        self._high_packets = self._high_bytes = self._waits = 0
        self._rejection: str | None = None

    def put(self, data: bytes) -> None:
        with self._condition:
            packet = self.owner.connection.last_packet
            try:
                require(
                    packet is not None
                    and packet.data == data
                    and packet is not self._last_source
                    and self._waiting is None,
                    "wire_packet_source",
                )
                self._last_source = packet
                self._waiting = packet
                if len(self._packets) >= 64 or self._bytes + len(data) > 262_144:
                    self._waits += 1
                while len(self._packets) >= 64 or self._bytes + len(data) > 262_144:
                    require(not self.owner.closing, "wire_queue_closed")
                    require(not self.owner.violated, "wire_queue_session_fault")
                    remaining = self.owner.connection._remaining()
                    self._condition.wait(timeout=min(0.05, remaining))
                require(not self.owner.closing, "wire_queue_closed")
                require(not self.owner.violated, "wire_queue_session_fault")
                self.owner.connection._remaining()
                self._packets.append(packet)
                self._bytes += len(data)
                self._waiting = None
                self._condition.notify_all()
                self._high_packets = max(self._high_packets, len(self._packets))
                self._high_bytes = max(self._high_bytes, self._bytes)
            except BaseException as exc:
                reason = str(exc) if type(exc) is ObservationError else "wire_queue_failure"
                self._rejection = (
                    reason
                    if reason
                    in {
                        "wire_packet_source",
                        "wire_queue_closed",
                        "wire_queue_session_fault",
                        "wire_deadline",
                        "wire_clock_invalid",
                    }
                    else "wire_queue_failure"
                )
                self.owner.fail(self._rejection)
                self.owner.fail("wire_queue_rejected")
                raise

    def take(self) -> Packet | None:
        with self._condition:
            if not self._packets:
                return None
            packet = self._packets.popleft()
            self._bytes -= len(packet.data)
            self._condition.notify_all()
            return packet

    def wait_for_packet(self, timeout: float) -> None:
        # Single consumer. Rechecking the predicate under the producer's lock
        # also covers a put between releasing ordered I/O and entering wait.
        with self._condition:
            self._condition.wait_for(
                lambda: (
                    self._packets or self._rejection or self.owner.closing or self.owner.violated
                ),
                timeout=timeout,
            )

    def pending(self) -> bool:
        with self._condition:
            return bool(self._packets) or self._waiting is not None

    def wake(self) -> None:
        with self._condition:
            self._condition.notify_all()

    def residual(self) -> dict[str, int | str | None]:
        with self._condition:
            return {
                "queued_packets": len(self._packets),
                "queued_bytes": self._bytes,
                "waiting_packets": int(self._waiting is not None),
                "waiting_bytes": len(self._waiting.data) if self._waiting is not None else 0,
                "high_water_packets": self._high_packets,
                "high_water_bytes": self._high_bytes,
                "capacity_waits": self._waits,
                "rejection_reason": self._rejection,
            }


class _WireBoundary(OfflineSDKBoundary):
    delivery_outcome = "written_to_transport"
    close_outcome = "transport_closed"
    native_close_expected = True

    def __init__(
        self,
        sdk: SDKBindings,
        wrapper: object,
        lease: LocalClientLease,
        *,
        config: CollectorConfig,
        activation: _Activation,
        deadline_ns: int,
        clock: Callable[[], int],
    ) -> None:
        self.sdk, self.config, self.activation = sdk, config, activation
        self.clock, self.lease, self.deadline = clock, lease, deadline_ns
        self.connect_deadline = min(deadline_ns, clock() + 2_000_000_000)
        self.cleanup_deadline = deadline_ns + 250_000_000
        self.trace = WireTrace(clock, max_records=2048, max_bytes=1_048_576)
        self.negotiated_version: int | None = None
        self.connection: FramedConnection | None = None
        self.closing = False
        self.connecting = False
        self._decoding = False
        self.problems: set[str] = set()
        self.queue = _PacketQueue(self)
        self.reader = None
        self.reader_joined = False
        self.api_hello = b"API\0" + sdk.comm.make_initial_msg("v100..226")
        super().__init__(sdk.client, wrapper, lease, deadline_ns=deadline_ns, clock=clock)
        # The prior port's configured simulation is deliberately erased. Native
        # connect must negotiate this value before a request can be transmitted.
        self._client.serverVersion_ = None
        self._client.msg_queue = self.queue
        for name in ("validateInvalidSymbols", "checkConnected", "startApi", "disconnect"):
            original = _bound(getattr(sdk.client, name))

            def guarded(client, *args, _original=original, **kwargs):
                if not self.connecting:
                    self._deny("sdk_method_forbidden")
                return _original(client, *args, **kwargs)

            setattr(self._client, name, MethodType(guarded, self._client))
        self._client.isConnected = MethodType(
            lambda client: (
                client.connState == sdk.client.CONNECTED
                and self.connection is not None
                and self.connection.isConnected()
            ),
            self._client,
        )

    def fail(self, code: str) -> None:
        self.problems.add(code)
        self._violation = True

    @property
    def closed(self) -> bool:
        return self._closed and (self.connection is None or self.connection.fenced)

    @property
    def resources_released(self) -> bool:
        return (self.connection is None or self.connection.fenced) and (
            self.reader is None or self.reader_joined
        )

    def _connection_factory(self, host: str, port: int) -> FramedConnection:
        require(self.connection is None, "wire_connection_reuse")
        self.connection = FramedConnection(self, host, port)
        return self.connection

    def _reader_factory(self, connection, queue):
        native_run = _bound(self.sdk.reader.run)
        self._reader_exited = Event()
        owner = self

        class OwnedReader(self.sdk.reader):
            def run(self) -> None:
                try:
                    native_run(self)
                except BaseException:
                    owner.fail("wire_reader_failed")
                finally:
                    if not owner.closing:
                        owner.fail("wire_reader_stopped")
                        # Fence even when native_run itself raises unexpectedly.
                        try:
                            connection.disconnect()
                        except BaseException:
                            owner.fail("wire_socket_close_failed")
                    owner._reader_exited.set()

        self.reader = OwnedReader(connection, queue)
        self.reader.daemon = True
        return self.reader

    def _decoder_factory(self, wrapper, version):
        # utils.decode also logs each raw field. Bind it and OrderDecoder's
        # unbound helpers locally, including dispatcher table function objects.
        # Merely overriding interpret's logger would still leak account fields
        # when the host application enables SDK DEBUG logging.
        native = self.sdk.decoder
        quiet_decode = _bound(native.processPositionDataMsg.__globals__["decode"])
        order_decoder = native.processOpenOrder.__globals__["OrderDecoder"]
        order_methods = {
            name: _bound(method, decode=quiet_decode)
            for name, method in inspect.getmembers(order_decoder, inspect.isfunction)
        }
        quiet_order = type("QuietOfficialOrderDecoder", (order_decoder,), order_methods)
        for method in order_methods.values():
            method.__globals__["OrderDecoder"] = quiet_order  # Only new, owned globals.
        methods = {
            name: _bound(method, decode=quiet_decode, OrderDecoder=quiet_order)
            for name, method in inspect.getmembers(native, inspect.isfunction)
        }
        native_guard = getattr(wrapper, "_native_classic_fields", None)
        if callable(native_guard):
            methods["interpret"] = _native_classic_interpret(methods["interpret"], native_guard)
        for table in ("msgId2handleInfo", "msgId2handleInfoProtoBuf"):
            entries = {}
            for key, original in getattr(native, table).items():
                entry = copy(original)
                if original.processMeth is not None:
                    entry.processMeth = methods[original.processMeth.__name__]
                    if table == "msgId2handleInfo":
                        entry.processMeth = _consuming_process(entry.processMeth)
                entries[key] = entry
            methods[table] = entries
        return type("QuietOfficialDecoder", (native,), methods)(wrapper, version)

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        super()._capture(message_id, payload, protobuf)
        frame = self.frames[-1]
        require(self.negotiated_version is not None, "wire_no_negotiation")
        packet = (
            self.sdk.comm.make_msg_proto(message_id, payload)
            if protobuf
            else self.sdk.comm.make_msg(message_id, self.negotiated_version >= 201, payload)
        )
        require(self.connection is not None, "wire_no_connection")
        self.connection.expect(frame.operation, packet)
        self.connection.sendMsg(packet)

    def invoke(self, operation: str, args: tuple = ()) -> None:
        if self._decoding and operation not in {"cancelAccountSummary", "cancelPositions"}:
            self._deny("wire_dispatch_during_decode")
        if operation != "startApi":
            super().invoke(operation, args)
            return
        self.lease.check()
        require(not self._begun and not self._closed and not self.violated, "wire_connect_reuse")
        self._begun = True
        self._invoked.add(operation)
        self._active = operation
        self.connecting = True
        try:
            connect = _bound(
                self.sdk.client.connect,
                Connection=self._connection_factory,
                reader=SimpleNamespace(EReader=self._reader_factory),
                decoder=SimpleNamespace(Decoder=self._decoder_factory),
            )
            connect(
                self._client,
                self.config.endpoint.host,
                self.config.endpoint.port,
                self.config.client_id,
            )
            require(
                not self.violated
                and len(self.frames) == 1
                and self.connection is not None
                and self.connection.isConnected(),
                "wire_connect_incomplete",
            )
        finally:
            self.connecting = False
            self._active = None

    def _message(self, packet: Packet) -> tuple[int, bytes]:
        body = packet.data
        if self.negotiated_version >= 201:
            require(len(body) >= 4, "wire_message_id")
            message_id, payload = int.from_bytes(body[:4], "big"), body[4:]
        else:
            require(b"\0" in body, "wire_message_id")
            code, payload = body.split(b"\0", 1)
            require(code.isdigit(), "wire_message_id")
            message_id = int(code)
        return message_id, payload

    def decode(self, packet: Packet) -> None:
        require(not self._decoding, "wire_decode_overlap")
        self._decoding = True
        try:
            message_id, payload = self._message(packet)
            if message_id > 200:
                self._client.decoder.processProtoBuf(payload, message_id - 200)
            else:
                require(payload.endswith(b"\0"), "wire_field_termination")
                fields = self.sdk.comm.read_fields(payload)
                decoder = self._client.decoder
                handler = decoder.msgId2handleInfo.get(message_id)
                if handler is not None and handler.wrapperMeth is not None:
                    require(
                        handler.wrapperParams is not None
                        and len(fields) == len(handler.wrapperParams),
                        "wire_classic_field_count",
                    )
                decoder.interpret(fields, message_id)
        finally:
            self._decoding = False

    def close(self) -> None:
        self._closed = True  # Fence encoder entry before any external close work.
        self.closing = True
        failure = None

        def step(code, action):
            nonlocal failure
            try:
                action()
            except BaseException as exc:
                if failure is None:
                    failure = exc
                    latch = getattr(self, "latch_transport_failure", None)
                    if latch is not None:
                        with suppress(BaseException):
                            latch(exc, code)
                self.fail(code)
                return False
            return True

        def sdk_disconnect():
            self._active = "disconnect"
            try:
                _bound(self.sdk.client.disconnect)(self._client)
            finally:
                self._active = None

        def physical_close():
            if self.connection is not None and not self.connection.fenced:
                self.connection.disconnect()
                require(self.connection.fenced, "wire_socket_not_fenced")

        def join_reader():
            remaining = max(0, join_end_ns - monotonic_ns()) / 1_000_000_000
            self.reader.join(timeout=remaining)
            self.reader_joined = self._reader_exited.is_set() and not self.reader.is_alive()
            require(self.reader_joined, "wire_reader_not_joined")

        def inspect_ingress():
            if self.queue.pending() or (
                self.connection is not None and self.connection.has_buffered_bytes
            ):
                self.fail("wire_pending_ingress_at_close")

        step("wire_queue_wake_failed", self.queue.wake)
        step("wire_sdk_disconnect_failed", sdk_disconnect)
        step("wire_socket_close_failed", physical_close)
        if self.reader is not None:
            self.reader_joined = False
            join_end_ns = monotonic_ns() + 200_000_000
            if not step("wire_reader_not_joined", join_reader):
                # One bounded cleanup-only attempt after an interrupted join.
                step("wire_reader_not_joined", join_reader)
        step("wire_close_inspection_failed", inspect_ingress)
        if failure is not None:
            raise failure


@dataclass(frozen=True, slots=True)
class WireReport:
    status: Literal["COMPLETE", "INCOMPLETE"]
    initial_snapshot: CollectorReport | None
    current: CollectorReport
    dispatches: tuple[Dispatch, ...]
    problems: tuple[str, ...]
    server_version: int | None
    lease_epoch: str | None
    wire_sha256: str
    wire_records: int
    finished: bool
    evidence_kind: Literal["controlled_fake_wire", "unverified_wire", "disabled"]
    session_open: Literal[False] = False
    paper_verified: Literal[False] = False
    readonly_verified: Literal[False] = False
    execution_authorized: Literal[False] = False


class PaperReadOnlyWireAdapter(ReadOnlyRuntimeAdapter):
    """Public construction/polling is inert. No public socket activation exists."""

    _activation_purpose = "snapshot"

    def __init__(
        self,
        config: CollectorConfig,
        *,
        sdk: SDKBindings | None = None,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        super().__init__(
            config,
            sdk_client_type=sdk.client if sdk else None,
            sdk_wrapper_type=sdk.wrapper if sdk else None,
            clock=clock,
        )
        self._sdk = sdk
        self._activation: _Activation | None = None
        self._packet_inflight: Packet | None = None

    def start_offline(self) -> None:
        raise ObservationError("wire_activation_required")

    def _make_wrapper(self) -> object:
        self._collector._bridge._enable_bootstrap(
            self._wrapper_type, snapshot=self._activation_purpose == "snapshot"
        )
        return super()._make_wrapper()

    def _drain(self) -> None:
        # Callback routing can prepare intents, but a packet is the atomic
        # validation boundary. Reentrant receive/poll cannot emit acquisition.
        if self._packet_inflight is None:
            super()._drain()

    def _start_with_activation(self, activation: _Activation) -> None:
        require(
            type(activation) is _Activation and self._activation is None, "wire_activation_required"
        )
        activation.claim(self._config, purpose=self._activation_purpose, generation=self.generation)
        self._activation = activation
        super().start_offline()

    def _make_boundary(self) -> _WireBoundary:
        return _WireBoundary(
            self._sdk,
            self._wrapper,
            self._lease,
            config=self._config,
            activation=self._activation,
            clock=self._clock,
            deadline_ns=self._collector._bridge.observation().deadline_ns,
        )

    def receive(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        with self._lock:
            self._receive_wire(generation, name, *args, **kwargs)

    def _receive_wire(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        port = self._port
        if port is not None:
            lifecycle = type(name) is str and (
                (name in {"connectAck", "error", "connectionClosed"} and port.connecting)
                or (name == "connectionClosed" and port.closing)
            )
            if self._packet_inflight is None and not lifecycle:
                self._faults.add("callback_without_wire_packet")
            canonical = PAIRS[name][1] if type(name) is str and name in PAIRS else name
            required = (
                {
                    "nextValidId": "startApi",
                    "managedAccounts": "startApi",
                    "accountSummary": "reqAccountSummary",
                    "accountSummaryEnd": "reqAccountSummary",
                    "position": "reqPositions",
                    "positionEnd": "reqPositions",
                    "openOrder": "reqAllOpenOrders",
                    "orderStatus": "reqAllOpenOrders",
                    "openOrderEnd": "reqAllOpenOrders",
                }.get(canonical)
                if type(canonical) is str
                else None
            )
            if required is not None:
                write = port.connection.writes.get(required) if port.connection else None
                if (
                    write is None
                    or write.completed_record is None
                    or self._packet_inflight is None
                    or self._packet_inflight.first_record <= write.completed_record
                ):
                    self._faults.add("callback_without_acquired_request_window")
        super().receive(generation, name, *args, **kwargs)

    def pump(self) -> WireReport:
        """Decode at most 64 already acquired frames; never blocks for a packet."""
        with self._lock:
            port = self._port
            if port is not None and not self._finished:
                for _ in range(64):
                    self._faults.update(port.problems)
                    if self._faults or port.violated:
                        self._finish()
                        break
                    packet = port.queue.take()
                    if packet is None:
                        break
                    self._packet_inflight = packet
                    before = self._collector._bridge.observation().captures
                    try:
                        self._decode_packet(packet)
                        require(
                            len(self._collector._bridge.observation().captures) > len(before),
                            "sdk_packet_no_callback",
                        )
                    except BaseException as exc:
                        self._faults.add("sdk_packet_decode_failed_or_no_callback")
                        self._finish()
                        if not isinstance(exc, Exception):
                            raise
                    finally:
                        self._packet_inflight = None
                    self._drain()
                    if self._finished:
                        break
            return self.poll()

    def _decode_packet(self, packet: Packet) -> None:
        bridge = self._collector._bridge
        bridge._begin_packet(self._port._message(packet)[0])
        try:
            self._port.decode(packet)
        finally:
            bridge._end_packet()

    def poll(self) -> WireReport:
        with self._lock:
            port = self._port
            if port is not None:
                self._faults.update(port.problems)
            report = super().poll()
            kind = (
                "disabled"
                if self._activation is None
                else "controlled_fake_wire"
                if self._activation.controlled_test
                else "unverified_wire"
            )
            return WireReport(
                report.status,
                report.initial_snapshot,
                report.current,
                report.dispatches,
                report.problems,
                port.negotiated_version if port else None,
                report.lease_epoch,
                port.trace.digest() if port else "",
                len(port.trace.records) if port else 0,
                report.finished,
                kind,
            )
