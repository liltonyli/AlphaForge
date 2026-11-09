"""Synthetic coverage and registered acquisition-span audit regressions."""

import copy
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D

import pytest
import test_paper_spending_cap as base

from alphaforge.paper import paper_spending_cap as cap
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.reconciliation import _hash


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    base.isolated.__wrapped__(monkeypatch)


def test_original_missing_activity_liability_coverage():
    c = base.case.__wrapped__()
    c.inputs = replace(c.inputs, coverage=None)
    r = base.assess(c)
    assert r.outcome is O.INDETERMINATE
    assert r.headroom is None


def test_original_registered_millisecond_limit():
    c = base.case.__wrapped__()
    inventory = replace(c.policy.inventory, max_collection_span=timedelta(milliseconds=1))
    c.inputs = replace(c.inputs, inventory=inventory)
    base.policy_changed(c, inventory=inventory)
    assert c.inputs.local.stamp.completed_at - c.inputs.local.stamp.started_at == timedelta(
        seconds=1
    )
    r = base.assess(c)
    assert r.outcome is O.BLOCKED
    assert any(f.subject == "local" and f.code is C.STALE for f in r.findings)


@pytest.fixture
def case():
    return base.case.__wrapped__()


def changed(case, **changes):
    return replace(case.inputs, coverage=replace(case.inputs.coverage, **changes))


@pytest.mark.parametrize(
    "field,value",
    [
        ("complete", None),
        ("complete", False),
        ("source", None),
        ("unresolved_activity", None),
        ("pending_transfer_in", None),
        ("pending_transfer_out", None),
        ("pending_adjustments", None),
        ("order_obligations", None),
        ("fee_liabilities", None),
        ("other_liabilities", None),
        ("schema_version", 2),
        ("semantics", "unknown"),
    ],
)
def test_unknown_or_incomplete_coverage_never_becomes_zero(case, field, value):
    r = base.assess(case, inputs=changed(case, **{field: value}))
    assert r.outcome is O.INDETERMINATE
    assert r.headroom is None and r.candidate_reservation is None
    assert any(f.subject == "coverage" for f in r.findings)


@pytest.mark.parametrize(
    "field",
    [
        "pending_transfer_in",
        "pending_transfer_out",
        "pending_adjustments",
        "order_obligations",
        "fee_liabilities",
        "other_liabilities",
    ],
)
@pytest.mark.parametrize("complete", [True, False, None])
def test_known_obligations_block_even_when_coverage_is_incomplete(case, field, complete):
    inputs = changed(case, **{field: D(".01"), "complete": complete})
    r = base.assess(case, inputs=inputs)
    assert r.outcome is O.BLOCKED and r.headroom is None
    if complete is not True:
        assert {f.outcome for f in r.findings} >= {O.BLOCKED, O.INDETERMINATE}


def test_unresolved_activity_and_revocation_block(case):
    for updates in ({"unresolved_activity": True}, {"revoked": True}):
        r = base.assess(case, inputs=changed(case, **updates))
        assert r.outcome is O.BLOCKED
        assert not base.current(case, base.assess(case), inputs=changed(case, **updates))


@pytest.mark.parametrize(
    "field,value",
    [
        ("account_id", "00000000-0000-0000-0000-000000000009"),
        ("environment", "live"),
        ("currency", "EUR"),
        ("policy_sha256", "a" * 64),
        ("account_capture_sha256", "a" * 64),
    ],
)
def test_coverage_binding_cannot_follow_a_different_account_or_policy(case, field, value):
    assert base.assess(case, inputs=changed(case, **{field: value})).outcome is O.BLOCKED


def test_policy_content_change_requires_rebinding_coverage(case):
    policy = replace(case.policy, version="v2")
    inputs = replace(case.inputs, policy_sha256=cap.spending_policy_fingerprint(policy))
    r = base.assess(case, policy=policy, inputs=inputs)
    assert r.outcome is O.BLOCKED
    assert any(f.subject == "coverage" and f.code is C.BINDING for f in r.findings)


@pytest.mark.parametrize("change", ["expiry", "interval", "source"])
def test_stale_coverage_is_indeterminate(case, change):
    c = case.inputs.coverage
    if change == "expiry":
        c = replace(c, expires_at=base.NOW)
    elif change == "interval":
        c = replace(c, covered_from=base.NOW - timedelta(seconds=30))
    else:
        c = replace(c, source=replace(c.source, started_at=base.NOW - timedelta(seconds=30)))
    r = base.assess(case, inputs=replace(case.inputs, coverage=c))
    assert r.outcome is O.INDETERMINATE
    assert any(f.subject == "coverage" and f.code is C.STALE for f in r.findings)


@pytest.mark.parametrize("field,delta", [("covered_from", 1), ("covered_through", -1000001)])
def test_coverage_must_cover_original_broker_collection_intervals(case, field, delta):
    c = case.inputs.coverage
    value = getattr(c, field) + timedelta(microseconds=delta)
    r = base.assess(case, inputs=changed(case, **{field: value}))
    assert r.outcome is O.INDETERMINATE


@pytest.mark.parametrize(
    "field,value",
    [
        ("covered_from", base.NOW + timedelta(microseconds=1)),
        ("covered_through", base.NOW + timedelta(microseconds=1)),
        ("covered_from", base.NOW.replace(tzinfo=None)),
        ("expires_at", ("datetime", base.NOW.isoformat())),
        ("fee_liabilities", True),
        ("fee_liabilities", "0"),
        ("fee_liabilities", D("NaN")),
        ("fee_liabilities", D("Infinity")),
        ("pending_adjustments", D("-.01")),
        ("complete", "true"),
    ],
)
def test_malformed_coverage_graph_is_invalid_and_not_current(case, field, value):
    inputs = changed(case, **{field: value})
    assert base.assess(case, inputs=inputs).outcome is O.INVALID
    assert not base.current(case, base.assess(case), inputs=inputs)


