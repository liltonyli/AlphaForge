"""Synthetic Contract B claims only; every I/O and authorization path is trapped."""

import copy
import http.client
import json
import socket
import sqlite3
from dataclasses import replace
from datetime import timedelta, timezone
from decimal import ROUND_DOWN, Inexact, localcontext
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_financial_evidence as financial

from alphaforge.backtesting.models import Side
from alphaforge.paper import paper_spending_cap as cap
from alphaforge.paper.coordination import PaperCoordinator
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.durable_execution import DurableExecutionCore, ExecutionBinding
from alphaforge.paper.evidence_bridge import bridge_paper_observations
from alphaforge.paper.fake_execution import FakeExecutionAdapter
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_evidence import FeeCategory, validate_funds
from alphaforge.paper.local_inventory import InventoryExpectation, InventoryProfile
from alphaforge.paper.models import amount
from alphaforge.paper.readiness import assess_readiness
from alphaforge.paper.readiness_models import EvidenceKind, FundsEvidence, ReadinessOutcome
from alphaforge.paper.readonly_models import OrderSelection, PositionView
from alphaforge.paper.reconciliation import _hash
from alphaforge.verification import alpaca

NOW = financial.NOW


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network, credentials, database or execution side effect")

    for obj, name in (
        (socket, "create_connection"),
        (socket.socket, "connect"),
        (http.client, "HTTPSConnection"),
        (sqlite3, "connect"),
        (alpaca, "load_credentials"),
        (DurablePaperCore, "open"),
        (DurableExecutionCore, "open"),
        (PaperCoordinator, "prepare"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "set_kill_switch"),
    ):
        monkeypatch.setattr(obj, name, forbidden)
    original = Path.open

    def guarded(path, *args, **kwargs):
        if path.name.startswith(".env") or path.suffix == ".sqlite3":
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)


@pytest.fixture
def case():
    f = financial.case.__wrapped__()
    evidence = bridge_paper_observations(f.request, f.inputs, f.policy, evaluated_at=NOW).evidence
    inventory = InventoryExpectation(
        ExecutionBinding(f.request.expected_account_id, "b" * 32, "/tmp/synthetic.sqlite3"),
        InventoryProfile.HTTP,
        1,
        2,
        3,
        "synthetic-owner",
        1,
        "synthetic-operator",
        evidence.local.revision - 1,
        "c" * 64,
        "d" * 64,
        financial.START - timedelta(seconds=1),
        NOW + timedelta(seconds=20),
        timedelta(seconds=5),
        "trusted_local_single_database",
    )
    policy = cap.PaperSpendingPolicy(
        "v1",
        cap.SEMANTICS,
        "alpaca-paper",
        f.request.expected_account_id,
        "USD",
        D("201"),
        f.policy,
        _hash(f.request),
        f.fees.version,
        _hash(f.fees),
        inventory,
        _hash(evidence.local),
        f.fees.source,
        financial.START,
        NOW + timedelta(seconds=20),
        False,
    )
    inputs = cap.PaperSpendingInputs(
        cap.spending_policy_fingerprint(policy),
        inventory,
        evidence.account,
        evidence.orders,
        evidence.positions,
        evidence.local,
        evidence.quotation,
    )
    inputs = replace(inputs, coverage=coverage(inputs, policy))
    return SimpleNamespace(
        f=f,
        request=f.request,
        inputs=inputs,
        policy=policy,
        fees=f.fees,
        reviews=(financial.approval(f.fees),),
    )


def assess(c, *, now=NOW, **kwargs):
    args = dict(
        request=c.request,
        inputs=c.inputs,
        policy=c.policy,
        fee_policy=c.fees,
        reviews=c.reviews,
        evaluated_at=now,
    )
    args.update(kwargs)
    return cap.assess_paper_spending_cap(**args)


def current(c, report, *, now=NOW, **kwargs):
    args = dict(
        request=c.request,
        inputs=c.inputs,
        policy=c.policy,
        fee_policy=c.fees,
        reviews=c.reviews,
        evaluated_at=now,
    )
    args.update(kwargs)
    return cap.paper_spending_claims_are_current(report, **args)


