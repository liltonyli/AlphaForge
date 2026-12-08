"""SQLite ownership from sealed attempt validation through durable register readback."""

import hashlib
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event

import pytest
from test_ibkr_paper_operational import buy_materials as buy_materials
from test_ibkr_paper_operational import cutoff as cutoff
from test_ibkr_paper_operational import enrolled as enrolled
from test_ibkr_paper_operational import failed_slot as failed_slot
from test_ibkr_paper_operational import harness as harness
from test_ibkr_paper_operational import issue as issue
from test_ibkr_paper_operational import legacy as legacy
from test_ibkr_paper_operational import local_slot as local_slot
from test_ibkr_paper_operational import packet as packet
from test_ibkr_paper_operational import pilot_packet as pilot_packet
from test_ibkr_paper_operational import rig as rig
from test_ibkr_paper_operational import sdk as sdk
from test_ibkr_paper_operational import synthetic_transport as synthetic_transport

from alphaforge.ibkr import paper_execution as rt
from alphaforge.ibkr import paper_operational as op
from alphaforge.paper.codec import loads
from alphaforge.paper.storage import StorageError

pytestmark = pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)


def durable_register(root):
    with closing(sqlite3.connect((root / op.DB).as_uri() + "?mode=ro", uri=True)) as db:
        done = [
            loads(row[0]) for row in db.execute("SELECT payload FROM journal WHERE kind='DONE'")
        ]
        state = loads(db.execute("SELECT payload FROM checkpoint WHERE id=1").fetchone()[0])
    return done, state


