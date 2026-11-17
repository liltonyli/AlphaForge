"""Synthetic crash windows and paired local journals; no Broker observations."""

import json
import shutil
import sqlite3
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_durable_execution import ACCOUNT, BROKER, Crash, T, account, intent, interrupt
from test_ibkr_native_execution import IDENTITY, POLICY, fee, fill, make, send

from alphaforge.ibkr import crash_recovery as m
from alphaforge.ibkr.execution_evidence import Provenance, SourceKind
from alphaforge.ibkr.native_persistence import (
    NativeEvidenceJournal,
    NativeJournalBinding,
    NativeReceipt,
    native_source_sha256,
)
from alphaforge.ibkr.supervised_lifecycle import (
    SimulationRecovery,
    _SimulationCore,
    initial_binding,
)
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_execution import intent_digest
from alphaforge.paper.fake_models import (
    FakeObservation,
    OperatorApproval,
    SessionWindow,
    Transmission,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakeStep
from alphaforge.paper.models import PaperLimits
from alphaforge.paper.one_time_permit import _PermitRegistry
from alphaforge.paper.storage import StateStore, StorageError, _digest

POLICY_HASH = "a" * 64


@pytest.fixture
def case(tmp_path):
    tmp_path.chmod(0o700)
    path = tmp_path / "lifecycle.sqlite3"
    binding = ExecutionBinding.new(path, ACCOUNT)
    transport = FakeExecutionTransport((FakeStep(FakeFailure.TIMEOUT),))
    core = _SimulationCore.create(
        path,
        binding=binding,
        account=account(),
        limits=PaperLimits(D(2000), D(2000), D(2000), ("SPY",), timedelta(seconds=30)),
        policy_version=POLICY_HASH,
        session=SessionWindow(
            "fictional-session", T - timedelta(minutes=1), T + timedelta(hours=1)
        ),
        clock=lambda: T,
        transport=transport,
    )
    c = SimpleNamespace(path=path, binding=binding, core=core, transport=transport)
    c.context = m.RecoveryContext(1, binding, str(tmp_path), 1, POLICY_HASH, T)
    yield c
    core.close()


def prepare(c):
    c.core.set_kill_switch(False)
    c.order = c.core.prepare(intent(), "fictional-key")
    return c.order


def approve(c):
    c.permit = c.core.authorize(
        c.order,
        OperatorApproval(
            "fictional-approval",
            ACCOUNT,
            c.order.order_id,
            intent_digest(c.order.intent),
            POLICY_HASH,
            "fictional-session",
            T + timedelta(seconds=20),
        ),
    )
    return c.permit


def native(c, bridge=None, *, coverage=False):
    owner = initial_binding(
        c.binding,
        paper_account=IDENTITY.account,
        session="fictional-session",
        client_id=5,
        policy_version="p1",
    )
    b = NativeJournalBinding(
        1,
        str(c.path.parent / "native.sqlite3"),
        owner,
        c.order,
        IDENTITY,
        c.core.reservation(c.order),
        c.core.result(c.order).transmission,
        T,
        T,
        timedelta(seconds=30),
    )
    c.native = b
    c.context = replace(c.context, native=b, native_policy=POLICY)
    with NativeEvidenceJournal.create(b, POLICY) as j:
        if bridge is not None:
            j.record(receipt(c, bridge, coverage=coverage), evaluated_at=T)
    return b


def receipt(c, bridge, number=1, *, coverage=False):
    observation = bridge.native_observation()
    return NativeReceipt(
        1,
        Provenance(
            1,
            f"fictional-receipt-{number}",
            SourceKind.SYNTHETIC,
            c.native.owner,
            "fictional-source",
            native_source_sha256(observation),
            "1052.1",
            T,
            T,
            T + timedelta(seconds=20),
        ),
        observation,
        coverage,
        T if coverage else None,
        T if coverage else None,
    )


def attempted(c):
    prepare(c)
    approve(c)
    c.core.dispatch(c.order, c.permit)
    c.core.set_kill_switch(True)


def report(c):
    c.core.close()
    return m.assess_crash_recovery(c.context)


def no_authority(r):
    public = json.loads(r.to_json())
    for key in (
        "authenticated",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
        "sell_authorized",
        "reservation_released",
        "inventory_credited",
        "broker_outcome_verified",
        "history_coverage_verified",
        "fee_finality_verified",
        "account_wide_fenced",
        "automatic_recovery_allowed",
    ):
        assert public[key] is False
    assert public["execution_fenced"] and public["human_review_required"]
    assert _PermitRegistry().consume(r) is None
    with pytest.raises(TypeError):
        bool(r)


@pytest.mark.parametrize("point", ["A", "B", "C", "D", "E", "F", "G", "H"])
def test_lifecycle_crash_matrix(case, monkeypatch, point):
    c = case
    if point == "C":
        c.core.set_kill_switch(False)
        interrupt(monkeypatch, "START", after=True)
        with pytest.raises(Crash):
            c.core.prepare(intent(), "fictional-key")
    else:
        prepare(c)
        if point == "A":
            interrupt(monkeypatch, "START", after=True)
            with pytest.raises(Crash):
                approve(c)
        else:
            approve(c)
            if point == "G":
                c.transport._submissions.clear()
                c.transport._submissions.append(FakeStep(object()))
            if point == "H":
                c.transport._submissions.clear()
                c.transport._submissions.append(
                    FakeStep(
                        FakeObservation(
                            "fictional-fill",
                            ACCOUNT,
                            c.order.client_order_id,
                            BROKER,
                            "SPY",
                            c.order.intent.request.side,
                            2,
                            D(100),
                            "filled",
                            2,
                            D(200),
                            D("0.12"),
                            T,
                        )
                    )
                )
            if point in ("D", "G", "H"):
                interrupt(monkeypatch, "PREPARED" if point == "D" else "BROKER", after=True)
            elif point in ("E", "F"):
                original = c.transport._send

                def crash_send(request):
                    if point == "F":
                        c.transport._sent.append(request)  # Fictional emission, no response.
                    raise Crash()

                monkeypatch.setattr(c.transport, "_send", crash_send)
                assert original is not None
            if point in ("D", "E", "F", "G", "H"):
                with pytest.raises(Crash):
                    c.core.dispatch(c.order, c.permit)
    emitted = len(c.transport.requests)
    r = report(c)
    before = c.path.read_bytes()
    assert r.outcome_for(m.Dimension.JOURNAL) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.outcome_for(m.Dimension.TRANSACTION) is (
        m.Outcome.CONSISTENT_UNVERIFIED if point == "B" else m.Outcome.INDETERMINATE
    )
    if point in ("D", "E", "F", "G"):
        assert r.local_transmission is Transmission.POTENTIALLY_SENT
    if point == "H":
        assert r.local_transmission is Transmission.BROKER_CONFIRMED
        assert r.outcome_for(m.Dimension.TRANSMISSION) is m.Outcome.INDETERMINATE
    if point != "C":
        assert r.local_reservation.cash == D(200) and r.local_reservation.fees == D(1)
    assert len(c.transport.requests) == emitted and c.path.read_bytes() == before
    assert r.outcome_for(m.Dimension.FENCE) is m.Outcome.BLOCKED  # No fabricated durable Stop.
    no_authority(r)


def test_I_missing_delayed_duplicate_fees_and_native_sources(case):
    c = case
    attempted(c)
    bridge = make()
    fill(bridge)
    native(c, bridge)
    r = report(c)
    before = c.path.read_bytes()
    assert r.outcome_for(m.Dimension.BINDING) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.outcome_for(m.Dimension.FEES) is m.Outcome.INDETERMINATE
    assert r.native_reconciliation.observed_quantity == D(1)
    assert r.native_reconciliation.unobserved_order_quantity == D(1)
    assert r.native_reconciliation.observed_fee_total is None
    original = r.native_reconciliation.native.observation.captures
    fill(bridge)  # Exact execId duplicate is not a second fill.
    send(bridge, "execDetailsEnd", 41)
    fee(bridge)
    with NativeEvidenceJournal.open(c.native, POLICY) as j:
        j.record(receipt(c, bridge, 2), evaluated_at=T)
    later = r.native_reconciliation
    assert later.observed_quantity == D(1) and later.observed_fee_total == D("0.12")
    assert later.native.observation.captures[: len(original)] == original
    assert r.local_transmission is Transmission.POTENTIALLY_SENT
    assert r.local_reservation == c.native.reservation
    assert r.outcome_for(m.Dimension.HISTORY) is m.Outcome.INDETERMINATE
    assert r.outcome_for(m.Dimension.FENCE) is m.Outcome.CONSISTENT_UNVERIFIED
    assert c.path.read_bytes() == before
    no_authority(r)


@pytest.mark.parametrize("committed", [False, True])
def test_J_K_uncertain_native_commit_before_publication(case, committed):
    c = case
    attempted(c)
    bridge = make()
    fill(bridge, shares=D(2), cumQty=D(2))
    fee(bridge)
    native(c)
    with NativeEvidenceJournal.open(c.native, POLICY) as j:
        append = j._store.append

        def uncertain(*args):
            if committed:
                append(*args)
            raise OSError("fictional uncertain commit")

        j._store.append = uncertain
        with pytest.raises(StorageError):
            j.record(receipt(c, bridge), evaluated_at=T)
    r = report(c)
    assert r.outcome_for(m.Dimension.FILLS) is (
        m.Outcome.CONSISTENT_UNVERIFIED if committed else m.Outcome.INDETERMINATE
    )
    assert r.local_transmission is Transmission.POTENTIALLY_SENT
    no_authority(r)


def test_L_publication_and_cleanup_failure_do_not_modify_journals(case, monkeypatch):
    c = case
    attempted(c)
    r = report(c)
    before = c.path.read_bytes()
    with monkeypatch.context() as p:
        p.setattr(m.json, "dumps", lambda *a, **kw: (_ for _ in ()).throw(OSError("publish")))
        with pytest.raises(OSError):
            r.to_json()
    assert c.path.read_bytes() == before
    original = StateStore.close

    def failed_close(store):
        original(store)
        raise OSError("private cleanup detail")

    with monkeypatch.context() as p:
        p.setattr(StateStore, "close", failed_close)
        assert r.outcome is m.Outcome.INVALID
        assert "private cleanup detail" not in r.to_json()
    assert r.outcome is m.Outcome.INDETERMINATE
    assert c.path.read_bytes() == before


def test_M_replay_interruption_releases_lease(case, monkeypatch):
    attempted(case)
    r = report(case)
    before = case.path.read_bytes()
    with monkeypatch.context() as p:

        def crash(*args):
            raise Crash()

        p.setattr(_SimulationCore, "_load_history", crash)
        with pytest.raises(Crash):
            r.to_json()
    assert case.path.read_bytes() == before
    assert r.outcome_for(m.Dimension.JOURNAL) is m.Outcome.CONSISTENT_UNVERIFIED


def test_N_restart_reacquisition_old_permit_and_epoch(case):
    c = case
    attempted(c)
    r = report(c)
    transport = FakeExecutionTransport()
    recovery = SimulationRecovery(c.path, binding=c.binding, clock=lambda: T, transport=transport)
    try:
        assert r.outcome is m.Outcome.INVALID  # Concurrent opener, no optimistic cached verdict.
        assert (
            recovery.kill_switch
            and recovery.result(c.order).transmission is Transmission.POTENTIALLY_SENT
        )
        assert recovery.reservation(c.order) == c.core.reservation(c.order)
        assert not hasattr(recovery, "dispatch") and not hasattr(recovery, "approve")
        assert recovery._core._handles == {}
        assert "fictional-approval" in recovery._core._adapter._consents
    finally:
        recovery.close()
    assert r.outcome is m.Outcome.INVALID  # Stale expected incarnation.
    r = m.assess_crash_recovery(replace(c.context, expected_epoch=2))
    assert r.outcome_for(m.Dimension.FENCE) is m.Outcome.CONSISTENT_UNVERIFIED
    assert transport.requests == ()
    no_authority(r)


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema_version", 2),
        ("schema_version", True),
        ("expected_epoch", 2),
        ("expected_epoch", True),
        ("expected_policy_sha256", "b" * 64),
        ("expected_local_tip", "0" * 64),
        ("private_root", "/private/tmp"),
        ("evaluated_at", T - timedelta(seconds=1)),
    ],
)
def test_registration_mismatch_and_clock_rollback(case, field, value):
    attempted(case)
    report(case)
    r = m.assess_crash_recovery(replace(case.context, **{field: value}))
    assert r.outcome is m.Outcome.INVALID
    no_authority(r)


