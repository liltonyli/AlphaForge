"""Offline regressions for writer handoff, durable snapshots and custody witnesses."""

import hashlib
import sqlite3
import subprocess
import sys
from contextlib import closing
from decimal import Decimal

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

from alphaforge.ibkr import paper_archive as archive
from alphaforge.ibkr import paper_buy_runtime as buy
from alphaforge.ibkr import paper_execution as rt
from alphaforge.ibkr import paper_operational as op
from alphaforge.paper.codec import dumps, loads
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
    attempt, native, declaration = archive._unpack(event, None)
    record = state["history"][-1]
    assert record["snapshot_sha256"] == event["snapshot_sha256"] and "snapshot" not in record
    assert (
        attempt[2]["status"] == "FILLED_OBSERVED" and len(native[1]) == native[2]["receipts"] == 1
    )
    assert loads(declaration.decode("ascii"))["review_sha256"] == record["review_sha256"]
    with op._open_operational(sdk, enrolled[2]) as book:
        assert book.state == state
    return folder


# Independent POSIX lock observer. The successful write is the original counterexample.
WRITER = """
import json, sqlite3, sys
from contextlib import closing
from decimal import Decimal
with closing(sqlite3.connect(sys.argv[1], timeout=0.05)) as db:
    try:
        db.execute("BEGIN IMMEDIATE")
        row, = db.execute("SELECT payload FROM checkpoint WHERE id=1").fetchone()
        state = json.loads(row)
        state["mapping"]["receipts"] = 0
        changed = json.dumps(state, sort_keys=True, separators=(",", ":"))
        db.execute("UPDATE checkpoint SET payload=? WHERE id=1", (changed,))
        db.commit()
        print("committed")
    except sqlite3.OperationalError as exc:
        print(exc.sqlite_errorname)
"""


def contend(path):
    return subprocess.run(
        [sys.executable, "-IB", "-c", WRITER, str(path)],
        capture_output=True,
        text=True,
        timeout=4,
        check=True,
    ).stdout.strip()


def test_native_changed_at_final_attempt_revision(issue, enrolled, monkeypatch):
    check = rt.StateStore._check_sealed_revision
    outcomes = []

    def diverge(store, state):
        check(store, state)
        if store.path.name == rt.ATTEMPT and store._connection.in_transaction:
            outcomes.append(contend(store.path.with_name("native.sqlite3")))

    monkeypatch.setattr(rt.StateStore, "_check_sealed_revision", diverge)
    with pytest.raises(ValueError):
        issue[0]()
    assert outcomes == ["committed"]
    done, state = durable_register(enrolled[0] / op.REGISTER)
    assert not done and state["active"]["phase"] == "POTENTIALLY_SENT"
    assert state["active"]["cash_hold"] == 105 and state["pilot_consumed"]


def test_restored_native_rows_do_not_rebase_writer_revision(issue, enrolled, monkeypatch):
    handoff = rt._Attempt.handoff_archive

    def restore(slot, book, event):
        with closing(sqlite3.connect(slot.store.path.with_name("native.sqlite3"))) as other:
            (original,) = other.execute("SELECT payload FROM checkpoint").fetchone()
            other.execute("UPDATE checkpoint SET payload='intermediate'")
            other.commit()
            other.execute("UPDATE checkpoint SET payload=?", (original,))
            other.commit()
        return handoff(slot, book, event)

    monkeypatch.setattr(rt._Attempt, "handoff_archive", restore)
    with pytest.raises(ValueError):
        issue[0]()
    done, state = durable_register(enrolled[0] / op.REGISTER)
    assert not done and state["active"]["cash_hold"] == 105


