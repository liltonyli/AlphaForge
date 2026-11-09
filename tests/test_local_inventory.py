"""Synthetic local databases only; read paths are trapped against writable APIs."""

import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from threading import Event, Thread

import pytest
import test_coordination as coordination
import test_durable_execution as execution
import test_http_coordination as http

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.durable_execution import DurableExecutionCore
from alphaforge.paper.fake_models import FakeClockDomain
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakeStep
from alphaforge.paper.local_inventory import (
    InventoryCode as C,
)
from alphaforge.paper.local_inventory import (
    InventoryExpectation,
    InventoryProfile,
    _read_authorizer,
    inspect_local_inventory,
)
from alphaforge.paper.models import Holding, OrderIntent
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.storage import StateStore, _digest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


def core(s):
    return getattr(s.core, "_core", s.core)


def pin(s):
    """Synthetic writer-side registration. Production reader never learns its pins."""
    c = core(s)
    rows = c._store._expected
    state = loads(rows[1])
    info = s.path.stat()
    return InventoryExpectation(
        c._binding,
        InventoryProfile(c._profile),
        info.st_dev,
        info.st_ino,
        Path(str(s.path) + ".lock").stat().st_ino,
        f"incarnation-{state['epoch']}",
        state["epoch"],
        c._header.get("operator"),
        len(rows[2]),
        c._store._head,
        hashlib.sha256(rows[1].encode()).hexdigest(),
        s.at,
        s.at + timedelta(seconds=10),
        timedelta(seconds=2),
        "trusted_local_single_database",
    )


def manifest(parent):
    return {
        p.name: (p.lstat().st_ino, p.lstat().st_mode, hashlib.sha256(p.read_bytes()).hexdigest())
        for p in parent.iterdir()
        if p.is_file() and not p.is_symlink()
    }


@contextmanager
def traps():
    with pytest.MonkeyPatch.context() as m:

        def forbidden(*args, **kwargs):
            pytest.fail("read-only inspection reached writable storage/recovery")

        for cls, method in (
            (StateStore, "__init__"),
            (StateStore, "initialize"),
            (StateStore, "append"),
            (DurablePaperCore, "open"),
            (DurableExecutionCore, "open"),
            (DurableExecutionCore, "create"),
            (DurableExecutionCore, "_recover_interrupted"),
        ):
            m.setattr(cls, method, forbidden)
        connect, open_fd = sqlite3.connect, os.open

        def readonly_connect(database, **kwargs):
            # SQLite must never resolve a source pathname, even in mode=ro.
            assert type(database) is str and database == ":memory:"
            assert not kwargs.get("uri", False)
            return connect(database, **kwargs)

        def readonly_fd(path, flags, *args, **kwargs):
            assert flags & os.O_ACCMODE == os.O_RDONLY
            assert not flags & (os.O_CREAT | os.O_TRUNC)
            return open_fd(path, flags, *args, **kwargs)

        m.setattr(sqlite3, "connect", readonly_connect)
        m.setattr(os, "open", readonly_fd)
        yield


def observe(s, expected=None, clock=None):
    expected = pin(s) if expected is None else expected
    before = manifest(s.path.parent)
    with traps():
        report = inspect_local_inventory(expected, clock=clock or (lambda: s.at))
    assert manifest(s.path.parent) == before
    assert not report.trading_authorized
    public = report.to_json() + repr(report) + repr(expected)
    for secret in (expected.binding.account_id, str(s.path), expected.binding.database_id):
        assert secret not in public
    return report


@pytest.mark.parametrize("setup", [execution.Setup, coordination.Setup, http.Setup])
def test_empty_each_profile_repeated_read_is_nonmutating(tmp_path, setup):
    s = setup(tmp_path / "inventory.sqlite3")
    s.core.set_kill_switch(True)
    expected = pin(s)
    s.core.close()
    reports = [observe(s, expected) for _ in range(3)]
    assert reports[0] == reports[1] == reports[2]
    report = reports[0]
    assert report.code is C.OBSERVED
    e = report.evidence
    assert e.inventory_complete and e.recovery_complete and e.kill_switch_enabled
    assert e.reserved_cash == e.reserved_fees == 0
    assert e.reserved_shares == e.outstanding_order_ids == e.unresolved_order_ids == ()
    assert e.revision == expected.journal_sequence + 1
    assert e.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
    with pytest.raises(TypeError):
        bool(report)