@pytest.mark.parametrize(
    "fault", ["missing", "digest", "reordered", "checkpoint", "profile", "semantic"]
)
def test_corruption_never_repaired(case, fault):
    attempted(case)
    r = report(case)
    with sqlite3.connect(case.path) as db:
        if fault == "missing":
            db.execute("DELETE FROM journal WHERE sequence=2")
        elif fault == "digest":
            db.execute("UPDATE journal SET digest=? WHERE sequence=1", ("0" * 64,))
        elif fault == "reordered":
            db.execute("UPDATE journal SET sequence=999 WHERE sequence=1")
        elif fault == "checkpoint":
            data = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
            data["killed"] = False
            db.execute("UPDATE checkpoint SET payload=?", (dumps(data),))
        elif fault == "profile":
            data = loads(db.execute("SELECT payload FROM header").fetchone()[0])
            data["profile"] = "unsupported-v9"
            db.execute("UPDATE header SET payload=?", (dumps(data),))
        else:
            # Rehash an impossible command: hashes alone must not validate history.
            rows = db.execute("SELECT * FROM journal ORDER BY sequence").fetchall()
            import hashlib

            previous = hashlib.sha256(
                db.execute("SELECT payload FROM header").fetchone()[0].encode()
            ).hexdigest()
            for sequence, kind, payload, digest in rows:
                if sequence == 1:
                    payload = dumps({"command": "invent_success", "args": ()})
                digest = _digest(previous, sequence, kind, payload)
                db.execute(
                    "UPDATE journal SET payload=?, digest=? WHERE sequence=?",
                    (payload, digest, sequence),
                )
                previous = digest
    before = case.path.read_bytes()
    assert r.outcome is m.Outcome.INVALID
    assert case.path.read_bytes() == before


