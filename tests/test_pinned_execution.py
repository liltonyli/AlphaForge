"""Independent pins and writer-owned preflight on disposable synthetic databases."""

import hashlib
import os
import sqlite3
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
import test_http_coordination as http
import test_local_inventory as inventory

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.dispatch_control import DispatchControl
from alphaforge.paper.fake_models import FakeError
from alphaforge.paper.guarded_http import GuardedHTTPPaperCoordinator, _GuardedHTTPCore
from alphaforge.paper.http_coordination import _HTTPCore
from alphaforge.paper.pinned_storage import ExecutionOpenAnchor
from alphaforge.paper.storage import StateStore, StorageError


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    http.offline.__wrapped__(monkeypatch)


class Setup(http.Setup):
    def __init__(self, path, transport=None):
        with patch.object(http, "HTTPPaperCoordinator", GuardedHTTPPaperCoordinator):
            super().__init__(path, transport)

    def reopen(self, transport=None):
        expected = anchor(self)
        self.core.close()
        self.transport = self.transport if transport is None else transport
        self.core = GuardedHTTPPaperCoordinator.open_pinned(
            expected, clock=lambda: self.at, transport=self.transport
        )
        return self.core


def anchor(s):
    """Synthetic writer-retained anchor, never a production discovery/refresh API."""
    c = getattr(s.core, "_core", s.core)
    rows = c._store._expected
    state = loads(rows[1])
    info, lock = s.path.stat(), Path(str(s.path) + ".lock").stat()
    return ExecutionOpenAnchor(
        2,
        c._profile,
        c._binding.account_id,
        c._binding.database_id,
        c._binding.path,
        info.st_dev,
        info.st_ino,
        lock.st_dev,
        lock.st_ino,
        c._header.get("operator"),
        c._header.get("deployment"),
        f"incarnation-{state['epoch']}",
        state["epoch"],
        len(rows[2]),
        c._store._head,
        hashlib.sha256(rows[1].encode("ascii")).hexdigest(),
        state["risk"]["account"].revision,
        s.at,
        s.at + timedelta(seconds=10),
        timedelta(seconds=5),
    )


def open_pinned(s, expected, *, clock=None):
    return GuardedHTTPPaperCoordinator.open_pinned(
        expected, transport=s.transport, clock=clock or (lambda: s.at)
    )


def test_observer_releases_then_writer_owns_one_lease_continuously(tmp_path, monkeypatch):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    observation = inventory.pin(s)
    s.core.close()
    assert inventory.observe(s, observation).evidence is not None
    store = StateStore.acquire_pinned(expected, clock=lambda: s.at)
    try:
        assert not hasattr(store, "_expected") and store._connection is None
        candidate = store.read_candidate()
        assert not hasattr(store, "_expected") and store._connection is None
        with pytest.raises(StorageError):
            store.read()
        for _ in range(2):
            with pytest.raises(StorageError):
                StateStore.acquire_pinned(expected, clock=lambda: s.at)
        store._accept_candidate(candidate)
        assert store._expected == candidate.rows
        store.assert_revision()
        with pytest.raises(StorageError):
            StateStore.acquire_pinned(expected, clock=lambda: s.at)
    finally:
        store.close()


@pytest.mark.parametrize("profile", ["fake", "coordination", "http"])
def test_each_legacy_profile_retains_replay_and_optional_pinned_startup(tmp_path, profile):
    import test_coordination
    import test_durable_execution

    from alphaforge.paper.coordination import _CoordinationCore
    from alphaforge.paper.durable_execution import DurableExecutionCore

    setup, core_type = {
        "fake": (test_durable_execution.Setup, DurableExecutionCore),
        "coordination": (test_coordination.Setup, _CoordinationCore),
        "http": (http.Setup, _HTTPCore),
    }[profile]
    s = setup(tmp_path / "legacy.sqlite3")
    expected = anchor(s)
    s.core.close()
    core = core_type.open_pinned(expected, clock=lambda: s.at, transport=s.transport)
    assert core.kill_switch and core._epoch == 2
    core.close()


def test_order_identifier_subclass_cannot_execute_code_under_control_lock():
    class Hostile(str):
        def __hash__(self):
            pytest.fail("untrusted hashing callback")

    from alphaforge.paper.models import PaperError

    with pytest.raises(PaperError):
        DispatchControl().admit(Hostile("order"))


def test_original_gap_modification_is_rejected_without_refresh(tmp_path):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.reopen()  # Competing incarnation commits after observer capture.
    s.core.close()
    before = s.path.read_bytes()
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert s.path.read_bytes() == before


