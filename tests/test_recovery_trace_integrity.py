"""Independent hash-valid journal attacks; only synthetic local evidence."""

import hashlib
import json
import sqlite3
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from test_durable_execution import ACCOUNT, Crash, T, account, intent, interrupt
from test_ibkr_crash_recovery import POLICY_HASH, approve, no_authority, prepare

from alphaforge.ibkr import crash_recovery as m
from alphaforge.ibkr.supervised_lifecycle import _SimulationCore
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.fake_models import FakeError, SessionWindow, Transmission
from alphaforge.paper.fake_transport import FakeExecutionTransport
from alphaforge.paper.models import PaperLimits
from alphaforge.paper.one_time_permit import _PermitRegistry
from alphaforge.paper.storage import StateStore, StorageError, _digest, order_rows, validate_rows


@pytest.fixture(params=[DurableExecutionCore, _SimulationCore], ids=["legacy-fake", "m4"])
def slot(tmp_path, request):
    tmp_path.chmod(0o700)
    path = tmp_path / "synthetic.sqlite3"
    binding = ExecutionBinding.new(path, ACCOUNT)
    core_type = request.param
    transport = FakeExecutionTransport()
    core = core_type.create(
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
    s = SimpleNamespace(
        path=path, core=core, core_type=core_type, binding=binding, transport=transport
    )
    s.context = m.RecoveryContext(
        1,
        binding,
        str(tmp_path),
        1,
        POLICY_HASH,
        T,
        expected_profile=core._profile,
    )
    yield s
    core.close()


def pending(s, monkeypatch, boundary="PREPARED"):
    prepare(s)
    approve(s)
    with monkeypatch.context() as patch:
        interrupt(patch, boundary, after=True)
        with pytest.raises(Crash):
            s.core.dispatch(s.order, s.permit)
    s.core.close()
    with sqlite3.connect(s.path) as db:
        return [
            (kind, loads(payload))
            for kind, payload in db.execute("SELECT kind, payload FROM journal ORDER BY sequence")
        ]


def rewrite(s, rows, checkpoint=None):
    """Preserve SQL/hash/materialization validity to isolate semantic verification."""
    with sqlite3.connect(s.path) as db:
        header = db.execute("SELECT payload FROM header").fetchone()[0]
        previous = hashlib.sha256(header.encode("ascii")).hexdigest()
        db.execute("DELETE FROM journal")
        for sequence, (kind, payload) in enumerate(rows, 1):
            encoded = dumps(payload)
            previous = _digest(previous, sequence, kind, encoded)
            db.execute("INSERT INTO journal VALUES (?,?,?,?)", (sequence, kind, encoded, previous))
        state = rows[-1][1]["state"] if checkpoint is None else checkpoint
        db.execute("UPDATE checkpoint SET payload=?", (dumps(state),))
        db.execute("DELETE FROM orders")
        db.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", order_rows(state))
    store = StateStore(s.path, create=False, timeout=0.1, execution=True)
    try:
        store.read()
        validate_rows(store._expected)  # This MUST pass: hashes are not the semantic oracle.
    finally:
        store.close()


def rejected(s, monkeypatch, *, context=None):
    before, sent = s.path.read_bytes(), s.transport.requests
    r = m.CrashRecoveryReport(s.context if context is None else context)
    for dimension in (m.Dimension.JOURNAL, m.Dimension.OWNER, m.Dimension.FENCE):
        assert r.outcome_for(dimension) is m.Outcome.INVALID
    assert r.local_transmission is Transmission.POTENTIALLY_SENT
    assert r.local_reservation is None  # Invalid state cannot certify an amount, including zero.
    assert r.native_reconciliation is None
    assert not any(f.outcome is m.Outcome.CONSISTENT_UNVERIFIED for f in r.findings)
    public = json.loads(r.to_json())
    assert public["outcomes"]["persisted_kill_switch"] == "INVALID"
    assert _PermitRegistry().consume(r) is None
    no_authority(r)
    restored = []
    original = s.core_type._operate

    def operate(self, *args):
        restored.append(args)
        return original(self, *args)

    caller = FakeExecutionTransport()
    with monkeypatch.context() as patch:
        patch.setattr(s.core_type, "_operate", operate)
        with pytest.raises(StorageError):
            s.core_type.open(s.path, binding=s.binding, clock=lambda: T, transport=caller)
    assert not restored and caller.requests == ()
    assert s.transport.requests == sent and s.path.read_bytes() == before
    # Original liabilities remain on disk; rejection never books or releases them.
    with sqlite3.connect(s.path) as db:
        reserved = db.execute(
            "SELECT reserved_cash,reserved_shares,reserved_fees FROM orders"
        ).fetchone()
    assert (D(reserved[0]), reserved[1], D(reserved[2])) == (D(200), 0, D(1))


@pytest.mark.parametrize("field", [None, "killed", "epoch", "revision", "owner_fenced"])
def test_duplicate_declaration_cannot_attest_state(slot, monkeypatch, field):
    rows = pending(slot, monkeypatch)
    extra = deepcopy(rows[-1])
    if field is not None:
        extra[1]["state"][field] = 42 if field in ("epoch", "revision") else True
    rows.append(extra)
    rewrite(slot, rows)
    context = replace(slot.context, expected_epoch=42) if field == "epoch" else slot.context
    rejected(slot, monkeypatch, context=context)


@pytest.mark.parametrize("field", ["killed", "epoch", "revision", "owner_fenced"])
def test_single_hash_valid_marker_must_be_reached_by_actual_execution(slot, monkeypatch, field):
    rows = pending(slot, monkeypatch)
    rows[-1][1]["state"][field] = 42 if field in ("epoch", "revision") else True
    rewrite(slot, rows)
    context = replace(slot.context, expected_epoch=42) if field == "epoch" else slot.context
    rejected(slot, monkeypatch, context=context)


@pytest.mark.parametrize(
    "fault",
    [
        "missing_declaration",
        "duplicate_broker",
        "reorder",
        "wrong_kind",
        "extra_field",
        "extra_clock",
        "missing_clock",
        "extra_stop",
        "false_stop",
        "missing_state_field",
        "decision_in_legacy",
        "wrong_order",
        "wrong_handle",
        "bool_handle",
        "wrong_arity",
        "wrong_command",
        "checkpoint_only",
        "incompatible_broker_time",
    ],
)
def test_semantically_invalid_dispatch_tail_never_becomes_trusted(slot, monkeypatch, fault):
    rows = pending(slot, monkeypatch, "BROKER")
    start, declaration, broker = rows[-3:]
    payload = declaration[1]
    if fault == "missing_declaration":
        del rows[-2]
    elif fault == "duplicate_broker":
        rows.append(deepcopy(broker))
    elif fault == "reorder":
        rows[-1], rows[-2] = rows[-2], rows[-1]
    elif fault == "wrong_kind":
        rows[-2] = "RECOVERY", payload
    elif fault == "extra_field":
        payload["invented"] = True
    elif fault == "extra_clock":
        broker[1]["clocks"] += (T,)
    elif fault == "missing_clock":
        broker[1]["clocks"] = broker[1]["clocks"][:-1]
    elif fault == "extra_stop":
        broker[1]["stops"] += (False,)
    elif fault == "false_stop":
        broker[1]["stops"] = tuple(True for _ in broker[1]["stops"]) or (True,)
    elif fault == "missing_state_field":
        del payload["state"]["killed"]
    elif fault == "decision_in_legacy":
        payload["decision"] = (1, slot.order.order_id, 1, True)
    elif fault in ("wrong_order", "wrong_handle", "bool_handle", "wrong_arity"):
        args = start[1]["args"]
        start[1]["args"] = {
            "wrong_order": ("another-order", args[1]),
            "wrong_handle": (args[0], 99),
            "bool_handle": (args[0], True),
            "wrong_arity": args + (1,),
        }[fault]
    elif fault == "wrong_command":
        start[1].update(command="kill", args=(True,))
    elif fault == "checkpoint_only":
        checkpoint = deepcopy(broker[1]["state"])
        checkpoint["killed"] = True
        rewrite(slot, rows, checkpoint)
        rejected(slot, monkeypatch)
        return
    elif fault == "incompatible_broker_time":
        broker[1]["at"] = T - timedelta(seconds=1)
    rewrite(slot, rows)
    rejected(slot, monkeypatch)


@pytest.mark.parametrize("boundary", ["START", "PREPARED", "BROKER"])
def test_legal_prefix_keeps_original_semantics_and_restart_fence(slot, monkeypatch, boundary):
    pending(slot, monkeypatch, boundary)
    before = slot.path.read_bytes()
    r = m.assess_crash_recovery(slot.context)
    assert r.outcome_for(m.Dimension.JOURNAL) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.outcome_for(m.Dimension.OWNER) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.outcome_for(m.Dimension.FENCE) is m.Outcome.BLOCKED
    assert r.local_reservation.cash == D(200)
    if boundary == "PREPARED":
        assert r.local_transmission is Transmission.POTENTIALLY_SENT
    assert slot.path.read_bytes() == before
    old = slot.permit
    transport = FakeExecutionTransport()
    core = slot.core_type.open(
        slot.path, binding=slot.binding, clock=lambda: T, transport=transport
    )
    try:
        assert core.kill_switch and core._epoch == 2 and core._handles == {}
        assert "fictional-approval" in core._adapter._consents
        with pytest.raises(FakeError):
            core.dispatch(slot.order, old)
        assert core.reservation(slot.order).cash == D(200)
    finally:
        core.close()
    assert transport.requests == ()
    restarted = m.assess_crash_recovery(replace(slot.context, expected_epoch=2))
    assert restarted.outcome_for(m.Dimension.JOURNAL) is m.Outcome.CONSISTENT_UNVERIFIED
    assert restarted.outcome_for(m.Dimension.OWNER) is m.Outcome.CONSISTENT_UNVERIFIED
    assert restarted.outcome_for(m.Dimension.FENCE) is m.Outcome.CONSISTENT_UNVERIFIED


def test_valid_persisted_stop_is_distinct_from_volatile_fencing(slot):
    prepare(slot)
    approve(slot)
    slot.core.set_kill_switch(True)
    slot.core.close()
    r = m.CrashRecoveryReport(slot.context)
    assert r.outcome_for(m.Dimension.FENCE) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.outcome_for(m.Dimension.OWNER) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.execution_fenced and not r.execution_authorized


def test_invalid_marker_in_earlier_interrupted_history_is_not_grandfathered(slot, monkeypatch):
    pending(slot, monkeypatch)
    core = slot.core_type.open(slot.path, binding=slot.binding, clock=lambda: T)
    core.close()
    with sqlite3.connect(slot.path) as db:
        rows = [
            (kind, loads(payload))
            for kind, payload in db.execute("SELECT kind,payload FROM journal ORDER BY sequence")
        ]
    interrupted = next(i for i, row in enumerate(rows) if row[0] == "INTERRUPTED")
    rows.insert(interrupted, deepcopy(rows[interrupted - 1]))
    rewrite(slot, rows)
    rejected(slot, monkeypatch, context=replace(slot.context, expected_epoch=2))


def test_legal_idempotent_prepare_can_have_empty_trace(slot, monkeypatch):
    prepare(slot)
    approve(slot)
    with monkeypatch.context() as patch:
        interrupt(patch, "PREPARED", after=True)
        with pytest.raises(Crash):
            slot.core.prepare(intent(), slot.order.idempotency_key)
    slot.core.close()
    with sqlite3.connect(slot.path) as db:
        kind, payload = db.execute(
            "SELECT kind,payload FROM journal ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
    assert kind == "PREPARED" and loads(payload)["clocks"] == ()
    r = m.CrashRecoveryReport(slot.context)
    assert r.outcome_for(m.Dimension.JOURNAL) is m.Outcome.CONSISTENT_UNVERIFIED
    assert r.local_reservation.cash == D(200)
    assert r.local_transmission is None


@pytest.mark.parametrize("field", ["killed", "epoch"])
def test_complete_checkpoint_requires_recorded_stop_or_restart_transition(slot, monkeypatch, field):
    prepare(slot)
    approve(slot)
    slot.core.close()
    with sqlite3.connect(slot.path) as db:
        rows = [
            (kind, loads(payload))
            for kind, payload in db.execute("SELECT kind,payload FROM journal ORDER BY sequence")
        ]
    assert rows[-1][0] == "DONE"
    rows[-1][1]["state"][field] = True if field == "killed" else 42
    rewrite(slot, rows)
    context = replace(slot.context, expected_epoch=42) if field == "epoch" else slot.context
    rejected(slot, monkeypatch, context=context)


@pytest.mark.parametrize("fault", ["missing_decision", "duplicate_decision", "denied_then_broker"])
def test_http_v2_still_requires_its_distinct_admission_sequence(tmp_path, monkeypatch, fault):
    from test_guarded_markers import completed_dispatch, reject_without_writes

    s, expected = completed_dispatch(tmp_path)
    with sqlite3.connect(s.path) as db:
        rows = [
            (kind, loads(payload))
            for kind, payload in db.execute("SELECT kind,payload FROM journal ORDER BY sequence")
        ]
    assert [kind for kind, _ in rows[-5:]] == ["START", "PREPARED", "PREPARED", "BROKER", "DONE"]
    rows.pop()  # Incomplete dispatch after the committed BROKER boundary.
    if fault == "missing_decision":
        del rows[-2]
    elif fault == "duplicate_decision":
        rows.insert(len(rows) - 1, deepcopy(rows[-2]))
    else:
        version, order, generation, _ = rows[-2][1]["decision"]
        rows[-2][1]["decision"] = (version, order, generation, False)
    rewrite(s, rows)
    store = StateStore(s.path, create=False, timeout=0.1, execution=True)
    try:
        store.read()
        expected = replace(
            expected,
            journal_sequence=len(rows),
            journal_sha256=store._head,
            checkpoint_sha256=hashlib.sha256(store._expected[1].encode("ascii")).hexdigest(),
        )
    finally:
        store.close()
    reject_without_writes(s, expected, monkeypatch)