def test_empty_constructed_report_and_no_cached_results(case):
    assert m.CrashRecoveryReport().outcome is m.Outcome.INVALID
    no_authority(m.CrashRecoveryReport())
    attempted(case)
    r = report(case)
    first = r.to_json()
    assert first == r.to_json()
    for secret in (ACCOUNT, case.binding.database_id, case.binding.path, "fictional", POLICY_HASH):
        assert secret not in first
    case.path.unlink()
    assert r.outcome is m.Outcome.INVALID
    assert r.local_transmission is None and r.local_reservation is None


def test_copied_path_and_restore_with_and_without_independent_tip(case):
    c = case
    prepare(c)
    approve(c)
    old = c.path.read_bytes()
    c.core.dispatch(c.order, c.permit)
    c.core.set_kill_switch(True)
    tip = c.core._store._head
    r = report(c)
    copy = c.path.with_name("copied.sqlite3")
    shutil.copyfile(c.path, copy)
    copy.chmod(0o600)
    shutil.copyfile(str(c.path) + ".lock", str(copy) + ".lock")
    Path(str(copy) + ".lock").chmod(0o600)
    changed = replace(c.context, local=replace(c.binding, path=str(copy)))
    assert m.assess_crash_recovery(changed).outcome is m.Outcome.INVALID
    c.path.write_bytes(old)
    assert (
        m.assess_crash_recovery(replace(c.context, expected_local_tip=tip)).outcome
        is m.Outcome.INVALID
    )
    # Coherent old state and matching local expectations cannot be disproved offline.
    assert r.outcome_for(m.Dimension.JOURNAL) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.outcome_for(m.Dimension.EXTERNAL) is m.Outcome.INDETERMINATE
    no_authority(r)