def policy_changed(c, **changes):
    c.policy = replace(c.policy, **changes)
    c.inputs = replace(c.inputs, policy_sha256=cap.spending_policy_fingerprint(c.policy))
    if c.inputs.coverage is not None:
        c.inputs = replace(
            c.inputs,
            coverage=replace(
                c.inputs.coverage, policy_sha256=cap.spending_policy_fingerprint(c.policy)
            ),
        )


def coverage(inputs, policy):
    """Explicit synthetic obligations; not inferred by production from empty inventory."""
    return cap.PaperActivityCoverage(
        1,
        cap.ACTIVITY_COVERAGE,
        policy.account_id,
        "alpaca-paper",
        "USD",
        cap.spending_policy_fingerprint(policy),
        _hash(inputs.account),
        policy.source,
        financial.START,
        NOW,
        NOW + timedelta(seconds=20),
        True,
        False,
        D(0),
        D(0),
        D(0),
        D(0),
        D(0),
        D(0),
        False,
    )


def local_changed(c, **changes):
    local = replace(c.inputs.local, **changes)
    c.inputs = replace(c.inputs, local=local)
    policy_changed(c, local_evidence_sha256=_hash(local))


def test_exact_full_budget_and_no_authority(case):
    r = assess(case)
    assert r.outcome is O.CONSISTENT_UNVERIFIED, r.findings
    assert (r.headroom, r.modeled_fees, r.candidate_reservation) == (D("201"), D(".01"), D("201"))
    assert current(case, r)
    assert assess(case) == r
    for name in ("authenticated", "approved", "execution_ready", "trading_authorized"):
        assert getattr(r, name) is False
    with pytest.raises(TypeError):
        bool(r)
    public = r.to_json()
    for secret in (case.policy.account_id, case.policy.inventory.binding.path, "201", "2000"):
        assert secret not in public and secret not in repr(r)
    assert json.loads(public)["settled_funds_proven"] is False


@pytest.mark.parametrize(
    "cash,buying,budget,expected",
    [
        ("2000", "2000", "201", "201"),
        ("200.9999", "2000", "201", "200.99"),
        ("2000", "200.9999", "201", "200.99"),
        ("2000", "2000", "200.99", "200.99"),
        ("201.0099", "201.001", "202", "201.00"),
    ],
)
def test_floor_cent_and_full_fee_budget(case, cash, buying, budget, expected):
    account = case.inputs.account
    view = replace(account.observation.records[0], cash=D(cash), buying_power=D(buying))
    case.inputs = replace(
        case.inputs,
        account=replace(account, observation=replace(account.observation, records=(view,))),
    )
    case.inputs = replace(
        case.inputs,
        coverage=replace(case.inputs.coverage, account_capture_sha256=_hash(case.inputs.account)),
    )
    policy_changed(case, explicit_budget=D(budget))
    r = assess(case)
    assert r.headroom == D(expected)
    assert r.candidate_reservation == D("201")
    assert r.outcome is (O.BLOCKED if D(expected) < D("201") else O.CONSISTENT_UNVERIFIED)


@pytest.mark.parametrize(
    "field", ["account", "orders", "positions", "local", "quotation", "inventory"]
)
def test_missing_never_defaults_to_zero(case, field):
    r = assess(case, inputs=replace(case.inputs, **{field: None}))
    assert r.outcome is O.INDETERMINATE
    assert r.headroom is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("environment", "live"),
        ("currency", "EUR"),
        ("semantics", "settled_unlevered_available_cash"),
        ("account_id", "00000000-0000-0000-0000-000000000009"),
        ("request_sha256", "e" * 64),
        ("fee_policy_version", "wrong"),
        ("fee_policy_sha256", "e" * 64),
        ("revoked", True),
        ("effective_at", NOW + timedelta(seconds=1)),
        ("expires_at", NOW),
        ("local_evidence_sha256", "e" * 64),
    ],
)
def test_policy_binding_and_revocation(case, field, value):
    policy_changed(case, **{field: value})
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner_epoch", 2),
        ("owner_id", "other-owner"),
        ("journal_sequence", 99),
        ("journal_sha256", "e" * 64),
    ],
)
def test_owner_or_inventory_claim_conflict(case, field, value):
    i = replace(case.inputs.inventory, **{field: value})
    assert assess(case, inputs=replace(case.inputs, inventory=i)).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("reserved_cash", D(".01")),
        ("reserved_fees", D(".01")),
        ("reserved_shares", (("SPY", 1),)),
        ("outstanding_order_ids", ("order",)),
        ("unresolved_order_ids", ("unresolved",)),
        ("pending_adjustments", ("adjustment",)),
        ("inventory_complete", False),
        ("recovery_complete", False),
        ("kill_switch_enabled", False),
    ],
)
def test_local_exposure_blocks_even_with_missing_unrelated_value(case, field, value):
    local_changed(case, **{field: value})
    case.inputs = replace(case.inputs, quotation=None)
    r = assess(case)
    assert r.outcome is O.BLOCKED
    assert {f.outcome for f in r.findings} >= {O.BLOCKED, O.INDETERMINATE}


