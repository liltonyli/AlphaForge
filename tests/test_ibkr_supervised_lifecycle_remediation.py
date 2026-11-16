"""M4-A01/A02 deterministic synthetic timing/arbitration, never real Broker activity.

Original audit scripts and all original 85 tests remain unchanged. These tests
use the corrected financial deadline to exercise later waits with valid consent.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from threading import Event

import pytest
from test_ibkr_supervised_lifecycle import NOW, consent, prepared, rebind, reopen, setup

from alphaforge.ibkr import execution_admission as admission
from alphaforge.ibkr import financial_coverage as coverage
from alphaforge.ibkr import supervised_exposure as exposure
from alphaforge.ibkr import supervised_lifecycle as m
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.fake_execution import intent_digest
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    FakeError,
    OperatorApproval,
    Transmission,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakePause, FakeStep
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.storage import StorageError

__all__ = ["setup"]


def constrained_plan(plan, source_index, origin):
    """Use original source times; cutoff is NOW+3, and preparation is NOW+2."""
    sources = list(plan.coverage_inputs.sources)
    source = sources[source_index]
    evidence = plan.evidence
    name = "liabilities" if source_index == 0 else "fees"
    node = getattr(evidence, name)
    policy = plan.budget_policy
    if origin in ("covered_from", "short-policy"):
        age = 10 if origin == "short-policy" else 30
        start = NOW - timedelta(seconds=age - 3)
        source = replace(source, covered_from=start)
        if source_index == 0:
            node = replace(node, covered_from=start)
        if origin == "short-policy":
            policy = replace(policy, max_age=timedelta(seconds=age))
    elif origin == "acquisition":
        p = replace(source.provenance, started_at=NOW - timedelta(seconds=27))
        source, node = replace(source, provenance=p), replace(node, provenance=p)
        policy = replace(policy, max_collection_span=timedelta(seconds=30))
        if source_index == 1:
            # The original admission contract also requires D2 to cover this
            # earlier D4 acquisition, so keep that supporting range consistent.
            evidence = replace(
                evidence, liabilities=replace(evidence.liabilities, covered_from=p.started_at)
            )
            sources[0] = replace(sources[0], covered_from=p.started_at)
    else:
        assert origin == "explicit-expiry"
        p = replace(source.provenance, expires_at=NOW + timedelta(seconds=3))
        source, node = replace(source, provenance=p), replace(node, provenance=p)
    sources[source_index] = source
    evidence = replace(evidence, **{name: node})
    evidence = replace(
        evidence,
        fees=replace(
            evidence.fees,
            context_sha256=admission.budget_context_sha256(plan.exposure.candidate, policy),
        ),
    )
    return replace(
        plan,
        evidence=evidence,
        budget_policy=policy,
        coverage_inputs=replace(plan.coverage_inputs, sources=tuple(sources)),
    )


@pytest.fixture
def timing_case(setup):
    opened = []

    def make(source_index=0, origin="covered_from", transport=None):
        s = setup()
        # Only replace this newly created, empty, explicitly synthetic test journal.
        s.sim.close()
        s.path.unlink()
        s.plan = constrained_plan(s.plan, source_index, origin)
        s.transport = transport or FakeExecutionTransport()
        s.sim = s.create()
        opened.append(s.sim)
        s.sim.enable_simulation()
        s.cutoff = NOW + timedelta(seconds=3)
        assert s.sim.checks.expires_at == s.cutoff
        assert s.sim.checks.expires_ns == 4_000_000_000
        return s

    yield make
    for sim in opened:
        sim.close()


def bounded_consent(s, order):
    original = consent(s, order)
    claim = replace(original.claim, expires_at=s.cutoff)
    claim = replace(
        claim,
        content_sha256=exposure.approval_content_sha256(
            s.plan.exposure, s.plan.exposure_policy, claim
        ),
    )
    value = replace(original, claim=claim)
    return replace(value, content_sha256=m.approval_sha256(s.plan, order, value))


def approve(s):
    order = s.sim.prepare()
    return order, s.sim.approve(order, bounded_consent(s, order))


def assert_m3_stale(s, source_index):
    r = coverage.assess_financial_coverage(
        s.plan.exposure.candidate,
        s.plan.evidence,
        s.plan.budget_policy,
        s.plan.coverage_inputs,
        replace(s.plan.coverage_context, evaluated_at=s.at, evaluated_ns=s.ns()),
    )
    dimension = coverage.Dimension.D2_SCOPE if source_index == 0 else coverage.Dimension.D4_SCOPE
    assert r.outcome_for(dimension) is O.BLOCKED
    assert any(f.dimension is dimension and f.code is coverage.Code.STALE for f in r.findings)


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2", "D4"])
@pytest.mark.parametrize(
    "origin", ["covered_from", "acquisition", "explicit-expiry", "short-policy"]
)
@pytest.mark.parametrize(
    "phase",
    [
        "initial",
        "approve",
        "consume",
        "persisted",
        "final-validation",
        "before-admission",
        "handoff-wait",
    ],
)
def test_m3_expiry_matrix(timing_case, monkeypatch, source_index, origin, phase):
    pause = FakePause() if phase == "handoff-wait" else None
    s = timing_case(source_index, origin, FakeExecutionTransport(before_handoff=pause))
    p = token = None
    if phase not in ("initial", "approve"):
        p, token = approve(s)
    elif phase == "approve":
        p = s.sim.prepare()
        value = bounded_consent(s, p)
    before = s.sim.reservation() if p is not None else None

    def expire():
        s.at = s.cutoff  # Equality is exclusive, never an allowed grace interval.
        assert_m3_stale(s, source_index)

    if phase == "initial":
        expire()
        with pytest.raises(FakeError):
            m.assess_simulation(s.plan, schema=s.schema, now=s.at, now_ns=s.ns())
    elif phase == "approve":
        expire()
        with pytest.raises(FakeError):
            s.sim.approve(p, value)
    elif phase == "consume":
        expire()
        with pytest.raises(FakeError):
            s.sim.dispatch(p, token)
        assert s.sim.reservation() == before
    else:
        if phase == "persisted":
            append = s.sim._core._store.append

            def delayed(kind, payload, state):
                append(kind, payload, state)
                if kind == "PREPARED":
                    expire()

            monkeypatch.setattr(s.sim._core._store, "append", delayed)
        elif phase == "final-validation":
            original = s.sim._core._adapter._last_chance

            def late(now):
                expire()
                return original(now)

            monkeypatch.setattr(s.sim._core._adapter, "_last_chance", late)
        elif phase == "before-admission":
            original = s.sim._core._adapter._admit_handoff

            def late(entry, request):
                expire()
                return original(entry, request)

            monkeypatch.setattr(s.sim._core._adapter, "_admit_handoff", late)
        if pause is not None:
            with ThreadPoolExecutor(1) as pool:
                pending = pool.submit(s.sim.dispatch, p, token)
                assert pause.entered.wait(3)
                try:
                    expire()
                finally:
                    pause.resume.set()
                result = pending.result(timeout=4)
        else:
            result = s.sim.dispatch(p, token)
        assert result.transmission is Transmission.NOT_SENT
        with pytest.raises(FakeError):
            s.sim.dispatch(p, token)
    assert s.transport.requests == ()


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2", "D4"])
def test_original_high_approval_is_now_rejected_early(timing_case, source_index):
    s = timing_case(source_index)
    p = s.sim.prepare()
    overlong = consent(s, p)  # The untouched independent repro asks for NOW+12.
    assert overlong.claim.expires_at > s.cutoff
    with pytest.raises(FakeError):
        s.sim.approve(p, overlong)
    assert not s.transport.requests


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2", "D4"])
def test_m3_expiry_after_valid_admission_preserves_possible_send(
    timing_case, monkeypatch, source_index
):
    s = timing_case(source_index)
    p, token = approve(s)
    before = s.sim.reservation()
    original = FakeExecutionTransport._send
    called = []

    def emission(transport, request):
        # G already admitted at NOW+2. Later expiry cannot retract that decision.
        called.append(True)
        s.at = s.cutoff
        assert_m3_stale(s, source_index)
        return original(transport, request)

    monkeypatch.setattr(FakeExecutionTransport, "_send", emission)
    result = s.sim.dispatch(p, token)
    assert result.outcome is DispatchOutcome.UNCERTAIN
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert called == [True] and len(s.transport.requests) == 1
    assert s.sim.reservation() == before and s.sim.kill_switch
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    recovery = reopen(s)
    try:
        assert recovery.result(p).transmission is Transmission.POTENTIALLY_SENT
        assert recovery.reservation(p) == before and recovery.kill_switch
    finally:
        recovery.close()


@pytest.mark.parametrize("clock", ["utc-rollback", "monotonic-only", "sub-ms-divergence"])
def test_final_m3_clock_contract_after_persistence(setup, monkeypatch, clock):
    s = setup()
    p, _, token = prepared(s)
    original = s.sim._core._store.append

    def delayed(kind, payload, state):
        original(kind, payload, state)
        if kind == "PREPARED":
            if clock == "utc-rollback":
                s.at -= timedelta(microseconds=1)
            else:
                increment = 1_000_000_000 if clock == "monotonic-only" else 500_000
                s.sim._mono = lambda: s.ns() + increment

    monkeypatch.setattr(s.sim._core._store, "append", delayed)
    result = s.sim.dispatch(p, token)
    assert result.transmission is Transmission.NOT_SENT and not s.transport.requests
    assert s.sim.kill_switch


@pytest.mark.parametrize("field", ["owner", "lease_epoch", "session", "configuration"])
def test_context_change_after_persistence_cannot_admit(setup, monkeypatch, field):
    s = setup()
    p, _, token = prepared(s)
    append = s.sim._core._store.append

    def changed(kind, payload, state):
        append(kind, payload, state)
        if kind == "PREPARED":
            if field == "configuration":
                s.sim._plan = replace(
                    s.plan,
                    readiness_policy=replace(
                        s.plan.readiness_policy,
                        runtime=replace(
                            s.plan.readiness_policy.runtime, configuration_version="changed"
                        ),
                    ),
                )
            else:
                s.sim._plan = rebind(
                    s.plan, replace(s.plan.exposure.candidate.binding, **{field: "changed"})
                )

    monkeypatch.setattr(s.sim._core._store, "append", changed)
    result = s.sim.dispatch(p, token)
    assert result.transmission is Transmission.NOT_SENT and not s.transport.requests


@pytest.mark.parametrize(
    "phase",
    [
        "before-final",
        "before-admission",
        "G-stop-wins",
        "G-admission-wins",
        "before-emission",
        "persistence-before",
        "persistence-after",
    ],
)
@pytest.mark.parametrize("action", ["stop", "revoke", "invalidate", "close"])
def test_stop_admission_matrix(setup, monkeypatch, phase, action):
    s = setup()
    p, _, token = prepared(s)
    reached, resume, latched = Event(), Event(), Event()
    core, adapter = s.sim._core, s.sim._core._adapter
    admitted_first = phase in ("G-admission-wins", "before-emission")

    def pause():
        reached.set()
        assert resume.wait(3)

    if phase == "before-final":
        original = adapter._last_chance

        def boundary(now):
            pause()
            return original(now)

        monkeypatch.setattr(adapter, "_last_chance", boundary)
    elif phase == "before-admission":
        original = adapter._admit_handoff

        def boundary(entry, request):
            pause()
            return original(entry, request)

        monkeypatch.setattr(adapter, "_admit_handoff", boundary)
    elif phase in ("G-stop-wins", "G-admission-wins"):
        original = core._dispatch_control.admit

        def boundary(order_id):
            if phase == "G-stop-wins":
                pause()
            decision = original(order_id)
            if phase == "G-admission-wins":
                pause()
            return decision

        monkeypatch.setattr(core._dispatch_control, "admit", boundary)
    elif phase == "before-emission":
        original = FakeExecutionTransport._send

        def boundary(transport, request):
            pause()
            return original(transport, request)

        monkeypatch.setattr(FakeExecutionTransport, "_send", boundary)
    else:
        original = core._store.append

        def boundary(kind, payload, state):
            if kind == "PREPARED" and phase == "persistence-before":
                pause()
            original(kind, payload, state)
            if kind == "PREPARED" and phase == "persistence-after":
                pause()

        monkeypatch.setattr(core._store, "append", boundary)
    original_stop = core._request_stop

    def latch():
        original_stop()
        latched.set()

    monkeypatch.setattr(core, "_request_stop", latch)
    with ThreadPoolExecutor(2) as pool:
        dispatch = pool.submit(s.sim.dispatch, p, token)
        assert reached.wait(3)
        control = (
            pool.submit(s.sim.revoke, token)
            if action == "revoke"
            else pool.submit(getattr(s.sim, action))
        )
        try:
            assert latched.wait(3)
            assert s.transport._sent == []
        finally:
            resume.set()
        result = dispatch.result(timeout=4)
        try:
            control.result(timeout=4)
        except FakeError:
            assert action == "revoke"  # Outer permit already consumed by dispatch.
    assert len(s.transport.requests) == int(admitted_first)
    assert (result.transmission is Transmission.NOT_SENT) is not admitted_first
    assert s.sim.kill_switch
    if admitted_first:
        assert result.reservation.cash == D(100)
    with pytest.raises((FakeError, StorageError)):
        s.sim.dispatch(p, token)
    assert len(s.transport.requests) == int(admitted_first)
    recovery = reopen(s)
    try:
        assert recovery.result(p) == result
        assert recovery.kill_switch
    finally:
        recovery.close()


class Crash(BaseException):
    pass


def test_crash_after_admission_before_emission_is_unknown(setup, monkeypatch):
    s = setup()
    p, _, token = prepared(s)
    before = s.sim.reservation()
    original = s.sim._core._admission_denied

    def admitted(order_id):
        assert original(order_id) is False
        raise Crash()

    monkeypatch.setattr(s.sim._core, "_admission_denied", admitted)
    with pytest.raises(Crash):
        s.sim.dispatch(p, token)
    assert not s.transport.requests and s.sim.reservation() == before
    recovery = reopen(s)
    try:
        assert recovery.result(p).transmission is Transmission.POTENTIALLY_SENT
        assert recovery.reservation(p) == before and recovery.kill_switch
    finally:
        recovery.close()


@pytest.mark.parametrize("after_commit", [False, True])
def test_declaration_commit_failure_never_reaches_G(setup, monkeypatch, after_commit):
    s = setup()
    p, _, token = prepared(s)
    before = s.sim.reservation()
    original = s.sim._core._store.append
    admissions = []
    admit = s.sim._core._dispatch_control.admit

    def recorded(order_id):
        admissions.append(order_id)
        return admit(order_id)

    def failure(kind, payload, state):
        if kind == "PREPARED":
            if after_commit:
                original(kind, payload, state)
            raise StorageError()
        return original(kind, payload, state)

    monkeypatch.setattr(s.sim._core._dispatch_control, "admit", recorded)
    monkeypatch.setattr(s.sim._core._store, "append", failure)
    with pytest.raises(StorageError):
        s.sim.dispatch(p, token)
    assert not admissions and not s.transport.requests
    assert s.sim.reservation() == before and s.sim.kill_switch
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)


@pytest.mark.parametrize("failure", [FakeFailure.TIMEOUT, FakeFailure.ACCEPT_THEN_TIMEOUT])
def test_admitted_unknown_recovery_uses_recorded_decision_only(setup, monkeypatch, failure):
    s = setup(transport=FakeExecutionTransport((FakeStep(failure),)))
    p, _, token = prepared(s)
    result = s.sim.dispatch(p, token)
    assert result.outcome is DispatchOutcome.UNCERTAIN

    # Historical replay must not ask G for current admission or call the live clock.
    def forbidden(*args, **kwargs):
        pytest.fail("recovery attempted fresh admission")

    monkeypatch.setattr(m.DispatchControl, "admit", forbidden)
    recovery = reopen(s)
    try:
        assert recovery.result(p) == result
        assert recovery.reservation(p) == result.reservation and recovery.kill_switch
    finally:
        recovery.close()


@pytest.mark.parametrize("send", [False, True])
def test_original_legacy_profile_remains_recoverable(setup, send):
    s = setup()
    path = s.path.with_name("legacy.sqlite3")
    binding = ExecutionBinding.new(path, s.binding.account_id)
    transport = FakeExecutionTransport()
    old = DurableExecutionCore.create(
        path,
        binding=binding,
        account=s.account,
        limits=s.plan.exposure_policy.limits,
        policy_version="legacy",
        session=s.plan.exposure.session_window,
        clock=lambda: s.at,
        transport=transport,
    )
    try:
        old.set_kill_switch(False)
        p = old.prepare(s.plan.exposure.candidate.intent, "legacy-key")
        permit = old.authorize(
            p,
            OperatorApproval(
                "legacy-consent",
                binding.account_id,
                p.order_id,
                intent_digest(p.intent),
                "legacy",
                s.plan.exposure.session_window.session_id,
                s.at + timedelta(seconds=10),
            ),
        )
        if send:
            old.dispatch(p, permit)
        reservation = old.reservation(p)
    finally:
        old.close()
    replay_transport = FakeExecutionTransport()
    recovery = m.SimulationRecovery(
        path, binding=binding, clock=lambda: s.at, transport=replay_transport
    )
    try:
        assert not replay_transport.requests and recovery.kill_switch
        assert recovery.reservation(p) == reservation
        assert (recovery.result(p) is not None) is send
    finally:
        recovery.close()


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2", "D4"])
@pytest.mark.parametrize(
    "origin", ["covered_from", "acquisition", "explicit-expiry", "short-policy"]
)
def test_last_microsecond_before_financial_cutoff_is_valid(timing_case, source_index, origin):
    s = timing_case(source_index, origin)
    p, token = approve(s)
    s.at = s.cutoff - timedelta(microseconds=1)
    result = s.sim.dispatch(p, token)
    assert result.outcome is DispatchOutcome.ACCEPTED
    assert len(s.transport.requests) == 1
    assert result.reservation.cash == D(100)


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2", "D4"])
def test_m3_evaluator_duration_cannot_extend_final_deadline(timing_case, monkeypatch, source_index):
    s = timing_case(source_index)
    p, token = approve(s)
    original = coverage.assess_financial_coverage
    hook = s.sim._core._adapter._admit_handoff
    in_final = []
    checked = []

    def at_admission(entry, request):
        in_final.append(True)
        return hook(entry, request)

    def slow(*args, **kwargs):
        result = original(*args, **kwargs)
        if in_final and not checked:
            assert result.outcome_for(coverage.Dimension.D2_SCOPE) is O.CONSISTENT_UNVERIFIED
            assert result.outcome_for(coverage.Dimension.D4_SCOPE) is O.CONSISTENT_UNVERIFIED
            # Final evaluation must use originals after durable declaration.
            assert args[3] == s.plan.coverage_inputs
            assert s.sim._core._store.read()[1][-1][0] == "PREPARED"
            checked.append(True)
            s.at = s.cutoff
        return result

    monkeypatch.setattr(s.sim._core._adapter, "_admit_handoff", at_admission)
    monkeypatch.setattr(coverage, "assess_financial_coverage", slow)
    result = s.sim.dispatch(p, token)
    assert checked == [True]
    assert result.transmission is Transmission.NOT_SENT and not s.transport.requests