@pytest.mark.parametrize(
    "fault", ["fee", "fill", "generation", "expired", "history", "owner", "intent"]
)
def test_native_conflict_freshness_history_and_binding(case, fault):
    c = case
    attempted(c)
    bridge = make()
    fill(bridge)
    fee(bridge)
    if fault == "fee":
        fee(bridge, value=9.0)
    if fault == "fill":
        fill(bridge, shares=D(2), cumQty=D(2))
    if fault == "generation":
        bridge.receive(8, "connectAck")
    native(c, bridge, coverage=fault != "history")
    r = report(c)
    if fault in ("owner", "intent"):
        b = (
            replace(c.native, owner=replace(c.native.owner, owner_epoch=2))
            if fault == "owner"
            else replace(c.native, prepared=replace(c.order, idempotency_key="another"))
        )
        r = m.assess_crash_recovery(replace(c.context, native=b))
        assert r.outcome is m.Outcome.INVALID
    elif fault == "expired":
        r = m.assess_crash_recovery(replace(c.context, evaluated_at=T + timedelta(seconds=30)))
        assert r.outcome_for(m.Dimension.FRESHNESS) is m.Outcome.INDETERMINATE
    elif fault == "history":
        assert r.outcome_for(m.Dimension.HISTORY) is m.Outcome.INDETERMINATE
    else:
        assert r.outcome_for(m.Dimension.BINDING) is m.Outcome.BLOCKED
        assert r.native_reconciliation is None
    no_authority(r)


