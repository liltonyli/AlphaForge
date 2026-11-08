"""Synthetic local SQLite/restart tests; no credential files, network or broker APIs."""

import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
from threading import Barrier, Event

import pytest

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.paper import (
    AccountState,
    Code,
    DurablePaperCore,
    FailureMode,
    Holding,
    OrderIntent,
    OrderState,
    PaperError,
    PaperLimits,
    Quote,
    StorageError,
)
from alphaforge.paper.codec import dumps, loads

NOW = datetime(2026, 11, 9, 15, tzinfo=UTC)  # Authored, not market evidence.


def limits():
    return PaperLimits(D("2000"), D("2000"), D("2000"), ("SPY", "QQQ"), timedelta(seconds=30))


def account(revision=1, sequence=0, cash="2000", holdings=()):
    return AccountState(
        revision,
        sequence,
        NOW,
        D(cash),
        D(cash),
        holdings,
        (Quote("SPY", D("100"), NOW), Quote("QQQ", D("100"), NOW)),
    )


def intent(shares=1, symbol="SPY", fee="0", side=Side.BUY):
    return OrderIntent(OrderRequest(symbol, side, shares), D("100"), D(fee))


def create(path, *, failure=FailureMode.NONE, cash="2000", holdings=()):
    core = DurablePaperCore.create(
        path, limits(), session_id="durable", clock=lambda: NOW, failure=failure
    )
    core.initialize_fresh(account(cash=cash, holdings=holdings))
    core.set_kill_switch(False)
    return core


def reopen(path):
    return DurablePaperCore.open(path, clock=lambda: NOW)


def rearm(core, revision=2, cash="2000", holdings=()):
    core.update_account(account(revision, len(core.mock_events), cash, holdings))
    core.set_kill_switch(False)


def test_restart_keeps_ids_keys_pending_reservations_and_kills(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(15, fee="5"), "same-key")
        assert order.state == OrderState.SUBMITTED
        before = core.audit_json()
    with reopen(path) as restored:
        assert restored.kill_switch and not restored.recovery_required
        assert restored.orders == (order,)
        assert restored.submit(intent(15, fee="5"), "same-key") == order
        assert restored.mock_submit_calls == 1
        assert restored.submit(intent(), "stopped").reason == Code.KILL_ON
        restored.set_kill_switch(False)
        assert restored.submit(intent(), "unreconciled").reason == Code.ACCOUNT_UNKNOWN
        rearm(restored)
        assert restored.submit(intent(5), "over").reason == Code.BUYING_POWER
        assert restored.submit(intent(4), "room").state == OrderState.SUBMITTED
        assert json.loads(restored.audit_json())[: len(json.loads(before))] == json.loads(before)
        assert restored.orders[0].reserved_cash == D("1500")
        assert restored.orders[0].reserved_fees == D("5")
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT client_key, reserved_cash, reserved_fees FROM orders").fetchall()
        assert ("same-key", "1500", "5") in rows


def test_partial_fill_across_multiple_restarts_has_no_double_count(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(8, fee="8"), "buy")
        event = core.mock_fill(order.order_id, 3, D("99"), D("3"), NOW)
        core.receive(event)
    with reopen(path) as core:
        assert core.orders[0].filled_quantity == 3
        assert core.orders[0].filled_notional == D("297")
        assert core.orders[0].reserved_cash == D("500")
        assert core.orders[0].reserved_fees == D("5")
        # 2000 - 297 - 3 = 1700; 505 reserved, leaving 1195.
        rearm(core, cash="1700", holdings=(Holding("SPY", 3),))
        assert core.submit(intent(12), "over").reason == Code.BUYING_POWER
        assert core.submit(intent(11, fee="95"), "exact").state == OrderState.SUBMITTED
        core.receive(event)
        assert core.orders[0].filled_quantity == 3
    with reopen(path) as core:
        assert core.orders[0].filled_quantity == 3
        assert core.orders[-1].reserved_cash == D("1100")
        assert core.mock_submit_calls == 2


def test_unconsumed_durable_fill_is_reconciled_without_submission(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(2), "buy")
        core.mock_fill(order.order_id, 1, D("99"), D("0"), NOW)
        assert core.orders[0].filled_quantity == 0
    with reopen(path) as core:
        assert core.orders[0].state == OrderState.PARTIALLY_FILLED
        assert core.orders[0].filled_notional == D("99")
        assert core.mock_submit_calls == 1
        assert core.kill_switch
        core.set_kill_switch(False)
        assert core.submit(intent(), "stale").reason == Code.ACCOUNT_UNKNOWN


def test_terminal_keys_and_cancel_survive_restart(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        a = core.submit(intent(2), "cancel-me")
        canceled = core.cancel(a.order_id)
        b = core.submit(intent(), "fill-me")
        filled = core.receive(core.mock_fill(b.order_id, 1, D("100"), D("0"), NOW))
    with reopen(path) as core:
        assert core.submit(intent(2), "cancel-me") == canceled
        assert core.submit(intent(), "fill-me") == filled
        assert core.mock_submit_calls == 2
        with pytest.raises(PaperError, match="idempotency_key_conflict"):
            core.submit(intent(3), "cancel-me")
        assert core.cancel(a.order_id) == canceled


@pytest.mark.parametrize("same_key", [True, False])
def test_simultaneous_keys_and_buying_power_are_serialized(tmp_path, same_key):
    path = tmp_path / "paper.sqlite3"
    with create(path, cash="1000") as core:
        barrier = Barrier(12)

        def submit(i):
            barrier.wait(timeout=10)
            return core.submit(intent(6), "same" if same_key else f"key-{i}")

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(submit, range(12)))
        assert len({o.order_id for o in results if o.state == OrderState.SUBMITTED}) == 1
        assert core.mock_submit_calls == 1
    with reopen(path) as core:
        assert sum(o.state == OrderState.SUBMITTED for o in core.orders) == 1


