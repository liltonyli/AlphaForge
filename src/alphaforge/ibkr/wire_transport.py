"""Bounded framed I/O behind explicit, single-use Paper operator activation.

Socket code is real; operator gates own exact authorization. Controlled
tests supply socket-shaped objects under OS/Python network denial. This module
does not authenticate Paper and is not a sandbox for hostile Python.
"""

import hashlib
import json
import socket
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import wraps
from threading import Condition, RLock, current_thread, get_ident
from typing import Literal

from alphaforge.ibkr.collector import CollectorConfig
from alphaforge.ibkr.observations import ObservationError, require

_SEAL = object()


def _scope(config: CollectorConfig) -> str:
    return hashlib.sha256(
        json.dumps(asdict(config), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class _Activation:
    """Private handoff for the explicit operator gates.

    No flag or environment variable supplies approval. The seal is an API
    boundary, not cryptographic identity or containment of arbitrary Python.
    """

    def __init__(
        self,
        seal: object,
        config: CollectorConfig,
        operator_evidence_sha256: str | None,
        *,
        test_factory: Callable | None,
        purpose: Literal[
            "snapshot", "handshake_only", "config_readback_once", "account_positions_v1"
        ] = "snapshot",
        generation: int | None = None,
    ) -> None:
        require(seal is _SEAL, "wire_activation_required")
        require(
            type(purpose) is str
            and purpose
            in {"snapshot", "handshake_only", "config_readback_once", "account_positions_v1"},
            "wire_activation_purpose",
        )
        require(
            (purpose == "snapshot" and generation is None)
            or (type(generation) is int and generation > 0),
            "wire_activation_generation",
        )
        if purpose in {"config_readback_once", "account_positions_v1"}:
            require(callable(test_factory), "config_real_activation_disabled")
        if test_factory is None:
            require(
                type(operator_evidence_sha256) is str
                and len(operator_evidence_sha256) == 64
                and all(c in "0123456789abcdef" for c in operator_evidence_sha256),
                "operator_evidence_required",
            )
        self._scope = _scope(config)
        self._purpose, self._generation = purpose, generation
        self._operator_evidence_sha256 = operator_evidence_sha256
        self._factory = test_factory
        self._claimed = False
        self._opened = False
        self._lock = RLock()

    @property
    def controlled_test(self) -> bool:
        return self._factory is not None

    def claim(
        self, config: CollectorConfig, *, purpose: str = "snapshot", generation: int | None = None
    ) -> None:
        with self._lock:
            require(
                self._scope == _scope(config)
                and not self._claimed
                and purpose == self._purpose
                and (self._generation is None or self._generation == generation),
                "wire_activation_scope_or_reuse",
            )
            self._claimed = True

    def check_authorization(self) -> None:
        """Additional handoff guard; legacy profiles keep their existing checks.

        The separate real config activation overrides this with its full consumed
        approval/binding/dual-clock guard. This hook grants no new permissions.
        """

    @contextmanager
    def authorized_io(self) -> Iterator[None]:
        """Legacy authorization is unchanged; real R1 adds local serialization."""
        self.check_authorization()
        yield

    def open_socket(self):
        with self._lock:
            require(self._claimed, "wire_activation_not_claimed")
            require(not self._opened, "wire_activation_socket_reuse")
            self._opened = True  # Failure never grants a second connection attempt.
        if self._purpose == "config_readback_once":
            require(callable(self._factory), "config_real_activation_disabled")
        # Legacy operator approval never grants production networking. Consume
        # the attempt before denial; only the separate R1 override can use its
        # independently gated real constructor. Controlled tests require OS denial.
        require(callable(self._factory), "legacy_real_activation_disabled")
        result = self._factory()
        require(not isinstance(result, socket.socket), "test_socket_cannot_be_real")
        return result


def _controlled_activation(
    config: CollectorConfig,
    socket_factory: Callable,
    *,
    purpose: Literal[
        "snapshot", "handshake_only", "config_readback_once", "account_positions_v1"
    ] = "snapshot",
    generation: int | None = None,
) -> _Activation:
    return _Activation(
        _SEAL, config, None, test_factory=socket_factory, purpose=purpose, generation=generation
    )


@dataclass(frozen=True, slots=True)
class WireRecord:
    sequence: int
    direction: str
    operation: str
    acquired_ns: int
    acquired_utc: str
    data: bytes = field(repr=False)
    written_bytes: int | None = None
    complete: bool = True


class WireTrace:
    def __init__(self, clock: Callable[[], int], *, max_records: int, max_bytes: int) -> None:
        self.clock = clock
        self.max_records = max_records
        self.max_bytes = max_bytes
        self.records: list[WireRecord] = []
        self.total = 0
        self.last_ns = 0
        self._lock = RLock()

    def now(self) -> int:
        with self._lock:
            now = self.clock()
            require(type(now) is int and now >= self.last_ns, "wire_clock_invalid")
            self.last_ns = now
            return now

    def add(
        self,
        direction: str,
        operation: str,
        data: bytes,
        *,
        written: int | None = None,
        complete: bool = True,
    ) -> int:
        with self._lock:
            now = self.now()
            require(
                type(data) is bytes
                and len(self.records) < self.max_records
                and self.total + len(data) <= self.max_bytes,
                "wire_evidence_bound",
            )
            self.last_ns = now
            self.total += len(data)
            sequence = len(self.records) + 1
            self.records.append(
                WireRecord(
                    sequence,
                    direction,
                    operation,
                    now,
                    datetime.now(UTC).isoformat(),
                    data,
                    written,
                    complete,
                )
            )
            return sequence

    def digest(self) -> str:
        digest = hashlib.sha256()
        with self._lock:
            for record in self.records:
                for part in (
                    record.direction.encode(),
                    record.operation.encode(),
                    record.data,
                    str(record.written_bytes).encode(),
                    str(record.complete).encode(),
                ):
                    digest.update(len(part).to_bytes(8, "big"))
                    digest.update(part)
        return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class Packet:
    data: bytes = field(repr=False)
    first_record: int
    last_record: int


@dataclass(frozen=True, slots=True)
class WriteReceipt:
    begin_record: int
    completed_record: int | None


def _sdk_connect_io(method):
    """Retain foreground handshake failures after releasing I/O, before SDK translation."""

    @wraps(method)
    def call(self, *args):
        try:
            return method(self, *args)
        except BaseException as exc:
            if (
                getattr(self.owner, "connecting", False)
                and self.owner.reader is not current_thread()
            ):
                self._latch_failure(exc, "socket_connect_failed")
                self._persist_connect_failure()
            raise

    return call


class FramedConnection:
    """Exactly one bounded frame per recvMsg; never drop handshake remainder."""

    def __init__(self, owner, host: str, port: int) -> None:
        self.owner = owner
        self.host, self.port = host, port
        self._socket = None
        self._connected = False
        self.fenced = True
        self._buffer = bytearray()
        self._segments: deque[tuple[int, int]] = deque()
        self._hello = False
        self._negotiated = False
        self._pending: tuple[str, bytes] | None = None
        self.last_packet: Packet | None = None
        self.writes: dict[str, WriteReceipt] = {}
        # Socket send/recv AND their evidence commits share one ordering fence.
        # A recv return cannot be recorded after a concurrent write completion.
        self._io_condition = Condition(RLock())
        self._io_owner: int | None = None
        self._io_depth = 0
        self._writers_waiting = 0

    @contextmanager
    def _ordered_io(
        self, *, writing: bool, cleanup: bool = False, until_ns: int | None = None
    ) -> Iterator[None]:
        """Serialize socket calls with evidence; waiting writers precede new reads.

        The reader's bounded recv cannot starve a queued request. Reentrancy is
        retained for controlled fake callbacks; their early ingress still has
        a sequence below completion and can never obtain a valid request window.
        """
        identity = get_ident()
        with self._io_condition:
            if writing:
                self._writers_waiting += 1
            try:
                while self._io_owner not in {None, identity} or (
                    self._io_owner is None and not writing and self._writers_waiting
                ):
                    timeout = min(0.05, self._remaining(cleanup=cleanup))
                    if until_ns is not None:
                        left = until_ns - self.owner.clock()
                        require(left > 0, "paper_admission_expired")
                        timeout = min(timeout, left / 1_000_000_000)
                    self._io_condition.wait(timeout=timeout)
                self._io_owner = identity
                self._io_depth += 1
            finally:
                if writing:
                    self._writers_waiting -= 1
                self._io_condition.notify_all()
        try:
            yield
        finally:
            with self._io_condition:
                self._io_depth -= 1
                if self._io_depth == 0:
                    self._io_owner = None
                self._io_condition.notify_all()

    def _lifecycle(self, operation: str, *, complete: bool = True) -> bool:
        """Optional owned evidence hook; its failure must never prevent close."""
        record = getattr(self.owner, "record_lifecycle", None)
        if record is None:
            return True
        try:
            record(operation, complete=complete)
            return True
        except BaseException:
            self.owner.fail("wire_lifecycle_evidence_failed")
            return False

    def _failure(self, exc: BaseException, fallback: str) -> None:
        self.owner.fail(fallback)
        # Never copy arbitrary exception text (which may contain account data)
        # into diagnostics. These are fixed local protocol/clock findings.
        if type(exc) is ObservationError and str(exc) in {
            "wire_deadline",
            "wire_clock_invalid",
            "wire_frame_length",
            "wire_buffer_bound",
            "wire_handshake_shape",
            "wire_server_version",
            "wire_read_shape",
            "wire_short_write_failure",
            "wire_evidence_bound",
        }:
            self.owner.fail(str(exc))

    def _remaining(self, *, cleanup: bool = False) -> float:
        self.owner.lease.check()
        now = self.owner.trace.now()
        end = (
            self.owner.cleanup_deadline
            if cleanup
            else (self.owner.deadline if self._negotiated else self.owner.connect_deadline)
        )
        require(now < end, "wire_deadline")
        return (end - now) / 1_000_000_000

    def _latch_failure(self, exc, reason):
        latch = getattr(self.owner, "latch_transport_failure", None)
        if latch is not None:
            latch(exc, reason)

    def _persist_connect_failure(self):
        persist = getattr(self.owner, "persist_transport_failure", None)
        if persist is not None:
            persist()

    def connect(self) -> None:
        require(self._socket is None, "wire_connection_reuse")
        endpoint = self.owner.config.endpoint
        require((self.host, self.port) == (endpoint.host, endpoint.port), "wire_endpoint_conflict")
        try:
            self.fenced = False
            self._socket = self.owner.activation.open_socket()
            self._socket.settimeout(self._remaining())
            require(self._lifecycle("connect_attempt"), "wire_lifecycle_evidence_failed")
            with self.owner.activation.authorized_io():
                try:
                    self._socket.connect((self.host, self.port))
                except BaseException as exc:
                    self._latch_failure(exc, "socket_connect_failed")
                    raise
            require(self._lifecycle("connect_returned"), "wire_lifecycle_evidence_failed")
            self._remaining()
            self._connected = True
        except BaseException as exc:
            self._latch_failure(exc, "socket_connect_failed")
            self._persist_connect_failure()
            self._failure(exc, "socket_connect_failed")
            self.disconnect()
            raise

    def isConnected(self) -> bool:
        return self._connected and not self.fenced

    @property
    def has_buffered_bytes(self) -> bool:
        return bool(self._buffer)

    def expect(self, operation: str, packet: bytes) -> None:
        require(self._pending is None, "wire_overlapping_write")
        self._pending = operation, packet

    @_sdk_connect_io
    def sendMsg(self, packet: bytes) -> int:
        cleanup = self._pending is not None and self._pending[0] in {
            "cancelAccountSummary",
            "cancelPositions",
        }
        with self._ordered_io(writing=True, cleanup=cleanup):
            require(type(packet) is bytes and self.isConnected(), "wire_not_connected")
            if not self._hello:
                require(packet == self.owner.api_hello, "wire_api_hello_denied")
                operation = "api_hello"
                self._hello = True
            else:
                require(
                    self._pending is not None and self._pending[1] == packet,
                    "wire_unapproved_packet",
                )
                operation = self._pending[0]
                self._pending = None
            cleanup = operation in {"cancelAccountSummary", "cancelPositions"}
            written = 0
            # Only a demonstrably completed write establishes the lower bound
            # for later acquisition. Neither record proves broker causality.
            begin = self.owner.trace.add("write_begin", operation, b"")
            try:
                while written < len(packet):
                    self._socket.settimeout(min(0.25, self._remaining(cleanup=cleanup)))
                    remaining_packet = packet[written:]
                    with self.owner.activation.authorized_io():
                        try:
                            n = self._socket.send(remaining_packet)
                        except BaseException as exc:
                            self._latch_failure(exc, "wire_write_failed")
                            raise
                    require(
                        type(n) is int and 0 < n <= len(packet) - written,
                        "wire_short_write_failure",
                    )
                    written += n
                    if operation == "placeOrder" and getattr(
                        self.owner, "freeze_on_short_order", False
                    ):
                        require(written == len(packet), "wire_short_write_failure")
                self._remaining(cleanup=cleanup)
                completed = self.owner.trace.add("outbound", operation, packet, written=written)
                self.writes[operation] = WriteReceipt(begin, completed)
                return written
            except BaseException as exc:
                self._latch_failure(exc, "wire_write_failed")
                self.writes[operation] = WriteReceipt(begin, None)
                self._failure(exc, "wire_write_failed")
                try:
                    self.owner.trace.add(
                        "outbound", operation, packet, written=written, complete=False
                    )
                except BaseException:
                    self.owner.fail("wire_write_evidence_failed")
                    raise
                raise

    def _packet(self) -> bytes | None:
        if len(self._buffer) < 4:
            return None
        length = int.from_bytes(self._buffer[:4], "big")
        require(0 < length <= 65_536, "wire_frame_length")
        if len(self._buffer) < length + 4:
            return None
        packet = bytes(self._buffer[: length + 4])
        del self._buffer[: length + 4]
        first = self._segments[0][1]
        remaining, last = len(packet), first
        while remaining:
            n, mark = self._segments.popleft()
            last = mark
            if n > remaining:
                self._segments.appendleft((n - remaining, mark))
                remaining = 0
            else:
                remaining -= n
        self.last_packet = Packet(packet[4:], first, last)
        if not self._negotiated:
            fields = packet[4:].split(b"\0")
            require(
                len(fields) == 3
                and fields[-1] == b""
                and fields[0].isdigit()
                and 0 < len(fields[1]) <= 128,
                "wire_handshake_shape",
            )
            version = int(fields[0])
            require(
                self.owner.sdk.minimum_version <= version <= self.owner.sdk.maximum_version,
                "wire_server_version",
            )
            self.owner.negotiated_version = version
            self._negotiated = True
        return packet

    @_sdk_connect_io
    def recvMsg(self) -> bytes:
        while self.isConnected():
            with self._ordered_io(writing=False):
                try:
                    self._remaining()
                    packet = self._packet()
                    if packet is not None:
                        return packet
                    self._socket.settimeout(min(0.05, self._remaining()))
                    try:
                        chunk = self._socket.recv(4096)
                    except TimeoutError:
                        continue
                    require(type(chunk) is bytes and len(chunk) <= 4096, "wire_read_shape")
                    if not chunk:
                        if not self.owner.closing:
                            self.owner.fail(
                                "wire_truncated_frame" if self._buffer else "wire_peer_closed"
                            )
                        self.disconnect()
                        return b""
                    mark = self.owner.trace.add("inbound", "raw_receive", chunk)
                    self._buffer.extend(chunk)
                    require(len(self._buffer) <= 69_636, "wire_buffer_bound")
                    self._segments.append((len(chunk), mark))
                except BaseException as exc:
                    if not self.owner.closing:
                        self._latch_failure(exc, "wire_receive_failed")
                        self._failure(exc, "wire_receive_failed")
                    raise
        return b""

    def disconnect(self) -> None:
        self._connected = False
        if self._socket is None:
            self.fenced = True
            return
        try:
            self._lifecycle("physical_close_attempt")
            self._socket.close()
            require(self._socket.fileno() < 0, "wire_socket_not_fenced")
            self.fenced = True
            self._lifecycle("physical_close_confirmed")
        except BaseException as exc:
            self._latch_failure(exc, "wire_socket_close_failed")
            self.owner.fail("wire_socket_close_failed")
            self._lifecycle("physical_close_failed", complete=False)
            raise
