"""Synthetic trust-boundary regressions; READY is not financial authentication."""

import copy
import json
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
import test_financial_evidence as fixtures

from alphaforge.paper import financial_evidence as financial
from alphaforge.paper.evidence_bridge import (
    FinancialValidationStatus as S,
)
from alphaforge.paper.evidence_bridge import (
    bridge_paper_observations,
    paper_evidence_is_current,
)
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.readiness_models import ReadinessOutcome as O


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    fixtures.isolation.__wrapped__(monkeypatch)


@pytest.fixture
def case():
    return fixtures.case.__wrapped__()


@pytest.mark.parametrize("which", ["fees", "funds", "review"])
def test_expired_projection_cannot_carry_financial_validation_through_bare_bridge(case, which):
    end = fixtures.NOW + timedelta(seconds=1)
    p = replace(case.fees, expires_at=end) if which == "fees" else case.fees
    f = replace(case.funds, expires_at=end) if which == "funds" else case.funds
    reviews = (fixtures.approval(p), fixtures.approval(f))
    if which == "review":
        reviews = (replace(reviews[0], expires_at=end), reviews[1])
    original = fixtures.integrated(case, fees=p, claim=f, reviews=reviews)
    detached = replace(case.inputs, fees=original.evidence.fees, funds=original.evidence.funds)
    bare = bridge_paper_observations(case.request, detached, case.policy, evaluated_at=end)
    assert bare.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert getattr(bare, "financial_validation_status", None) == "NOT_ASSESSED"
    assert json.loads(bare.to_json())["financial_validation_status"] == "NOT_ASSESSED"
    check_current = getattr(financial, "financial_claims_are_current", None)
    assert callable(check_current)
    for report in (original, bare):
        assert not check_current(
            report,
            case.request,
            case.inputs,
            case.policy,
            fee_policy=p,
            funds_claim=f,
            reviews=reviews,
            evaluated_at=end,
        )


def test_forged_reviewer_and_funds_source_remain_explicitly_unauthenticated(case):
    claim = replace(
        case.funds,
        source=replace(case.funds.source, sha256="f" * 64, reference="invented-settlement-record"),
    )
    reviews = (
        replace(fixtures.approval(case.fees), reviewer="invented-fee-reviewer"),
        replace(fixtures.approval(claim), reviewer="invented-funds-reviewer"),
    )
    result = fixtures.integrated(case, claim=claim, reviews=reviews)
    assert result.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert getattr(result, "financial_validation_status", None) == "CLAIMS_CONSISTENT_UNVERIFIED"
    assert getattr(result, "approval_authenticated", None) is False
    assert getattr(result, "funds_source_authenticated", None) is False


def test_current_claim_check_requires_present_revocation_information(case):
    result = fixtures.integrated(case)
    revoked = (replace(fixtures.approval(case.fees), approved=False), fixtures.approval(case.funds))
    check_current = getattr(financial, "financial_claims_are_current", None)
    assert callable(check_current)
    assert not check_current(
        result,
        case.request,
        case.inputs,
        case.policy,
        fee_policy=case.fees,
        funds_claim=case.funds,
        reviews=revoked,
        evaluated_at=fixtures.NOW,
    )


def current(case, report, **changes):
    values = dict(
        request=case.request,
        inputs=case.inputs,
        policy=case.policy,
        fee_policy=case.fees,
        funds_claim=case.funds,
        reviews=(fixtures.approval(case.fees), fixtures.approval(case.funds)),
        evaluated_at=fixtures.NOW,
    )
    values.update(changes)
    return financial.financial_claims_are_current(report, **values)


def test_currentness_is_recomputed_and_snapshot_is_deterministic_immutable(case):
    before = copy.deepcopy(case)
    first = fixtures.integrated(case)
    second = fixtures.integrated(case)
    assert type(first) is financial.FinancialEvidenceReport
    assert first == second and first.to_json() == second.to_json()
    assert current(case, first)
    assert current(case, first, evaluated_at=fixtures.NOW + timedelta(microseconds=1))
    assert case == before
    assert first.financial_validation_status is S.CLAIMS_CONSISTENT_UNVERIFIED
    assert first.assessment.financial_validation_status is S.NOT_ASSESSED
    assert first.evidence.funds.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert first.evidence.fees.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
    with pytest.raises(FrozenInstanceError):
        first.binding_sha256 = "f" * 64
    with pytest.raises(TypeError):
        bool(first)