@pytest.mark.parametrize("field", ["account", "client_id", "session", "lease_epoch", "database"])
def test_native_owner_identity_is_exact(case, field):
    c = case
    attempted(c)
    b = make()
    fill(b)
    native(c, b)
    report(c)
    value = 6 if field == "client_id" else "different-private-identity"
    changed = replace(c.native, owner=replace(c.native.owner, **{field: value}))
    assert m.assess_crash_recovery(replace(c.context, native=changed)).outcome is m.Outcome.INVALID


def test_native_registration_tip_and_source_are_rechecked_on_every_read(case):
    c = case
    attempted(c)
    b = make()
    fill(b, shares=D(2), cumQty=D(2))
    fee(b)
    native(c, b, coverage=True)
    r = report(c)
    assert r.outcome_for(m.Dimension.FILLS) is m.Outcome.CONSISTENT_UNVERIFIED
    with NativeEvidenceJournal.open(c.native, POLICY) as journal:
        tip = journal._store._head
        assert r.outcome is m.Outcome.INVALID
    assert (
        m.assess_crash_recovery(replace(c.context, expected_native_tip=tip)).outcome
        is m.Outcome.INDETERMINATE
    )
    assert (
        m.assess_crash_recovery(replace(c.context, expected_native_tip="0" * 64)).outcome
        is m.Outcome.INVALID
    )
    with sqlite3.connect(c.native.path) as db:
        db.execute("UPDATE journal SET payload=? WHERE sequence=1", ("corrupted-private-source",))
    before = Path(c.native.path).read_bytes()
    assert r.outcome is m.Outcome.INVALID and r.native_reconciliation is None
    assert "corrupted-private-source" not in r.to_json()
    assert Path(c.native.path).read_bytes() == before


def test_explicit_restart_before_unused_approval_preserves_consumption(case):
    c = case
    prepare(c)
    approve(c)
    old_permit = c.permit
    report(c)
    with pytest.raises(TypeError):
        bool(m.CrashRecoveryReport())
    recovery = SimulationRecovery(
        c.path, binding=c.binding, clock=lambda: T, transport=FakeExecutionTransport()
    )
    try:
        assert recovery.kill_switch
        assert "fictional-approval" in recovery._core._adapter._consents
        assert recovery._core._handles == {}
        from alphaforge.paper.fake_models import FakeError

        with pytest.raises(FakeError):
            recovery._core.dispatch(c.order, old_permit)
        with pytest.raises(FakeError):
            recovery._core.dispatch(c.order, m.assess_crash_recovery(c.context))
        assert recovery.reservation(c.order).cash == D(200)
    finally:
        recovery.close()


def test_same_owner_repeated_assessment_does_not_increment_epoch(case):
    attempted(case)
    r = report(case)
    before = case.path.read_bytes()
    assert r.to_json() == r.to_json()
    assert case.path.read_bytes() == before
    assert r.outcome_for(m.Dimension.OWNER) is m.Outcome.CONSISTENT_UNVERIFIED