def test_native_reader_and_writer_during_publication(issue, enrolled, sdk, monkeypatch):
    register = rt.StateStore.append_done
    seal = buy.NativeEvidenceJournal.seal
    source = {}

    def remember(writer):
        seal(writer)
        source.update(
            binding=writer._binding,
            policy=writer._policy,
            evaluated_at=writer._payloads[-1]["evaluated_at"],
        )

    def publish(store, encoded, state):
        event = loads(encoded)
        path = store.path.parent / event["session"] / "native.sqlite3"
        with closing(sqlite3.connect(path, isolation_level=None)) as independent:
            independent.execute("BEGIN IMMEDIATE")

            def replay():
                return buy.reconcile_native_journal(
                    **source, wrapper_type=sdk.wrapper, limits=buy.BUY_LIMITS
                )

            assert replay().observed_quantity == 1
            assert independent.in_transaction and contend(path) == "SQLITE_BUSY"
            independent.rollback()
        assert contend(path) == "committed"
        assert replay().outcome.value == "INVALID"
        register(store, encoded, state)

    monkeypatch.setattr(buy.NativeEvidenceJournal, "seal", remember)
    monkeypatch.setattr(rt.StateStore, "append_done", publish)
    assert issue[0]()["phase"] == "ARCHIVED"
    assert_archive(enrolled, sdk)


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


@pytest.mark.parametrize(
    "failure", ["witness", "commit_denied", "lost_readback", "release_denied", "source_release"]
)
def test_archive_uncertainty_preserves_committed_result(issue, enrolled, sdk, monkeypatch, failure):
    root = enrolled[0] / op.REGISTER
    append, mark, close = rt.StateStore.append_done, op._mark, rt.StateStore.close
    handoff = rt._Attempt.handoff_archive
    entered = []

    def entering(slot, book, event):
        entered.append(slot)
        if failure == "source_release":
            slot.store._connection.set_authorizer(
                lambda action, name, *_: (
                    sqlite3.SQLITE_DENY
                    if (action, name) == (sqlite3.SQLITE_TRANSACTION, "ROLLBACK")
                    else sqlite3.SQLITE_OK
                )
            )
        return handoff(slot, book, event)

    def witness(directory, seq, head):
        if entered and failure == "witness" and directory.name == op.ENROLLMENT:
            raise OSError("second witness denied")
        mark(directory, seq, head)

    def publishing(store, encoded, state):
        if failure == "commit_denied":
            store._connection.set_authorizer(
                lambda action, name, *_: (
                    sqlite3.SQLITE_DENY
                    if (action, name) == (sqlite3.SQLITE_TRANSACTION, "COMMIT")
                    else sqlite3.SQLITE_OK
                )
            )
        if failure == "lost_readback":
            rows = store._rows

            def readback():
                if not store._connection.in_transaction:
                    raise OSError("register readback interrupted")
                return rows()

            monkeypatch.setattr(store, "_rows", readback)
        append(store, encoded, state)

    def release(store):
        close(store)
        if entered and store is entered[0].store and failure == "release_denied":
            raise OSError("attempt release interrupted")

    monkeypatch.setattr(rt._Attempt, "handoff_archive", entering)
    monkeypatch.setattr(op, "_mark", witness)
    monkeypatch.setattr(rt.StateStore, "append_done", publishing)
    monkeypatch.setattr(rt.StateStore, "close", release)
    with pytest.raises(
        {"commit_denied": StorageError, "source_release": sqlite3.DatabaseError}.get(
            failure, OSError
        )
    ):
        issue[0]()
    assert len(entered) == 1 and not entered[0].diagnostics_open
    done, state = durable_register(root)
    if failure in {"commit_denied", "witness", "source_release"}:
        assert not done and state["active"]["cash_hold"] == 105 and state["pilot_consumed"]
        if failure == "source_release":
            with op._open_operational(sdk, enrolled[2]) as book:
                assert book.state == state
        else:
            with pytest.raises(ValueError, match="operational_anchor_mismatch"):
                with op._open_operational(sdk, enrolled[2]):
                    pytest.fail("higher witnesses reopened")
    else:
        assert len(done) == 1 and not state["active"] and state["pilot_consumed"]
        assert_archive(enrolled, sdk)