CRASH_SCRIPT = """
import os, sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from alphaforge.paper import DurablePaperCore, OrderIntent
from alphaforge.backtesting.models import OrderRequest, Side
at = datetime(2026,11,9,15,tzinfo=UTC)
core = DurablePaperCore.open(Path(sys.argv[1]), clock=lambda:at)
from alphaforge.paper import AccountState, Quote
core.update_account(AccountState(2, len(core.mock_events), at, Decimal('2000'), Decimal('2000'), (),
    (Quote('SPY',Decimal('100'),at), Quote('QQQ',Decimal('100'),at))))
core.set_kill_switch(False)
original = core._store.append
def crash(kind, payload, state):
    original(kind, payload, state)
    if kind == sys.argv[2]: os._exit(73)
core._store.append = crash
core.submit(OrderIntent(OrderRequest('SPY',Side.BUY,15),Decimal('100'),Decimal('5')), 'crash-key')
raise AssertionError('crash boundary not reached')
"""


@pytest.mark.parametrize("boundary", ["START", "PREPARED", "BROKER", "DONE"])
def test_real_process_death_at_submission_boundaries(tmp_path, boundary):
    path = tmp_path / "paper.sqlite3"
    create(path).close()
    child = subprocess.run(
        [sys.executable, "-B", "-c", CRASH_SCRIPT, str(path), boundary],
        env={"PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"), "PATH": os.defpath},
        capture_output=True,
        timeout=20,
    )
    assert child.returncode == 73, child.stderr.decode()
    with reopen(path) as core:
        assert core.kill_switch
        order = next(o for o in core.orders if o.idempotency_key == "crash-key")
        assert order.reserved_cash == D("1500") and order.reserved_fees == D("5")
        assert core.submit(intent(15, fee="5"), "crash-key") == order
        assert core.mock_submit_calls == (1 if boundary in ("BROKER", "DONE") else 0)
        if boundary in ("START", "PREPARED"):
            assert core.recovery_required and not order.acknowledged
            with pytest.raises(PaperError, match="recovery_required"):
                core.set_kill_switch(False)
        else:
            assert not core.recovery_required and order.acknowledged
            rearm(core, revision=3)
            assert core.submit(intent(5), "over").reason == Code.BUYING_POWER
    with reopen(path) as core:
        assert core.mock_submit_calls == (1 if boundary in ("BROKER", "DONE") else 0)


def test_uncertain_accepted_mock_is_reconciled_not_retried(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path, failure=FailureMode.UNCERTAIN) as core:
        order = core.submit(intent(), "uncertain")
        assert not order.acknowledged and core.recovery_required
    with reopen(path) as core:
        assert core.orders[0].acknowledged and not core.recovery_required
        assert core.mock_submit_calls == 1
        assert core.submit(intent(), "uncertain").order_id == order.order_id


@pytest.mark.parametrize("fault", ["version", "record", "hash", "truncated", "projection"])
def test_corrupt_or_incompatible_database_rejected(tmp_path, fault):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(), "key")
    with sqlite3.connect(path) as db:
        if fault == "version":
            db.execute("PRAGMA user_version = 999")
        elif fault == "record":
            db.execute("UPDATE checkpoint SET payload = '{}' ")
        elif fault == "hash":
            db.execute("UPDATE journal SET digest = 'bad' WHERE sequence=1")
        elif fault == "truncated":
            db.execute("DELETE FROM journal WHERE sequence=1")
        elif fault == "projection":
            db.execute("UPDATE orders SET reserved_cash = '0'")
    with pytest.raises(StorageError):
        reopen(path)


def test_missing_database_never_becomes_a_fresh_session(tmp_path):
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(StorageError):
        reopen(path)
    assert not path.exists()