@pytest.mark.parametrize("setup", [execution.Setup, coordination.Setup, http.Setup])
def test_running_owner_is_unavailable_even_same_process(tmp_path, setup):
    s = setup(tmp_path / "inventory.sqlite3")
    try:
        assert observe(s).code is C.UNAVAILABLE
    finally:
        s.core.close()


@pytest.mark.parametrize("setup", [execution.Setup, coordination.Setup, http.Setup])
def test_prepared_order_and_accepted_order_keep_cash_and_fees(tmp_path, setup):
    s = setup(tmp_path / "inventory.sqlite3")
    p, permit = s.ready()
    s.core.dispatch(p, permit)
    s.core.set_kill_switch(True)
    expected = pin(s)
    requests = tuple(s.transport.requests)
    s.core.close()
    r = observe(s, expected)
    assert r.code is C.BLOCKED and r.evidence.inventory_complete
    assert r.evidence.reserved_cash == D(200) and r.evidence.reserved_fees == D(1)
    assert len(r.evidence.outstanding_order_ids) == 1
    assert tuple(s.transport.requests) == requests


@pytest.mark.parametrize(
    "status,q,total,fee",
    [
        ("partially_filled", 1, "99", ".10"),
        ("pending_cancel", 1, "99", ".10"),
        ("canceled", 1, "99", ".10"),
        ("filled", 2, "198", ".20"),
        ("pending_replace", 0, "0", "0"),
        ("unknown", 0, "0", "0"),
    ],
)
def test_lifecycle_history_uses_existing_reservations(tmp_path, status, q, total, fee):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    p, permit = s.ready()
    s.core.dispatch(p, permit)
    s.transport._observations.append(FakeStep(s.observation(p, status, q, total, fee)))
    s.core.refresh(p)
    expected = pin(s)
    s.core.close()
    r = observe(s, expected)
    assert r.code is C.BLOCKED and r.evidence.inventory_complete
    assert r.evidence.reserved_cash == D(200) and r.evidence.reserved_fees == D(1)
    assert not r.evidence.recovery_complete
    assert len(s.transport.requests) == 1


@pytest.mark.parametrize("failure", [FakeFailure.TIMEOUT, FakeFailure.ACCEPT_THEN_TIMEOUT])
def test_uncertainty_and_restart_do_not_resubmit_or_release(tmp_path, failure):
    s = execution.Setup(
        tmp_path / "inventory.sqlite3", FakeExecutionTransport((FakeStep(failure),))
    )
    p, permit = s.ready()
    s.core.dispatch(p, permit)
    for restart in range(2):
        expected = pin(s)
        s.core.close()
        r = observe(s, expected)
        assert r.code is C.BLOCKED and not r.evidence.recovery_complete
        assert r.evidence.unresolved_order_ids == (p.order_id,)
        assert (r.evidence.reserved_cash, r.evidence.reserved_fees) == (D(200), D(1))
        if restart == 0:
            s.reopen()
    assert len(s.transport.requests) == 1


def test_contradictory_observations_remain_quarantined(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    p, permit = s.ready()
    s.core.dispatch(p, permit)
    s.transport._observations.append(
        FakeStep(
            s.observation(
                p,
                "filled",
                2,
                "198",
                ".10",
                clock_domain=FakeClockDomain.UNVERIFIED,
            )
        )
    )
    s.core.refresh(p)
    s.transport._observations.append(FakeStep(s.observation(p, event="regression")))
    s.core.refresh(p)
    expected = pin(s)
    s.core.close()
    r = observe(s, expected)
    assert r.evidence.unresolved_order_ids == (p.order_id,)
    assert not r.evidence.recovery_complete and r.evidence.kill_switch_enabled
    assert r.evidence.reserved_cash == D(200)


@pytest.mark.parametrize(
    "command,barrier",
    [
        (command, barrier)
        for command, barriers in (
            ("prepare", ("START", "PREPARED", "DONE")),
            ("dispatch", ("START", "PREPARED", "BROKER", "DONE")),
            ("refresh", ("START", "BROKER", "DONE")),
        )
        for barrier in barriers
    ],
)
def test_interrupted_tail_never_executes_recovery(tmp_path, monkeypatch, command, barrier):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    p = permit = None
    if command != "prepare":
        p, permit = s.ready()
    if command == "refresh":
        s.core.dispatch(p, permit)
    execution.interrupt(monkeypatch, barrier, after=True)
    with pytest.raises(execution.Crash):
        if command == "prepare":
            s.core.prepare(execution.intent(), "key")
        elif command == "dispatch":
            s.core.dispatch(p, permit)
        else:
            s.core.refresh(p)
    expected = pin(s)
    s.core.close()
    for _ in range(2):
        r = observe(s, expected)
        if barrier == "DONE":
            assert r.evidence is not None
        else:
            assert r.code is C.INCOMPLETE and r.evidence is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner_id", "incarnation-999"),
        ("owner_epoch", 999),
        ("journal_sequence", 999),
        ("journal_sha256", "f" * 64),
        ("checkpoint_sha256", "f" * 64),
        ("inode", 999),
        ("device", 999),
    ],
)
def test_independently_pinned_identity_and_tip_required(tmp_path, field, value):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = replace(pin(s), **{field: value})
    s.core.close()
    assert observe(s, expected).evidence is None


