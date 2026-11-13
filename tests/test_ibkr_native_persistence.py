"""Fictional native sources in isolated SQLite files; no orders or network."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from test_ibkr_native_execution import IDENTITY, POLICY, fee, fill, make, send

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.ibkr.callback_bridge import NativeObservation, replay_native_captures
from alphaforge.ibkr.execution_evidence import Binding, Provenance, SourceKind
from alphaforge.ibkr.native_persistence import (
    NativeEvidenceJournal,
    NativeJournalBinding,
    NativeReceipt,
    native_source_sha256,
)
from alphaforge.paper.fake_models import PreparedOrder, Reservation, Transmission
from alphaforge.paper.models import OrderIntent
from alphaforge.paper.storage import StorageError

T = datetime(2026, 1, 2, 20, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline native journal attempted network or execution")

    from alphaforge.paper.fake_execution import FakeExecutionAdapter
    from alphaforge.verification import alpaca

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(alpaca, "load_credentials", forbidden)
    for name in ("dispatch", "authorize", "set_kill_switch"):
        monkeypatch.setattr(FakeExecutionAdapter, name, forbidden)


@pytest.fixture
def binding(tmp_path):
    return registration(tmp_path)


def registration(tmp_path):
    tmp_path.chmod(0o700)
    return NativeJournalBinding(
        1,
        str(tmp_path / "native.sqlite3"),
        Binding(
            IDENTITY.account, "fictional-session", 5, "owner", 1, "lease-1", "database-1", 0, "p1"
        ),
        PreparedOrder(
            "intent-1",
            "client-1",
            "key-1",
            OrderIntent(OrderRequest("SPY", Side.BUY, 2), D(100), D(1)),
            T - timedelta(seconds=2),
        ),
        IDENTITY,
        Reservation(D(200), 0, D(1)),
        Transmission.POTENTIALLY_SENT,
        T - timedelta(seconds=1),
        T - timedelta(seconds=2),
        timedelta(seconds=30),
    )


def receipt(bridge, binding, number=1, *, coverage=True, **changes):
    native = bridge.native_observation()
    provenance = Provenance(
        1,
        f"evidence-{number}",
        SourceKind.SYNTHETIC,
        binding.owner,
        "fictional-captures",
        native_source_sha256(native),
        "1052.1",
        binding.acquisition_started_at,
        T,
        T + timedelta(seconds=20),
    )
    return NativeReceipt(
        1,
        provenance,
        native,
        coverage,
        binding.history_from if coverage else None,
        T if coverage else None,
        **changes,
    )


def complete_bridge():
    bridge = make()
    fill(bridge)
    fee(bridge)
    return bridge


def assert_fenced(report, binding):
    assert report.execution_authorized is False
    assert report.execution_fenced and report.recovery_required
    assert report.reservation_claim == binding.reservation
    assert report.transmission_claim is binding.transmission_claim
    public = report.to_json()
    for private in (IDENTITY.account, "fictional", "key-1", "intent-1", binding.path):
        assert private not in public
    assert json.loads(public)["reservation_released"] is False
    assert json.loads(public)["history_coverage_verified"] is False
    assert json.loads(public)["fee_finality_verified"] is False
    with pytest.raises(TypeError):
        bool(report)


def test_roundtrip_missing_then_delayed_commission_and_restart(binding):
    bridge = make()
    fill(bridge, req_id=41)
    send(bridge, "execDetailsEnd", 41)
    first = receipt(bridge, binding)
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        before = journal.record(first, evaluated_at=T)
        assert before.status == "INCOMPLETE"
        assert before.native.fee_for("fictional.fill.01") is None
        original = before.native.observation.captures
        assert_fenced(before, binding)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        replayed = journal.report(evaluated_at=T)
        assert replayed.native.observation.captures == original
        assert replayed.native.missing_commissions == ("fictional.fill.01",)
        fee(bridge, value=0.0)
        after = journal.record(receipt(bridge, binding, 2), evaluated_at=T)
        assert after.status == "CONSISTENT_UNVERIFIED"
        assert after.native.fee_for("fictional.fill.01").commissionAndFees == 0.0
        assert after.native.observation.captures[: len(original)] == original
        assert before.native.fee_for("fictional.fill.01") is None
        assert_fenced(after, binding)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        assert journal.report(evaluated_at=T).native.observation == after.native.observation
        assert_fenced(journal.report(evaluated_at=T), binding)
    with sqlite3.connect(binding.path) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM orders").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM journal").fetchone() == (2,)


def test_duplicate_callbacks_and_duplicate_receipt_never_multiply_events(binding):
    bridge = complete_bridge()
    fill(bridge, req_id=41)
    fee(bridge)
    entry = receipt(bridge, binding)
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        one = journal.record(entry, evaluated_at=T)
        two = journal.record(entry, evaluated_at=T + timedelta(seconds=1))
        assert one.receipts == two.receipts == 1
        assert len(two.native.observation.snapshot.executions) == 1
        assert len(two.native.observation.snapshot.commissions) == 1
        assert one.native.observation.captures == two.native.observation.captures


@pytest.mark.parametrize(
    "fault", ["exec_conflict", "order", "fee", "correction", "late_details", "duplicate_end"]
)
def test_quarantine_survives_restart_and_cannot_be_cleared(binding, fault):
    bridge = complete_bridge()
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        first = receipt(bridge, binding)
        journal.record(first, evaluated_at=T)
        if fault == "exec_conflict":
            fill(bridge, price=98.0)
        elif fault == "order":
            fill(bridge, orderId=13)
        elif fault == "fee":
            fee(bridge, value=0.13)
        elif fault == "correction":
            fill(bridge, execId="fictional.fill.02")
        else:
            send(bridge, "execDetailsEnd", 41)
            if fault == "late_details":
                fill(bridge, req_id=41)
            else:
                send(bridge, "execDetailsEnd", 41)
        result = journal.record(receipt(bridge, binding, 2), evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert (
            result.native.observation.captures[: len(first.native.observation.captures)]
            == first.native.observation.captures
        )
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        replayed = journal.report(evaluated_at=T)
        assert replayed.status == "QUARANTINED"
        assert replayed.native.observation.captures == result.native.observation.captures
        assert_fenced(replayed, binding)
        # A rewritten, superficially consistent prefix cannot erase the fence.
        clean = journal.record(
            replace(first, provenance=replace(first.provenance, evidence_id="later")),
            evaluated_at=T,
        )
        assert clean.status == "QUARANTINED"
        assert "capture_prefix_conflict" in clean.quarantine


@pytest.mark.parametrize(
    "fault",
    [
        "identity",
        "client",
        "owner",
        "session",
        "hash",
        "operator",
        "stale",
        "generation",
        "not_sent",
    ],
)
def test_untrusted_or_stale_claims_persist_only_as_quarantined(binding, fault):
    bridge = complete_bridge()
    if fault == "not_sent":
        binding = replace(binding, transmission_claim=Transmission.NOT_SENT)
    entry = receipt(bridge, binding)
    p = entry.provenance
    if fault in {"identity", "client", "owner", "session"}:
        changed = {
            "identity": {"account": "DU7654321"},
            "client": {"client_id": 6},
            "owner": {"owner_epoch": 2},
            "session": {"session": "other"},
        }[fault]
        entry = replace(entry, provenance=replace(p, binding=replace(p.binding, **changed)))
    elif fault == "hash":
        entry = replace(entry, provenance=replace(p, source_sha256="0" * 64))
    elif fault == "operator":
        entry = replace(entry, provenance=replace(p, kind=SourceKind.OPERATOR_ATTESTED))
    elif fault == "generation":
        source = entry.native.observation
        captures = (replace(source.captures[0], generation=6), *source.captures[1:])
        native = NativeObservation(replace(source, captures=captures))
        entry = replace(
            entry, native=native, provenance=replace(p, source_sha256=native_source_sha256(native))
        )
    now = T + timedelta(seconds=31) if fault == "stale" else T
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        result = journal.record(entry, evaluated_at=now)
        assert result.status == "QUARANTINED"
        assert_fenced(result, binding)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        assert journal.report(evaluated_at=now).status == "QUARANTINED"


@pytest.mark.parametrize("coverage", [None, False, "gap", "future"])
def test_missing_history_coverage_never_releases_reservations(binding, coverage):
    entry = receipt(complete_bridge(), binding, coverage=coverage is not None)
    if coverage is False:
        entry = replace(entry, history_complete=False)
    elif coverage == "gap":
        entry = replace(entry, covered_from=T)
    elif coverage == "future":
        entry = replace(entry, covered_through=T + timedelta(seconds=1))
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        result = journal.record(entry, evaluated_at=T)
        assert result.status == ("QUARANTINED" if coverage == "future" else "INCOMPLETE")
        assert_fenced(result, binding)


@pytest.mark.parametrize("change", ["key", "intent", "reservation", "owner", "path", "policy"])
def test_registration_is_immutable_and_incompatible_with_reuse(binding, change):
    with NativeEvidenceJournal.create(binding, POLICY):
        pass
    candidate, policy = binding, POLICY
    if change == "key":
        candidate = replace(binding, prepared=replace(binding.prepared, idempotency_key="other"))
    elif change == "intent":
        intent = replace(binding.prepared.intent, request=OrderRequest("SPY", Side.BUY, 1))
        candidate = replace(binding, prepared=replace(binding.prepared, intent=intent))
    elif change == "reservation":
        candidate = replace(binding, reservation=Reservation(D(201), 0, D(1)))
    elif change == "owner":
        candidate = replace(binding, owner=replace(binding.owner, owner_epoch=2))
    elif change == "path":
        candidate = replace(binding, path=binding.path.replace("native.sqlite3", "missing.sqlite3"))
    else:
        policy = replace(POLICY, generation=8)
    with pytest.raises(StorageError):
        NativeEvidenceJournal.open(candidate, policy)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        assert_fenced(journal.report(evaluated_at=T), binding)
    with pytest.raises(StorageError):
        NativeEvidenceJournal.create(binding, POLICY)


class Crash(BaseException):
    pass


@pytest.mark.parametrize("committed", [False, True])
def test_crash_boundary_has_exact_old_or_committed_receipt(binding, committed):
    journal = NativeEvidenceJournal.create(binding, POLICY)
    append = journal._store.append

    def interrupted(*args):
        if committed:
            append(*args)
        raise Crash()

    journal._store.append = interrupted
    with pytest.raises(Crash):
        journal.record(receipt(complete_bridge(), binding), evaluated_at=T)
    assert journal.report(evaluated_at=T).status == "QUARANTINED"
    journal.close()
    with NativeEvidenceJournal.open(binding, POLICY) as recovered:
        result = recovered.report(evaluated_at=T)
        assert result.receipts == int(committed)
        assert_fenced(result, binding)


def test_interrupted_replay_does_not_write_and_releases_owner(binding, monkeypatch):
    import alphaforge.ibkr.native_persistence as module

    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        journal.record(receipt(complete_bridge(), binding), evaluated_at=T)
    original = Path(binding.path).read_bytes()
    replay = module.replay_native_captures
    count = 0

    def interrupt(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            raise Crash()
        return replay(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(module, "replay_native_captures", interrupt)
        with pytest.raises(Crash):
            NativeEvidenceJournal.open(binding, POLICY)
    assert Path(binding.path).read_bytes() == original
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        assert_fenced(journal.report(evaluated_at=T), binding)


@pytest.mark.parametrize(
    "object_name,mode", [("directory", 0o755), ("database", 0o644), ("lock", 0o644)]
)
def test_private_permissions_required(binding, object_name, mode):
    with NativeEvidenceJournal.create(binding, POLICY):
        pass
    path = {
        "directory": Path(binding.path).parent,
        "database": Path(binding.path),
        "lock": Path(binding.path + ".lock"),
    }[object_name]
    path.chmod(mode)
    with pytest.raises(StorageError):
        NativeEvidenceJournal.open(binding, POLICY)


def test_single_owner_lease_and_expiry_do_not_rejuvenate_evidence(binding):
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        journal.record(receipt(complete_bridge(), binding), evaluated_at=T)
        with pytest.raises(StorageError):
            NativeEvidenceJournal.open(binding, POLICY)
        stale = journal.report(evaluated_at=T + timedelta(seconds=30))
        assert stale.status == "INCOMPLETE"
        assert_fenced(stale, binding)
        assert journal.report(evaluated_at=T - timedelta(seconds=1)).status == "QUARANTINED"


def test_existing_checkpoint_tamper_is_rejected(binding):
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        journal.record(receipt(complete_bridge(), binding), evaluated_at=T)
    with sqlite3.connect(binding.path) as db:
        # Header/journal remain intact; checkpoint must still match recomputation.
        from alphaforge.paper.codec import dumps, loads

        state = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
        db.execute(
            "UPDATE checkpoint SET payload = ?", (dumps({**state, "facts_sha256": "0" * 64}),)
        )
    with pytest.raises(StorageError):
        NativeEvidenceJournal.open(binding, POLICY)


def test_packet_metadata_cannot_borrow_another_message_presence(binding):
    from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS

    source = complete_bridge().native_observation().observation
    captures = list(source.captures)
    captures[-1] = replace(captures[-1], message_id=11)
    with pytest.raises(ValueError, match="native_replay_packet"):
        replay_native_captures(
            POLICY,
            client_id=5,
            limits=DEFAULT_LIMITS,
            started_ns=source.started_ns,
            observed_ns=source.observed_ns,
            captures=tuple(captures),
            problems=(),
        )


def test_broken_source_fails_and_fences_writer(binding):
    from alphaforge.ibkr.callback_bridge import Capture

    bridge = complete_bridge()
    native = bridge.native_observation()
    bad = NativeObservation(
        replace(native.observation, captures=(Capture(7, 2, 100, "execDetails", b"invalid"),))
    )
    entry = replace(receipt(bridge, binding), native=bad)
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        with pytest.raises(StorageError):
            journal.record(entry, evaluated_at=T)
        assert journal.report(evaluated_at=T).status == "QUARANTINED"
        with pytest.raises(StorageError):
            journal.record(receipt(bridge, binding), evaluated_at=T)


@pytest.mark.parametrize("window", ["before", "uncommitted", "committed"])
def test_process_exit_around_sql_transaction_retains_claims(binding, window):
    with NativeEvidenceJournal.create(binding, POLICY):
        pass
    code = """