def test_exclusive_lifetime_lease_and_no_overwrite(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        with pytest.raises(StorageError):
            reopen(path)
        with pytest.raises(StorageError):
            create(path)
        core.submit(intent(), "still-owner")
    before = path.read_bytes()
    with pytest.raises(StorageError):
        create(path)
    assert path.read_bytes() == before
    reopen(path).close()


def test_out_of_order_event_fence_is_durable(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(3), "key")
        core.mock_fill(order.order_id, 1, D("100"), D("0"), NOW)
        second = core.mock_fill(order.order_id, 1, D("100"), D("0"), NOW)
        with pytest.raises(PaperError, match="invalid_event"):
            core.receive(second)
        assert core.recovery_required
    with reopen(path) as core:
        assert core.orders[0].filled_quantity == 2
        assert core.recovery_required and core.kill_switch
        with pytest.raises(PaperError, match="recovery_required"):
            core.set_kill_switch(False)


def test_codec_exact_types_and_decimal_not_float():
    values = (D("1000000000000000000"), D("0.000000000000000000000001"), True, 1, "1", None)
    assert loads(dumps(values)) == values
    assert dumps(True) != dumps(1) != dumps("1")
    for value in ('{"x":1,"x":2}', "0.75", "NaN", '{"decimal":"Infinity"}'):
        with pytest.raises((PaperError, ValueError)):
            loads(value)


@pytest.mark.parametrize("boundary", ["PREPARED", "BROKER"])
def test_crash_during_cancel_preserves_unresolved_transport(tmp_path, boundary):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(15), "open")
    script = """
import os, sys
from datetime import UTC, datetime
from pathlib import Path
from alphaforge.paper import DurablePaperCore
core = DurablePaperCore.open(Path(sys.argv[1]), clock=lambda:datetime(2026,11,9,15,tzinfo=UTC))
original = core._store.append
def crash(kind, payload, state):
    original(kind, payload, state)
    if kind == sys.argv[2]: os._exit(73)
core._store.append = crash
core.cancel(core.orders[0].order_id)
"""
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, str(path), boundary],
        env={"PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"), "PATH": os.defpath},
        capture_output=True,
        timeout=20,
    )
    assert child.returncode == 73, child.stderr.decode()
    for _ in range(2):
        with reopen(path) as core:
            if boundary == "PREPARED":
                assert core.recovery_required
                assert core.orders[0].state == OrderState.SUBMITTED
                assert core.orders[0].reserved_cash == D("1500")
                assert len(core.mock_events) == 1  # Never resend the cancellation.
                with pytest.raises(PaperError, match="recovery_required"):
                    core.set_kill_switch(False)
            else:
                assert not core.recovery_required
                assert core.orders[0].state == OrderState.CANCELED
                assert core.orders[0].reserved_cash == 0
            assert core.orders[0].order_id == order.order_id


def test_database_lock_fails_before_acceptance_and_fences_owner(tmp_path):
    path = tmp_path / "paper.sqlite3"
    core = create(path)
    with sqlite3.connect(path) as blocker:
        blocker.execute("BEGIN IMMEDIATE")
        with pytest.raises(StorageError):
            core.submit(intent(), "locked")
        assert core.kill_switch and core.recovery_required
        assert core.mock_submit_calls == 0
        blocker.rollback()
    with pytest.raises(StorageError):
        core.submit(intent(), "cannot-resume-after-storage-error")
    core.close()
    with reopen(path) as recovered:
        assert recovered.mock_submit_calls == 0


@pytest.mark.parametrize("boundary", ["START", "PREPARED", "BROKER", "DONE"])
def test_transaction_rollback_at_each_boundary(tmp_path, boundary, monkeypatch):
    path = tmp_path / "paper.sqlite3"
    core = create(path)
    original = core._store.append

    class FailingConnection:
        def __getattr__(self, name):
            return getattr(connection, name)

        def execute(self, sql, *args):
            if sql == "DELETE FROM orders":
                raise sqlite3.OperationalError("synthetic-private-failure")
            return connection.execute(sql, *args)

    connection = core._store._connection

    def fail_transaction(kind, payload, state):
        if kind == boundary:
            core._store._connection = FailingConnection()
        return original(kind, payload, state)

    monkeypatch.setattr(core._store, "append", fail_transaction)
    with pytest.raises(StorageError) as failure:
        core.submit(intent(15, fee="5"), "atomic")
    assert str(failure.value) == "storage_failure"
    assert "synthetic-private-failure" not in core.audit_json()
    assert core.kill_switch and core.recovery_required
    core.close()
    with sqlite3.connect(path) as db:
        # Failed INSERT/checkpoint/projection changes all rolled back together.
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    with reopen(path) as recovered:
        assert recovered.kill_switch
        if boundary == "START":
            assert not recovered.orders
        else:
            assert recovered.orders[0].reserved_cash == D("1500")
            assert recovered.orders[0].reserved_fees == D("5")
            assert recovered.mock_submit_calls == (1 if boundary == "DONE" else 0)
            assert recovered.recovery_required == (boundary != "DONE")


def test_prepared_order_key_reservation_and_audit_are_committed_before_mock(tmp_path, monkeypatch):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        raw = core._raw["submit"]

        def inspect_then_submit(order, at):
            with sqlite3.connect(path) as db:
                row = db.execute("SELECT * FROM orders").fetchone()
                snapshot = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
                assert db.execute(
                    "SELECT kind FROM journal ORDER BY sequence DESC LIMIT 1"
                ).fetchone() == ("PREPARED",)
            assert row[0:2] == (order.order_id, "atomic")
            assert row[3:] == ("1500", 0, "5")
            assert snapshot["orders"][0].state == OrderState.SUBMITTED
            assert snapshot["audit"][-1].code == Code.SUBMITTED
            return raw(order, at)

        monkeypatch.setitem(core._raw, "submit", inspect_then_submit)
        assert core.submit(intent(15, fee="5"), "atomic").acknowledged
    reopen(path).close()


@pytest.mark.parametrize("fault", ["db-symlink", "lock-symlink", "bytes", "schema"])
def test_unsafe_or_unrecognized_files_fail_closed(tmp_path, fault):
    path = tmp_path / "paper.sqlite3"
    if fault in ("bytes", "schema"):
        if fault == "bytes":
            path.write_bytes(b"not a database")
        else:
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE unrelated (x)")
    else:
        target = tmp_path / "target.sqlite3"
        target.write_bytes(b"must stay intact")
        link = path if fault == "db-symlink" else path.with_name(path.name + ".lock")
        link.symlink_to(target)
    with pytest.raises(StorageError):
        reopen(path)
    if fault.endswith("symlink"):
        assert target.read_bytes() == b"must stay intact"