def test_original_native_binding_survives_explicit_restart(case):
    c = case
    attempted(c)
    b = make()
    fill(b)
    native(c, b)
    report(c)
    recovery = SimulationRecovery(
        c.path, binding=c.binding, clock=lambda: T, transport=FakeExecutionTransport()
    )
    recovery.close()
    r = m.assess_crash_recovery(replace(c.context, expected_epoch=2))
    assert r.outcome_for(m.Dimension.BINDING) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.native_reconciliation.observed_quantity == D(1)
    assert r.local_transmission is Transmission.POTENTIALLY_SENT


@pytest.mark.parametrize("fault", ["not_sent", "reservation", "profile", "native_generation"])
def test_cross_journal_conflicts_never_promote_native_totals(case, fault):
    c = case
    attempted(c)
    b = make()
    fill(b, shares=D(2), cumQty=D(2))
    fee(b)
    native(c, b)
    report(c)
    if fault == "profile":
        context = replace(c.context, expected_profile="offline-single-order-http-v2")
    elif fault == "native_generation":
        context = replace(c.context, native_policy=replace(POLICY, generation=8))
    else:
        changed = (
            replace(c.native, transmission_claim=Transmission.NOT_SENT)
            if fault == "not_sent"
            else replace(c.native, reservation=replace(c.native.reservation, fees=D(2)))
        )
        context = replace(c.context, native=changed)
    r = m.assess_crash_recovery(context)
    assert r.outcome is m.Outcome.INVALID and r.native_reconciliation is None
    no_authority(r)


def test_full_supervised_simulation_to_native_assessment(tmp_path, request):
    """Use the actual M4 outer validators with the pinned SDK fixture, not just its core."""
    from test_ibkr_supervised_lifecycle import prepared
    from test_ibkr_supervised_lifecycle import setup as lifecycle_setup

    try:
        request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("Run the pinned SDK integration partition")
    generator = lifecycle_setup.__wrapped__(tmp_path, request)
    make_simulation = next(generator)
    try:
        s = make_simulation(transport=FakeExecutionTransport((FakeStep(FakeFailure.TIMEOUT),)))
        order, _, permit = prepared(s)
        s.sim.dispatch(order, permit)
        s.sim.stop()
        binding = NativeJournalBinding(
            1,
            str(tmp_path / "native.sqlite3"),
            s.plan.exposure.candidate.binding,
            order,
            IDENTITY,
            s.sim.reservation(),
            s.sim.result().transmission,
            s.at,
            order.prepared_at,
            timedelta(seconds=30),
        )
        tmp_path.chmod(0o700)
        bridge = make()
        fill(bridge)
        fee(bridge)
        captured = bridge.native_observation()
        source = Provenance(
            1,
            "fictional-m4-m5-source",
            SourceKind.SYNTHETIC,
            binding.owner,
            "fictional-m4-m5-capture",
            native_source_sha256(captured),
            "1052.1",
            s.at,
            s.at,
            s.at + timedelta(seconds=10),
        )
        with NativeEvidenceJournal.create(binding, POLICY) as journal:
            journal.record(NativeReceipt(1, source, captured), evaluated_at=s.at)
        s.sim.close()
        from alphaforge.ibkr.supervised_lifecycle import plan_sha256

        context = m.RecoveryContext(
            1,
            s.binding,
            str(tmp_path),
            1,
            plan_sha256(s.plan),
            s.at,
            native=binding,
            native_policy=POLICY,
        )
        r = m.assess_crash_recovery(context)
        assert r.outcome_for(m.Dimension.BINDING) is m.Outcome.CONSISTENT_UNVERIFIED
        assert r.outcome_for(m.Dimension.FILLS) is m.Outcome.CONSISTENT_UNVERIFIED
        assert r.outcome_for(m.Dimension.FEES) is m.Outcome.CONSISTENT_UNVERIFIED
        assert r.local_reservation.cash == D(100)
        assert r.local_transmission is Transmission.POTENTIALLY_SENT
        assert r.native_reconciliation.observed_quantity == D(1)
        no_authority(r)
    finally:
        with pytest.raises(StopIteration):
            next(generator)
