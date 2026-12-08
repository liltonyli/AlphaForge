"""Transaction ownership at the synthetic attempt's SQLite boundary."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import pytest

from alphaforge.ibkr.paper_execution import _Attempt
from alphaforge.paper.storage import StateStore


@pytest.fixture
def attempt(tmp_path):
    with closing(
        StateStore(tmp_path / "attempt.sqlite3", create=True, execution=True, timeout=0.1)
    ) as store:
        slot = _Attempt.__new__(_Attempt)
        slot.store = store
        slot.state = {"orders": (), "status": "UNKNOWN"}
        store.initialize({"schema": 1}, slot.state)
        slot.storage_fenced = False
        slot.diagnostics_open = True
        yield slot


@pytest.mark.parametrize("first", ["note", "mandatory"])
@pytest.mark.parametrize("second", ["other_commit", "seal", "close"])
def test_serialized_attempt_lifecycle(attempt, first, second):
    staged, competing, release = Event(), Event(), Event()
    store = attempt.store

    def trace(sql):
        if sql.startswith("INSERT INTO journal") and not staged.is_set():
            staged.set()
            release.wait(2)

    store._connection.set_trace_callback(trace)

    def commit(which):
        if which == "note":
            attempt.commit("BROKER", {"event": "primary_failure"})
        else:
            attempt.commit("BROKER", {"event": "closed"}, status="CONFLICT")

    def compete():
        competing.set()
        if second == "other_commit":
            commit("mandatory" if first == "note" else "note")
        elif second == "seal":
            attempt.seal()
        else:
            store.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(commit, first)
        try:
            assert staged.wait(2)
            contender = pool.submit(compete)
            assert competing.wait(2)
        finally:
            release.set()
        writer.result(timeout=3)
        contender.result(timeout=3)

    if second in {"close", "seal"}:
        with pytest.raises(ValueError):
            commit("note")
    with closing(sqlite3.connect(store.path)) as db:
        events = db.execute("SELECT payload FROM journal ORDER BY sequence").fetchall()
        (checkpoint,) = db.execute("SELECT payload FROM checkpoint").fetchone()
    assert checkpoint == store._expected[1]
    assert [e[0] for e in events] == [row[2] for row in store._expected[2]]
    assert len(events) == (2 if second == "other_commit" else 1)
    if first == "mandatory" or second == "other_commit":
        assert any('"closed"' in payload for (payload,) in events)
        assert '"CONFLICT"' in checkpoint and attempt.state["status"] == "CONFLICT"


@pytest.mark.parametrize("phase", ["BEGIN", "COMMIT"])
def test_sqlite_transaction_denial(attempt, phase):
    store = attempt.store
    operations = []

    def authorize(action, verb, _b, _db, _source):
        if action == sqlite3.SQLITE_TRANSACTION:
            operations.append(verb)
            if verb == phase:
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    store._connection.set_authorizer(authorize)
    with pytest.raises(OSError if phase == "BEGIN" else ValueError):
        attempt.commit("BROKER", {"event": "primary_failure"})
    store._connection.set_authorizer(None)
    assert store._rows() == store._expected
    if phase == "BEGIN":
        assert "ROLLBACK" not in operations and not attempt.storage_fenced
        attempt.commit("BROKER", {"event": "closed"})
        assert store.read()[1] == (("BROKER", {"event": "closed"}),)
    else:
        assert attempt.storage_fenced
        with pytest.raises(ValueError):
            attempt.commit("BROKER", {"event": "closed"})


def test_reentrant_connection_use_cannot_interrupt_owner(attempt):
    store = attempt.store
    rejected = []

    def trace(sql):
        if sql.startswith("UPDATE checkpoint"):
            for op in (
                store.close,
                store.read,
                lambda: store.append_note({"event": "primary_failure"}, attempt.state),
            ):
                try:
                    op()
                except ValueError:
                    rejected.append(True)

    store._connection.set_trace_callback(trace)
    attempt.commit("BROKER", {"event": "closed"}, status="CONFLICT")
    assert rejected == [True] * 3 and store._rows() == store._expected
    _, entries, state = store.read()
    assert entries == (("BROKER", {"event": "closed"}),) and state["status"] == "CONFLICT"


@pytest.mark.parametrize("point", ["seal", "handoff"])
def test_archive_admission_compares_original_checkpoint(attempt, point):
    store = attempt.store
    expected = store._expected
    if point == "handoff":
        attempt.seal()
    with closing(sqlite3.connect(store.path)) as other:
        other.execute("UPDATE checkpoint SET payload=? WHERE id=1", ('{"orders":[]}',))
        other.commit()

    class Register:
        def append(self, *_):
            pytest.fail("divergent attempt reached DONE")

    with pytest.raises(ValueError):
        if point == "seal":
            attempt.seal()
        else:
            attempt.handoff_archive(Register(), {})
    assert attempt.storage_fenced and store._expected == expected
    assert store._rows() != expected and not attempt.diagnostics_open


def test_seal_leaves_unowned_transaction_with_its_owner(attempt):
    db = attempt.store._connection
    db.execute("BEGIN IMMEDIATE")
    db.execute("UPDATE checkpoint SET payload='staged' WHERE id=1")
    with pytest.raises(ValueError):
        attempt.seal()
    assert attempt.storage_fenced and db.in_transaction
    assert db.execute("SELECT payload FROM checkpoint").fetchone() == ("staged",)
    db.rollback()
    with pytest.raises(ValueError):
        attempt.seal()


@pytest.mark.parametrize("invalid", ["existing_transaction", "wal"])
def test_publication_requires_idle_rollback_journal(attempt, invalid):
    attempt.seal()
    store = attempt.store
    if invalid == "existing_transaction":
        store._connection.execute("BEGIN IMMEDIATE")
        store._connection.execute("UPDATE checkpoint SET payload='foreign transaction'")
    else:
        with closing(sqlite3.connect(store.path)) as other:
            assert other.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    with pytest.raises(ValueError):
        attempt.handoff_archive(None, {})
    assert attempt.storage_fenced and store._write_failed
    assert store._connection.in_transaction == (invalid == "existing_transaction")
    if invalid == "existing_transaction":
        assert store._connection.execute("SELECT payload FROM checkpoint").fetchone() == (
            "foreign transaction",
        )
        store._connection.rollback()
    with closing(sqlite3.connect(store.path)) as reader:
        assert reader.execute("SELECT count(*) FROM journal").fetchone() == (0,)
        assert reader.execute("SELECT payload FROM checkpoint").fetchone() == (store._expected[1],)
