"""Synthetic report-content mutations with an independent test-side hash oracle."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from decimal import localcontext

import pytest
import test_financial_evidence as fixtures

from alphaforge.paper.financial_evidence import financial_claims_are_current
from alphaforge.paper.readiness import assess_readiness
from alphaforge.paper.readiness_models import EvidenceKind, ReadinessFinding
from alphaforge.paper.readiness_models import ReadinessCode as C
from alphaforge.paper.readiness_models import ReadinessOutcome as O


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    fixtures.isolation.__wrapped__(monkeypatch)


@pytest.fixture
def case():
    return fixtures.case.__wrapped__()


def current(case, candidate, **changes):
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
    return financial_claims_are_current(candidate, **values)


def test_astra_assessment_funds_zero_with_original_digests_is_not_current(case):
    r = fixtures.integrated(case)
    evidence = replace(r.evidence, funds=replace(r.evidence.funds, spendable_cash=D(0)))
    bad = replace(r, assessment=replace(r.assessment, evidence=evidence))
    assert bad.financial_validation_status == "CLAIMS_CONSISTENT_UNVERIFIED"
    assert (
        assess_readiness(
            case.request,
            bad.evidence,
            case.policy,
            evaluated_at=fixtures.NOW,
        ).outcome
        is O.BLOCKED
    )
    assert current(case, bad) is False


def test_astra_nested_funds_zero_with_recomputed_subject_digest_is_not_current(case):
    r = fixtures.integrated(case)
    altered_claim = replace(case.funds, spendable_cash=D(0))
    bad = replace(
        r,
        funds=replace(
            r.funds,
            evidence=replace(r.funds.evidence, spendable_cash=D(0)),
            subject_sha256=fixtures.digest(("financial-subject-v1", altered_claim)),
        ),
    )
    assert bad.financial_validation_status == "CLAIMS_CONSISTENT_UNVERIFIED"
    assert bad.funds.evidence.spendable_cash != r.funds.evidence.spendable_cash
    assert current(case, bad) is False


@pytest.mark.parametrize("where", ["assessment", "validation", "both"])
@pytest.mark.parametrize("digests", ["unchanged", "recomputed", "forged"])
def test_funds_content_substitution_is_rejected_despite_digest_strategy(case, where, digests):
    original = fixtures.integrated(case)
    bad = original
    zero = replace(original.evidence.funds, spendable_cash=D(0))
    if where in ("assessment", "both"):
        bad = replace(
            bad,
            assessment=replace(
                bad.assessment,
                evidence=replace(bad.evidence, funds=zero),
            ),
        )
    if where in ("validation", "both"):
        bad = replace(bad, funds=replace(bad.funds, evidence=zero))
    if digests == "recomputed":
        altered_claim = replace(case.funds, spendable_cash=D(0))
        bad = replace(
            bad,
            funds=replace(
                bad.funds,
                subject_sha256=fixtures.digest(("financial-subject-v1", altered_claim)),
            ),
        )
        if where in ("assessment", "both"):
            inputs = replace(case.inputs, fees=bad.evidence.fees, funds=bad.evidence.funds)
            readiness = replace(
                bad.readiness,
                context_fingerprint=fixtures.digest(
                    (
                        "paper-readiness-v2",
                        case.request,
                        bad.evidence,
                        case.policy,
                    )
                ),
            )
            bad = replace(
                bad,
                assessment=replace(
                    bad.assessment,
                    readiness=readiness,
                    input_fingerprint=fixtures.digest(
                        (
                            "paper-evidence-bridge-v1",
                            case.request,
                            inputs,
                            case.policy,
                        )
                    ),
                ),
            )
    elif digests == "forged":
        # Copy genuine current input bindings over contradictory report content.
        # Matching these legitimate strings is insufficient to validate the body.
        bad = replace(
            bad,
            binding_sha256=original.binding_sha256,
            funds=replace(
                bad.funds,
                subject_sha256=original.funds.subject_sha256,
                context_sha256=original.funds.context_sha256,
            ),
        )
    if where in ("assessment", "both"):
        direct = assess_readiness(
            case.request, bad.evidence, case.policy, evaluated_at=fixtures.NOW
        )
        assert direct.outcome is O.BLOCKED
    assert current(case, bad) is False


@pytest.mark.parametrize("where", ["assessment", "validation", "both"])
def test_fee_ceiling_substitution_does_not_inherit_current_report_status(case, where):
    r = fixtures.integrated(case)
    evidence = replace(r.evidence.fees, total_upper_bound=D("2.00"))
    bad = r
    if where in ("assessment", "both"):
        bad = replace(
            bad,
            assessment=replace(
                bad.assessment,
                evidence=replace(bad.evidence, fees=evidence),
            ),
        )
        assert (
            assess_readiness(
                case.request,
                bad.evidence,
                case.policy,
                evaluated_at=fixtures.NOW,
            ).outcome
            is O.BLOCKED
        )
    if where in ("validation", "both"):
        bad = replace(bad, fees=replace(bad.fees, evidence=evidence))
    assert bad.financial_validation_status == "CLAIMS_CONSISTENT_UNVERIFIED"
    assert current(case, bad) is False


@pytest.mark.parametrize("subject", ["fees", "funds"])
@pytest.mark.parametrize("field", ["subject", "subject_sha256", "context_sha256", "expires_at"])
def test_nested_validation_metadata_must_match_the_independent_recalculation(case, subject, field):
    r = fixtures.integrated(case)
    value = {
        "subject": "repackaged-financial-result",
        "subject_sha256": "f" * 64,
        "context_sha256": "f" * 64,
        "expires_at": fixtures.NOW - timedelta(seconds=1),
    }[field]
    bad = replace(r, **{subject: replace(getattr(r, subject), **{field: value})})
    assert current(case, bad) is False


@pytest.mark.parametrize(
    "field", ["cash", "provenance", "missing_evidence", "fee_evidence_missing"]
)
def test_assessment_projection_changes_are_not_hidden_by_a_valid_context_string(case, field):
    r = fixtures.integrated(case)
    evidence = r.evidence
    if field == "cash":
        obs = evidence.account.observation
        obs = replace(obs, records=(replace(obs.records[0], cash=D(0), buying_power=D(0)),))
        evidence = replace(evidence, account=replace(evidence.account, observation=obs))
    elif field == "provenance":
        evidence = replace(
            evidence,
            funds=replace(
                evidence.funds,
                stamp=replace(evidence.funds.stamp, kind=EvidenceKind.SYNTHETIC),
            ),
        )
    elif field == "missing_evidence":
        evidence = None
    else:
        evidence = replace(evidence, fees=None)
    bad = replace(r, assessment=replace(r.assessment, evidence=evidence))
    assert current(case, bad) is False


@pytest.mark.parametrize(
    "change", ["add_ready_finding", "block", "remove", "version", "kind", "expiry"]
)
def test_assessment_findings_outcome_and_metadata_are_part_of_content_validation(case, change):
    r = fixtures.integrated(case)
    findings = r.readiness.findings
    values = {
        "add_ready_finding": {
            "findings": (
                *findings,
                ReadinessFinding(
                    "fabricated-check",
                    O.READY_FOR_FUTURE_AUTHORIZATION,
                    C.PREREQUISITES_MET,
                ),
            )
        },
        "block": {"findings": (*findings, ReadinessFinding("funds", O.BLOCKED, C.EXPOSURE))},
        "remove": {"findings": ()},
        "version": {"policy_version": "forged-policy-version"},
        "kind": {"evidence_kind": EvidenceKind.SYNTHETIC},
        "expiry": {"expires_at": r.readiness.expires_at + timedelta(seconds=1)},
    }[change]
    bad = replace(r, assessment=replace(r.assessment, readiness=replace(r.readiness, **values)))
    if change == "block":
        assert bad.outcome is O.BLOCKED
    assert current(case, bad) is False


@pytest.mark.parametrize("subject", ["fees", "funds"])
def test_even_extra_nonblocking_validation_findings_cannot_be_invented(case, subject):
    r = fixtures.integrated(case)
    finding = ReadinessFinding(subject, O.READY_FOR_FUTURE_AUTHORIZATION, C.PREREQUISITES_MET)
    altered = replace(getattr(r, subject), findings=(finding,))
    assert current(case, replace(r, **{subject: altered})) is False


@pytest.mark.parametrize("change", ["fee_budget", "quantity", "limit_price", "account", "policy"])
def test_report_cannot_be_reused_for_changed_independent_scope(case, change):
    r = fixtures.integrated(case)
    request, policy = case.request, case.policy
    if change == "fee_budget":
        request = replace(request, intent=replace(request.intent, fee_budget=D(".01")))
    elif change == "quantity":
        request = replace(
            request,
            intent=replace(
                request.intent,
                request=replace(request.intent.request, quantity=1),
            ),
        )
    elif change == "limit_price":
        request = replace(request, intent=replace(request.intent, limit_price=D("99.99")))
    elif change == "account":
        request = replace(request, expected_account_id="00000000-0000-0000-0000-000000000099")
    else:
        policy = replace(policy, version="different-risk-policy")
    assert current(case, r, request=request, policy=policy) is False


@pytest.mark.parametrize(
    "change", ["fee_expired", "funds_expired", "review_expired", "revoked", "missing_funds"]
)
def test_report_revalidation_keeps_expiry_revocation_and_missing_claim_failures(case, change):
    r = fixtures.integrated(case)
    values = {}
    if change in ("fee_expired", "funds_expired"):
        name = "fees" if change == "fee_expired" else "funds"
        subject = replace(getattr(case, name), expires_at=fixtures.NOW)
        values["fee_policy" if name == "fees" else "funds_claim"] = subject
        values["reviews"] = (
            (fixtures.approval(subject), fixtures.approval(case.funds))
            if name == "fees"
            else (fixtures.approval(case.fees), fixtures.approval(subject))
        )
    elif change == "missing_funds":
        values["funds_claim"] = None
    else:
        review = fixtures.approval(case.fees)
        review = replace(
            review, **({"approved": False} if change == "revoked" else {"expires_at": fixtures.NOW})
        )
        values["reviews"] = (review, fixtures.approval(case.funds))
    assert current(case, r, **values) is False


def test_valid_snapshot_remains_current_at_a_later_evaluation_without_rewriting_its_timestamps(
    case,
):
    r = fixtures.integrated(case)
    assert r == fixtures.integrated(case)
    assert current(case, r)
    assert current(case, r, evaluated_at=fixtures.NOW + timedelta(seconds=1))
    assert r.to_json() == fixtures.integrated(case).to_json()
    with localcontext() as context:
        context.prec = 2
        assert current(case, r)
    assert (
        not r.trading_authorized
        and not r.approval_authenticated
        and not r.funds_source_authenticated
    )


@pytest.mark.parametrize("cash,expected", [(D(201), True), (D("200.99"), False)])
def test_available_cash_boundary_still_uses_existing_risk_arithmetic(case, cash, expected):
    claim = replace(case.funds, spendable_cash=cash)
    reviews = (fixtures.approval(case.fees), fixtures.approval(claim))
    report = fixtures.integrated(case, claim=claim, reviews=reviews)
    assert current(case, report, funds_claim=claim, reviews=reviews) is expected


@pytest.mark.parametrize("budget,expected", [(D(".01"), True), (D(0), False)])
def test_fee_budget_equality_and_overrun_remain_exact(case, budget, expected):
    request = replace(case.request, intent=replace(case.request.intent, fee_budget=budget))
    # The test-side encoder binds a new exact request, without production hashes.
    context = fixtures.digest(("financial-context-v1", request, case.policy))
    p = replace(case.fees, context_sha256=context)
    f = replace(case.funds, context_sha256=context)
    reviews = (fixtures.approval(p), fixtures.approval(f))
    from alphaforge.paper.financial_evidence import bridge_with_financial_evidence

    r = bridge_with_financial_evidence(
        request,
        case.inputs,
        case.policy,
        fee_policy=p,
        funds_claim=f,
        reviews=reviews,
        evaluated_at=fixtures.NOW,
    )
    assert (
        current(case, r, request=request, fee_policy=p, funds_claim=f, reviews=reviews) is expected
    )


def test_decimal_representation_change_cannot_retain_an_exact_content_fingerprint(case):
    r = fixtures.integrated(case)
    # Numerically equal does not make the recorded source representation identical.
    value = replace(r.funds.evidence, spendable_cash=D("2000.00"))
    assert value.spendable_cash == r.funds.evidence.spendable_cash
    assert current(case, replace(r, funds=replace(r.funds, evidence=value))) is False