def test_exact_coverage_expiry_and_repeated_evaluation(case):
    case.inputs = changed(case, expires_at=base.NOW + timedelta(seconds=2))
    r = base.assess(case)
    assert r == base.assess(case)
    assert r.expires_at == case.inputs.coverage.expires_at
    assert base.current(case, r, now=r.expires_at - timedelta(microseconds=1))
    assert not base.current(case, r, now=r.expires_at)
    assert not base.current(case, r, now=r.expires_at + timedelta(microseconds=1))
    assert base.assess(case, now=r.expires_at).outcome is O.INDETERMINATE


def test_recomputed_digests_and_report_serialization_do_not_hide_coverage_changes(case):
    r = base.assess(case)
    inputs = changed(case, fee_liabilities=D(".01"))
    fingerprint = _hash((cap.SEMANTICS, case.request, inputs, case.policy, case.fees, case.reviews))
    forged = replace(r, input_sha256=fingerprint)
    assert not base.current(case, forged, inputs=inputs)
    assert not base.current(case, json.loads(r.to_json()))
    assert not base.current(case, r, inputs=replace(case.inputs, coverage=None))
    corrupt = copy.deepcopy(inputs)
    object.__setattr__(corrupt.coverage, "complete", ("bool", True))
    assert not base.current(case, forged, inputs=corrupt)


def test_caller_source_labels_and_replayed_claims_never_authenticate(case):
    c = case.inputs.coverage
    source = replace(
        c.source, author="fake-broker-authority", reference="forged-ledger", sha256="e" * 64
    )
    case.inputs = changed(case, source=source)
    r = base.assess(case)
    assert r.outcome is O.CONSISTENT_UNVERIFIED
    assert not (r.authenticated or r.approved or r.execution_ready or r.trading_authorized)
    assert "forged-ledger" not in r.to_json()
    revoked = changed(case, revoked=True)
    assert base.assess(case, inputs=revoked).outcome is O.BLOCKED
    # A replayed caller registry cannot prove that its revocation claim is current.
    assert not base.assess(case).authenticated


@pytest.mark.parametrize(
    "span_us,expected",
    [
        (999, O.CONSISTENT_UNVERIFIED),
        (1000, O.CONSISTENT_UNVERIFIED),
        (1001, O.BLOCKED),
    ],
)
def test_registered_local_span_exact_boundary_preserves_timestamps(case, span_us, expected):
    inventory = replace(case.policy.inventory, max_collection_span=timedelta(milliseconds=1))
    case.inputs = replace(case.inputs, inventory=inventory)
    base.policy_changed(case, inventory=inventory)
    end = case.inputs.local.stamp.completed_at
    stamp = replace(case.inputs.local.stamp, started_at=end - timedelta(microseconds=span_us))
    base.local_changed(case, stamp=stamp)
    original = copy.deepcopy(case.inputs.local.stamp)
    r = base.assess(case)
    assert r.outcome is expected
    assert case.inputs.local.stamp == original


def test_registered_and_global_collection_limits_are_independent(case):
    risk = replace(case.policy.risk_policy, max_collection_span=timedelta(milliseconds=1))
    fees = replace(case.fees, context_sha256=base.financial.context_fingerprint(case.request, risk))
    base.policy_changed(case, risk_policy=risk, fee_policy_sha256=_hash(fees))
    r = base.assess(case, fee_policy=fees, reviews=(base.financial.approval(fees),))
    assert r.outcome is O.BLOCKED
    assert any(f.subject == "collection" and f.code is C.STALE for f in r.findings)
    assert not any(f.subject == "local" and f.code is C.STALE for f in r.findings)


def test_coordinated_local_digest_and_registration_mutation_cannot_hide_overrun(case):
    r = base.assess(case)
    inventory = replace(case.policy.inventory, max_collection_span=timedelta(milliseconds=1))
    case.inputs = replace(case.inputs, inventory=inventory)
    base.policy_changed(case, inventory=inventory, local_evidence_sha256=_hash(case.inputs.local))
    bad = base.assess(case)
    assert bad.outcome is O.BLOCKED
    assert not base.current(case, replace(r, input_sha256=bad.input_sha256))


@pytest.mark.parametrize("change", ["rollback", "future", "registration_expiry"])
def test_local_clock_order_and_registration_expiry_remain_fail_closed(case, change):
    stamp = case.inputs.local.stamp
    if change == "rollback":
        case.inputs = copy.deepcopy(case.inputs)
        object.__setattr__(
            case.inputs.local.stamp, "completed_at", stamp.started_at - timedelta(microseconds=1)
        )
    elif change == "future":
        base.local_changed(
            case, stamp=replace(stamp, completed_at=base.NOW + timedelta(microseconds=1))
        )
    else:
        inventory = replace(case.policy.inventory, expires_at=base.NOW)
        case.inputs = replace(case.inputs, inventory=inventory)
        base.policy_changed(case, inventory=inventory)
    assert base.assess(case).outcome in (O.INVALID, O.BLOCKED)


def test_unknown_coverage_with_known_local_exposure_preserves_both_findings(case):
    base.local_changed(case, reserved_cash=D("100"))
    case.inputs = replace(case.inputs, coverage=None)
    r = base.assess(case)
    assert r.outcome is O.BLOCKED
    assert {f.outcome for f in r.findings} >= {O.INDETERMINATE, O.BLOCKED}