import os, sys
from pathlib import Path
from test_ibkr_native_persistence import registration, complete_bridge, receipt, POLICY, T
from alphaforge.ibkr.native_persistence import NativeEvidenceJournal
b = registration(Path(sys.argv[1]))
j = NativeEvidenceJournal.open(b, POLICY)
window = sys.argv[2]
if window == "before":
    j._store.append = lambda *args: os._exit(91)
else:
    connection = j._store._connection
    class Connection:
        def __getattr__(self, name):
            return getattr(connection, name)
        def execute(self, statement, *args):
            result = connection.execute(statement, *args)
            if window == "uncommitted" and statement.startswith("UPDATE checkpoint"):
                os._exit(91)
            return result
        def commit(self):
            connection.commit()
            if window == "committed":
                os._exit(91)
    j._store._connection = Connection()
j.record(receipt(complete_bridge(), b), evaluated_at=T)
raise AssertionError("crash window not reached")
"""
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", code, str(Path(binding.path).parent), window],
        cwd=root,
        env={"PYTHONPATH": os.pathsep.join((str(root / "src"), str(root / "tests")))},
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 91, result.stderr
    with NativeEvidenceJournal.open(binding, POLICY) as recovered:
        report = recovered.report(evaluated_at=T)
        assert report.receipts == int(window == "committed")
        assert_fenced(report, binding)
        # SQLite may retain a non-hot rollback sidecar until its next write.
        # Do not delete it manually or infer a committed receipt from existence.
        recovered.record(receipt(complete_bridge(), binding), evaluated_at=T)
        assert recovered.report(evaluated_at=T).receipts == 1
    assert not Path(binding.path + "-journal").exists()


@pytest.mark.parametrize("transmission", list(Transmission))
def test_partial_and_unknown_outcomes_never_change_supplied_transmission(binding, transmission):
    binding = replace(binding, transmission_claim=transmission)
    bridge = make()
    fill(bridge)  # Partial quantity; an orderStatus would not close this uncertainty.
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        report = journal.record(receipt(bridge, binding, coverage=None), evaluated_at=T)
        assert report.status != "CONSISTENT_UNVERIFIED"
        assert report.native.fee_for("fictional.fill.01") is None
        assert_fenced(report, binding)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        assert_fenced(journal.report(evaluated_at=T), binding)


def test_sells_keep_unresolved_share_claims_across_restart(binding):
    intent = replace(binding.prepared.intent, request=OrderRequest("SPY", Side.SELL, 2))
    binding = replace(
        binding,
        prepared=replace(binding.prepared, intent=intent),
        reservation=Reservation(D(0), 2, D(1)),
    )
    bridge = make()
    fill(bridge, side="SLD")
    fee(bridge)
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        assert_fenced(journal.record(receipt(bridge, binding), evaluated_at=T), binding)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        report = journal.report(evaluated_at=T)
        assert report.reservation_claim.shares == 2
        assert_fenced(report, binding)


def test_profile_is_rejected_by_fake_execution_core_without_changes(binding):
    from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding

    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        journal.record(receipt(complete_bridge(), binding), evaluated_at=T)
    original = Path(binding.path).read_bytes()
    fake_binding = ExecutionBinding.new(Path(binding.path), "12345678-1234-4234-8234-123456789001")
    with pytest.raises(StorageError):
        DurableExecutionCore.open(Path(binding.path), binding=fake_binding, clock=lambda: T)
    assert Path(binding.path).read_bytes() == original
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        assert_fenced(journal.report(evaluated_at=T), binding)


def test_source_bytes_are_replayed_instead_of_supplied_derived_snapshot(binding):
    bridge = make()
    fill(bridge)
    missing = bridge.native_observation()
    fake_result = complete_bridge().native_observation().observation
    # Derived fields are deliberately untrusted; only captures/provenance persist.
    native = NativeObservation(replace(missing.observation, snapshot=fake_result.snapshot))
    entry = replace(receipt(bridge, binding), native=native)
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        report = journal.record(entry, evaluated_at=T)
        assert report.status == "INCOMPLETE"
        assert report.native.fee_for("fictional.fill.01") is None


@pytest.mark.parametrize(
    "fault", ["prefix", "receipt_id", "clock", "hashchain", "revision", "bound"]
)
def test_fail_closed_integrity_and_bounded_history(binding, fault, monkeypatch):
    import alphaforge.ibkr.native_persistence as module

    bridge = complete_bridge()
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        first = receipt(bridge, binding)
        journal.record(first, evaluated_at=T)
        if fault in {"revision", "hashchain"}:
            with sqlite3.connect(binding.path) as db:
                db.execute("UPDATE journal SET digest = ?", ("0" * 64,))
            assert journal.report(evaluated_at=T).status == "QUARANTINED"
            with pytest.raises(StorageError):
                journal.record(first, evaluated_at=T)
        elif fault == "bound":
            monkeypatch.setattr(module, "MAX_RECEIPTS", 1)
            with pytest.raises(StorageError):
                journal.record(receipt(bridge, binding, 2), evaluated_at=T)
        else:
            if fault == "prefix":
                changed = make()
                fee(changed)
                fill(changed)
                entry = receipt(changed, binding, 2)
            elif fault == "receipt_id":
                fee(bridge)
                entry = receipt(bridge, binding)
            else:
                entry = receipt(bridge, binding, 2)
            result = journal.record(
                entry, evaluated_at=T - timedelta(microseconds=1) if fault == "clock" else T
            )
            assert result.status == "QUARANTINED"
    if fault in {"hashchain", "revision"}:
        with pytest.raises(StorageError):
            NativeEvidenceJournal.open(binding, POLICY)


def test_h1_empty_native_numeric_and_packet_failure_survive_replay(binding):
    from types import SimpleNamespace

    bridge = make()
    fill(bridge)
    bridge._begin_packet(59)
    bridge._native_classic_fields(
        59, (b"1", b"fictional.fill.01", b"", b"USD", b"0", b"0", b"0"), 226
    )
    bridge.receive(
        7,
        "commissionAndFeesReport",
        SimpleNamespace(execId="fictional.fill.01", commissionAndFees=0.0, currency="USD"),
    )
    bridge._end_packet(validated=False)
    original = bridge.native_observation().observation.captures
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        result = journal.record(receipt(bridge, binding), evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert result.native.fee_for("fictional.fill.01") is None
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        report = journal.report(evaluated_at=T)
        assert report.status == "QUARANTINED"
        assert report.native.observation.captures == original


def test_imported_client_id_requires_exact_native_integer_type(binding):
    from alphaforge.ibkr.callback_bridge import CallbackBridge

    identity = replace(IDENTITY, clientId=1)
    policy = replace(POLICY, clientIds=(1,), native_orders=(identity,))
    binding = replace(binding, owner=replace(binding.owner, client_id=1), native_order=identity)
    bridge = CallbackBridge(policy, client_id=1, clock=lambda: 100)
    bridge.receive(7, "connectAck")
    bridge.receive(7, "managedAccounts", identity.account)
    fill(bridge, clientId=1)
    fee(bridge)
    original = bridge.native_observation()
    assert original.status == "CONSISTENT_UNVERIFIED"
    forged = NativeObservation(replace(original.observation, connection_client_id=True))
    entry = replace(receipt(bridge, binding), native=forged)
    entry = replace(
        entry, provenance=replace(entry.provenance, source_sha256=native_source_sha256(forged))
    )
    with NativeEvidenceJournal.create(binding, policy) as journal:
        report = journal.record(entry, evaluated_at=T)
        assert report.status == "QUARANTINED"
        assert "callback_scope_mismatch" in report.quarantine
    with NativeEvidenceJournal.open(binding, policy) as journal:
        assert journal.report(evaluated_at=T).status == "QUARANTINED"


F1_CASES = (
    ("orderId", 11, 1, b"13"),
    ("conId", 11, 2, b"756734"),
    ("account", 11, 15, b"DU7654321"),
    ("permId", 11, 20, b"998878"),
    ("clientId", 11, 21, b"6"),
    ("execId", 11, 13, b"fictional.other.01"),
    ("commission", 59, 2, b"0.25"),
    ("end", 55, 1, b"42"),
)


def contradiction(binding, case):
    from alphaforge.ibkr.callback_bridge import _decode, _encode

    _, code, index, value = case
    bridge = complete_bridge()
    send(bridge, "execDetailsEnd", 41)
    entry = receipt(bridge, binding)
    original = entry.native.observation
    captures = list(original.captures)
    for i, capture in enumerate(captures):
        if capture.name == "nativeClassicFields" and capture.message_id == code:
            (version, fields), kwargs = _decode(capture.source)
            tokens = list(fields)
            tokens[index] = value
            captures[i] = replace(
                capture, source=_encode(((version, tuple(tokens)), kwargs), 65536)
            )
    native = NativeObservation(replace(original, captures=tuple(captures)))
    return replace(
        entry,
        native=native,
        provenance=replace(entry.provenance, source_sha256=native_source_sha256(native)),
    )


@pytest.mark.parametrize("case", F1_CASES, ids=[c[0] for c in F1_CASES])
def test_f1_append_and_reopen_recompute_raw_correspondence(binding, case):
    entry = contradiction(binding, case)
    assert entry.native.status == "CONSISTENT_UNVERIFIED"  # Untrusted cached projection.
    assert entry.native.observation.problems == ()
    with NativeEvidenceJournal.create(binding, POLICY) as journal:
        result = journal.record(entry, evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert "native_classic_correspondence" in result.native.observation.problems
        assert result.native.observation.captures == entry.native.observation.captures
        assert_fenced(result, binding)
    with NativeEvidenceJournal.open(binding, POLICY) as journal:
        result = journal.report(evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert result.native.observation.captures == entry.native.observation.captures


@pytest.mark.parametrize("case", F1_CASES, ids=[c[0] for c in F1_CASES])
def test_f1_legacy_matching_hash_and_consistent_checkpoint_cannot_bypass_replay(
    binding, case, monkeypatch
):
    import alphaforge.ibkr.callback_bridge as module

    entry = contradiction(binding, case)
    # Synthetic legacy fixture: disable only the new F1 check to write the old
    # candidate's accepted state, preserving its real StateStore hash/checkpoint.
    with monkeypatch.context() as patch:
        patch.setattr(module, "_native_classic_correspondence", lambda captures: ())
        with NativeEvidenceJournal.create(binding, POLICY) as journal:
            assert journal.record(entry, evaluated_at=T).status == "CONSISTENT_UNVERIFIED"
    original = Path(binding.path).read_bytes()
    with pytest.raises(StorageError):
        NativeEvidenceJournal.open(binding, POLICY)
    assert Path(binding.path).read_bytes() == original


@pytest.mark.parametrize(
    "fault",
    [
        "missing_raw",
        "missing_callback",
        "extra_callback",
        "extra_raw",
        "name",
        "generation",
        "packet",
        "interleave",
    ],
)
def test_f1_packet_cardinality_identity_and_ordering(binding, fault):
    from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS, Capture

    native = complete_bridge().native_observation()
    captures = list(native.observation.captures)
    if fault == "missing_raw":
        del captures[2]
    elif fault == "missing_callback":
        del captures[3]
    elif fault == "extra_callback":
        captures.insert(4, captures[3])
    elif fault == "extra_raw":
        captures.insert(3, captures[2])
    elif fault == "name":
        captures[3] = replace(captures[3], name="execDetailsEnd")
    elif fault == "generation":
        captures[3] = replace(captures[3], generation=6)
    elif fault == "packet":
        # Two complete execution pairs claim the same packet identity/code.
        captures[4:4] = captures[2:4]
    else:
        captures.insert(3, Capture(7, 4, 100, "connectAck", captures[0].source))
    captures = tuple(replace(c, sequence=i) for i, c in enumerate(captures, 1))
    result = replay_native_captures(
        POLICY,
        client_id=5,
        limits=DEFAULT_LIMITS,
        started_ns=100,
        observed_ns=100,
        captures=captures,
        problems=(),
    )
    assert result.status == "QUARANTINED"
    assert result.observation.captures == captures


def test_f1_duplicate_event_sequence_is_rejected_without_repair():
    from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS

    captures = list(complete_bridge().native_observation().observation.captures)
    captures[3] = replace(captures[3], sequence=3)
    with pytest.raises(ValueError, match="native_replay_sequence"):
        replay_native_captures(
            POLICY,
            client_id=5,
            limits=DEFAULT_LIMITS,
            started_ns=100,
            observed_ns=100,
            captures=tuple(captures),
            problems=(),
        )


F2_FORMS = (
    "duplicate_account",
    "duplicate_equal",
    "duplicate_metadata",
    "invalid_boolean",
    "integer_coercion",
    "integer_spelling",
    "decimal_spelling",
    "float_spelling",
    "extra_float",
    "none_payload",
    "extra_enum",
    "byte_whitespace",
    "args_list",
    "kwargs_list",
    "envelope_list",
)


def encoding_contradiction(binding, fault):
    bridge = complete_bridge()
    entry = receipt(bridge, binding)
    original = entry.native.observation
    captures = list(original.captures)
    index = 2 if fault in {"byte_whitespace", "kwargs_list"} else 3
    source = captures[index].source
    node = json.loads(source)
    target = {
        "duplicate_account": "acctNumber",
        "duplicate_equal": "acctNumber",
        "duplicate_metadata": "primaryExchange",
        "invalid_boolean": "pendingPriceRevision",
        "integer_coercion": "liquidation",
        "integer_spelling": "clientId",
        "decimal_spelling": "shares",
        "float_spelling": "strike",
        "extra_float": "price",
        "none_payload": "deltaNeutralContract",
        "extra_enum": "optExerciseOrLapseType",
    }.get(fault)

    def mutate(tree):
        if type(tree) is not list:
            return False
        if fault == "byte_whitespace" and tree and tree[0] == "bytes" and tree[1]:
            tree[1] = " ".join(tree[1][i : i + 2] for i in range(0, len(tree[1]), 2))
            return True
        if tree and tree[0] == "object":
            for i, pair in enumerate(tree[1:], 1):
                if pair[0] != target:
                    continue
                if fault.startswith("duplicate"):
                    bad = pair[1] if fault == "duplicate_equal" else ["str", "DU7654321"]
                    tree.insert(i, [target, bad])
                else:
                    pair[1] = {
                        "invalid_boolean": ["bool", "not-a-bool"],
                        "integer_coercion": ["int", False],
                        "integer_spelling": ["int", "05"],
                        "decimal_spelling": ["Decimal", "01.000"],
                        "float_spelling": ["float", "0"],
                        "extra_float": [*pair[1], "discarded"],
                        "none_payload": ["NoneType", "not-none"],
                        "extra_enum": [
                            "enum",
                            "ibapi.execution.OptionExerciseType",
                            "NoneItem",
                            ["tuple", ["int", "-1"], ["str", "None"]],
                            "discarded",
                        ],
                    }[fault]
                return True
        return any(mutate(child) for child in tree if type(child) is list)

    if fault == "args_list":
        node[1][0] = "list"
    elif fault == "kwargs_list":
        node[2] = ["list"]
    elif fault == "envelope_list":
        node[0] = "list"
    else:
        assert mutate(node)
    bad = json.dumps(node, separators=(",", ":")).encode()
    captures[index] = replace(captures[index], source=bad)
    native = NativeObservation(replace(original, captures=tuple(captures)))
    return (
        replace(
            entry,
            native=native,
            provenance=replace(entry.provenance, source_sha256=native_source_sha256(native)),
        ),
        source,
        bad,
    )


@pytest.mark.parametrize("fault", F2_FORMS)
def test_f2_invalid_encoding_append_reopen_and_legacy_checkpoint(binding, fault, monkeypatch):
    import alphaforge.ibkr.callback_bridge as module

    entry, source, bad = encoding_contradiction(binding, fault)
    decode = module._decode
    # Model only the precisely known old lossy materialization for this fixture.
    # Actual rejected-SDK journals are separately retained and checked by the
    # verifier; do not implement another unsafe decoder to construct unit data.
    with monkeypatch.context() as patch:
        patch.setattr(module, "_decode", lambda value: decode(source if value == bad else value))
        with NativeEvidenceJournal.create(binding, POLICY) as journal:
            assert journal.record(entry, evaluated_at=T).status == "CONSISTENT_UNVERIFIED"
    before = Path(binding.path).read_bytes()
    with pytest.raises(StorageError):
        NativeEvidenceJournal.open(binding, POLICY)
    assert Path(binding.path).read_bytes() == before

    # A separate new file must persist quarantine, never the old successful state.
    fresh = replace(binding, path=binding.path.replace("native.sqlite3", "fresh.sqlite3"))
    with NativeEvidenceJournal.create(fresh, POLICY) as journal:
        result = journal.record(entry, evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert result.native.observation.captures == entry.native.observation.captures
        assert {"source_encoding_invalid", "native_replay_classic_source"} & set(
            result.native.observation.problems
        )
        assert_fenced(result, fresh)
    with NativeEvidenceJournal.open(fresh, POLICY) as journal:
        result = journal.report(evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert result.native.observation.captures == entry.native.observation.captures


@pytest.mark.parametrize("index", [2, 3])
def test_f3_unset_substitute_append_reopen_and_legacy_checkpoint(binding, index, monkeypatch):
    import alphaforge.ibkr.bootstrap as module
    from alphaforge.ibkr.callback_bridge import _decode, _encode, _fields

    bridge = complete_bridge()
    send(bridge, "orderStatus", 12, "Submitted", D(0), D(2), 0.0, 998877, 0, 0.0, 5, "", 0.0)
    entry = receipt(bridge, binding)
    captures = list(entry.native.observation.captures)
    (version, tokens), kwargs = _decode(captures[-2].source)
    changed = list(tokens)
    changed[index] = b"2147483647"
    captures[-2] = replace(captures[-2], source=_encode(((version, tuple(changed)), kwargs), 65536))
    fields = _fields("orderStatus", captures[-1].source, native=True)
    fields["filled" if index == 2 else "remaining"] = D("2147483647")
    captures[-1] = replace(captures[-1], source=_encode(((), fields), 65536))
    native = NativeObservation(replace(entry.native.observation, captures=tuple(captures)))
    entry = replace(
        entry,
        native=native,
        provenance=replace(entry.provenance, source_sha256=native_source_sha256(native)),
    )
    with monkeypatch.context() as patch:
        patch.setattr(module, "_CLASSIC_UNSET_DECIMAL", set())  # Old 2147483647 comparison rule.
        with NativeEvidenceJournal.create(binding, POLICY) as journal:
            assert journal.record(entry, evaluated_at=T).status == "CONSISTENT_UNVERIFIED"
    before = Path(binding.path).read_bytes()
    with pytest.raises(StorageError):
        NativeEvidenceJournal.open(binding, POLICY)
    assert Path(binding.path).read_bytes() == before
    fresh = replace(binding, path=binding.path.replace("native.sqlite3", "fresh.sqlite3"))
    with NativeEvidenceJournal.create(fresh, POLICY) as journal:
        result = journal.record(entry, evaluated_at=T)
        assert result.status == "QUARANTINED"
        assert "native_classic_correspondence" in result.native.observation.problems
        assert result.native.observation.captures == tuple(captures)
    with NativeEvidenceJournal.open(fresh, POLICY) as journal:
        assert journal.report(evaluated_at=T).status == "QUARANTINED"