@pytest.mark.parametrize("binding_field", ["account_id", "database_id", "path"])
def test_cross_account_database_path_rejected(tmp_path, binding_field):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    value = {
        "account_id": "00000000-0000-0000-0000-000000000099",
        "database_id": "f" * 32,
        "path": str(tmp_path / "copy.sqlite3"),
    }[binding_field]
    expected = replace(pin(s), binding=replace(s.binding, **{binding_field: value}))
    s.core.close()
    assert observe(s, expected).evidence is None


def test_owner_restart_invalidates_old_anchor(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    old = pin(s)
    s.reopen()
    new = pin(s)
    s.core.close()
    assert observe(s, old).evidence is None
    r = observe(s, new)
    assert r.code is C.BLOCKED and not r.evidence.recovery_complete
    assert r.evidence.kill_switch_enabled


def test_stale_backup_same_inode_rejected_by_external_tip(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    old = s.path.read_bytes()
    s.core.prepare(execution.intent(), "new-order")
    expected = pin(s)
    s.core.close()
    s.path.write_bytes(old)  # Same inode; a path/inode check alone cannot detect rollback.
    assert observe(s, expected).evidence is None


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_any_sidecar_fails_before_sqlite_connect(tmp_path, monkeypatch, suffix):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    Path(str(s.path) + suffix).touch()
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: pytest.fail("sidecar preflight bypass"))
    assert observe(s, expected).evidence is None


@pytest.mark.parametrize(
    "kind",
    [
        "db_symlink",
        "lock_symlink",
        "db_hardlink",
        "lock_hardlink",
        "db_mode",
        "lock_mode",
        "directory_mode",
        "missing_lock",
    ],
)
def test_unsafe_filesystem_inputs(tmp_path, kind):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    lock = s.path.with_name(s.path.name + ".lock")
    target = lock if kind.startswith("lock") or kind == "missing_lock" else s.path
    if kind.endswith("symlink"):
        destination = tmp_path / "original"
        target.rename(destination)
        target.symlink_to(destination)
    elif kind.endswith("hardlink"):
        os.link(target, tmp_path / "alias")
    elif kind == "directory_mode":
        tmp_path.chmod(0o755)
    elif kind == "missing_lock":
        lock.unlink()
    else:
        target.chmod(0o644)
    assert observe(s, expected).evidence is None


@pytest.mark.parametrize("which", ["database", "lock"])
def test_path_replaced_during_collection_rejects_output(tmp_path, which):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    calls = []

    def clock():
        calls.append(True)
        if len(calls) == 2:
            path = s.path if which == "database" else Path(str(s.path) + ".lock")
            old = path.with_name("old-" + path.name)
            path.rename(old)
            shutil.copyfile(old, path)
            path.chmod(0o600)
        return s.at

    with traps():
        assert inspect_local_inventory(expected, clock=clock).evidence is None


@pytest.mark.parametrize(
    "change",
    [
        "version",
        "application",
        "schema",
        "journal",
        "sequence",
        "checkpoint",
        "orders",
        "reservation",
        "unknown_state",
    ],
)
def test_corruption_and_unknown_schema_fail_closed(tmp_path, change):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    s.core.prepare(execution.intent(), "key")
    expected = pin(s)
    s.core.close()
    with sqlite3.connect(s.path) as db:
        if change == "version":
            db.execute("PRAGMA user_version=1")
        elif change == "application":
            db.execute("PRAGMA application_id=0")
        elif change == "schema":
            db.execute("CREATE TABLE unexpected (x TEXT)")
        elif change == "journal":
            db.execute("UPDATE journal SET digest=? WHERE sequence=1", ("0" * 64,))
        elif change == "sequence":
            db.execute("DELETE FROM journal WHERE sequence=1")
        elif change == "checkpoint":
            db.execute("UPDATE checkpoint SET payload='{' ")
        elif change == "orders":
            db.execute("DELETE FROM orders")
        elif change == "reservation":
            db.execute("UPDATE orders SET reserved_cash='NaN'")
        else:
            state = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
            state["unrecognized"] = True
            db.execute("UPDATE checkpoint SET payload=?", (dumps(state),))
    assert observe(s, expected).evidence is None


def test_rehashed_journal_and_checkpoint_still_require_semantic_replay(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    with sqlite3.connect(s.path) as db:
        sequence, kind, encoded = db.execute(
            "SELECT sequence,kind,payload FROM journal ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        payload = loads(encoded)
        payload["state"]["epoch"] = 999
        previous = db.execute(
            "SELECT digest FROM journal WHERE sequence=?", (sequence - 1,)
        ).fetchone()[0]
        encoded = dumps(payload)
        head = _digest(previous, sequence, kind, encoded)
        checkpoint = dumps(payload["state"])
        db.execute(
            "UPDATE journal SET payload=?,digest=? WHERE sequence=?", (encoded, head, sequence)
        )
        db.execute("UPDATE checkpoint SET payload=?", (checkpoint,))
    # Even a caller supplying freshly forged pins cannot bypass replay equivalence.
    expected = replace(
        expected,
        journal_sha256=head,
        checkpoint_sha256=hashlib.sha256(checkpoint.encode()).hexdigest(),
    )
    assert observe(s, expected).code is C.INVALID


@pytest.mark.parametrize("kind", ["missing", "truncated", "wal_header"])
def test_invalid_file_never_creates_or_repairs(tmp_path, kind):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    if kind == "missing":
        s.path.unlink()
    elif kind == "truncated":
        s.path.write_bytes(b"SQLite format 3\0")
    else:
        content = bytearray(s.path.read_bytes())
        content[18:20] = b"\x02\x02"
        s.path.write_bytes(content)
    assert observe(s, expected).evidence is None


def test_schema_v1_has_no_execution_identity_and_is_not_migrated(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    s.path.unlink()
    legacy = DurablePaperCore.create(
        s.path,
        execution.PaperLimits(D(2000), D(2000), D(2000), ("SPY",), timedelta(seconds=30)),
        session_id="legacy",
        clock=lambda: s.at,
    )
    legacy.close()
    expected = replace(expected, inode=s.path.stat().st_ino)
    assert observe(s, expected).evidence is None


@pytest.mark.parametrize("offset", [-1, 10, 11])
def test_expired_or_future_registration(tmp_path, offset):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    assert observe(s, expected, lambda: s.at + timedelta(seconds=offset)).evidence is None


def test_collection_clock_rollback_or_excess_span(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    for offset in (-1, 3):
        times = iter((s.at, s.at + timedelta(seconds=offset)))
        assert observe(s, expected, lambda times=times: next(times)).evidence is None


def test_second_thread_cannot_start_writer_during_inspection(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    entered, finished = Event(), Event()
    results = []

    def writer():
        assert entered.wait(5)
        try:
            execution.DurableExecutionCore.open(s.path, binding=s.binding, clock=lambda: s.at)
        except execution.StorageError:
            results.append("locked")
        finally:
            finished.set()

    thread = Thread(target=writer)
    thread.start()
    calls = []

    def clock():
        calls.append(True)
        if len(calls) == 2:
            entered.set()
            assert finished.wait(5)
        return s.at

    before = manifest(tmp_path)
    report = inspect_local_inventory(expected, clock=clock)
    thread.join(5)
    assert results == ["locked"] and report.evidence is not None
    assert manifest(tmp_path) == before


def test_other_process_lease_blocks_inspection(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    script = """
import fcntl, os, sys
fd=os.open(sys.argv[1],os.O_RDONLY)
fcntl.flock(fd,fcntl.LOCK_EX)
print('locked',flush=True)
sys.stdin.readline()
os.close(fd)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(s.path) + ".lock"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout.readline().strip() == "locked"
        assert observe(s, expected).code is C.UNAVAILABLE
    finally:
        child.communicate("done\n", timeout=5)
    assert observe(s, expected).evidence is not None


@pytest.mark.parametrize(
    "action",
    [
        sqlite3.SQLITE_INSERT,
        sqlite3.SQLITE_UPDATE,
        sqlite3.SQLITE_DELETE,
        sqlite3.SQLITE_ATTACH,
        sqlite3.SQLITE_CREATE_TABLE,
        sqlite3.SQLITE_FUNCTION,
    ],
)
def test_sqlite_authorizer_denies_writes_and_extensions(action):
    assert _read_authorizer(action, "anything", None, None, None) == sqlite3.SQLITE_DENY


def test_readonly_sqlite_defense_rejects_direct_write(tmp_path):
    path = tmp_path / "synthetic.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE t (v INTEGER)")
    before = manifest(tmp_path)
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(_read_authorizer)
        for sql in (
            "INSERT INTO t VALUES(1)",
            "PRAGMA query_only=OFF",
            "ATTACH ':memory:' AS other",
        ):
            with pytest.raises(sqlite3.DatabaseError):
                db.execute(sql)
    finally:
        db.close()
    assert manifest(tmp_path) == before


def test_sell_share_reservations_and_local_holdings_remain_blocked(tmp_path, monkeypatch):
    original = execution.account
    monkeypatch.setattr(
        execution,
        "account",
        lambda *a, **kw: replace(original(*a, **kw), holdings=(Holding("SPY", 5),)),
    )
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    p = s.core.prepare(OrderIntent(OrderRequest("SPY", Side.SELL, 2), D(100), D(1)), "sale")
    s.core.set_kill_switch(True)
    expected = pin(s)
    s.core.close()
    r = observe(s, expected)
    assert r.code is C.BLOCKED and not r.evidence.recovery_complete
    assert r.evidence.reserved_shares == (("SPY", 2),)
    assert r.evidence.reserved_cash == 0 and r.evidence.reserved_fees == D(1)
    assert r.evidence.outstanding_order_ids == (p.order_id,)


def test_multiple_orders_sum_existing_reservations_once(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    s.core.prepare(execution.intent(q=2, fee=".25"), "first")
    s.core.prepare(execution.intent(q=3, fee=".75"), "second")
    s.core.set_kill_switch(True)
    expected = pin(s)
    s.core.close()
    r = observe(s, expected)
    assert (r.evidence.reserved_cash, r.evidence.reserved_fees) == (D(500), D(1))
    assert len(r.evidence.outstanding_order_ids) == 2


def test_completed_recovery_record_is_replayed_without_new_recovery(tmp_path, monkeypatch):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    p, permit = s.ready()
    with monkeypatch.context() as m:
        execution.interrupt(m, "PREPARED", after=True)
        with pytest.raises(execution.Crash):
            s.core.dispatch(p, permit)
    s.reopen()  # Explicit synthetic fixture recovery, outside the reader.
    expected = pin(s)
    s.core.close()
    report = observe(s, expected)
    assert report.code is C.BLOCKED and report.evidence.reserved_cash == D(200)
    assert report.evidence.unresolved_order_ids == (p.order_id,)


@pytest.mark.parametrize("mode", ["rollback_hot", "wal_sidecars"])
def test_actual_sqlite_process_crash_artifacts_rejected_without_repair(tmp_path, mode):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    script = """
import os, sqlite3, sys
c=sqlite3.connect(sys.argv[1])
if sys.argv[2]=='wal_sidecars':
 c.execute('PRAGMA journal_mode=WAL')
c.execute('BEGIN IMMEDIATE')
c.execute("UPDATE checkpoint SET payload='invalid synthetic payload'")
if sys.argv[2]=='wal_sidecars': c.commit()
os._exit(37)
"""
    result = subprocess.run([sys.executable, "-c", script, str(s.path), mode], check=False)
    assert result.returncode == 37
    assert Path(str(s.path) + ("-journal" if mode == "rollback_hot" else "-wal")).exists()
    for _ in range(2):
        assert observe(s, expected).evidence is None


@pytest.mark.parametrize("command", ["dispatch", "refresh"])
def test_process_exit_after_broker_commit_retains_unfinished_state(tmp_path, command):
    # Child creates only its own synthetic fixture. Parent pins committed rows
    # as test data; no production auto-registration API is supplied by the reader.
    path = tmp_path / "inventory.sqlite3"
    script = f"""
import os, sys
from pathlib import Path
sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
from test_durable_execution import Setup
from alphaforge.paper.storage import StateStore
s=Setup(Path(sys.argv[1]))
p,permit=s.ready()
if sys.argv[2]=='refresh': s.core.dispatch(p,permit)
original=StateStore.append
def crash(self,kind,payload,state):
 original(self,kind,payload,state)
 if kind=='BROKER': os._exit(38)
StateStore.append=crash
if sys.argv[2]=='dispatch':s.core.dispatch(p,permit)
else:s.core.refresh(p)
"""
    result = subprocess.run([sys.executable, "-c", script, str(path), command], check=False)
    assert result.returncode == 38
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        header = loads(db.execute("SELECT payload FROM header").fetchone()[0])
        checkpoint = db.execute("SELECT payload FROM checkpoint").fetchone()[0]
        sequence, head = db.execute(
            "SELECT sequence,digest FROM journal ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        assert db.execute("SELECT reserved_cash,reserved_fees FROM orders").fetchall() == [
            ("200", "1")
        ]
    b = header["binding"]
    expected = InventoryExpectation(
        execution.ExecutionBinding(b["account"], b["database"], b["path"]),
        InventoryProfile.FAKE,
        path.stat().st_dev,
        path.stat().st_ino,
        Path(str(path) + ".lock").stat().st_ino,
        "incarnation-1",
        1,
        None,
        sequence,
        head,
        hashlib.sha256(checkpoint.encode()).hexdigest(),
        execution.T,
        execution.T + timedelta(seconds=10),
        timedelta(seconds=2),
        "trusted_local_single_database",
    )
    before = manifest(tmp_path)
    for _ in range(3):
        with traps():
            r = inspect_local_inventory(expected, clock=lambda: execution.T)
        assert r.code is C.INCOMPLETE and r.evidence is None
        assert manifest(tmp_path) == before


def test_replaced_lease_before_inspection_is_not_a_new_ownership_proof(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    lock = Path(str(s.path) + ".lock")
    lock.rename(tmp_path / "old-lease")  # Original active owner still holds old inode.
    lock.touch(mode=0o600)
    try:
        assert observe(s, expected).evidence is None
    finally:
        s.core.close()


def test_raw_sqlite_lock_alone_is_not_the_supported_owner_lease(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    writer = sqlite3.connect(s.path)
    try:
        writer.execute("BEGIN EXCLUSIVE")
        # The snapshot parser does not open the source with SQLite. A bare SQL
        # lock with no byte changes is not an execution owner or a source of
        # freshness evidence. Supported writers MUST hold the StateStore lease;
        # active-owner rejection remains tested in this and separate processes.
        report = observe(s, expected)
        assert report.code is C.BLOCKED  # The persisted Kill Switch is disabled.
        assert report.evidence.revision == expected.journal_sequence + 1
        assert not report.evidence.kill_switch_enabled
    finally:
        writer.rollback()
        writer.close()


def test_risk_rejection_record_is_accounted_for_without_fabricated_reservations(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    with pytest.raises(execution.FakeError):
        s.core.prepare(execution.intent(q=100), "too-large")
    assert s.core._adapter._risk.orders  # Rejected row exists outside execution entries.
    s.core.set_kill_switch(True)
    expected = pin(s)
    s.core.close()
    report = observe(s, expected)
    assert report.evidence.inventory_complete
    assert report.evidence.reserved_cash == report.evidence.reserved_fees == 0
    assert report.evidence.outstanding_order_ids == ()


def test_wrong_profile_operator_and_snapshot_kind_are_rejected(tmp_path):
    s = coordination.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    for bad in (
        replace(expected, operator_id="different-operator"),
        replace(expected, profile=InventoryProfile.HTTP),
    ):
        assert observe(s, bad).evidence is None


def test_local_evidence_enters_existing_readiness_without_authorizing(tmp_path):
    s = coordination.Setup(tmp_path / "inventory.sqlite3")
    expected = pin(s)
    s.core.close()
    report = observe(s, expected)
    assert report.code is C.OBSERVED
    # Mixed synthetic/observed provenance is intentionally rejected by Readiness.
    evidence = replace(s.evidence, local=report.evidence)
    assessment = coordination.assess_readiness(s.request, evidence, s.policy, evaluated_at=s.at)
    assert not assessment.trading_authorized
    assert assessment.outcome.value != "READY_FOR_FUTURE_AUTHORIZATION"


def test_after_lease_release_new_owner_invalidates_prior_snapshot(tmp_path):
    s = execution.Setup(tmp_path / "inventory.sqlite3")
    s.core.set_kill_switch(True)
    expected = pin(s)
    s.core.close()
    assert observe(s, expected).code is C.OBSERVED
    s.reopen()
    updated = pin(s)
    s.core.close()
    assert observe(s, expected).evidence is None
    assert observe(s, updated).evidence.recovery_complete is False