@pytest.mark.parametrize("which", ["fee_policy", "funds_claim", "reviews"])
def test_currentness_requires_all_present_subjects_and_approval_claims(case, which):
    original = fixtures.integrated(case)
    assert not current(case, original, **{which: () if which == "reviews" else None})
    with pytest.raises(TypeError):
        financial.financial_claims_are_current(
            original,
            case.request,
            case.inputs,
            case.policy,
            evaluated_at=fixtures.NOW,
        )


@pytest.mark.parametrize(
    "change", ["reviewer", "reference", "reviewed_at", "expires_at", "approved"]
)
def test_review_claim_identity_and_period_are_bound_even_if_repackaged(case, change):
    original = fixtures.integrated(case)
    reviews = (fixtures.approval(case.fees), fixtures.approval(case.funds))
    value = {
        "reviewer": "renamed-authority",
        "reference": "repackaged-approval-record",
        "reviewed_at": fixtures.START + timedelta(microseconds=1),
        "expires_at": fixtures.NOW + timedelta(seconds=50),
        "approved": False,
    }[change]
    reviews = (replace(reviews[0], **{change: value}), reviews[1])
    assert not current(case, original, reviews=reviews)
    fresh = fixtures.integrated(case, reviews=reviews)
    assert fresh.binding_sha256 != original.binding_sha256
    assert fresh.approval_authenticated is False
    assert fresh.funds_source_authenticated is False
    if change == "approved":
        assert fresh.outcome is O.BLOCKED


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize("field", ["version", "reference", "context_sha256", "source"])
def test_subject_content_changes_cannot_reuse_prior_validation(case, which, field):
    original = fixtures.integrated(case)
    subject = getattr(case, which)
    value = {
        "version": "updated-v2",
        "reference": "different-financial-record",
        "context_sha256": "f" * 64,
        "source": replace(subject.source, sha256="f" * 64),
    }[field]
    modified = replace(subject, **{field: value})
    keyword = "fee_policy" if which == "fees" else "funds_claim"
    assert not current(case, original, **{keyword: modified})
    # Even a new matching approval cannot reuse the previous assessment binding.
    reviews = (
        (fixtures.approval(modified), fixtures.approval(case.funds))
        if which == "fees"
        else (
            fixtures.approval(case.fees),
            fixtures.approval(modified),
        )
    )
    assert not current(case, original, reviews=reviews, **{keyword: modified})


@pytest.mark.parametrize("field", ["effective_at", "expires_at"])
def test_fee_effective_period_is_bound(case, field):
    original = fixtures.integrated(case)
    value = fixtures.NOW if field == "effective_at" else fixtures.NOW + timedelta(seconds=50)
    policy = replace(case.fees, **{field: value})
    assert not current(
        case,
        original,
        fee_policy=policy,
        reviews=(fixtures.approval(policy), fixtures.approval(case.funds)),
    )


@pytest.mark.parametrize("change", ["account", "quantity", "limit", "policy", "observation"])
def test_account_order_policy_and_observations_are_bound(case, change):
    original = fixtures.integrated(case)
    values = {}
    if change == "account":
        values["request"] = replace(
            case.request,
            expected_account_id="00000000-0000-0000-0000-000000000099",
        )
    elif change == "quantity":
        values["request"] = replace(
            case.request,
            intent=replace(
                case.request.intent,
                request=replace(case.request.intent.request, quantity=1),
            ),
        )
    elif change == "limit":
        values["request"] = replace(
            case.request,
            intent=replace(
                case.request.intent,
                limit_price=D("99.99"),
            ),
        )
    elif change == "policy":
        values["policy"] = replace(case.policy, version="changed-policy-v2")
    else:
        values["inputs"] = replace(case.inputs, quotation=None)
    assert not current(case, original, **values)


@pytest.mark.parametrize("which", ["fee_policy", "funds_claim"])
def test_omitted_claim_cannot_inherit_previous_projection(case, which):
    old = fixtures.integrated(case)
    inputs = replace(case.inputs, fees=old.evidence.fees, funds=old.evidence.funds)
    values = dict(fee_policy=case.fees, funds_claim=case.funds)
    values[which] = None
    report = financial.bridge_with_financial_evidence(
        case.request,
        inputs,
        case.policy,
        **values,
        reviews=(fixtures.approval(case.fees), fixtures.approval(case.funds)),
        evaluated_at=fixtures.NOW,
    )
    assert report.outcome is O.INDETERMINATE
    assert report.financial_validation_status is S.INCOMPLETE_OR_INVALID
    assert (report.evidence.fees if which == "fee_policy" else report.evidence.funds) is None