def assert_archive(enrolled, sdk):
    root = enrolled[0] / op.REGISTER
    (event,), state = durable_register(root)
    assert state["active"] is None and state["pilot_consumed"]
    folder = root / event["session"]
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
    assert event["artifacts"] == state["history"][-1]["artifacts"] == hashes
    with closing(sqlite3.connect((folder / rt.ATTEMPT).as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        checkpoint = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
        assert checkpoint["status"] == "FILLED_OBSERVED"
    with op._open_operational(sdk, enrolled[2]) as book:
        assert book.state == state
    return folder


# A separate process exercises kernel locks even when SQLite's same-process
# bookkeeping would still reject a contender after an accidental raw-fd close.
WRITER = """
import sqlite3, sys
from contextlib import closing
for path in sys.argv[1:]:
    with closing(sqlite3.connect(path, timeout=0.05)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        try:
            db.execute("UPDATE checkpoint SET payload='competing revision' WHERE id=1")
            db.commit()
            print("committed")
        except sqlite3.OperationalError as exc:
            print(exc.sqlite_errorname)
"""


@pytest.mark.parametrize("point", ["after_digest", "before_commit", "commit_readback"])
def test_archive_excludes_independent_writers(issue, enrolled, sdk, monkeypatch, point):
    root = enrolled[0] / op.REGISTER
    at_boundary = Event()

    def contend():
        assert at_boundary.wait(10)
        (path,) = root.glob("*/attempt.sqlite3")
        result = subprocess.run(
            [sys.executable, "-IB", "-c", WRITER, str(path), str(path.with_name("native.sqlite3"))],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
        )
        return result.stdout.splitlines()

    append = rt.StateStore.append
    with ThreadPoolExecutor(max_workers=1) as pool:
        writer = pool.submit(contend)

        def check_competitor():
            at_boundary.set()
            assert writer.result(timeout=4) == ["SQLITE_BUSY", "SQLITE_BUSY"]

        enter_register = op._OperationalRegister.append

        def at_digest(book, kind, event):
            if kind == "DONE" and point == "after_digest":
                assert rt.ATTEMPT in event["artifacts"]
                check_competitor()
            return enter_register(book, kind, event)

        def observe(store, kind, event, state):
            if kind == "DONE" and point == "before_commit":
                check_competitor()
            if kind == "DONE" and point == "commit_readback":
                rows = store._rows

                def readback():
                    if not store._connection.in_transaction:
                        # StateStore.append has committed and must still verify its rows.
                        check_competitor()
                    return rows()

                monkeypatch.setattr(store, "_rows", readback)
            return append(store, kind, event, state)

        monkeypatch.setattr(op._OperationalRegister, "append", at_digest)
        monkeypatch.setattr(rt.StateStore, "append", observe)
        assert issue[0]()["phase"] == "ARCHIVED"
        assert at_boundary.is_set()
    folder = assert_archive(enrolled, sdk)
    # The critical window has ended. A later SQLite change is detected on reopen.
    with closing(sqlite3.connect(folder / rt.ATTEMPT)) as other:
        other.execute("UPDATE checkpoint SET payload='post-archive change' WHERE id=1")
        other.commit()
    with pytest.raises(ValueError, match="archive_changed"):
        with op._open_operational(sdk, enrolled[2]):
            pytest.fail("changed archive reopened")
    (done,), _ = durable_register(root)
    assert (
        done["artifacts"][rt.ATTEMPT]
        != hashlib.sha256((folder / rt.ATTEMPT).read_bytes()).hexdigest()
    )


def test_preexisting_writer_keeps_its_transaction(issue, enrolled, sdk, monkeypatch):
    handoff = rt._Attempt.handoff_archive
    observed = []

    def competing_writer(slot, book, event):
        with closing(sqlite3.connect(slot.store.path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            other.execute("UPDATE checkpoint SET payload='uncommitted competitor'")
            try:
                return handoff(slot, book, event)
            finally:
                observed.append(
                    (
                        other.in_transaction,
                        other.execute("SELECT payload FROM checkpoint").fetchone(),
                    )
                )
                other.rollback()

    monkeypatch.setattr(rt._Attempt, "handoff_archive", competing_writer)
    with pytest.raises(sqlite3.OperationalError) as caught:
        issue[0]()
    assert caught.value.sqlite_errorcode == sqlite3.SQLITE_BUSY
    assert observed == [(True, ("uncommitted competitor",))]
    done, state = durable_register(enrolled[0] / op.REGISTER)
    assert not done and state["active"]["phase"] == "POTENTIALLY_SENT"
    with op._open_operational(sdk, enrolled[2]) as book:
        assert book.state == state


@pytest.mark.parametrize("failure", ["commit_denied", "lost_readback", "release_denied"])
def test_archive_uncertainty_preserves_committed_result(issue, enrolled, sdk, monkeypatch, failure):
    root = enrolled[0] / op.REGISTER
    handoff, append = rt._Attempt.handoff_archive, rt.StateStore.append
    slots = []

    def deny(verb):
        def authorizer(action, name, *_):
            if action == sqlite3.SQLITE_TRANSACTION and name == verb:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        return authorizer

    def entering(slot, book, event):
        slots.append(slot)
        if failure == "release_denied":
            slot.store._connection.set_authorizer(deny("ROLLBACK"))
        return handoff(slot, book, event)

    def publishing(store, kind, event, state):
        if kind == "DONE":
            if failure == "commit_denied":
                store._connection.set_authorizer(deny("COMMIT"))
            if failure == "lost_readback":
                rows = store._rows

                def uncertain():
                    if not store._connection.in_transaction:
                        raise OSError("register readback interrupted")
                    return rows()

                monkeypatch.setattr(store, "_rows", uncertain)
        return append(store, kind, event, state)

    monkeypatch.setattr(rt._Attempt, "handoff_archive", entering)
    monkeypatch.setattr(rt.StateStore, "append", publishing)
    expected = {
        "commit_denied": StorageError,
        "lost_readback": OSError,
        "release_denied": sqlite3.DatabaseError,
    }
    with pytest.raises(expected[failure]) as caught:
        issue[0]()
    if failure == "release_denied":
        assert caught.value.sqlite_errorcode == sqlite3.SQLITE_AUTH
    if failure == "lost_readback":
        assert str(caught.value) == "register readback interrupted"
    (slot,) = slots
    assert slot.storage_fenced and slot.store._write_failed and not slot.diagnostics_open
    done, state = durable_register(root)
    if failure == "commit_denied":
        assert not done and state["active"]["cash_hold"] > 0 and state["pilot_consumed"]
        with pytest.raises(ValueError, match="operational_anchor_mismatch"):
            with op._open_operational(sdk, enrolled[2]):
                pytest.fail("higher witnesses must block reopening")
    else:
        assert_archive(enrolled, sdk)