@pytest.mark.parametrize(
    "field,value",
    [
        ("account_id", "00000000-0000-0000-0000-000000000009"),
        ("database_id", "e" * 32),
        ("profile", "offline-single-order-http-v1"),
        ("owner_epoch", 2),
        ("owner_id", "another-owner"),
        ("account_revision", 2),
        ("operator_id", "another-operator"),
        ("deployment", "other-mode"),
        ("journal_sequence", 1),
        ("journal_sha256", "e" * 64),
        ("checkpoint_sha256", "e" * 64),
        ("inode", 99999),
        ("lock_inode", 99999),
        ("lock_device", 99999),
    ],
)
def test_external_mismatches_never_promote_or_write(tmp_path, field, value):
    s = Setup(tmp_path / "p.sqlite3")
    expected = replace(anchor(s), **{field: value})
    s.core.close()
    before = inventory.manifest(tmp_path)
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("sidecar", ["-journal", "-wal", "-shm"])
def test_sidecars_fail_before_any_source_sqlite_open(tmp_path, sidecar, monkeypatch):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    Path(str(s.path) + sidecar).write_bytes(b"")
    before = inventory.manifest(tmp_path)
    original = sqlite3.connect

    def memory_only(path, *args, **kwargs):
        assert path == ":memory:"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", memory_only)
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize(
    "target,attack",
    [
        ("db", "symlink"),
        ("db", "hardlink"),
        ("lock", "symlink"),
        ("lock", "hardlink"),
        ("db", "missing"),
        ("lock", "missing"),
    ],
)
def test_unsafe_or_missing_source_is_not_created_or_followed(tmp_path, target, attack):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    path = s.path if target == "db" else Path(str(s.path) + ".lock")
    backup = tmp_path / (target + ".backup")
    path.rename(backup)
    if attack == "symlink":
        path.symlink_to(backup)
    elif attack == "hardlink":
        os.link(backup, path)
    before = inventory.manifest(tmp_path)
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("boundary", ["candidate", "accept"])
@pytest.mark.parametrize("target", ["db", "lock"])
def test_replacement_under_lease_is_rejected(tmp_path, boundary, target):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    store = StateStore.acquire_pinned(expected, clock=lambda: s.at)
    try:
        candidate = store.read_candidate() if boundary == "accept" else None
        path = s.path if target == "db" else Path(str(s.path) + ".lock")
        data = path.read_bytes()
        path.rename(tmp_path / (target + ".old"))
        path.write_bytes(data)
        path.chmod(0o600)
        before = inventory.manifest(tmp_path)
        with pytest.raises(StorageError):
            store.read_candidate() if boundary == "candidate" else store._accept_candidate(
                candidate
            )
        assert inventory.manifest(tmp_path) == before
    finally:
        store.close()


def test_candidate_cannot_be_forged_and_pinned_read_does_not_refresh_expected(tmp_path):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    store = StateStore.acquire_pinned(expected, clock=lambda: s.at)
    try:
        candidate = store.read_candidate()
        with pytest.raises(StorageError):
            store._accept_candidate(replace(candidate))
        store._accept_candidate(candidate)
        with pytest.raises(StorageError):
            store.assert_revision(("forged",))
        with pytest.raises(StorageError):
            store._accept_candidate(candidate)
        assert store.read()[0]["profile"] == expected.profile
    finally:
        store.close()


def test_deterministic_history_is_validated_before_writable_acceptance(tmp_path, monkeypatch):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    before = inventory.manifest(tmp_path)

    def reject(*args, **kwargs):
        raise StorageError()

    monkeypatch.setattr(_GuardedHTTPCore, "_load_history", reject)
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert inventory.manifest(tmp_path) == before


@pytest.mark.parametrize("clock_delta", [timedelta(seconds=10), timedelta(microseconds=-1)])
def test_expiry_and_clock_rollback_do_not_write(tmp_path, clock_delta):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    before = inventory.manifest(tmp_path)
    with pytest.raises(StorageError):
        open_pinned(s, expected, clock=lambda: s.at + clock_delta)
    assert inventory.manifest(tmp_path) == before


def test_clock_span_includes_replay_and_promotion(tmp_path, monkeypatch):
    s = Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    before = inventory.manifest(tmp_path)
    now = [s.at]
    original = _GuardedHTTPCore._load_history

    def delayed(self, *args):
        value = original(self, *args)
        now[0] += timedelta(seconds=6)
        return value

    monkeypatch.setattr(_GuardedHTTPCore, "_load_history", delayed)
    with pytest.raises(StorageError):
        open_pinned(s, expected, clock=lambda: now[0])
    assert inventory.manifest(tmp_path) == before