@pytest.mark.parametrize("replace_file", ["database", "lease"])
def test_path_replacement_during_session_fences_before_transport(tmp_path, replace_file):
    path = tmp_path / "paper.sqlite3"
    core = create(path)
    victim = path if replace_file == "database" else path.with_name(path.name + ".lock")
    original = tmp_path / "preserved"
    victim.rename(original)
    victim.write_bytes(b"replacement")
    with pytest.raises(StorageError):
        core.submit(intent(), "unsafe")
    assert core.kill_switch and core.mock_submit_calls == 0
    core.close()


def test_kill_is_persistent_and_concurrent_requests_after_stop_cannot_submit(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        open_order = core.submit(intent(2), "open")
        core.set_kill_switch(True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda n: core.submit(intent(), f"stop-{n}"), range(16)))
        assert all(o.reason == Code.KILL_ON for o in results)
        assert core.mock_submit_calls == 1
    with sqlite3.connect(path) as db:
        snapshot = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
        assert snapshot["killed"] is True
    with reopen(path) as core:
        assert core.kill_switch
        assert core.orders[0].order_id == open_order.order_id
        assert core.orders[0].reserved_cash == D("200")
        core.receive(core.mock_fill(open_order.order_id, 1, D("100"), D("0"), NOW))
        core.cancel(open_order.order_id)
        assert core.orders[0].state == OrderState.CANCELED


def test_closed_and_uninitialized_sessions_cannot_trade(tmp_path):
    path = tmp_path / "paper.sqlite3"
    core = DurablePaperCore.create(path, limits(), session_id="fresh", clock=lambda: NOW)
    assert core.recovery_required and core.kill_switch
    assert core.submit(intent(), "early").reason == Code.KILL_ON
    core.close()
    with pytest.raises(StorageError):
        core.submit(intent(), "closed")
    with reopen(path) as core:
        assert core.recovery_required and core.kill_switch
        core.initialize_fresh(account())
        core.set_kill_switch(False)
        assert core.submit(intent(), "initialized").state == OrderState.SUBMITTED


def test_schema_and_recorded_states_reject_tampering_even_with_rehashed_journal(tmp_path):
    import hashlib

    from alphaforge.paper.storage import _digest

    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(2), "key")
    with sqlite3.connect(path) as db:
        previous = hashlib.sha256(
            db.execute("SELECT payload FROM header").fetchone()[0].encode()
        ).hexdigest()
        for sequence, kind, payload in db.execute(
            "SELECT sequence, kind, payload FROM journal ORDER BY sequence"
        ).fetchall():
            decoded = loads(payload)
            if kind == "PREPARED":
                order = decoded["state"]["orders"][0]
                decoded["state"]["orders"] = (replace(order, idempotency_key="forged"),)
                payload = dumps(decoded)
            digest = _digest(previous, sequence, kind, payload)
            db.execute(
                "UPDATE journal SET payload=?, digest=? WHERE sequence=?",
                (payload, digest, sequence),
            )
            previous = digest
    with pytest.raises(StorageError):
        reopen(path)


def test_snapshot_update_still_requires_freshness_and_correct_sequence(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(), "key")
        core.receive(core.mock_fill(order.order_id, 1, D("100"), D("0"), NOW))
    with reopen(path) as core:
        for state in (
            account(1, 2),
            account(2, 1),
            replace(account(2, 2), observed_at=NOW + timedelta(seconds=1)),
        ):
            with pytest.raises(PaperError):
                core.update_account(state)
        core.set_kill_switch(False)
        assert core.submit(intent(), "unreconciled").reason == Code.ACCOUNT_UNKNOWN


def test_mock_fill_validation_failures_remain_replayable(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        order = core.submit(intent(2), "key")
        for price, qty in ((D("101"), 1), (D("100"), 3)):
            with pytest.raises(PaperError):
                core.mock_fill(order.order_id, qty, price, D("0"), NOW)
        assert len(core.mock_events) == 1
    with reopen(path) as core:
        assert core.orders[0].filled_quantity == 0 and not core.recovery_required


def test_durable_core_has_no_credential_or_network_dependency(tmp_path, monkeypatch):
    import socket

    from alphaforge.verification import alpaca

    def forbidden(*args, **kwargs):
        pytest.fail("offline persistence must not access credentials or network")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(), "offline")
    with reopen(path) as core:
        assert core.orders[0].acknowledged


def test_corrupt_replay_boundary_cannot_be_swallowed_as_a_transport_failure(tmp_path):
    import hashlib

    from alphaforge.paper.storage import _digest

    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(2), "key")
    with sqlite3.connect(path) as db:
        rows = db.execute(
            "SELECT sequence, kind, payload FROM journal ORDER BY sequence"
        ).fetchall()
        prepared = next(r for r in rows if r[1] == "PREPARED")
        prior_state = loads(rows[prepared[0] - 3][2])["state"]
        forged = loads(prepared[2])
        forged["state"]["orders"] = ()
        db.execute("DELETE FROM journal WHERE sequence > ?", (prepared[0],))
        db.execute("UPDATE journal SET payload=? WHERE sequence=?", (dumps(forged), prepared[0]))
        db.execute("UPDATE checkpoint SET payload=?", (dumps(prior_state),))
        db.execute("DELETE FROM orders")
        previous = hashlib.sha256(
            db.execute("SELECT payload FROM header").fetchone()[0].encode()
        ).hexdigest()
        for seq, kind, payload in db.execute(
            "SELECT sequence, kind, payload FROM journal ORDER BY sequence"
        ).fetchall():
            previous = _digest(previous, seq, kind, payload)
            db.execute("UPDATE journal SET digest=? WHERE sequence=?", (previous, seq))
    with pytest.raises(StorageError):
        reopen(path)


