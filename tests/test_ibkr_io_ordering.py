"""Synthetic concurrent socket-shaped I/O; no sockets or broker access."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from test_ibkr_wire import Peer, frame, make

from alphaforge.ibkr.observations import ObservationError


def connected():
    connection, owner, peer, problems, clock = make(Peer([frame(b"200\0Synthetic UTC\0")]))
    connection.sendMsg(owner.api_hello)
    connection.recvMsg()
    return connection, owner, peer, problems, clock


def test_partial_write_and_completion_commit_precede_concurrent_ingress():
    conn, owner, peer, problems, _ = connected()
    partial, release, receive_called, reader_ready = Event(), Event(), Event(), Event()
    send, recv = peer.send, peer.recv
    source = frame(b"Synthetic response")
    peer.chunks = [source]

    def paused_send(data):
        n = send(data)
        if not partial.is_set():
            partial.set()
            assert release.wait(1)
        return n

    def observed_recv(size):
        receive_called.set()
        return recv(size)

    def reader():
        reader_ready.set()
        return conn.recvMsg()

    peer.send, peer.recv = paused_send, observed_recv
    request = frame(b"Synthetic request")
    conn.expect("reqAccountSummary", request)
    with ThreadPoolExecutor(2) as pool:
        writer = pool.submit(conn.sendMsg, request)
        assert partial.wait(1)
        incoming = pool.submit(reader)
        assert reader_ready.wait(1)
        try:
            assert not receive_called.is_set()
            assert "reqAccountSummary" not in conn.writes
        finally:
            release.set()
        assert writer.result(timeout=1) == len(request)
        assert incoming.result(timeout=1) == source
    receipt = conn.writes["reqAccountSummary"]
    assert receipt.begin_record < receipt.completed_record < conn.last_packet.first_record
    record = owner.trace.records[conn.last_packet.first_record - 1]
    assert record.data == source and record.acquired_ns == 100
    assert not problems
    conn.disconnect()


def test_acquired_ingress_delayed_evidence_commit_cannot_follow_write_completion():
    conn, owner, peer, _, _ = connected()
    acquired, release, writer_ready = Event(), Event(), Event()
    add = owner.trace.add
    peer.chunks = [frame(b"Earlier response")]

    def delayed_add(direction, operation, data, **kwargs):
        if direction == "inbound":
            acquired.set()
            assert release.wait(1)
        return add(direction, operation, data, **kwargs)

    owner.trace.add = delayed_add
    request = frame(b"Later request")
    conn.expect("reqPositions", request)

    def write():
        writer_ready.set()
        return conn.sendMsg(request)

    with ThreadPoolExecutor(2) as pool:
        incoming = pool.submit(conn.recvMsg)
        assert acquired.wait(1)
        writer = pool.submit(write)
        assert writer_ready.wait(1)
        try:
            assert not writer.done()
        finally:
            release.set()
        incoming.result(timeout=1)
        writer.result(timeout=1)
    assert conn.last_packet.first_record < conn.writes["reqPositions"].completed_record
    assert owner.trace.records[conn.last_packet.first_record - 1].acquired_ns == 100
    conn.disconnect()


def test_failed_partial_write_never_has_completion_receipt():
    conn, owner, peer, problems, _ = connected()
    counts = iter((2, 0))
    peer.send = lambda data: next(counts)
    request = frame(b"Never complete")
    conn.expect("reqPositions", request)
    with pytest.raises(ObservationError, match="short_write_failure"):
        conn.sendMsg(request)
    assert conn.writes["reqPositions"].completed_record is None
    assert "wire_write_failed" in problems
    assert owner.trace.records[-1].written_bytes == 2
    assert not owner.trace.records[-1].complete
    conn.disconnect()
