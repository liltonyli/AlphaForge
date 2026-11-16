"""Original HIGH scenarios with legitimate consent and observed final boundaries.

The same tests run against rejected and corrected implementations. Consent is
bounded by each implementation's public deadline, never extended after issuance.
Original independent audit files and assertions are not changed.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Event, get_ident

import pytest
from test_ibkr_supervised_lifecycle import NOW, consent, reopen, setup

from alphaforge.ibkr import financial_coverage as coverage
from alphaforge.ibkr import supervised_exposure as exposure
from alphaforge.ibkr import supervised_lifecycle as m
from alphaforge.paper.fake_models import DispatchOutcome, FakeCode, FakeError, Transmission
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakePause
from alphaforge.paper.financial_admission import AdmissionOutcome as O

__all__ = ["setup"]


@pytest.fixture
def high_case(setup):
    opened = []

    def make(source_index, transport=None):
        s = setup()
        s.sim.close()
        s.path.unlink()  # Only this newly created empty synthetic journal.
        sources = list(s.plan.coverage_inputs.sources)
        old_start = NOW - timedelta(seconds=27)
        sources[source_index] = replace(sources[source_index], covered_from=old_start)
        evidence = s.plan.evidence
        if source_index == 0:
            evidence = replace(
                evidence, liabilities=replace(evidence.liabilities, covered_from=old_start)
            )
        s.plan = replace(
            s.plan,
            evidence=evidence,
            coverage_inputs=replace(s.plan.coverage_inputs, sources=tuple(sources)),
        )
        source = sources[source_index]
        s.cutoff = min(source.provenance.started_at, source.covered_from) + min(
            s.plan.budget_policy.max_age, s.plan.budget_policy.limits.max_state_age
        )
        assert s.cutoff == NOW + timedelta(seconds=3)
        s.dimension = (
            coverage.Dimension.D2_SCOPE if source_index == 0 else coverage.Dimension.D4_SCOPE
        )
        s.transport = transport or FakeExecutionTransport()
        s.sim = s.create()
        opened.append(s.sim)
        s.sim.enable_simulation()
        s.order = s.sim.prepare()
        s.original_consent = consent(s, s.order)
        # Honor the implementation's advertised boundary. Rejected HEAD allows
        # NOW+12; corrected HEAD allows only NOW+3. No guard is bypassed.
        claim = replace(
            s.original_consent.claim,
            expires_at=min(s.original_consent.claim.expires_at, s.sim.checks.expires_at),
        )
        claim = replace(
            claim,
            content_sha256=exposure.approval_content_sha256(
                s.plan.exposure, s.plan.exposure_policy, claim
            ),
        )
        s.consent = replace(s.original_consent, claim=claim)
        s.consent = replace(s.consent, content_sha256=m.approval_sha256(s.plan, s.order, s.consent))
        return s

    yield make
    for sim in opened:
        sim.close()


def raw_report(s, evaluator):
    return evaluator(
        s.plan.exposure.candidate,
        s.plan.evidence,
        s.plan.budget_policy,
        s.plan.coverage_inputs,
        replace(s.plan.coverage_context, evaluated_at=s.at, evaluated_ns=s.ns()),
    )


def assert_stale(s, report):
    assert report.outcome_for(s.dimension) is O.BLOCKED
    assert any(
        f.dimension is s.dimension and f.code is coverage.Code.STALE for f in report.findings
    )


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2-liabilities", "D4-fees"])
@pytest.mark.parametrize("delay", [0, 1], ids=["expiry-equality", "after-expiry"])
@pytest.mark.parametrize("boundary", ["transport-wait", "durable-declaration", "final-admission"])
def test_original_high_reaches_boundary_and_rejects_stale_m3(
    high_case, monkeypatch, source_index, delay, boundary
):
    pause = FakePause() if boundary == "transport-wait" else None
    s = high_case(source_index, FakeExecutionTransport(before_handoff=pause))
    evaluator = coverage.assess_financial_coverage
    assert raw_report(s, evaluator).outcome_for(s.dimension) is O.CONSISTENT_UNVERIFIED
    assert s.at < s.cutoff and s.at < s.consent.claim.expires_at
    token = s.sim.approve(s.order, s.consent)  # Must succeed, not an expected exception.
    assert s.sim._permits.get(token) is not None
    original_plan_hash = m.plan_sha256(s.plan)
    reached, resume = (pause.entered, pause.resume) if pause else (Event(), Event())
    worker, final_evaluations = [], []

    def observe(*args, **kwargs):
        report = evaluator(*args, **kwargs)  # Observe the original; never replace its verdict.
        if worker and get_ident() == worker[0] and args[4].evaluated_at >= s.cutoff:
            assert args[3] == s.plan.coverage_inputs
            final_evaluations.append(report)
        return report

    monkeypatch.setattr(coverage, "assess_financial_coverage", observe)
    if boundary == "durable-declaration":
        append = s.sim._core._store.append

        def persisted(kind, payload, state):
            append(kind, payload, state)
            if kind == "PREPARED":
                reached.set()
                assert resume.wait(3)

        monkeypatch.setattr(s.sim._core._store, "append", persisted)
    elif boundary == "final-admission":
        admit = s.sim._core._adapter._admit_handoff

        def before_admit(entry, request):
            reached.set()
            assert resume.wait(3)
            return admit(entry, request)

        monkeypatch.setattr(s.sim._core._adapter, "_admit_handoff", before_admit)

    admitted = []
    final_hook = s.sim._core._adapter._admit_handoff

    def observe_admission(entry, request):
        value = final_hook(entry, request)
        admitted.append(True)  # Only a successful return, never mere hook entry.
        return value

    monkeypatch.setattr(s.sim._core._adapter, "_admit_handoff", observe_admission)

    def dispatch():
        worker.append(get_ident())
        return s.sim.dispatch(s.order, token)

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(dispatch)
        try:
            assert reached.wait(3)  # Proves approval and consumption did not reject early.
            assert s.sim._attempted and s.sim._permits.get(token) is None
            assert not s.transport._sent
            if boundary != "transport-wait":
                assert s.sim._core._store.read()[1][-1][0] == "PREPARED"
            s.at = s.cutoff + timedelta(seconds=delay)
            assert_stale(s, raw_report(s, evaluator))
            with pytest.raises(FakeError):
                m.assess_simulation(s.plan, schema=s.schema, now=s.at, now_ns=s.ns())
        finally:
            resume.set()
        result = pending.result(timeout=4)

    # This is the original security assertion, reached on both revisions. On
    # rejected HEAD it fails with exactly one emitted request, not setup failure.
    assert len(s.transport.requests) == 0, (
        f"Expired original M3 evidence emitted {len(s.transport.requests)} Fake request(s)"
    )
    assert not admitted
    assert result.outcome is DispatchOutcome.DENIED
    assert result.transmission is Transmission.NOT_SENT and result.code is FakeCode.STALE
    assert final_evaluations  # Not just expiry of the coupled approval.
    for report in final_evaluations:
        assert_stale(s, report)
    assert s.consent.claim.expires_at <= s.cutoff <= s.at  # Scenario D; C is unreachable.
    assert m.plan_sha256(s.plan) == original_plan_hash
    with pytest.raises(FakeError):
        s.sim.dispatch(s.order, token)
    assert not s.transport.requests
    recovery = reopen(s)
    try:
        assert recovery.result(s.order) == result and recovery.kill_switch
    finally:
        recovery.close()


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2-liabilities", "D4-fees"])
def test_original_overlong_approval_rejected_and_scenario_C_unreachable(high_case, source_index):
    s = high_case(source_index)
    # Original audit requests NOW+12. It is valid at creation under M1 but exceeds
    # M4's corrected M3 cutoff. This is the exact early failure in both originals.
    assert s.at == NOW + timedelta(seconds=2)
    assert s.original_consent.claim.expires_at == NOW + timedelta(seconds=12)
    with pytest.raises(FakeError) as error:
        s.sim.approve(s.order, s.original_consent)
    assert error.value.code is FakeCode.STALE
    assert not s.sim._attempted and not s.sim._approved and not s.transport.requests
    assert not s.sim._core._adapter._entry(s.sim._core._order(s.order.order_id)).claimed
    token = s.sim.approve(s.order, s.consent)
    assert s.sim._permits.get(token) is not None
    # Every accepted approval must satisfy A <= E; at time t >= E, t < A is
    # impossible. Do not extend consent or change original sources to simulate C.
    assert s.consent.claim.expires_at <= s.sim.checks.expires_at <= s.cutoff
    s.at = s.cutoff
    assert not s.at < s.consent.claim.expires_at
    assert_stale(s, raw_report(s, coverage.assess_financial_coverage))
    assert not s.transport.requests


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2-liabilities", "D4-fees"])
def test_expiry_after_valid_admission_before_emission_stays_unknown(
    high_case, monkeypatch, source_index
):
    s = high_case(source_index)
    token = s.sim.approve(s.order, s.consent)
    reservation = s.sim.reservation()
    sent = FakeExecutionTransport._send
    at_emission = []
    admitted = []
    final_hook = s.sim._core._adapter._admit_handoff

    def observe_admission(entry, request):
        value = final_hook(entry, request)
        assert s.at < s.cutoff and s.at < s.consent.claim.expires_at
        admitted.append(s.at)
        return value

    monkeypatch.setattr(s.sim._core._adapter, "_admit_handoff", observe_admission)

    def emit(transport, request):
        assert admitted == [s.at] and s.at < s.cutoff and not transport._sent
        # Corrected core's local admission already completed; no authorization
        # facts are changed, only coherent clock progress before actual emission.
        at_emission.append(True)
        s.at = s.cutoff
        assert_stale(s, raw_report(s, coverage.assess_financial_coverage))
        return sent(transport, request)

    monkeypatch.setattr(FakeExecutionTransport, "_send", emit)
    result = s.sim.dispatch(s.order, token)
    assert at_emission == [True] and len(s.transport.requests) == 1
    assert result.outcome is DispatchOutcome.UNCERTAIN
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert s.sim.reservation() == reservation and s.sim.kill_switch
    with pytest.raises(FakeError):
        s.sim.dispatch(s.order, token)
    recovery = reopen(s)
    try:
        assert recovery.result(s.order) == result
        assert recovery.reservation(s.order) == reservation and recovery.kill_switch
    finally:
        recovery.close()
    assert len(s.transport.requests) == 1


@pytest.mark.parametrize("source_index", [0, 1], ids=["D2-liabilities", "D4-fees"])
@pytest.mark.parametrize(
    "admitted_first", [False, True], ids=["stop-before-admission", "stop-after-admission"]
)
def test_stop_on_original_high_evidence_obeys_admission_order(
    high_case, monkeypatch, source_index, admitted_first
):
    s = high_case(source_index)
    token = s.sim.approve(s.order, s.consent)
    reservation = s.sim.reservation()
    reached, resume, stopped = Event(), Event(), Event()
    admit = s.sim._core._adapter._admit_handoff

    def boundary(entry, request):
        if admitted_first:
            admit(entry, request)
        reached.set()
        assert resume.wait(3)
        if not admitted_first:
            admit(entry, request)

    monkeypatch.setattr(s.sim._core._adapter, "_admit_handoff", boundary)
    stop = s.sim._core._request_stop

    def latch():
        stop()
        stopped.set()

    monkeypatch.setattr(s.sim._core, "_request_stop", latch)
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(s.sim.dispatch, s.order, token)
        try:
            assert reached.wait(3)
            stopping = pool.submit(s.sim.stop)
            assert stopped.wait(3) and not s.transport._sent
        finally:
            resume.set()
        result = pending.result(timeout=4)
        stopping.result(timeout=4)
    assert len(s.transport.requests) == int(admitted_first)
    assert (result.transmission is Transmission.NOT_SENT) is not admitted_first
    if admitted_first:
        assert s.sim.reservation() == reservation
    assert s.sim.kill_switch
    with pytest.raises(FakeError):
        s.sim.dispatch(s.order, token)
    recovery = reopen(s)
    try:
        assert recovery.result(s.order) == result and recovery.kill_switch
    finally:
        recovery.close()
    assert len(s.transport.requests) == int(admitted_first)