@pytest.mark.parametrize("accepted", [False, True])
@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
def test_unexpected_mock_failure_is_fenced_and_never_retried(
    tmp_path, monkeypatch, accepted, failure
):
    path = tmp_path / "paper.sqlite3"
    core = create(path)
    raw = core._raw["submit"]

    def broken(*args):
        if accepted:
            raw(*args)
        raise failure("synthetic-private-transport-text")

    monkeypatch.setitem(core._raw, "submit", broken)
    with pytest.raises(StorageError if failure is RuntimeError else KeyboardInterrupt):
        core.submit(intent(5), "uncertain")
    assert core.recovery_required and core.kill_switch
    assert "synthetic-private-transport-text" not in core.audit_json()
    core.close()
    assert b"synthetic-private-transport-text" not in path.read_bytes()
    with reopen(path) as core:
        assert core.recovery_required and core.kill_switch
        assert core.orders[0].reserved_cash == D("500")
        assert core.mock_submit_calls == 0  # No broker commit existed; never resend.


@pytest.mark.parametrize("boundary", ["before", "after"])
def test_failed_recovery_publication_never_returns_tradeable_owner(tmp_path, monkeypatch, boundary):
    from alphaforge.paper.storage import StateStore

    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(3), "open")
    original = StateStore.append

    def interrupted(store, kind, payload, state):
        if kind == "RECOVERY":
            if boundary == "after":
                original(store, kind, payload, state)
            raise OSError("synthetic-private-storage-text")
        return original(store, kind, payload, state)

    with monkeypatch.context() as patch:
        patch.setattr(StateStore, "append", interrupted)
        with pytest.raises(StorageError):
            reopen(path)
    with reopen(path) as core:
        assert core.kill_switch and core.orders[0].reserved_cash == D("300")
        assert core.mock_submit_calls == 1


def test_process_death_after_partial_fill_commit_before_receiving(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(4, fee="1"), "partial")
    script = """
import os,sys
from datetime import UTC,datetime
from decimal import Decimal
from pathlib import Path
from alphaforge.paper import DurablePaperCore
at=datetime(2026,11,9,15,tzinfo=UTC)
core=DurablePaperCore.open(Path(sys.argv[1]),clock=lambda:at)
core.mock_fill(core.orders[0].order_id,1,Decimal('99'),Decimal('0.25'),at)
os._exit(73)
"""
    child = subprocess.run(
        [sys.executable, "-B", "-c", script, str(path)],
        env={"PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"), "PATH": os.defpath},
        capture_output=True,
        timeout=20,
    )
    assert child.returncode == 73, child.stderr.decode()
    for _ in range(2):
        with reopen(path) as core:
            order = core.orders[0]
            assert (order.filled_quantity, order.filled_notional, order.fees) == (
                1,
                D("99"),
                D("0.25"),
            )
            assert (order.reserved_cash, order.reserved_fees) == (D("300"), D("0.75"))
            assert core.mock_submit_calls == 1 and len(core.mock_events) == 2


def test_partial_sale_reservations_after_restart(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path, cash="100", holdings=(Holding("SPY", 10),)) as core:
        order = core.submit(intent(8, fee="8", side=Side.SELL), "sale")
        core.receive(core.mock_fill(order.order_id, 3, D("101"), D("3"), NOW))
    with reopen(path) as core:
        rearm(core, cash="400", holdings=(Holding("SPY", 7),))
        assert core.orders[0].reserved_shares == 5 and core.orders[0].reserved_fees == 5
        assert core.submit(intent(3, side=Side.SELL), "oversell").reason == Code.OVERSELL
        assert core.submit(intent(2, side=Side.SELL), "exact").state == OrderState.SUBMITTED
        assert core.submit(intent(4, symbol="QQQ"), "no-proceeds").reason == Code.BUYING_POWER


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-1", "1e99999", "1e-99999"])
def test_nonfinite_or_extreme_financial_records_do_not_enter_state(tmp_path, bad):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        with pytest.raises(PaperError):
            OrderIntent(OrderRequest("SPY", Side.BUY, 1), D(bad), D("0"))
        assert core.mock_submit_calls == 0
    reopen(path).close()


def test_subcent_prices_and_cash_values_round_trip_exactly(tmp_path):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        proposed = OrderIntent(OrderRequest("SPY", Side.BUY, 10), D("1.005"), D("0.01"))
        order = core.submit(proposed, "subcent")
        core.receive(core.mock_fill(order.order_id, 3, D("1.005"), D("0.01"), NOW))
    with reopen(path) as core:
        assert core.orders[0].filled_notional == D("3.015")
        assert core.orders[0].reserved_cash == D("7.035")
        assert core.orders[0].reserved_fees == 0


