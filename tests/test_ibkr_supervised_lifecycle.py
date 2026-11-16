"""Fictional one-slot journeys; native schema requires the opt-in offline verifier."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, is_dataclass, replace
from datetime import timedelta
from decimal import Decimal as D
from threading import Event
from types import SimpleNamespace

import pytest
import test_ibkr_execution_admission as budget_fixtures
import test_ibkr_financial_coverage as coverage_fixtures
import test_ibkr_paper_readiness as readiness_fixtures
import test_ibkr_supervised_exposure as exposure_fixtures

from alphaforge.backtesting.models import Side
from alphaforge.ibkr import config_evidence as config
from alphaforge.ibkr import execution_admission as admission
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import financial_coverage as coverage
from alphaforge.ibkr import paper_readiness as readiness
from alphaforge.ibkr import supervised_exposure as exposure
from alphaforge.ibkr import supervised_lifecycle as m
from alphaforge.paper.durable_execution import ExecutionBinding
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    FakeError,
    FakeObservation,
    FakePermit,
    Transmission,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakePause, FakeStep
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.models import AccountState, Holding, Quote
from alphaforge.paper.one_time_permit import OneTimePermit
from alphaforge.paper.storage import StorageError

NOW = budget_fixtures.NOW


def rebind(value, binding):
    if type(value) is e.Binding:
        return binding
    if is_dataclass(value):
        return replace(
            value, **{f.name: rebind(getattr(value, f.name), binding) for f in fields(value)}
        )
    if type(value) is tuple:
        return tuple(rebind(v, binding) for v in value)
    return value


@pytest.fixture
def setup(tmp_path, request):
    try:
        sdk = request.getfixturevalue("pinned_readiness_sdk")
        fake = request.getfixturevalue("readiness_fake_socket")
    except pytest.FixtureLookupError:
        pytest.skip("Run tools/verify_ibkr_supervised_lifecycle.py with pinned SDK and OS denial")
    opened = []

    def make(side=Side.BUY, transport=None):
        path = tmp_path / f"slot-{len(opened)}.sqlite3"
        binding = ExecutionBinding.new(
            path, "12345678-1234-4234-8234-123456789001"
        )  # Fictional, never acquired.
        b = m.initial_binding(
            binding,
            paper_account="DU1234567",
            session="fictional-session",
            client_id=5,
            policy_version="p1",
        )
        x = exposure_fixtures.case.__wrapped__()
        if side is Side.SELL:
            exposure_fixtures.sell(x)
        x.context, x.policy, x.history = (rebind(v, b) for v in (x.context, x.policy, x.history))
        x.history = replace(x.history, minimum_database_revision=0)
        f = budget_fixtures.case.__wrapped__()
        f.candidate = x.context.candidate
        f.policy = replace(rebind(f.policy, b), explicit_budget=D(2000), limits=x.policy.limits)
        f.evidence = rebind(f.evidence, b)
        f.evidence = replace(
            f.evidence,
            identity=replace(f.evidence.identity, account=b.account, managed_accounts=(b.account,)),
            financial=replace(
                f.evidence.financial,
                cash=e.NativeAmount("TotalCashValue", "USD", D(2000)),
                equity=e.NativeAmount(
                    "NetLiquidation", "USD", D(2100 if side is Side.SELL else 2000)
                ),
            ),
            fees=replace(
                f.evidence.fees,
                context_sha256=admission.budget_context_sha256(f.candidate, f.policy),
            ),
            position=replace(
                f.evidence.position,
                quantity=D(side is Side.SELL),
                unreserved_shares=D(side is Side.SELL),
            ),
        )
        inputs, ctx = coverage_fixtures.bundle.__wrapped__(f)
        r = readiness_fixtures.case.__wrapped__()
        r.policy, r.bundle = rebind(r.policy, b), rebind(r.bundle, b)
        records, sources = zip(
            *(readiness_fixtures.seal(v) for v in r.bundle.observations), strict=True
        )
        r.bundle = replace(r.bundle, observations=records, sources=sources)
        r.sdk, r.fake, r.schema = (
            sdk,
            fake,
            config.configuration_schema(sdk.wrapper, sdk_version="1052.1"),
        )
        readiness_fixtures.configuration(r)
        x.context = replace(
            x.context,
            configuration=r.bundle.configuration.claim,
            expected_tws_instance=r.policy.runtime.tws_instance,
            expected_generation=r.policy.runtime.generation,
            expected_configuration_version=r.policy.runtime.configuration_version,
            quotation=f.evidence.quotation,
            risk_equity=f.evidence.financial.equity.value,
            session_window=replace(x.context.session_window, session_id=b.session),
            prepared_at=NOW + timedelta(seconds=2),
        )
        plan = m.SimulationPlan(
            x.context,
            x.policy,
            x.history,
            f.evidence,
            f.policy,
            inputs,
            ctx,
            r.bundle,
            r.policy,
            r.context,
        )
        s = SimpleNamespace(
            path=path,
            binding=binding,
            plan=plan,
            schema=r.schema,
            at=NOW + timedelta(seconds=2),
            transport=transport or FakeExecutionTransport(),
        )
        s.account = AccountState(
            1,
            0,
            NOW,
            D(2000),
            D(2000),
            (Holding("SPY", 1),) if side is Side.SELL else (),
            (Quote("SPY", D(100), NOW),),
        )
        s.ns = lambda: 10**9 + (s.at - NOW) // timedelta(microseconds=1) * 1000
        s.create = lambda: m.SupervisedSimulation.create(
            path,
            binding=binding,
            plan=s.plan,
            account=s.account,
            operator_id="fictional-operator",
            clock=lambda: s.at,
            monotonic=s.ns,
            schema=s.schema,
            transport=s.transport,
        )
        s.sim = s.create()
        opened.append(s.sim)
        s.sim.enable_simulation()
        return s

    yield make
    for sim in opened:
        sim.close()


def consent(s, order):
    claim = exposure.ApprovalClaim(
        1,
        "fictional-consent",
        "0" * 64,
        s.plan.exposure.prepared_at,
        s.at,
        s.at + timedelta(seconds=10),
    )
    claim = replace(
        claim,
        content_sha256=exposure.approval_content_sha256(
            s.plan.exposure, s.plan.exposure_policy, claim
        ),
    )
    value = m.SyntheticApproval("fictional-operator", claim, "0" * 64)
    return replace(value, content_sha256=m.approval_sha256(s.plan, order, value))


def prepared(s):
    order = s.sim.prepare()
    value = consent(s, order)
    permit = s.sim.approve(order, value)
    return order, value, permit


def reopen(s):
    s.sim.close()
    transport = FakeExecutionTransport()
    recovery = m.SimulationRecovery(
        s.path, binding=s.binding, clock=lambda: s.at, transport=transport
    )
    assert recovery.kill_switch and transport.requests == ()
    return recovery


def test_clean_prepare_and_one_buy_handoff(setup):
    s = setup()
    order, value, permit = prepared(s)
    checks = s.sim.checks
    assert checks.exposure.outcome is O.CONSISTENT_UNVERIFIED
    assert checks.coverage.outcome_for(coverage.Dimension.D2_PROOF) is O.INDETERMINATE
    assert checks.coverage.outcome_for(coverage.Dimension.D4_PROOF) is O.INDETERMINATE
    assert checks.readiness.outcome_for(readiness.Dimension.PAPER) is readiness.Outcome.UNKNOWN
    assert not checks.execution_authorized and not checks.funding_admitted
    with pytest.raises(TypeError):
        bool(checks)
    assert s.transport.requests == ()
    result = s.sim.dispatch(order, permit)
    assert result.outcome is DispatchOutcome.ACCEPTED
    assert result.transmission is Transmission.BROKER_CONFIRMED  # Synthetic only.
    assert len(s.transport.requests) == 1
    assert s.sim.reservation().cash == D(100) and s.sim.reservation().fees == D(".60")
    header, entries, _ = s.sim._core._store.read()
    assert header["policy"] == m.plan_sha256(s.plan)
    approvals = [v["args"][1] for k, v in entries if k == "START" and v["command"] == "authorize"]
    assert approvals[0].consent_id == value.content_sha256
    assert any(k == "PREPARED" for k, _ in entries)
    recovery = reopen(s)
    try:
        assert recovery.result(order) == result
        assert recovery.reservation(order) == result.reservation
    finally:
        recovery.close()


def test_duplicate_key_approval_and_send_rejected(setup):
    s = setup()
    p, approval, permit = prepared(s)
    with pytest.raises(FakeError):
        s.sim.prepare()
    with pytest.raises(FakeError):
        s.sim.approve(p, approval)
    s.sim.dispatch(p, permit)
    with pytest.raises(FakeError):
        s.sim.dispatch(p, permit)
    assert len(s.transport.requests) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("order_id", "other"),
        ("client_order_id", "other"),
        ("idempotency_key", "other"),
        ("prepared_at", NOW),
    ],
)
def test_mutated_order_cannot_use_approval(setup, field, value):
    s = setup()
    p, _, permit = prepared(s)
    with pytest.raises(FakeError):
        s.sim.dispatch(replace(p, **{field: value}), permit)
    assert s.transport.requests == () and s.sim.kill_switch


@pytest.mark.parametrize("field", ["quantity", "price", "fees", "side"])
def test_mutated_economic_terms(setup, field):
    s = setup()
    p, _, permit = prepared(s)
    intent = p.intent
    if field == "quantity":
        intent = replace(intent, request=replace(intent.request, quantity=2))
    elif field == "price":
        intent = replace(intent, limit_price=D(101))
    elif field == "fees":
        intent = replace(intent, fee_budget=D(1))
    else:
        intent = replace(intent, request=replace(intent.request, side=Side.SELL))
    with pytest.raises(FakeError):
        s.sim.dispatch(replace(p, intent=intent), permit)
    assert not s.transport.requests


@pytest.mark.parametrize("field", ["content_sha256", "operator_id", "claim"])
def test_mutated_approval_content(setup, field):
    s = setup()
    p = s.sim.prepare()
    a = consent(s, p)
    value = {
        "content_sha256": "f" * 64,
        "operator_id": "different",
        "claim": replace(a.claim, approval_id="other"),
    }[field]
    with pytest.raises(FakeError):
        s.sim.approve(p, replace(a, **{field: value}))
    assert not s.transport.requests


@pytest.mark.parametrize(
    "field", ["financial", "liabilities", "fees", "identity", "position", "contract"]
)
def test_missing_evidence_blocks_handoff(setup, field):
    s = setup()
    s.sim._plan = replace(s.plan, evidence=replace(s.plan.evidence, **{field: None}))
    with pytest.raises((ValueError, AttributeError)):
        s.sim.prepare()
    assert not s.transport.requests


@pytest.mark.parametrize(
    "mutation", ["source", "account", "session", "fee", "configuration", "external"]
)
def test_rehashed_bad_evidence_fails_assessors(setup, mutation):
    s = setup()
    plan = s.plan
    if mutation == "source":
        sources = plan.readiness_bundle.sources
        plan = replace(
            plan,
            readiness_bundle=replace(
                plan.readiness_bundle, sources=(replace(sources[0], content=b"wrong"), *sources[1:])
            ),
        )
    elif mutation in ("account", "session"):
        identity = plan.evidence.identity
        binding = replace(identity.provenance.binding, **{mutation: "wrong"})
        plan = replace(
            plan,
            evidence=replace(
                plan.evidence,
                identity=replace(
                    identity, provenance=replace(identity.provenance, binding=binding)
                ),
            ),
        )
    elif mutation == "fee":
        plan = replace(
            plan,
            coverage_inputs=replace(
                plan.coverage_inputs,
                fees=replace(plan.coverage_inputs.fees, missing_or_delayed=True),
            ),
        )
    elif mutation == "configuration":
        plan = replace(
            plan,
            readiness_context=replace(
                plan.readiness_context, invalidations=(readiness.Invalidation.RECONNECT,)
            ),
        )
    else:
        plan = replace(
            plan, readiness_context=replace(plan.readiness_context, unknown_external_activity=None)
        )
    with pytest.raises((ValueError, AttributeError)):
        m.assess_simulation(plan, schema=s.schema, now=s.at, now_ns=s.ns())
    assert not s.transport.requests


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "OTHER"),
        ("session", "OTHER"),
        ("owner", "OTHER"),
        ("owner_epoch", 2),
        ("lease_epoch", "OTHER"),
        ("database", "OTHER"),
        ("database_revision", 1),
        ("policy_version", "OTHER"),
    ],
)
def test_binding_change_invalidates_approval(setup, field, value):
    s = setup()
    p, a, token = prepared(s)
    changed = rebind(s.plan, replace(s.plan.exposure.candidate.binding, **{field: value}))
    assert m.approval_sha256(changed, p, a) != a.content_sha256
    s.sim._plan = changed
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    assert not s.transport.requests


@pytest.mark.parametrize("action", ["stop", "revoke", "invalidate", "expiry"])
def test_stop_revocation_reconnect_expiry(setup, action):
    s = setup()
    p, _, token = prepared(s)
    if action == "expiry":
        s.at += timedelta(seconds=10)
    elif action == "revoke":
        s.sim.revoke(token)
    else:
        getattr(s.sim, action)()
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    assert not s.transport.requests
    with pytest.raises(FakeError):
        s.sim.enable_simulation()


@pytest.mark.parametrize("during", [False, True])
def test_concurrent_kill_and_dispatch(setup, during):
    pause = FakePause()
    transport = FakeExecutionTransport(**{"during_emission" if during else "before_handoff": pause})
    s = setup(transport=transport)
    p, _, token = prepared(s)
    with ThreadPoolExecutor(2) as pool:
        dispatch = pool.submit(s.sim.dispatch, p, token)
        assert pause.entered.wait(2)
        stopped = Event()
        original = s.sim._core._request_stop

        def latch():
            original()
            stopped.set()

        s.sim._core._request_stop = latch
        stop = pool.submit(s.sim.stop)
        assert stopped.wait(2)
        pause.resume.set()
        result = dispatch.result(timeout=5)
        stop.result(timeout=5)
    assert s.sim.kill_switch
    if during:
        assert len(transport.requests) == 1
        assert result.transmission is not Transmission.NOT_SENT
        assert s.sim.reservation().cash == D(100)
    else:
        assert not transport.requests and result.transmission is Transmission.NOT_SENT


@pytest.mark.parametrize(
    "failure", [FakeFailure.TIMEOUT, FakeFailure.ACCEPT_THEN_TIMEOUT, FakeFailure.CONNECTION]
)
def test_unknown_keeps_reservations_and_stops_retry(setup, failure):
    s = setup(transport=FakeExecutionTransport((FakeStep(failure),)))
    p, _, token = prepared(s)
    before = s.sim.reservation()
    result = s.sim.dispatch(p, token)
    assert result.outcome is DispatchOutcome.UNCERTAIN and s.sim.kill_switch
    assert s.sim.reservation() == before
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    recovery = reopen(s)
    try:
        assert recovery.reservation(p) == before and recovery.kill_switch
    finally:
        recovery.close()


def test_separate_sell_needs_ownership_and_fresh_consent(setup):
    buy, sell = setup(), setup(Side.SELL)
    bp, ba, bt = prepared(buy)
    sp = sell.sim.prepare()
    with pytest.raises(FakeError):
        sell.sim.approve(sp, ba)
    with pytest.raises(FakeError):
        sell.sim.dispatch(sp, bt)
    st = sell.sim.approve(sp, consent(sell, sp))
    assert sell.sim.dispatch(sp, st).outcome is DispatchOutcome.ACCEPTED
    assert sell.sim.reservation().shares == 1
    broken = replace(
        sell.plan,
        evidence=replace(
            sell.plan.evidence,
            position=replace(sell.plan.evidence.position, ownership_supported=None),
        ),
    )
    with pytest.raises(ValueError):
        m.assess_simulation(broken, schema=sell.schema, now=sell.at, now_ns=sell.ns())
    assert buy.transport.requests == ()


@pytest.mark.parametrize(
    "status,quantity,notional,fee",
    [
        ("filled", 1, D(100), None),
        ("canceled", 0, D(0), None),
        ("accepted", 0, D(0), D(99)),
        ("partially_filled", 1, D(100), None),
    ],
)
def test_terminal_partial_or_bad_fee_never_releases(setup, status, quantity, notional, fee):
    s = setup()
    p, _, token = prepared(s)
    r = FakeObservation(
        "synthetic-event",
        s.binding.account_id,
        p.client_order_id,
        "12345678-1234-4234-8234-123456789002",
        "SPY",
        Side.BUY,
        1,
        D(100),
        status,
        quantity,
        notional,
        fee,
        s.at,
    )
    s.transport._submissions.append(FakeStep(r))
    before = s.sim.reservation()
    result = s.sim.dispatch(p, token)
    assert s.sim.reservation() == before and s.sim.kill_switch
    if status == "partially_filled":
        # One-share integer envelope cannot have a valid nonterminal partial fill.
        assert result.outcome is DispatchOutcome.MALFORMED
    with pytest.raises(FakeError):
        s.sim.prepare()


class Crash(BaseException):
    pass


@pytest.mark.parametrize(
    "window",
    [
        "prepare-before",
        "prepare-after",
        "dispatch-before",
        "dispatch-after",
        "response-after",
        "done-after",
    ],
)
def test_crash_windows_never_replay_send(setup, window):
    s = setup()
    if window.startswith("prepare"):
        operation = s.sim.prepare
    else:
        p, _, token = prepared(s)

        def operation():
            return s.sim.dispatch(p, token)

    original = s.sim._core._store.append

    def append(kind, payload, state):
        command = payload.get("command")
        crash = (
            (window == "prepare-before" and kind == "START" and command == "prepare")
            or (window == "prepare-after" and kind == "PREPARED")
            or (window == "dispatch-before" and kind == "START" and command == "dispatch")
            or (window == "dispatch-after" and kind == "PREPARED")
            or (window == "response-after" and kind == "BROKER")
            or (window == "done-after" and kind == "DONE")
        )
        original(kind, payload, state)
        if crash:
            raise Crash()

    s.sim._core._store.append = append
    with pytest.raises(Crash):
        operation()
    count = len(s.transport.requests)
    recovery = reopen(s)
    try:
        assert len(s.transport.requests) == count
        if window == "prepare-before":
            assert not recovery.orders
        elif window == "dispatch-after":
            result = recovery.result(recovery.orders[0])
            assert result.transmission is Transmission.POTENTIALLY_SENT
            assert recovery.reservation(recovery.orders[0]).cash == D(100)
    finally:
        recovery.close()


def test_restart_stale_approval_and_wrong_database(setup):
    s = setup()
    p, a, token = prepared(s)
    recovery = reopen(s)
    try:
        assert recovery.orders == (p,)
        assert not hasattr(recovery, "dispatch") and not hasattr(recovery, "approve")
        with pytest.raises((FakeError, StorageError)):
            s.sim.dispatch(p, token)
    finally:
        recovery.close()
    with pytest.raises(StorageError):
        m.SimulationRecovery(
            s.path,
            binding=replace(s.binding, database_id="f" * 32),
            clock=lambda: s.at,
            transport=FakeExecutionTransport(),
        )
    with pytest.raises(StorageError):
        s.create()


def test_journal_tampering_blocks_dispatch(setup):
    s = setup()
    p, _, token = prepared(s)
    db = s.sim._core._store._connection
    db.execute("UPDATE checkpoint SET payload = '{}' WHERE id = 1")
    with pytest.raises(StorageError):
        s.sim.dispatch(p, token)
    assert s.sim.kill_switch and not s.transport.requests


def test_content_hash_and_validation_have_no_transport_calls(setup, monkeypatch):
    s = setup()
    p = s.sim.prepare()
    a = consent(s, p)

    def forbidden(*args, **kwargs):
        pytest.fail("content validation attempted transport")

    monkeypatch.setattr(FakeExecutionTransport, "_send", forbidden)
    monkeypatch.setattr(FakeExecutionTransport, "_query", forbidden)
    assert m.approval_sha256(s.plan, p, a) == a.content_sha256
    m.assess_simulation(s.plan, schema=s.schema, now=s.at, now_ns=s.ns(), approval=a.claim)
    s.sim.approve(p, a)
    assert not s.transport.requests


def test_foreign_permits_and_transport_subclasses_are_not_capabilities():
    class OtherTransport(FakeExecutionTransport):
        pass

    with pytest.raises(FakeError):
        m.SupervisedSimulation.create(
            None,
            binding=None,
            plan=None,
            account=None,
            operator_id="x",
            clock=lambda: NOW,
            monotonic=lambda: 0,
            schema=None,
            transport=OtherTransport(),
        )
    assert type(FakePermit()) is not OneTimePermit


@pytest.mark.parametrize(
    "field", ["financial", "liabilities", "fees", "identity", "position", "contract"]
)
def test_missing_original_nodes_fail_closed_without_creation(setup, field):
    s = setup()
    plan = replace(s.plan, evidence=replace(s.plan.evidence, **{field: None}))
    with pytest.raises(FakeError):
        m.assess_simulation(plan, schema=s.schema, now=s.at, now_ns=s.ns())
    assert not s.transport.requests


@pytest.mark.parametrize(
    "kind",
    [
        e.SourceKind.BROKER_OBSERVED,
        e.SourceKind.OPERATOR_ATTESTED,
        e.SourceKind.LOCAL_PERSISTED,
        e.SourceKind.UNSUPPORTED,
    ],
)
def test_real_labeled_evidence_cannot_enter_synthetic_flow(setup, kind):
    s = setup()
    node = s.plan.evidence.financial
    plan = replace(
        s.plan,
        evidence=replace(
            s.plan.evidence, financial=replace(node, provenance=replace(node.provenance, kind=kind))
        ),
    )
    with pytest.raises(FakeError):
        m.assess_simulation(plan, schema=s.schema, now=s.at, now_ns=s.ns())


@pytest.mark.parametrize("node", ["claim", "configuration", "source"])
def test_supplied_runtime_and_claim_sources_remain_bound(setup, node):
    s = setup()
    p, a, token = prepared(s)
    if node == "claim":
        changed = replace(
            s.plan,
            exposure=replace(
                s.plan.exposure, round=replace(s.plan.exposure.round, round_id="other-round")
            ),
        )
    elif node == "configuration":
        changed = replace(
            s.plan,
            readiness_policy=replace(
                s.plan.readiness_policy,
                runtime=replace(s.plan.readiness_policy.runtime, connection_epoch="new-connection"),
            ),
        )
    else:
        bundle = s.plan.readiness_bundle
        source = replace(bundle.sources[0], content=b"changed")
        changed = replace(
            s.plan, readiness_bundle=replace(bundle, sources=(source, *bundle.sources[1:]))
        )
    assert m.approval_sha256(changed, p, a) != a.content_sha256
    s.sim._plan = changed
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    assert not s.transport.requests


def test_expiry_while_waiting_for_handoff_blocks_send(setup):
    pause = FakePause()
    s = setup(transport=FakeExecutionTransport(before_handoff=pause))
    p, _, token = prepared(s)
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(s.sim.dispatch, p, token)
        assert pause.entered.wait(2)
        s.at += timedelta(seconds=10)
        pause.resume.set()
        result = task.result(timeout=5)
    assert result.transmission is Transmission.NOT_SENT
    assert not s.transport.requests and s.sim.kill_switch


@pytest.mark.parametrize("clock", ["utc-backward", "monotonic-backward", "monotonic-divergence"])
def test_clock_rollback_and_divergence_fence(setup, clock):
    s = setup()
    p, _, token = prepared(s)
    if clock == "utc-backward":
        s.at -= timedelta(seconds=1)
    elif clock == "monotonic-backward":
        s.sim._mono = lambda: 0
    else:
        s.sim._mono = lambda: s.ns() + 1_000_000_000
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    assert not s.transport.requests and s.sim.kill_switch


@pytest.mark.parametrize("field", ["account_id", "client_order_id", "symbol", "side"])
def test_wrong_response_identity_is_quarantined(setup, field):
    s = setup()
    p, _, token = prepared(s)
    response = FakeObservation(
        "synthetic-event",
        s.binding.account_id,
        p.client_order_id,
        "12345678-1234-4234-8234-123456789002",
        "SPY",
        Side.BUY,
        1,
        D(100),
        "accepted",
        0,
        D(0),
        None,
        s.at,
    )
    wrong = {
        "account_id": "12345678-1234-4234-8234-123456789003",
        "client_order_id": "wrong",
        "symbol": "QQQ",
        "side": Side.SELL,
    }[field]
    s.transport._submissions.append(FakeStep(replace(response, **{field: wrong})))
    result = s.sim.dispatch(p, token)
    assert result.outcome is DispatchOutcome.MALFORMED and s.sim.kill_switch
    assert result.transmission is Transmission.POTENTIALLY_SENT
    assert s.sim.reservation().cash == D(100)


def test_stale_owner_epoch_cannot_dispatch(setup):
    s = setup()
    p, _, token = prepared(s)
    s.sim._core._epoch += 1
    with pytest.raises(FakeError):
        s.sim.dispatch(p, token)
    assert not s.transport.requests


def test_mutating_returned_order_cannot_mutate_canonical_order(setup):
    s = setup()
    p = s.sim.prepare()
    original = s.sim._core.orders[0].intent.limit_price
    object.__setattr__(p.intent, "limit_price", D(999))
    assert s.sim._core.orders[0].intent.limit_price == original
    assert s.sim._order.intent.limit_price == original
    with pytest.raises(FakeError):
        s.sim.approve(p, consent(s, p))


def test_second_owner_cannot_open_active_database(setup):
    s = setup()
    with pytest.raises(StorageError):
        m.SimulationRecovery(
            s.path, binding=s.binding, clock=lambda: s.at, transport=FakeExecutionTransport()
        )
    assert not s.transport.requests


def test_risk_veto_remains_authoritative(setup):
    s = setup()
    # Independently exercise the existing reservation oracle, not only the M1 report.
    s.sim._core._adapter._risk.set_kill_switch(True)
    with pytest.raises(FakeError):
        s.sim.prepare()
    assert not s.transport.requests and not s.sim._core.orders


def test_original_monotonic_expiry_survives_utc_tolerance(setup):
    s = setup()
    bundle = s.plan.readiness_bundle
    record = bundle.observations[0]
    # M2 allows 250ms timestamp-domain tolerance; never extend the original ns expiry.
    stamp = replace(
        record.stamp,
        expires_ns=12_800_000_000,
        provenance=replace(record.stamp.provenance, expires_at=NOW + timedelta(seconds=12)),
    )
    record, source = readiness_fixtures.seal(replace(record, stamp=stamp))
    plan = replace(
        s.plan,
        readiness_bundle=replace(
            bundle,
            observations=(record, *bundle.observations[1:]),
            sources=(source, *bundle.sources[1:]),
        ),
    )
    checks = m.assess_simulation(plan, schema=s.schema, now=s.at, now_ns=s.ns())
    assert checks.expires_at == NOW + timedelta(seconds=12)
    assert checks.expires_ns == 12_800_000_000
    # Final core clock enforces both bounds, even after the last SQLite/transport wait.
    s.sim._deadline = (checks.expires_at, checks.expires_ns)
    s.at = NOW + timedelta(seconds=11, microseconds=900000)
    with pytest.raises(FakeError):
        s.sim._core_clock()
    assert not s.transport.requests


def test_durable_intent_and_approval_precede_fake_emission(setup, monkeypatch):
    s = setup()
    p, approval, token = prepared(s)
    original = FakeExecutionTransport._send
    seen = []

    def send(transport, request):
        header, entries, checkpoint = s.sim._core._store.read()
        assert entries[-1][0] == "PREPARED"
        assert header["policy"] == m.plan_sha256(s.plan)
        assert checkpoint["entries"][0]["claimed"] is True
        assert checkpoint["entries"][0]["prepared"] == p
        assert checkpoint["handles"][0][2].consent_id == approval.content_sha256
        assert s.sim.reservation().cash == D(100)
        seen.append(True)
        return original(transport, request)

    monkeypatch.setattr(FakeExecutionTransport, "_send", send)
    assert s.sim.dispatch(p, token).outcome is DispatchOutcome.ACCEPTED
    assert seen == [True]


def test_close_queued_before_handoff_blocks_send(setup):
    pause = FakePause()
    s = setup(transport=FakeExecutionTransport(before_handoff=pause))
    p, _, token = prepared(s)
    stopped = Event()
    original = s.sim._core._request_stop

    def latch():
        original()
        stopped.set()

    s.sim._core._request_stop = latch
    with ThreadPoolExecutor(2) as pool:
        dispatch = pool.submit(s.sim.dispatch, p, token)
        assert pause.entered.wait(2)
        close = pool.submit(s.sim.close)
        assert stopped.wait(2)
        pause.resume.set()
        result = dispatch.result(timeout=5)
        close.result(timeout=5)
    assert result.transmission is Transmission.NOT_SENT
    assert not s.transport.requests and s.sim.kill_switch