@pytest.mark.parametrize("fault", ["native_busy", "native_wal", "native_fenced"])
def test_native_handoff_requires_confirmed_idle_revision(issue, enrolled, monkeypatch, fault):
    handoff = rt._Attempt.handoff_archive

    def obstruct(slot, book, event):
        path = slot.store.path.with_name("native.sqlite3")
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            if fault == "native_busy":
                other.execute("BEGIN IMMEDIATE")
                other.execute("UPDATE checkpoint SET payload='staged'")
            elif fault == "native_wal":
                assert other.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
            else:
                slot.native_writer._failed = True
            try:
                return handoff(slot, book, event)
            finally:
                if fault == "native_busy":
                    assert other.in_transaction
                    assert other.execute("SELECT payload FROM checkpoint").fetchone() == ("staged",)
                    other.rollback()

    monkeypatch.setattr(rt._Attempt, "handoff_archive", obstruct)
    with pytest.raises((ValueError, sqlite3.OperationalError)):
        issue[0]()
    done, state = durable_register(enrolled[0] / op.REGISTER)
    assert not done and state["active"]["cash_hold"] == 105 and state["pilot_consumed"]


def reencode(image, change):
    """Alter logical evidence and rebuild every journal digest on this in-memory copy."""
    from alphaforge.paper.storage import _digest

    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(image)
        head = hashlib.sha256(
            db.execute("SELECT payload FROM header").fetchone()[0].encode()
        ).hexdigest()
        rows = db.execute("SELECT sequence,kind,payload FROM journal ORDER BY sequence").fetchall()
        for seq, kind, encoded in rows:
            value = loads(encoded)
            change(kind, value)
            encoded = dumps(value)
            head = _digest(head, seq, kind, encoded)
            db.execute(
                "UPDATE journal SET payload=?,digest=? WHERE sequence=?", (encoded, head, seq)
            )
        checkpoint = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
        change("checkpoint", checkpoint)
        db.execute("UPDATE checkpoint SET payload=?", (dumps(checkpoint),))
        db.commit()
        return db.serialize()


def test_rehashed_snapshots_require_writer_identity_and_semantic_replay(
    issue, enrolled, sdk, monkeypatch
):
    publish = op._OperationalRegister.publish_snapshot
    examined = []

    def inspect(book, event, attempt, native, declaration):
        def change(kind, value):
            if kind == "checkpoint":
                value["receipts"] = 0

        wrong_native = reencode(native, change)

        def change_approval(kind, value):
            if kind == "PREPARED":
                value["approval"]["content_sha256"] = "0" * 64

        def change_order(kind, value):
            if value.get("event") == "closed":
                (write,) = (
                    r
                    for r in value["wire"]
                    if r["operation"] == "placeOrder" and r["direction"] == "outbound"
                )
                write["data"] = (
                    "00" + write["data"][2:]
                    if not write["data"].startswith("00")
                    else "ff" + write["data"][2:]
                )

        def change_binding(kind, value):
            if "native_binding" in value:
                value["native_binding"]["owner"]["lease_epoch"] = "a" * 32

        def change_fee(kind, value):
            if "native_binding" in value:
                value["financial_breach"] = True

        def change_claim(kind, value):
            if kind == "checkpoint":
                value["reserved_cash"] += 1

        def drop_fee(kind, value):
            if kind == "BROKER":
                source = value["source"]
                source["captures"] = tuple(
                    c for c in source["captures"] if "commission" not in c["name"].lower()
                )
                value["provenance"]["source_sha256"] = hashlib.sha256(
                    dumps(source).encode()
                ).hexdigest()

        good = archive.pack_snapshot(attempt, native, declaration)
        faults = {
            "version": good | {"snapshot_version": True},
            "truncated": archive.pack_snapshot(attempt, native[:-1], declaration),
            "oversized": good | {"snapshot_length": archive.IMAGE_LIMIT + 1},
            "declaration": archive.pack_snapshot(attempt, native, declaration + b"x"),
            "native_checkpoint": archive.pack_snapshot(attempt, wrong_native, declaration),
            "missing_fee": archive.pack_snapshot(attempt, reencode(native, drop_fee), declaration),
            "exec_ids": good | {"exec_ids": ("different.01",)},
        }
        for name, mutation in (
            ("approval", change_approval),
            ("wire", change_order),
            ("binding", change_binding),
            ("fee", change_fee),
            ("hold", change_claim),
        ):
            faults[name] = archive.pack_snapshot(reencode(attempt, mutation), native, declaration)
        for name, body in faults.items():
            with pytest.raises((ValueError, sqlite3.Error)):
                # The reopen verifier has no original writer object to consult.
                book.transition(book.state, "DONE", event | body, historical=True)
            examined.append(name)
        monkeypatch.setattr(
            archive, "pack_snapshot", lambda *args: good | faults["native_checkpoint"]
        )
        return publish(book, event, attempt, native, declaration)

    monkeypatch.setattr(op._OperationalRegister, "publish_snapshot", inspect)
    with pytest.raises(ValueError, match="archive_writer_revision"):
        issue[0]()
    done, state = durable_register(enrolled[0] / op.REGISTER)
    assert len(examined) == 12 and not done and state["active"]["cash_hold"] == 105
    with op._open_operational(sdk, enrolled[2]) as book:
        assert book.state == state