def test_historical_execution_barrier_stays_closed_for_durable_labels(tmp_path):
    from alphaforge.backtesting.engine import BacktestEngine
    from alphaforge.backtesting.models import BacktestError, DataSource, PriceBasis

    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        core.submit(intent(), "offline-only")

        def forbidden(*args):
            pytest.fail("durable paper state must not authorize historical execution")

        with pytest.raises(BacktestError):
            BacktestEngine().run(
                {},
                DataSource("durable-paper", "local", PriceBasis.RAW, True),
                "2026-11-09",
                "2026-11-10",
                forbidden,
            )


def test_second_process_cannot_open_owned_database(tmp_path):
    path = tmp_path / "paper.sqlite3"
    script = """
import sys
from datetime import UTC,datetime
from pathlib import Path
from alphaforge.paper import DurablePaperCore,StorageError
try: DurablePaperCore.open(Path(sys.argv[1]),clock=lambda:datetime(2026,11,9,15,tzinfo=UTC))
except StorageError: sys.exit(74)
sys.exit(1)
"""
    with create(path) as core:
        child = subprocess.run(
            [sys.executable, "-B", "-c", script, str(path)],
            env={
                "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
                "PATH": os.defpath,
            },
            capture_output=True,
            timeout=20,
        )
        assert child.returncode == 74, child.stderr.decode()
        assert core.submit(intent(), "owner-continues").acknowledged


def test_clock_failure_fences_even_when_enabling_stop(tmp_path):
    path = tmp_path / "paper.sqlite3"
    core = create(path)
    core._clock = lambda: None
    with pytest.raises(StorageError):
        core.set_kill_switch(True)
    assert core.kill_switch and core.recovery_required
    core.close()
    with reopen(path) as core:
        assert core.kill_switch


def test_stop_during_inflight_submission_is_serialized_and_durable(tmp_path, monkeypatch):
    path = tmp_path / "paper.sqlite3"
    with create(path) as core:
        entered, release, stopping = Event(), Event(), Event()
        raw = core._raw["submit"]

        def delayed(*args):
            entered.set()
            assert release.wait(timeout=10)
            return raw(*args)

        def stop():
            stopping.set()
            core.set_kill_switch(True)

        monkeypatch.setitem(core._raw, "submit", delayed)
        with ThreadPoolExecutor(max_workers=2) as pool:
            sending = pool.submit(core.submit, intent(2), "in-flight")
            assert entered.wait(timeout=10)
            halted = pool.submit(stop)
            assert stopping.wait(timeout=10) and not halted.done()
            release.set()
            assert sending.result(timeout=10).state == OrderState.SUBMITTED
            halted.result(timeout=10)
        assert core.submit(intent(), "after-stop").reason == Code.KILL_ON
        assert core.mock_submit_calls == 1
    with reopen(path) as core:
        assert core.kill_switch and core.mock_submit_calls == 1
        assert core.orders[0].reserved_cash == D("200")


@pytest.mark.parametrize("limit_kind", ["position", "gross", "order"])
def test_exposure_and_order_caps_survive_restart(tmp_path, limit_kind):
    path = tmp_path / "paper.sqlite3"
    policy = PaperLimits(D("2000"), D("1000"), D("1500"), ("SPY", "QQQ"), timedelta(seconds=30))
    with DurablePaperCore.create(path, policy, session_id="exposure", clock=lambda: NOW) as core:
        core.initialize_fresh(account(holdings=(Holding("SPY", 5),)))
        core.set_kill_switch(False)
        core.submit(intent(4), "existing-pending")
    with reopen(path) as core:
        rearm(core, holdings=(Holding("SPY", 5),))
        proposed, reason = {
            "position": (intent(2), Code.POSITION_LIMIT),
            "gross": (intent(7, "QQQ"), Code.GROSS_LIMIT),
            "order": (intent(21, "QQQ"), Code.ORDER_LIMIT),
        }[limit_kind]
        assert core.submit(proposed, "exceeds").reason == reason
        assert core.mock_submit_calls == 1


def stale_then_uncertain(path, kind="account"):
    """The independent audit sequence; the first rejection never contacts the mock."""
    at = [NOW]
    core = DurablePaperCore.create(
        path, limits(), session_id="stale-risk", clock=lambda: at[0], failure=FailureMode.UNCERTAIN
    )
    initial = account()
    if kind == "quotes":
        initial = replace(
            initial,
            quotes=tuple(
                Quote(q.symbol, q.price, NOW - timedelta(seconds=31)) for q in initial.quotes
            ),
        )
    core.initialize_fresh(initial)
    core.set_kill_switch(False)
    if kind == "account":
        at[0] += timedelta(seconds=31)
    rejected = core.submit(intent(6, fee="3"), "expired-input")
    assert rejected.state == OrderState.REJECTED and rejected.reason == Code.STALE_STATE
    assert not core.recovery_required and core.mock_submit_calls == 0
    core.update_account(
        replace(
            account(2),
            observed_at=at[0],
            quotes=(
                Quote("SPY", D("100"), at[0]),
                Quote("QQQ", D("100"), at[0]),
            ),
        )
    )
    pending = core.submit(intent(6, fee="3"), "accepted-after-refresh")
    assert not pending.acknowledged and core.recovery_required
    assert core.mock_submit_calls == 1 and len(core.mock_events) == 1
    return core, at


