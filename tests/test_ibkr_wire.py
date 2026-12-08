"""Bounded transport adversaries; fictional identities, socket-shaped objects only.

Official SDK full-stack assertions are separately opt-in via verify_ibkr_wire.py.
This suite requires no SDK installation and must never create a real socket.
"""

import hashlib
import socket
from dataclasses import replace
from threading import Event, Thread
from types import SimpleNamespace

import pytest
from test_ibkr_runtime import CONFIG, Clock

from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, _PacketQueue, _WireBoundary
from alphaforge.ibkr.wire_transport import (
    FramedConnection,
    Packet,
    WireTrace,
    _Activation,
    _controlled_activation,
)


class Peer:
    def __init__(self, chunks=(), *, short=3):
        self.chunks = list(chunks)
        self.sent = bytearray()
        self.short = short
        self.endpoint = None
        self.closed = False

    def settimeout(self, timeout):
        assert 0 < timeout <= 2

    def connect(self, endpoint):
        self.endpoint = endpoint

    def send(self, data):
        n = min(self.short, len(data))
        self.sent.extend(data[:n])
        return n

    def recv(self, size):
        assert size == 4096
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        self.closed = True

    def fileno(self):
        return -1 if self.closed else 12345


def frame(data):
    return len(data).to_bytes(4, "big") + data


def make(peer=None):
    peer = peer or Peer()
    clock = Clock()
    problems = set()
    owner = SimpleNamespace(
        config=CONFIG,
        activation=_controlled_activation(CONFIG, lambda: peer),
        clock=clock,
        lease=SimpleNamespace(check=lambda: None),
        deadline=10_000,
        connect_deadline=1000,
        cleanup_deadline=20_000,
        sdk=SimpleNamespace(minimum_version=100, maximum_version=226),
        api_hello=b"API\0" + frame(b"v100..226"),
        closing=False,
        violated=False,
        negotiated_version=None,
        trace=WireTrace(clock, max_records=2048, max_bytes=1_048_576),
        fail=problems.add,
    )
    owner.activation.claim(CONFIG)
    connection = FramedConnection(owner, CONFIG.endpoint.host, CONFIG.endpoint.port)
    owner.connection = connection
    connection.connect()
    return connection, owner, peer, problems, clock


