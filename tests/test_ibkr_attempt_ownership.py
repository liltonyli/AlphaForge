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