@pytest.mark.parametrize("kind", ["account", "quotes"])
def test_stale_risk_rejection_does_not_poison_confirmed_recovery(tmp_path, kind):
    path = tmp_path / "paper.sqlite3"
    core, at = stale_then_uncertain(path, kind)
    order_id = core.orders[-1].order_id
    core.close()
    for revision in (3, 4):
        with DurablePaperCore.open(path, clock=lambda: at[0]) as core:
            pending = next(o for o in core.orders if o.order_id == order_id)
            assert pending.acknowledged and not core.recovery_required
            assert pending.order_id == order_id and core.mock_submit_calls == 1
            assert (pending.reserved_cash, pending.reserved_fees) == (D("600"), D("3"))
            assert core.kill_switch
            core.set_kill_switch(False)
            assert (
                core.submit(intent(), f"no-fresh-account-{revision}").reason == Code.ACCOUNT_UNKNOWN
            )
            core.update_account(
                replace(
                    account(revision, len(core.mock_events)),
                    observed_at=at[0],
                    quotes=(Quote("SPY", D("100"), at[0]), Quote("QQQ", D("100"), at[0])),
                )
            )
            assert core.submit(intent(6, fee="3"), "accepted-after-refresh").order_id == order_id
            assert core.mock_submit_calls == 1
            if revision == 4:
                core.set_kill_switch(False)
                assert core.submit(intent(), "new-after-recovery").state == OrderState.SUBMITTED
                assert core.mock_submit_calls == 2


def test_frozen_legacy_v1_recovery_remains_byte_compatible(tmp_path):
    import hashlib

    from alphaforge.paper import RecoveryPolicy

    fixture = json.loads(
        (Path(__file__).parent / "fixtures/paper_legacy_recovery.json").read_text()
    )
    path = tmp_path / "paper.sqlite3"
    core, at = stale_then_uncertain(path)
    with sqlite3.connect(path) as db:
        header = db.execute("SELECT payload FROM header").fetchone()[0]
        head = db.execute("SELECT digest FROM journal ORDER BY sequence DESC LIMIT 1").fetchone()[0]
    assert hashlib.sha256(header.encode("ascii")).hexdigest() == fixture["header_sha256"]
    assert head == fixture["prefix_digest"]
    legacy = loads(fixture["recovery_payload"])
    assert set(legacy) == {"at", "state"}  # Actual old format, without a policy tag.
    assert legacy["state"]["halted"] and legacy["state"]["orders"][-1].acknowledged
    core._store.append("RECOVERY", legacy, legacy["state"])
    core.close()
    with sqlite3.connect(path) as db:
        before = db.execute("SELECT * FROM journal ORDER BY sequence").fetchall()
        assert before[-1][2:] == (fixture["recovery_payload"], fixture["recovery_digest"])
    for _ in range(2):
        with DurablePaperCore.open(path, clock=lambda: at[0]) as restored:
            assert not restored.recovery_required and restored.kill_switch
            assert restored.mock_submit_calls == 1
            accepted = next(
                o for o in restored.orders if o.idempotency_key == "accepted-after-refresh"
            )
            assert accepted.acknowledged and accepted.reserved_cash + accepted.reserved_fees == D(
                "603"
            )
    with sqlite3.connect(path) as db:
        after = db.execute("SELECT * FROM journal ORDER BY sequence").fetchall()
        assert after[: len(before)] == before  # No rewriting of raw legacy payloads or hashes.
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("SELECT payload FROM header").fetchone() == (header,)
        assert loads(after[-1][2])["policy"] is RecoveryPolicy.CLASSIFIED_V1


@pytest.mark.parametrize(
    "kind", ["no-order", "wrong-reason", "acknowledged", "no-time", "extra-context", "wrong-time"]
)
def test_ambiguous_legacy_stale_provenance_is_never_recoverable(kind):
    from alphaforge.paper import AuditEntry, FaultKind, OrderRecord

    rejected = OrderRecord(
        "legacy-order", "legacy-key", intent(), OrderState.REJECTED, NOW, reason=Code.STALE_STATE
    )
    entry = AuditEntry(1, NOW, Code.STALE_STATE, order=rejected)
    assert entry.recovery_fault is FaultKind.STALE_INPUT_REJECTION
    entry = {
        "no-order": replace(entry, order=None),
        "wrong-reason": replace(entry, order=replace(rejected, reason=Code.BUYING_POWER)),
        "acknowledged": replace(entry, order=replace(rejected, acknowledged=True)),
        "no-time": replace(entry, occurred_at=None),
        "extra-context": replace(entry, account=account()),
        "wrong-time": replace(entry, occurred_at=NOW + timedelta(seconds=1)),
    }[kind]
    assert entry.recovery_fault is FaultKind.AMBIGUOUS
    assert entry.recovery_fault.blocks_recovery


@pytest.mark.parametrize(
    "code,kind",
    [
        (Code.STALE_STATE, "clock"),
        (Code.INVALID_EVENT, "protocol"),
        (Code.STORAGE_FAILURE, "storage"),
    ],
)
def test_genuine_fault_classes_block_recovery(code, kind):
    from alphaforge.paper import AuditEntry

    entry = AuditEntry(1, None, code)
    assert entry.recovery_fault.value == kind and entry.recovery_fault.blocks_recovery