def test_default_adapter_is_inert_even_with_socket_functions_denied(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Default wire adapter attempted socket or DNS access")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    adapter = PaperReadOnlyWireAdapter(CONFIG)
    assert adapter.poll().evidence_kind == "disabled"
    assert adapter.poll().status == "INCOMPLETE"
    with pytest.raises(ObservationError, match="real_connection_not_authorized"):
        adapter.connect()
    with pytest.raises(ObservationError, match="wire_activation_required"):
        adapter.start_offline()
    with pytest.raises(ObservationError, match="wire_activation_required"):
        adapter._start_with_activation(True)
    assert not adapter.poll().execution_authorized


def test_activation_seal_scope_single_use_and_no_real_socket_creation():
    with pytest.raises(ObservationError, match="wire_activation_required"):
        _Activation(object(), CONFIG, "0" * 64, test_factory=None)
    activation = _controlled_activation(CONFIG, Peer)
    with pytest.raises(ObservationError, match="not_claimed"):
        activation.open_socket()
    with pytest.raises(ObservationError, match="scope_or_reuse"):
        activation.claim(replace(CONFIG, max_events=100))
    activation.claim(CONFIG)
    with pytest.raises(ObservationError, match="scope_or_reuse"):
        activation.claim(CONFIG)
    assert type(activation.open_socket()) is Peer
    with pytest.raises(ObservationError, match="socket_reuse"):
        activation.open_socket()


def test_partial_writes_complete_exact_hello_and_approved_bytes_only():
    conn, owner, peer, problems, _ = make()
    assert conn.sendMsg(owner.api_hello) == len(owner.api_hello)
    packet = frame(b"71\x002\x005\x00\x00")
    conn.expect("startApi", packet)
    assert conn.sendMsg(packet) == len(packet)
    assert bytes(peer.sent) == owner.api_hello + packet
    assert conn.writes["startApi"].completed_record is not None
    with pytest.raises(ObservationError, match="unapproved_packet"):
        conn.sendMsg(frame(b"3\0placeOrder\0"))
    assert not problems
    conn.disconnect()
    assert conn.fenced and peer.closed


@pytest.mark.parametrize("bad_send", [0, -1, True, 999999, None])
def test_invalid_write_results_are_retained_without_success(bad_send):
    peer = Peer()
    peer.send = lambda data: bad_send
    conn, owner, _, problems, _ = make(peer)
    with pytest.raises(ObservationError, match="short_write_failure"):
        conn.sendMsg(owner.api_hello)
    assert "wire_write_failed" in problems
    assert conn.writes["api_hello"].completed_record is None
    record = owner.trace.records[-1]
    assert not record.complete and record.written_bytes == 0
    conn.disconnect()


def test_fragmentation_coalescing_retains_original_bytes_and_acquisition_order():
    hello = frame(b"200\0Synthetic UTC\0")
    callback = frame(b"9\0001\x00300\0")
    source = hello + callback
    conn, owner, _, problems, _ = make(Peer([source[:2], source[2:7], source[7:]]))
    assert conn.recvMsg() == hello
    assert owner.negotiated_version == 200
    assert conn.recvMsg() == callback
    assert conn.last_packet.data == callback[4:]
    assert conn.last_packet.first_record == conn.last_packet.last_record == 3
    assert b"".join(r.data for r in owner.trace.records) == source
    assert not conn.has_buffered_bytes and not problems
    conn.disconnect()


@pytest.mark.parametrize("packet", [b"\0\0\0\0", (65_537).to_bytes(4, "big")])
def test_zero_and_oversized_frame_prefix_fail_before_body_allocation(packet):
    conn, owner, _, problems, _ = make(Peer([packet]))
    with pytest.raises(ObservationError, match="frame_length"):
        conn.recvMsg()
    assert owner.trace.records[-1].data == packet
    assert "wire_receive_failed" in problems
    conn.disconnect()


@pytest.mark.parametrize("packet", [b"\0\0", frame(b"200\0UTC\0")[:-1]])
def test_truncated_peer_close_retains_partial_evidence(packet):
    conn, owner, _, problems, _ = make(Peer([packet]))
    assert conn.recvMsg() == b""
    assert conn.fenced
    assert "wire_truncated_frame" in problems
    assert owner.trace.records[-1].data == packet


def test_peer_eof_after_handshake_is_failure_not_completion():
    conn, _, _, problems, _ = make(Peer([frame(b"200\0UTC\0")]))
    conn.recvMsg()
    assert conn.recvMsg() == b""
    assert "wire_peer_closed" in problems and conn.fenced


def test_connect_and_read_deadlines_and_clock_rollback():
    conn, owner, _, problems, clock = make()
    clock.value = owner.connect_deadline
    with pytest.raises(ObservationError, match="wire_deadline"):
        conn.recvMsg()
    assert "wire_receive_failed" in problems
    conn.disconnect()
    conn, owner, _, _, clock = make()
    owner.trace.add("inbound", "raw_receive", b"x")
    clock.value -= 1
    with pytest.raises(ObservationError, match="wire_clock_invalid"):
        conn.sendMsg(owner.api_hello)
    conn.disconnect()


def test_cleanup_has_separate_bounded_deadline_and_lease_is_checked():
    conn, owner, _, _, clock = make(Peer([frame(b"200\0UTC\0")]))
    conn.sendMsg(owner.api_hello)
    conn.recvMsg()
    clock.value = owner.deadline
    packet = frame(b"64\x001\0")
    conn.expect("cancelPositions", packet)
    assert conn.sendMsg(packet) == len(packet)
    clock.value = owner.cleanup_deadline
    conn.expect("cancelAccountSummary", packet)
    with pytest.raises(ObservationError, match="wire_deadline"):
        conn.sendMsg(packet)
    conn.disconnect()


def test_evidence_record_and_byte_bounds_are_explicit_and_digest_is_deterministic():
    def capture():
        trace = WireTrace(lambda: 100, max_records=2, max_bytes=4)
        trace.add("inbound", "raw_receive", b"ab")
        trace.add("outbound", "reqPositions", b"cd", written=2)
        return trace

    first, second = capture(), capture()
    assert first.digest() == second.digest()
    assert first.digest() != hashlib.sha256(b"abcd").hexdigest()
    with pytest.raises(ObservationError, match="wire_evidence_bound"):
        first.add("inbound", "raw_receive", b"")
    trace = WireTrace(lambda: 100, max_records=10, max_bytes=1)
    with pytest.raises(ObservationError, match="wire_evidence_bound"):
        trace.add("inbound", "raw_receive", b"too big")
    assert not trace.records


def test_queue_bounds_and_source_ownership_do_not_evict_old_packets():
    conn, owner, _, problems, clock = make()
    queue = _PacketQueue(owner)
    for i in range(64):
        conn.last_packet = Packet(b"synthetic", i + 1, i + 1)
        queue.put(b"synthetic")
    conn.last_packet = Packet(b"synthetic", 65, 65)
    clock.value = owner.connect_deadline
    with pytest.raises(ObservationError, match="wire_deadline"):
        queue.put(b"synthetic")
    assert "wire_queue_rejected" in problems
    assert [queue.take().data for _ in range(64)] == [b"synthetic"] * 64
    assert queue.take() is None
    assert queue.pending()  # The unqueued acquired packet is retained, not discarded.
    assert queue.residual()["waiting_packets"] == 1
    assert queue.residual()["rejection_reason"] == "wire_deadline"
    with pytest.raises(ObservationError, match="wire_packet_source"):
        queue.put(b"changed")
    conn.disconnect()


@pytest.mark.parametrize("packet_size, capacity", [(1, 64), (65_536, 4)])
@pytest.mark.parametrize("finish", ["consume", "close", "deadline", "violation"])
def test_bounded_queue_backpressure_wakes_and_retains_sources(packet_size, capacity, finish):
    conn, owner, _, problems, clock = make()
    queue = _PacketQueue(owner)
    data = b"s" * packet_size
    sources = [Packet(data, i + 1, i + 1) for i in range(capacity + 1)]
    for packet in sources[:-1]:
        conn.last_packet = packet
        queue.put(data)
    waiting = Event()
    remaining = conn._remaining

    def noticed_wait(**kwargs):
        waiting.set()
        return remaining(**kwargs)

    conn._remaining = noticed_wait
    conn.last_packet = sources[-1]
    failures = []

    def produce():
        try:
            queue.put(data)
        except ObservationError as exc:
            failures.append(str(exc))

    producer = Thread(target=produce, daemon=True)
    producer.start()
    try:
        assert waiting.wait(1)
        snapshot = queue.residual()
        assert snapshot["queued_packets"] == capacity
        assert snapshot["queued_bytes"] == packet_size * capacity
        assert snapshot["waiting_packets"] == 1 and producer.is_alive()
        assert snapshot["high_water_packets"] <= 64
        assert snapshot["high_water_bytes"] <= 262_144
        if finish == "consume":
            assert queue.take() is sources[0]
        elif finish == "close":
            owner.closing = True
        elif finish == "violation":
            owner.violated = True
        else:
            clock.value = owner.connect_deadline
        queue.wake()
        producer.join(1)
        assert not producer.is_alive()
        if finish == "consume":
            assert not failures and not problems
            assert [queue.take() for _ in range(capacity)] == sources[1:]
            assert not queue.pending()
        else:
            expected = {
                "close": "wire_queue_closed",
                "deadline": "wire_deadline",
                "violation": "wire_queue_session_fault",
            }[finish]
            assert failures == [expected]
            assert queue.residual()["rejection_reason"] == expected
            assert [queue.take() for _ in range(capacity)] == sources[:-1]
            assert queue._waiting is sources[-1]
    finally:
        owner.closing = True
        queue.wake()
        producer.join(1)
        conn.disconnect()


@pytest.mark.parametrize("source", ["different_bytes", "duplicate_packet", "no_packet"])
def test_queue_rejects_source_mismatch_without_laundering_origin(source):
    conn, owner, _, problems, _ = make()
    queue = _PacketQueue(owner)
    conn.last_packet = Packet(b"synthetic", 1, 1)
    if source == "duplicate_packet":
        queue.put(b"synthetic")
    if source == "no_packet":
        conn.last_packet = None
    with pytest.raises(ObservationError, match="wire_packet_source"):
        queue.put(b"changed" if source == "different_bytes" else b"synthetic")
    assert queue.residual()["rejection_reason"] == "wire_packet_source"
    assert "wire_queue_rejected" in problems
    conn.disconnect()


def test_reader_unhandled_failure_always_attempts_physical_close():
    class SyntheticReader(Thread):
        def __init__(self, connection, queue):
            super().__init__()

        def run(self):
            raise KeyboardInterrupt("synthetic reader failure")

    conn, owner, peer, problems, _ = make()
    owner.sdk.reader = SyntheticReader
    reader = _WireBoundary._reader_factory(owner, conn, None)
    reader.start()
    reader.join(1)
    assert not reader.is_alive()
    assert conn.fenced and peer.closed
    assert {"wire_reader_failed", "wire_reader_stopped"} <= problems


def test_failed_sdk_and_physical_close_still_join_reader_and_inspect_ingress():
    def disconnect(client):
        raise ValueError("synthetic SDK close failure")

    conn, owner, peer, problems, _ = make()
    owner.sdk.client = SimpleNamespace(disconnect=disconnect)
    owner._client = object()
    owner.queue = _PacketQueue(owner)
    conn.last_packet = Packet(b"synthetic", 1, 1)
    owner.queue.put(b"synthetic")
    joined = []
    owner._reader_exited = Event()
    owner._reader_exited.set()
    owner.reader = SimpleNamespace(join=lambda **_: joined.append(True), is_alive=lambda: False)

    def failed_close():
        raise OSError("synthetic physical close failure")

    peer.close = failed_close
    with pytest.raises(ValueError, match="synthetic SDK close failure"):
        _WireBoundary.close(owner)
    assert joined == [True] and owner.reader_joined
    assert not conn.fenced
    assert {"wire_socket_close_failed", "wire_pending_ingress_at_close"} <= problems
    assert owner.queue.pending()