def test_new_incarnation_is_killed_and_old_permit_is_invalid(tmp_path):
    s = Setup(tmp_path / "p.sqlite3")
    binding, permit = s.ready()
    epoch = s.core.owner_epoch
    s.reopen()
    assert s.core.owner_epoch == epoch + 1 and s.core.inspect().kill_switch
    assert s.core.control_status[1] and s.core.inspect().recovery_required
    assert s.core.dispatch(binding, permit).outcome.value == "BLOCKED"
    assert not s.transport.requests
    s.core.close()


def test_legacy_profile_still_opens_normally_and_can_be_pinned(tmp_path):
    s = http.Setup(tmp_path / "p.sqlite3")
    expected = anchor(s)
    s.core.close()
    c = _HTTPCore.open_pinned(expected, clock=lambda: s.at, transport=s.transport)
    assert c.kill_switch and c._epoch == 2
    c.close()
    s.reopen()
    assert s.core.owner_epoch == 3
    s.core.close()
    with pytest.raises(FakeError):
        GuardedHTTPPaperCoordinator.open(s.path)


def test_dispatch_control_has_no_reusable_stop_or_attempt_ticket():
    c = DispatchControl()
    g = c.status[0]
    assert c.rearm(g)
    assert c.admit("one")[3] and not c.admit("one")[3]
    ticket = c.register_stop()
    assert c.status[2] == 1
    assert not c.admit("two")[3]
    assert not c._complete_stop(object(), persisted=True)
    assert not c.rearm(c.status[0])
    assert c._complete_stop(ticket, persisted=True)
    assert not c._complete_stop(ticket, persisted=True)
    assert c.rearm(c.status[0])


def test_stop_failure_remains_pending_and_fenced():
    c = DispatchControl()
    ticket = c.register_stop()
    assert not c._complete_stop(ticket, persisted=False)
    assert c.status[2:] == (1, True)
    assert not c.rearm(c.status[0]) and not c.admit("new")[3]


@pytest.mark.parametrize(
    "sql",
    [
        "PRAGMA user_version=1",
        "PRAGMA application_id=0",
        "CREATE TABLE unexpected (x TEXT)",
        "UPDATE checkpoint SET payload='{'",
        "DELETE FROM journal WHERE sequence=1",
        "UPDATE journal SET digest='bad' WHERE sequence=1",
        "DELETE FROM orders",
        "UPDATE orders SET reserved_cash='0'",
    ],
)
def test_corrupt_schema_history_materialization_and_reservations_fail_without_writes(tmp_path, sql):
    s = Setup(tmp_path / "corrupt.sqlite3")
    s.ready()
    expected = anchor(s)
    s.core.close()
    with sqlite3.connect(s.path) as db:
        db.execute(sql)
    before = inventory.manifest(tmp_path)
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert inventory.manifest(tmp_path) == before


def test_rehashed_unknown_decision_rejected_before_baseline_promotion(tmp_path):
    from alphaforge.paper.storage import _digest

    s = Setup(tmp_path / "unknown.sqlite3")
    binding, permit = s.ready()
    s.transport.script(submissions=(s.reply(binding),))
    s.core.dispatch(binding, permit)
    expected = anchor(s)
    s.core.close()
    with sqlite3.connect(s.path) as db:
        header = db.execute("SELECT payload FROM header").fetchone()[0]
        previous = hashlib.sha256(header.encode("ascii")).hexdigest()
        for seq, kind, encoded in db.execute(
            "SELECT sequence,kind,payload FROM journal"
        ).fetchall():
            payload = loads(encoded)
            if kind == "PREPARED" and "decision" in payload:
                payload["decision"] = (99, *payload["decision"][1:])
                encoded = dumps(payload)
            previous = _digest(previous, seq, kind, encoded)
            db.execute(
                "UPDATE journal SET payload=?,digest=? WHERE sequence=?", (encoded, previous, seq)
            )
    expected = replace(expected, journal_sha256=previous)
    before = inventory.manifest(tmp_path)
    with pytest.raises(StorageError):
        open_pinned(s, expected)
    assert inventory.manifest(tmp_path) == before


def test_no_candidate_promotion_on_clock_rollback_after_read(tmp_path):
    s = Setup(tmp_path / "rollback.sqlite3")
    expected = anchor(s)
    s.core.close()
    samples = iter((s.at, s.at, s.at - timedelta(microseconds=1)))
    store = StateStore.acquire_pinned(expected, clock=lambda: next(samples))
    try:
        candidate = store.read_candidate()
        before = inventory.manifest(tmp_path)
        with pytest.raises(StorageError):
            store._accept_candidate(candidate)
        assert not hasattr(store, "_expected") and store._connection is None
        assert inventory.manifest(tmp_path) == before
    finally:
        store.close()