def test_reopen_rejects_rehashed_inconsistent_persisted_snapshot(issue, enrolled, sdk):
    import base64

    from alphaforge.paper.storage import _digest

    assert issue[0]()["phase"] == "ARCHIVED"
    root = enrolled[0] / op.REGISTER
    (event,), state = durable_register(root)
    raw = base64.b64decode(event["snapshot"])
    a, n, _ = archive.PREFIX.unpack_from(raw)
    start = archive.PREFIX.size

    def change(kind, value):
        if kind == "checkpoint":
            value["receipts"] = 0

    forged = archive.pack_snapshot(
        raw[start : start + a],
        reencode(raw[start + a : start + a + n], change),
        raw[start + a + n :],
    )
    changed = event | forged
    state["history"][-1].update({k: v for k, v in forged.items() if k != "snapshot"})
    with closing(sqlite3.connect(root / op.DB)) as db:
        (seq,) = db.execute("SELECT sequence FROM journal WHERE kind='DONE'").fetchone()
        (prev,) = db.execute("SELECT digest FROM journal WHERE sequence=?", (seq - 1,)).fetchone()
        head = _digest(prev, seq, "DONE", dumps(changed))
        db.execute(
            "UPDATE journal SET payload=?,digest=? WHERE sequence=?", (dumps(changed), head, seq)
        )
        db.execute("UPDATE checkpoint SET payload=?", (dumps(state),))
        db.commit()
    for directory in (op._witness(root.parent), root.parent / op.ENROLLMENT):
        (directory / str(seq)).write_text(head)
    with pytest.raises(ValueError, match="journal_replay_mismatch"):
        with op._open_operational(sdk, enrolled[2]):
            pytest.fail("semantic mismatch reopened")
    assert durable_register(root) == ([changed], state)


def set_approved_summary(monkeypatch, summary):
    confirm = rt._confirm

    def review_summary(terminal, review, verb, *args, **kwargs):
        if verb == "OWNER_APPROVED PAPER BUY":
            assert review["native_summary"] == dict.fromkeys(
                ("AvailableFunds", "TotalCashValue"), Decimal(1900)
            )
            review["native_summary"] = summary
        return confirm(terminal, review, verb, *args, **kwargs)

    monkeypatch.setattr(rt, "_confirm", review_summary)