@pytest.mark.parametrize("subject", ["orders", "positions"])
def test_nonzero_remote_exposure_blocks(case, subject):
    capture = getattr(case.inputs, subject)
    if subject == "positions":
        record = PositionView(
            "00000000-0000-0000-0000-000000000003", "SPY", D(1), D(100), D(100), financial.START
        )
    else:
        import test_alpaca_readonly as raw

        from alphaforge.paper.alpaca_readonly import _order

        record = _order(raw.order(), financial.START)
    case.inputs = replace(
        case.inputs,
        **{subject: replace(capture, observation=replace(capture.observation, records=(record,)))},
    )
    assert assess(case).outcome is O.BLOCKED


@pytest.mark.parametrize("complete", [None, False])
def test_pagination_completion_is_explicit(case, complete):
    inputs = replace(case.inputs, orders=replace(case.inputs.orders, complete=complete))
    assert assess(case, inputs=inputs).outcome is O.INDETERMINATE


@pytest.mark.parametrize("status", [OrderSelection.ALL, OrderSelection.CLOSED])
def test_all_history_is_not_open_inventory(case, status):
    orders = case.inputs.orders
    query = replace(orders.observation.query, status=status)
    inputs = replace(
        case.inputs, orders=replace(orders, observation=replace(orders.observation, query=query))
    )
    assert assess(case, inputs=inputs).outcome is O.BLOCKED


@pytest.mark.parametrize(
    "value", [True, 1.0, "201", D("NaN"), D("Infinity"), D("-1"), D("1e19"), D(".001")]
)
def test_budget_rejects_invalid_financial_types_and_bounds(case, value):
    assert assess(case, policy=replace(case.policy, explicit_budget=value)).outcome is O.INVALID


@pytest.mark.parametrize("which", ["quantity", "price", "side", "type", "day"])
def test_invalid_or_unsupported_order(case, which):
    r = case.request
    if which == "quantity":
        # Bypass construction to exercise the public validation boundary.
        r = copy.deepcopy(r)
        object.__setattr__(r.intent.request, "quantity", True)
    elif which == "price":
        r = replace(r, intent=replace(r.intent, limit_price=D("100.001")))
    elif which == "side":
        r = replace(r, intent=replace(r.intent, request=replace(r.intent.request, side=Side.SELL)))
    elif which == "type":
        r = replace(r, order_type="market")
    else:
        r = replace(r, time_in_force="gtc")
    assert assess(case, request=r).outcome in (O.INVALID, O.BLOCKED)