def test_ambiguous_fault_marker_cannot_inherit_a_false_legacy_halt_flag(tmp_path):
    from alphaforge.paper import AuditEntry, FaultKind

    with create(tmp_path / "paper.sqlite3") as core:
        # Fault-injected legacy metadata: evaluator must not rely on the old flag.
        entry = AuditEntry(len(core.audit) + 1, NOW, Code.STALE_STATE)
        assert entry.recovery_fault is FaultKind.AMBIGUOUS
        assert not core.recovery_required
        core._core._audit.append(entry)
        core._reconcile()
        assert core.recovery_required and core.kill_switch
        with pytest.raises(PaperError, match="recovery_required"):
            core._core.set_kill_switch(False)


def test_persisted_clock_fault_stays_hard_across_classified_recovery(tmp_path):
    from alphaforge.paper import FaultKind

    path = tmp_path / "paper.sqlite3"
    at = [NOW]
    with DurablePaperCore.create(
        path, limits(), session_id="clock-fault", clock=lambda: at[0]
    ) as core:
        core.initialize_fresh(account())
        core.set_kill_switch(False)
        core.submit(intent(), "known-open")
        at[0] -= timedelta(seconds=1)  # Valid UTC, genuinely regressing core clock.
        with pytest.raises(PaperError, match="stale_state"):
            core.submit(intent(), "clock-regressed")
        assert any(e.recovery_fault is FaultKind.CLOCK for e in core.audit)
    at[0] = NOW
    for _ in range(2):
        with DurablePaperCore.open(path, clock=lambda: at[0]) as core:
            assert core.recovery_required and core.kill_switch
            assert core.mock_submit_calls == 1
            with pytest.raises(PaperError, match="recovery_required"):
                core.set_kill_switch(False)


def test_real_protocol_fault_after_stale_rejection_cannot_be_cleared(tmp_path):
    from alphaforge.paper import FaultKind

    path = tmp_path / "paper.sqlite3"
    core, at = stale_then_uncertain(path)
    order_id = core.orders[-1].order_id
    core.close()
    with DurablePaperCore.open(path, clock=lambda: at[0]) as core:
        assert not core.recovery_required
        core.mock_fill(order_id, 1, D("100"), D("0"), at[0])
        second = core.mock_fill(order_id, 1, D("100"), D("0"), at[0])
        with pytest.raises(PaperError, match="invalid_event"):
            core.receive(second)
        assert any(e.recovery_fault is FaultKind.PROTOCOL for e in core.audit)
    with DurablePaperCore.open(path, clock=lambda: at[0]) as core:
        assert core.recovery_required and core.kill_switch
        order = next(o for o in core.orders if o.order_id == order_id)
        assert order.filled_quantity == 2 and order.reserved_cash == D("400")
        assert core.mock_submit_calls == 1
        with pytest.raises(PaperError, match="recovery_required"):
            core.set_kill_switch(False)


def test_missing_broker_record_stays_unresolved_even_after_ordinary_stale_rejection(tmp_path):
    from alphaforge.paper.storage import order_rows

    path = tmp_path / "paper.sqlite3"
    core, at = stale_then_uncertain(path)
    order_id = core.orders[-1].order_id
    core.close()
    # Reproduce the real PREPARED crash prefix; no durable broker outcome exists.
    with sqlite3.connect(path) as db:
        seq, payload = db.execute(
            "SELECT sequence, payload FROM journal WHERE kind='PREPARED'"
        ).fetchone()
        prepared = loads(payload)["state"]
        db.execute("DELETE FROM journal WHERE sequence > ?", (seq,))
        db.execute("UPDATE checkpoint SET payload=?", (dumps(prepared),))
        db.execute("DELETE FROM orders")
        db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", order_rows(prepared))
    for _ in range(2):
        with DurablePaperCore.open(path, clock=lambda: at[0]) as core:
            assert core.recovery_required and core.kill_switch
            order = next(o for o in core.orders if o.order_id == order_id)
            assert not order.acknowledged and order.reserved_cash + order.reserved_fees == D("603")
            assert core.mock_submit_calls == 0
            assert core.submit(intent(6, fee="3"), "accepted-after-refresh") == order
            with pytest.raises(PaperError, match="recovery_required"):
                core.set_kill_switch(False)


@pytest.mark.parametrize("fault", ["ambiguous-checkpoint", "unknown-policy"])
def test_untrusted_classified_recovery_state_is_rejected(tmp_path, fault):
    from alphaforge.paper.storage import _digest

    path = tmp_path / "paper.sqlite3"
    core, at = stale_then_uncertain(path)
    core.close()
    with DurablePaperCore.open(path, clock=lambda: at[0]):
        pass
    with sqlite3.connect(path) as db:
        if fault == "ambiguous-checkpoint":
            checkpoint = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
            checkpoint["audit"] = tuple(
                replace(e, order=None) if e.code is Code.STALE_STATE else e
                for e in checkpoint["audit"]
            )
            db.execute("UPDATE checkpoint SET payload=?", (dumps(checkpoint),))
        else:
            seq, kind, payload, digest = db.execute(
                "SELECT * FROM journal ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous = db.execute(
                "SELECT digest FROM journal WHERE sequence=?", (seq - 1,)
            ).fetchone()[0]
            decoded = loads(payload)
            decoded["policy"] = "unknown-future-policy"
            encoded = dumps(decoded)
            db.execute(
                "UPDATE journal SET payload=?, digest=? WHERE sequence=?",
                (encoded, _digest(previous, seq, kind, encoded), seq),
            )
    with pytest.raises(StorageError):
        DurablePaperCore.open(path, clock=lambda: at[0])
