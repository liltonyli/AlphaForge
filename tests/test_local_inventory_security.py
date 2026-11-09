"""Deterministic synthetic reproductions of the B3-E4B security audit."""

import os
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
import test_local_inventory as inventory

import alphaforge.paper.local_inventory as subject
from alphaforge.paper.fake_execution import FakeExecutionAdapter


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    inventory.offline.__wrapped__(monkeypatch)


def closed_fixture(tmp_path, *, order=False):
    s = inventory.execution.Setup(tmp_path / "inventory.sqlite3")
    if order:
        s.ready()
    s.core.set_kill_switch(True)
    expected = inventory.pin(s)
    s.core.close()
    return s, expected


def wal_replacement(tmp_path):
    path = tmp_path / "replacement.sqlite3"
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE hostile (value)")
    db.close()
    path.chmod(0o600)
    assert path.read_bytes()[18:20] == b"\x02\x02"
    return path


def test_source_replaced_at_sqlite_connect_never_creates_sidecars(tmp_path, monkeypatch):
    s, expected = closed_fixture(tmp_path)
    replacement = wal_replacement(tmp_path)
    connect = sqlite3.connect
    seen = []
    expected_bytes = replacement.read_bytes()

    def swapped(database, **kwargs):
        os.replace(replacement, s.path)
        db = connect(database, **kwargs)
        db.set_trace_callback(
            lambda sql: seen.extend(
                p.name for p in tmp_path.iterdir() if p.name.endswith(("-wal", "-shm", "-journal"))
            )
        )
        return db

    monkeypatch.setattr(sqlite3, "connect", swapped)
    report = subject.inspect_local_inventory(expected, clock=lambda: s.at)
    assert report.evidence is None
    assert s.path.read_bytes() == expected_bytes
    assert not seen
    assert not any(Path(str(s.path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal"))


@pytest.mark.parametrize("stage", ["mapping", "final_digest"])
@pytest.mark.parametrize("delay", [2.000001, 10])
def test_completion_includes_mapping_and_final_verification(tmp_path, monkeypatch, stage, delay):
    s, expected = closed_fixture(tmp_path, order=stage == "mapping")
    now = [s.at]
    before = inventory.manifest(tmp_path)
    calls = []
    if stage == "mapping":
        original = FakeExecutionAdapter.reservation

        def delayed(self, prepared):
            value = original(self, prepared)
            calls.append(True)
            now[0] = s.at + timedelta(seconds=delay)
            return value

        monkeypatch.setattr(FakeExecutionAdapter, "reservation", delayed)
    else:
        original = subject._file_digest

        def delayed(fd, size):
            value = original(fd, size)
            calls.append(True)
            if len(calls) == 2:
                now[0] = s.at + timedelta(seconds=delay)
            return value

        monkeypatch.setattr(subject, "_file_digest", delayed)
    report = subject.inspect_local_inventory(expected, clock=lambda: now[0])
    assert calls
    assert report.evidence is None
    assert report.code is not subject.InventoryCode.OBSERVED
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize(
    "boundary",
    [
        "before_open",
        "after_open",
        "first_digest",
        "image_read",
        "connect",
        "deserialize",
        "rows",
        "replay",
        "mapping",
        "final_digest",
    ],
)
@pytest.mark.parametrize("target", ["database", "lease"])
def test_replacement_at_each_boundary_is_rejected_without_sqlite_file_access(
    tmp_path, monkeypatch, boundary, target
):
    s, expected = closed_fixture(tmp_path, order=True)
    replacement = wal_replacement(tmp_path)
    destination = s.path if target == "database" else Path(str(s.path) + ".lock")
    replacement_bytes = replacement.read_bytes()
    calls = []
    connect = sqlite3.connect

    def attack():
        if not calls:
            os.replace(replacement, destination)
            calls.append(True)

    class MemoryOnly(sqlite3.Connection):
        def deserialize(self, data, **kwargs):
            if boundary == "deserialize":
                attack()
            return super().deserialize(data, **kwargs)

    def memory_connect(database, **kwargs):
        assert database == ":memory:" and not kwargs.get("uri", False)
        if boundary == "connect":
            attack()
        return connect(database, factory=MemoryOnly, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", memory_connect)
    if boundary in ("before_open", "after_open"):
        original = os.open

        def opened(path, flags, *args, **kwargs):
            assert flags & os.O_ACCMODE == os.O_RDONLY
            if Path(path) == destination and boundary == "before_open":
                attack()
            fd = original(path, flags, *args, **kwargs)
            if Path(path) == destination and boundary == "after_open":
                attack()
            return fd

        monkeypatch.setattr(os, "open", opened)
    elif boundary in ("first_digest", "final_digest"):
        original = subject._file_digest
        count = []

        def digest(fd, size):
            result = original(fd, size)
            count.append(True)
            if len(count) == (1 if boundary == "first_digest" else 2):
                attack()
            return result

        monkeypatch.setattr(subject, "_file_digest", digest)
    elif boundary == "image_read":
        original = os.pread
        image_size = s.path.stat().st_size
        full_reads = []

        def read(fd, size, offset):
            result = original(fd, size, offset)
            # These small synthetic DBs fit in one digest block: the second
            # full read is precisely the image supplied to deserialize.
            if size == image_size:
                full_reads.append(True)
                if len(full_reads) == 2:
                    attack()
            return result

        monkeypatch.setattr(os, "pread", read)
    elif boundary == "rows":
        original = subject.read_rows

        def rows(*args):
            result = original(*args)
            attack()
            return result

        monkeypatch.setattr(subject, "read_rows", rows)
    elif boundary == "replay":
        original = subject.DurableExecutionCore._inspect_history

        def replay(*args):
            result = original(*args)
            attack()
            return result

        monkeypatch.setattr(subject.DurableExecutionCore, "_inspect_history", replay)
    elif boundary == "mapping":
        original = FakeExecutionAdapter.reservation

        def reservation(self, prepared):
            result = original(self, prepared)
            attack()
            return result

        monkeypatch.setattr(FakeExecutionAdapter, "reservation", reservation)
    report = subject.inspect_local_inventory(expected, clock=lambda: s.at)
    assert calls and report.evidence is None
    assert destination.read_bytes() == replacement_bytes
    assert not any(p.name.endswith(("-wal", "-shm", "-journal")) for p in tmp_path.iterdir())


@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize("boundary", ["registration", "collection", "owner"])
def test_final_verification_exact_expiry_and_span(tmp_path, monkeypatch, delta, boundary):
    from dataclasses import replace

    # Exact UTC boundaries require zero modeled callback latency. Real elapsed
    # time and slow clocks are independently covered by publication tests.
    monkeypatch.setattr(subject, "monotonic_ns", lambda: 0)
    s, expected = closed_fixture(tmp_path)
    # Registration and collection each end at t+2s. Owner expiration is
    # independently recovered from its committed journal, never caller-forged.
    if boundary == "owner":
        owner_expiry = s.core._adapter._owner.expires_at
        start = owner_expiry - timedelta(seconds=2)
        expected = replace(
            expected, verified_at=start, expires_at=owner_expiry + timedelta(seconds=5)
        )
    else:
        start = s.at
        owner_expiry = None
        if boundary == "registration":
            expected = replace(expected, expires_at=start + timedelta(seconds=2))
    now = [start]
    original = subject._file_digest
    calls = []

    def delayed(fd, size):
        value = original(fd, size)
        calls.append(True)
        if len(calls) == 2:
            now[0] = start + timedelta(seconds=2, microseconds=delta)
        return value

    monkeypatch.setattr(subject, "_file_digest", delayed)
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=lambda: now[0])
    if delta > 0 or (boundary == "registration" and delta == 0):
        assert report.evidence is None
    elif boundary == "owner" and delta == 0:
        # Publication now discards every expired-owner candidate, including
        # previously diagnostic BLOCKED evidence. This tightens expiry semantics.
        assert report.code is subject.InventoryCode.INVALID
        assert report.evidence is None
    else:
        assert report.code is subject.InventoryCode.OBSERVED
        assert report.evidence.stamp.completed_at == now[0]
    assert inventory.manifest(tmp_path) == before


def test_source_changes_during_final_digest_are_detected(tmp_path, monkeypatch):
    s, expected = closed_fixture(tmp_path)
    digest = subject._file_digest
    calls = []

    def changed(fd, size):
        value = digest(fd, size)
        calls.append(True)
        if len(calls) == 2:
            # Attacker activity, not an acquisition write; restore the same bytes
            # but change metadata after the digest was computed.
            os.utime(s.path, ns=(s.path.stat().st_atime_ns, s.path.stat().st_mtime_ns + 1))
        return value

    monkeypatch.setattr(subject, "_file_digest", changed)
    assert subject.inspect_local_inventory(expected, clock=lambda: s.at).evidence is None


def test_memory_parser_denies_sql_writes_attach_and_functions(tmp_path, monkeypatch):
    s, expected = closed_fixture(tmp_path)
    read_rows = subject.read_rows
    blocked = []

    def guarded(connection, version):
        for sql in (
            "CREATE TABLE injected(x)",
            "PRAGMA query_only=OFF",
            "ATTACH DATABASE ':memory:' AS injected",
            "SELECT load_extension('fake')",
            "DELETE FROM journal",
            "PRAGMA journal_mode=WAL",
        ):
            with pytest.raises(sqlite3.DatabaseError):
                connection.execute(sql)
            blocked.append(sql)
        return read_rows(connection, version)

    monkeypatch.setattr(subject, "read_rows", guarded)
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=lambda: s.at)
    assert len(blocked) == 6 and report.code is subject.InventoryCode.OBSERVED
    assert inventory.manifest(tmp_path) == before


def test_deserialize_unavailable_fails_closed_without_fallback(tmp_path, monkeypatch):
    s, expected = closed_fixture(tmp_path)
    connect = sqlite3.connect
    destinations = []

    class Unsupported(sqlite3.Connection):
        def deserialize(self, data, **kwargs):
            raise NotImplementedError("synthetic runtime lacks deserialize")

    def memory_only(database, **kwargs):
        destinations.append(database)
        return connect(database, factory=Unsupported, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", memory_only)
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=lambda: s.at)
    assert report.evidence is None and destinations == [":memory:"]
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("second", ["reader", "owner"])
def test_lease_remains_exclusive_during_final_digest(tmp_path, monkeypatch, second):
    from threading import Thread

    s, expected = closed_fixture(tmp_path)
    original = subject._file_digest
    calls, results = [], []

    def contender():
        if second == "reader":
            results.append(subject.inspect_local_inventory(expected, clock=lambda: s.at).code)
        else:
            try:
                inventory.execution.DurableExecutionCore.open(
                    s.path, binding=s.binding, clock=lambda: s.at
                )
            except inventory.execution.StorageError:
                results.append(subject.InventoryCode.UNAVAILABLE)

    def delayed(fd, size):
        value = original(fd, size)
        calls.append(True)
        if len(calls) == 2:
            thread = Thread(target=contender, daemon=True)
            thread.start()
            thread.join(5)
            assert not thread.is_alive()
        return value

    monkeypatch.setattr(subject, "_file_digest", delayed)
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=lambda: s.at)
    assert report.code is subject.InventoryCode.OBSERVED
    assert results == [subject.InventoryCode.UNAVAILABLE]
    assert inventory.manifest(tmp_path) == before


def test_clock_rollback_during_final_verification_is_rejected(tmp_path, monkeypatch):
    s, expected = closed_fixture(tmp_path)
    now = [s.at]
    original = subject._file_digest
    calls = []

    def delayed(fd, size):
        value = original(fd, size)
        calls.append(True)
        if len(calls) == 2:
            now[0] -= timedelta(microseconds=1)
        return value

    monkeypatch.setattr(subject, "_file_digest", delayed)
    before = inventory.manifest(tmp_path)
    report = subject.inspect_local_inventory(expected, clock=lambda: now[0])
    assert report.evidence is None
    assert inventory.manifest(tmp_path) == before