@pytest.mark.parametrize("subject", ["account", "orders", "positions", "local", "quotation"])
@pytest.mark.parametrize("change", ["stale", "future", "missing_source"])
def test_each_observation_freshness_and_provenance(case, subject, change):
    value = getattr(case.inputs, subject)
    stamp = value.stamp
    if change == "stale":
        stamp = replace(stamp, started_at=NOW - timedelta(minutes=6))
    elif change == "future":
        stamp = replace(stamp, completed_at=NOW + timedelta(seconds=1))
    else:
        stamp = replace(stamp, artifact_sha256=None)
    value = replace(value, stamp=stamp)
    case.inputs = replace(case.inputs, **{subject: value})
    if subject == "local":
        policy_changed(case, local_evidence_sha256=_hash(value))
    assert assess(case).outcome is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize(
    "change",
    ["missing", "revoked", "expired", "category", "rounding", "coverage", "route", "bound"],
)
def test_complete_fee_applicability_is_required(case, change):
    fees = case.fees
    if change == "missing":
        assert assess(case, fee_policy=None).outcome is O.INDETERMINATE
        return
    if change in ("revoked", "expired"):
        review = replace(
            case.reviews[0], **({"approved": False} if change == "revoked" else {"expires_at": NOW})
        )
        assert assess(case, reviews=(review,)).outcome is O.BLOCKED
        return
    updates = {
        "category": {"rules": fees.rules[:-1]},
        "rounding": {"rounding": "down"},
        "coverage": {"categories_complete": None},
        "route": {"routing": "unknown"},
        "bound": {"total_upper_bound": D(0)},
    }[change]
    fees = replace(fees, **updates)
    policy_changed(case, fee_policy_sha256=_hash(fees))
    assert (
        assess(case, fee_policy=fees, reviews=(financial.approval(fees),)).outcome
        is not O.CONSISTENT_UNVERIFIED
    )


def test_affine_fee_rounding_exact_budget_and_caller_decimal_context(case):
    rules = tuple(
        replace(r, per_share=D(".001"), per_dollar=D(".00001"), fixed=D(".0001"))
        for r in case.fees.rules
    )
    fees = replace(case.fees, rules=rules, total_upper_bound=D(".06"))
    policy_changed(case, fee_policy_sha256=_hash(fees))
    with localcontext() as ctx:
        ctx.prec, ctx.rounding, ctx.traps[Inexact] = 2, ROUND_DOWN, True
        r = assess(case, fee_policy=fees, reviews=(financial.approval(fees),))
    assert r.outcome is O.CONSISTENT_UNVERIFIED
    assert r.modeled_fees == D(".06") and r.candidate_reservation == D("201")
    assert {r.category for r in rules} == set(FeeCategory)


@pytest.mark.parametrize(
    "field,value",
    [
        ("headroom", D(9999)),
        ("modeled_fees", D(0)),
        ("candidate_reservation", D(0)),
        ("input_sha256", "a" * 64),
        ("findings", ()),
        ("schema_version", 2),
        ("expires_at", "2026-11-10T16:00:10+00:00"),
        ("headroom", True),
    ],
)
def test_actual_report_content_is_recomputed(case, field, value):
    r = assess(case)
    candidate = replace(r, **{field: value})
    if candidate == r:
        assert current(case, candidate)
    else:
        assert not current(case, candidate)


def test_forged_report_fingerprint_cannot_hide_mutations(case):
    r = assess(case)
    bad = replace(r, headroom=D(9999), input_sha256=_hash(("forged", r)))
    assert not current(case, bad)
    assert not current(case, json.loads(r.to_json()))
    assert not current(case, replace(r, expires_at=("datetime", r.expires_at.isoformat())))


def test_exact_expiry_revocation_and_missing_claims(case):
    r = assess(case)
    assert current(case, r, now=r.expires_at - timedelta(microseconds=1))
    assert not current(case, r, now=r.expires_at)
    assert not current(case, r, now=r.expires_at + timedelta(microseconds=1))
    assert not current(case, r, fee_policy=None)
    assert not current(case, r, reviews=())
    assert not current(case, r, reviews=(replace(case.reviews[0], approved=False),))
    assert not current(case, r, now=NOW - timedelta(microseconds=1))


def test_equivalent_aware_clocks_are_valid_but_naive_are_not(case):
    r = assess(case)
    assert current(case, r, now=NOW.astimezone(timezone(timedelta(hours=2))))
    assert assess(case, now=NOW.replace(tzinfo=None)).outcome is O.INVALID