def test_generic_bridge_currentness_is_explicitly_informational(case):
    result = fixtures.integrated(case)
    supplied = replace(case.inputs, fees=result.evidence.fees, funds=result.evidence.funds)
    generic = bridge_paper_observations(
        case.request, supplied, case.policy, evaluated_at=fixtures.NOW
    )
    assert paper_evidence_is_current(
        generic,
        case.request,
        supplied,
        case.policy,
        evaluated_at=fixtures.NOW,
    )
    assert generic.financial_validation_status is S.NOT_ASSESSED
    assert not current(case, generic)
    for r in (generic, result.assessment, result):
        assert r.approval_authenticated is False
        assert r.funds_source_authenticated is False
        assert r.trading_authorized is False


def test_repackaging_expired_result_does_not_restore_current_financial_claims(case):
    end = fixtures.NOW + timedelta(seconds=1)
    policy = replace(case.fees, expires_at=end)
    reviews = (fixtures.approval(policy), fixtures.approval(case.funds))
    original = fixtures.integrated(case, fees=policy, reviews=reviews)
    inputs = replace(case.inputs, fees=original.evidence.fees, funds=original.evidence.funds)
    bare = bridge_paper_observations(case.request, inputs, case.policy, evaluated_at=end)
    repackaged = replace(original, assessment=bare)
    assert not current(case, repackaged, fee_policy=policy, reviews=reviews, evaluated_at=end)


def test_replayed_approval_claim_never_becomes_authenticated(case):
    original = fixtures.integrated(case)
    # The module cannot discover a revocation omitted from caller input.
    # Replayed claims can be structurally current, but never authenticated.
    assert current(case, original)
    assert original.approval_authenticated is False
    assert "no_authoritative_revocation_or_replay_protection" in original.to_json()


@pytest.mark.parametrize("which", ["fees", "funds"])
def test_standalone_validators_never_authenticate_claimed_authority(case, which):
    result = (fixtures.fee if which == "fees" else fixtures.funds)(case)
    assert result.supported
    assert result.financial_validation_status is S.CLAIMS_CONSISTENT_UNVERIFIED
    assert result.approval_authenticated is False
    assert result.source_authenticated is False


@pytest.mark.parametrize("review", [None, SimpleNamespace(approved=True)])
def test_renamed_or_unsupported_review_records_fail_closed(case, review):
    result = fixtures.integrated(case, reviews=(review,))
    assert result.outcome is O.ERROR
    assert result.financial_validation_status is S.INCOMPLETE_OR_INVALID
    assert not result.approval_authenticated


@pytest.mark.parametrize(
    "budget,expected", [(D(".01"), O.READY_FOR_FUTURE_AUTHORIZATION), (D(0), O.BLOCKED)]
)
def test_existing_fee_budget_boundary_survives_trust_boundary(case, budget, expected):
    request = replace(case.request, intent=replace(case.request.intent, fee_budget=budget))
    context = financial.context_fingerprint(request, case.policy)
    p, f = replace(case.fees, context_sha256=context), replace(case.funds, context_sha256=context)
    report = financial.bridge_with_financial_evidence(
        request,
        case.inputs,
        case.policy,
        fee_policy=p,
        funds_claim=f,
        reviews=(fixtures.approval(p), fixtures.approval(f)),
        evaluated_at=fixtures.NOW,
    )
    assert report.outcome is expected
    assert not report.approval_authenticated and not report.trading_authorized


@pytest.mark.parametrize("delay", [timedelta(seconds=-1), timedelta(seconds=31)])
def test_clock_rollback_and_stale_evidence_cannot_pass_currentness(case, delay):
    report = fixtures.integrated(case)
    assert not current(case, report, evaluated_at=fixtures.NOW + delay)


def test_report_outputs_fixed_trust_status_without_sensitive_claim_details(case):
    result = fixtures.integrated(case)
    output = result.to_json() + repr(result)
    for sensitive in (
        case.request.expected_account_id,
        "policy-author",
        "independent-reviewer",
        "synthetic-review-record",
        "synthetic-official-shape",
        "2000",
    ):
        assert sensitive not in output
    payload = json.loads(result.to_json())
    assert payload["financial_validation_status"] == "CLAIMS_CONSISTENT_UNVERIFIED"
    assert payload["assessment"]["financial_validation_status"] == "NOT_ASSESSED"
    assert payload["funds"]["source_authenticated"] is False


def test_invalid_input_preserves_structured_error_and_unbound_status(case):
    result = financial.bridge_with_financial_evidence(
        case.request,
        None,
        case.policy,
        fee_policy=case.fees,
        funds_claim=case.funds,
        reviews=(fixtures.approval(case.fees), fixtures.approval(case.funds)),
        evaluated_at=fixtures.NOW,
    )
    assert result.outcome is O.ERROR
    assert result.binding_sha256 is None
    assert result.financial_validation_status is S.INCOMPLETE_OR_INVALID