@pytest.mark.parametrize(
    "summary",
    [
        {"AvailableFunds": Decimal(0), "TotalCashValue": Decimal(1900)},
        {"AvailableFunds": Decimal(1900), "TotalCashValue": Decimal(0)},
        {"AvailableFunds": Decimal(1900)},
        dict.fromkeys(("AvailableFunds", "TotalCashValue", "BuyingPower"), Decimal(1900)),
        {"AvailableFunds": 1900, "TotalCashValue": Decimal(1900)},
    ],
    ids=[
        "original_available_funds",
        "total_cash_value",
        "missing_tag",
        "extra_tag",
        "untyped_amount",
    ],
)
def test_archive_requires_approved_admission_summary(issue, enrolled, sdk, monkeypatch, summary):
    set_approved_summary(monkeypatch, summary)
    root = enrolled[0] / op.REGISTER
    before = op.inspect_operational(sdk, enrolled[2])
    with pytest.raises(ValueError, match="^archive_admission_summary$"):
        issue[0]()
    done, state = durable_register(root)
    assert not done and state["active"]["phase"] == "POTENTIALLY_SENT"
    assert state["active"]["cash_hold"] == 105 and state["retained"] == before["retained"]
    after = op.inspect_operational(sdk, enrolled[2])
    assert after["historical_holds"] == before["historical_holds"] and after["pilot_consumed"]
    assert not after["trading_authorized"] and not after["retry_authorized"]
    with pytest.raises(ValueError, match="^pilot_already_consumed$"):
        issue[0]()
    assert sum(len(peer.order_writes) for peer in issue[1]) == 1


def test_reopen_rejects_witnessed_conflicting_summary(issue, enrolled, sdk, monkeypatch):
    from alphaforge.ibkr.paper_execution_register import _transition

    # Seed the predecessor's durable result. Both writers supply their real images and the
    # register computes its real hashes and witnesses. Restore the normal path before reopen.
    def seed(book, event, attempt, native, declaration):
        done = event | archive.pack_snapshot(attempt, native, declaration)
        encoded = dumps(done)
        updated = _transition(book.header, book.state, "DONE", done)
        book.before_append("DONE", encoded)
        book.store.append_done(encoded, updated)
        book.after_append(updated)
        book.check_anchor()

    with monkeypatch.context() as predecessor:
        set_approved_summary(
            predecessor, {"AvailableFunds": Decimal(0), "TotalCashValue": Decimal(1900)}
        )
        predecessor.setattr(op._OperationalRegister, "publish_snapshot", seed)
        assert issue[0]()["phase"] == "ARCHIVED"
    root = enrolled[0] / op.REGISTER
    original = durable_register(root)
    (done,), state = original
    assert state["history"][0]["snapshot_sha256"] == done["snapshot_sha256"]
    with pytest.raises(ValueError, match="^archive_admission_summary$"):
        op.inspect_operational(sdk, enrolled[2])
    assert durable_register(root) == original


def test_later_summary_cannot_complete_admission_prefix(issue, enrolled, monkeypatch):
    admit = rt._admit_sources

    def early_cut(boundary, capture, until_ns, check_time, assess, commit):
        def assess_at_cut():
            sources, cash, risk = assess()
            # Bind the prefix ending at the outbound summary request. Its replies remain
            # present in the final wire and supply both correct amounts only after that cut.
            first = next(
                i
                for i, c in enumerate(sources["callbacks"])
                if c["name"] == "accountSummaryProtoBuf"
            )
            request = next(
                r
                for r in sources["wire"]
                if r["operation"] == "reqAccountSummary" and r["direction"] == "outbound"
            )
            prefix = {
                "callbacks": sources["callbacks"][:first],
                "wire": sources["wire"][: request["sequence"]],
            }
            return prefix, cash, risk

        return admit(boundary, capture, until_ns, check_time, assess_at_cut, commit)

    monkeypatch.setattr(rt, "_admit_sources", early_cut)
    with pytest.raises(ValueError, match="^archive_admission_summary$"):
        issue[0]()
    done, state = durable_register(enrolled[0] / op.REGISTER)
    assert not done and state["active"]["cash_hold"] == 105 and state["pilot_consumed"]