def test_forged_review_and_source_labels_never_authenticate(case):
    # A caller can forge consistent claims and replay an old registry. This
    # implementation explicitly cannot establish authority or revocation truth.
    review = replace(case.reviews[0], reviewer="forged-reviewer", reference="forged-registry")
    r = assess(case, reviews=(review,))
    assert r.outcome is O.CONSISTENT_UNVERIFIED
    assert current(case, r, reviews=(review,))
    assert not r.authenticated and not r.approved and not r.trading_authorized
    imported = replace(
        case.inputs.quotation,
        stamp=replace(case.inputs.quotation.stamp, kind=EvidenceKind.SYNTHETIC),
    )
    assert not assess(case, inputs=replace(case.inputs, quotation=imported)).authenticated


def test_contract_b_cannot_satisfy_contract_a_or_readiness(case):
    r = assess(case)
    injected = copy.deepcopy(case.f.inputs)
    object.__setattr__(injected, "funds", r)
    bridged = bridge_paper_observations(case.request, injected, case.f.policy, evaluated_at=NOW)
    assert bridged.outcome is ReadinessOutcome.ERROR
    assert not bridged.trading_authorized
    evidence = bridge_paper_observations(
        case.f.request, case.f.inputs, case.f.policy, evaluated_at=NOW
    ).evidence
    assert (
        assess_readiness(case.request, r, case.f.policy, evaluated_at=NOW).outcome
        is ReadinessOutcome.ERROR
    )
    b = FundsEvidence(
        case.policy.account_id, r.headroom, "USD", cap.SEMANTICS, evidence.funds.stamp
    )
    result = assess_readiness(
        case.request, replace(evidence, funds=b), case.f.policy, evaluated_at=NOW
    )
    assert result.outcome is ReadinessOutcome.INDETERMINATE
    claim = replace(case.f.funds, semantics=cap.SEMANTICS)
    result = validate_funds(
        case.request,
        case.f.policy,
        claim,
        case.f.account,
        reviews=(financial.approval(claim),),
        evaluated_at=NOW,
    )
    assert not result.supported
    assert not result.trading_authorized


def test_subcent_reservation_is_never_rounded_down(case):
    intent = replace(
        case.request.intent,
        limit_price=D(".1234"),
        request=replace(case.request.intent.request, quantity=1),
    )
    request = replace(case.request, intent=intent)
    policy_changed(case, request_sha256=_hash(request), explicit_budget=D("1.12"))
    fees = replace(case.fees, context_sha256=financial.context_fingerprint(request, case.f.policy))
    policy_changed(case, fee_policy_sha256=_hash(fees))
    r = assess(case, request=request, fee_policy=fees, reviews=(financial.approval(fees),))
    assert r.candidate_reservation == D("1.13")
    assert r.outcome is O.BLOCKED


def test_positive_cent_validation_is_not_caller_rounding(case):
    with localcontext() as ctx:
        ctx.prec = 1
        amount(D("201.00"), tick="cent")


@pytest.mark.parametrize(
    "field",
    [
        "reserved_cash",
        "reserved_fees",
        "reserved_shares",
        "pending_adjustments",
        "recovery_complete",
    ],
)
def test_unknown_local_obligations_are_never_zero(case, field):
    local_changed(case, **{field: None})
    assert assess(case).outcome is O.INDETERMINATE


@pytest.mark.parametrize("field", ["cash", "buying_power"])
@pytest.mark.parametrize("bad", [True, 1.0, "2000", D("NaN"), D("Infinity"), D("-1")])
def test_observed_money_cannot_impersonate_decimal(case, field, bad):
    capture = copy.deepcopy(case.inputs.account)
    object.__setattr__(capture.observation.records[0], field, bad)
    assert assess(case, inputs=replace(case.inputs, account=capture)).outcome is O.INVALID


@pytest.mark.parametrize(
    "field,value",
    [
        ("trading_blocked", True),
        ("account_blocked", True),
        ("transfers_blocked", True),
        ("trade_suspended_by_user", True),
        ("status", "UNKNOWN"),
    ],
)
def test_restricted_account_blocks(case, field, value):
    c = case.inputs.account
    obs = replace(c.observation, records=(replace(c.observation.records[0], **{field: value}),))
    assert (
        assess(case, inputs=replace(case.inputs, account=replace(c, observation=obs))).outcome
        is O.BLOCKED
    )


@pytest.mark.parametrize(
    "field", ["max_order_notional", "max_position_exposure", "max_gross_exposure"]
)
def test_existing_risk_limits_still_block(case, field):
    risk = case.policy.risk_policy
    risk = replace(risk, limits=replace(risk.limits, **{field: D("199")}))
    policy_changed(case, risk_policy=risk)
    fees = replace(case.fees, context_sha256=financial.context_fingerprint(case.request, risk))
    policy_changed(case, fee_policy_sha256=_hash(fees))
    r = assess(case, fee_policy=fees, reviews=(financial.approval(fees),))
    assert r.outcome is O.BLOCKED
    assert any(f.code is C.RISK for f in r.findings)


@pytest.mark.parametrize("change", ["account", "order", "policy", "inventory", "fee_budget"])
def test_old_report_cannot_follow_changed_binding(case, change):
    r = assess(case)
    if change == "account":
        case.request = replace(
            case.request, expected_account_id="00000000-0000-0000-0000-000000000009"
        )
    elif change == "order":
        case.request = replace(
            case.request, intent=replace(case.request.intent, limit_price=D("99"))
        )
    elif change == "fee_budget":
        case.request = replace(
            case.request, intent=replace(case.request.intent, fee_budget=D(".99"))
        )
    elif change == "policy":
        policy_changed(case, version="v2")
    else:
        case.inputs = replace(case.inputs, inventory=replace(case.inputs.inventory, owner_epoch=2))
    assert not current(case, r)


@pytest.mark.parametrize("value", ["CONSISTENT_UNVERIFIED", (), True])
def test_nested_finding_type_and_digest_forgery_fail_closed(case, value):
    r = assess(case)
    finding = cap.SpendingFinding("assessment", value, C.SCOPE)
    bad = replace(r, findings=(finding,), input_sha256="a" * 64)
    assert not current(case, bad)


def test_unknown_category_missing_rate_and_overflow_are_not_fee_ceilings(case):
    for fees in (
        replace(
            case.fees, rules=(replace(case.fees.rules[0], category="other"), *case.fees.rules[1:])
        ),
        replace(
            case.fees, rules=(replace(case.fees.rules[0], per_share=None), *case.fees.rules[1:])
        ),
        replace(
            case.fees,
            rules=(replace(case.fees.rules[0], per_share=D("1e100")), *case.fees.rules[1:]),
        ),
    ):
        assert assess(case, fee_policy=fees).outcome is not O.CONSISTENT_UNVERIFIED


def test_same_policy_version_with_changed_content_is_not_replay(case):
    r = assess(case)
    policy_changed(case, explicit_budget=D("202"))
    assert not current(case, r)
    assert assess(case).outcome is O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize(
    "attribute,value",
    [
        ("policy_sha256", "x" * 4097),
        ("policy_sha256", True),
    ],
)
def test_bounded_input_and_exact_scalar_types(case, attribute, value):
    assert assess(case, inputs=replace(case.inputs, **{attribute: value})).outcome is O.INVALID


@pytest.mark.parametrize(
    "budget,expected",
    [("0", O.BLOCKED), (".01", O.CONSISTENT_UNVERIFIED), (".02", O.CONSISTENT_UNVERIFIED)],
)
def test_exact_modeled_fee_and_cash_boundaries(case, budget, expected):
    request = replace(case.request, intent=replace(case.request.intent, fee_budget=D(budget)))
    fees = replace(case.fees, context_sha256=financial.context_fingerprint(request, case.f.policy))
    policy_changed(
        case,
        request_sha256=_hash(request),
        fee_policy_sha256=_hash(fees),
        explicit_budget=D("200.02"),
    )
    r = assess(case, request=request, fee_policy=fees, reviews=(financial.approval(fees),))
    assert r.outcome is expected
    if expected is O.CONSISTENT_UNVERIFIED:
        assert r.candidate_reservation == D("200") + D(budget)


def test_mutated_diagnostics_cannot_leak_arbitrary_strings(case):
    r = assess(case)
    secret = "synthetic-sensitive-identifier"
    bad = replace(r, findings=(cap.SpendingFinding(secret, O.INVALID, C.INVALID),))
    assert secret not in bad.to_json()
    assert json.loads(bad.to_json())["outcome"] == "INVALID"
    assert not current(case, bad)
