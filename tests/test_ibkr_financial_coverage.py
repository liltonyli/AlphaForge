"""Fictional D2/D4 claims only. No account evidence or rate schedule is asserted."""

import json
from dataclasses import fields, replace
from datetime import timedelta
from decimal import Decimal as D
from decimal import Inexact, localcontext

import pytest
from test_ibkr_execution_admission import NOW, START, case, no_io, sell

from alphaforge.backtesting.models import Side
from alphaforge.ibkr import execution_admission as a
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import financial_coverage as f
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import FeeCategory, FundsClaim
from alphaforge.paper.readiness_models import FundsEvidence

# Reuse the existing explicitly synthetic fixtures and denial hooks unchanged.
__all__ = ["case", "no_io"]


@pytest.fixture
def bundle(case):
    sources = []
    for name, form in (
        ("liabilities", f.SourceForm.LIABILITY_COVERAGE),
        ("fees", f.SourceForm.ACCOUNT_FEE_TERMS),
    ):
        node = getattr(case.evidence, name)
        p = replace(node.provenance, source_reference="fictional-" + name)
        case.evidence = replace(case.evidence, **{name: replace(node, provenance=p)})
        sources.append(
            f.SourceDescription(
                p,
                form,
                START,
                NOW,
                NOW,
                NOW,
                "fictional scope; no authentication or finality",
                False,
            )
        )
    inputs = f.CoverageInputs(
        1,
        tuple(sources),
        f.LiabilityDetails("liabilities", True, D(0), False, True, None, True),
        f.FeeDetails(
            "fees",
            f.FeePlan.FIXED,
            f.FeePlan.FIXED,
            case.candidate.contract,
            "SMART",
            (Side.BUY, Side.SELL),
            True,
            True,
            False,
            False,
            tuple(
                f.FeeTerms(
                    c,
                    True,
                    True,
                    "fictional zero minimum",
                    "fictional per-charge cents",
                    D(0),
                    D(0),
                    2,
                    True,
                    True,
                    True,
                )
                for c in FeeCategory
            ),
        ),
    )
    context = f.CoverageContext(1, START, NOW, NOW, 10**9, START, 0)
    return inputs, context


def assess(case, bundle):
    report = f.assess_financial_coverage(case.candidate, case.evidence, case.policy, *bundle)
    for attr in (
        "authenticated",
        "identity_admitted",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
    ):
        assert getattr(report, attr) is False
        assert json.loads(report.to_json())[attr] is False
    assert report.outcome is not O.CONSISTENT_UNVERIFIED
    assert report.outcome_for(f.Dimension.D2_PROOF) is O.INDETERMINATE
    assert report.outcome_for(f.Dimension.D4_PROOF) is O.INDETERMINATE
    return report


def change_source(bundle, index=0, **kwargs):
    inputs, context = bundle
    sources = list(inputs.sources)
    sources[index] = replace(sources[index], **kwargs)
    return replace(inputs, sources=tuple(sources)), context


def has(report, code):
    return any(v.code is code for v in report.findings)


@pytest.mark.parametrize("side", list(Side))
def test_complete_declarations_never_independent_proof(case, bundle, side):
    if side is Side.SELL:
        sell(case)
    before = repr(vars(case))
    report = assess(case, bundle)
    assert report == assess(case, bundle)
    assert before == repr(vars(case))
    for d in (f.Dimension.D2_SCOPE, f.Dimension.D4_SCOPE, f.Dimension.EXISTING_CONTRACT):
        assert report.outcome_for(d) is O.CONSISTENT_UNVERIFIED
    assert report.outcome is O.INDETERMINATE
    assert has(report, f.Code.COMPLETE)
    assert has(report, f.Code.ZERO)
    with pytest.raises(TypeError):
        bool(report)
    for typ in (FundsClaim, FundsEvidence, a.AdmissionReport):
        with pytest.raises(ValueError):
            validate_contract(report, typ)
    public = report.to_json() + repr(report)
    for private in (case.candidate.binding.account, "fictional-", "SMART", report.input_sha256):
        assert private not in public


@pytest.mark.parametrize("field", ["liabilities", "fees"])
def test_missing_nodes(case, bundle, field):
    case.evidence = replace(case.evidence, **{field: None})
    report = assess(case, bundle)
    assert has(report, f.Code.MISSING)
    assert (
        report.outcome_for(f.Dimension.D2_SCOPE if field == "liabilities" else f.Dimension.D4_SCOPE)
        is O.INDETERMINATE
    )


@pytest.mark.parametrize(
    "field",
    [
        "pending_transfers",
        "gross_adjustments",
        "order_obligations",
        "existing_fees",
        "other_liabilities",
    ],
)
@pytest.mark.parametrize("value,outcome", [(None, O.INDETERMINATE), (D(1), O.BLOCKED)])
def test_missing_and_known_gross_liabilities(case, bundle, field, value, outcome):
    case.evidence = replace(
        case.evidence, liabilities=replace(case.evidence.liabilities, **{field: value})
    )
    assert assess(case, bundle).outcome_for(f.Dimension.D2_SCOPE) is outcome


@pytest.mark.parametrize(
    "field,value,outcome",
    [
        ("unpublished_obligations", None, O.INDETERMINATE),
        ("unpublished_obligations", D(1), O.BLOCKED),
        ("unresolved_obligations", True, O.BLOCKED),
        ("publication_complete", None, O.INDETERMINATE),
        ("corrections_complete", False, O.INDETERMINATE),
        ("external_activity_absent", None, O.INDETERMINATE),
        ("external_activity_absent", False, O.BLOCKED),
    ],
)
def test_d2_unknowns_are_not_zero(case, bundle, field, value, outcome):
    inputs, context = bundle
    inputs = replace(inputs, liabilities=replace(inputs.liabilities, **{field: value}))
    assert assess(case, (inputs, context)).outcome_for(f.Dimension.D2_SCOPE) is outcome


def test_external_order_after_observation(case, bundle):
    inputs, ctx = bundle
    later = NOW + timedelta(seconds=1)
    inputs = replace(
        inputs,
        liabilities=replace(
            inputs.liabilities, external_activity_absent=False, last_external_activity_at=later
        ),
    )
    ctx = replace(ctx, evaluated_at=later, evaluated_ns=2 * 10**9)
    result = assess(case, (inputs, ctx))
    assert result.outcome_for(f.Dimension.D2_SCOPE) is O.BLOCKED
    assert has(result, f.Code.EXPOSURE)
    # Contradictory absence cannot erase the known event.
    inputs = replace(inputs, liabilities=replace(inputs.liabilities, external_activity_absent=True))
    assert assess(case, (inputs, ctx)).outcome_for(f.Dimension.D2_SCOPE) is O.INVALID


@pytest.mark.parametrize(
    "form", [f.SourceForm.HISTORICAL_STATEMENT, f.SourceForm.SNAPSHOT, f.SourceForm.PUBLIC_RATES]
)
def test_zero_claims_from_inadequate_source(case, bundle, form):
    result = assess(case, change_source(bundle, form=form))
    assert result.outcome_for(f.Dimension.D2_SCOPE) is O.INDETERMINATE
    assert has(result, f.Code.ZERO)
    assert has(result, f.Code.UNSUPPORTED)


def test_historical_period_not_refreshed_by_recent_download(case, bundle):
    old = NOW - timedelta(days=1)
    node = case.evidence.liabilities
    case.evidence = replace(
        case.evidence, liabilities=replace(node, covered_from=old, covered_through=old)
    )
    result = assess(
        case,
        change_source(
            bundle, covered_from=old, covered_through=old, published_at=old, correction_through=old
        ),
    )
    assert has(result, f.Code.INCOMPLETE)
    assert has(result, f.Code.STALE)
    assert result.outcome_for(f.Dimension.D2_SCOPE) is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("covered_from", NOW),
        ("covered_through", START),
        ("correction_through", START),
        ("published_at", None),
        ("correction_through", None),
    ],
)
def test_interval_and_publication_gaps(case, bundle, field, value):
    result = assess(case, change_source(bundle, **{field: value}))
    assert result.outcome_for(f.Dimension.D2_SCOPE) is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize("conflict", [False, True])
def test_duplicate_or_conflicting_sources(case, bundle, conflict):
    inputs, ctx = bundle
    duplicate = inputs.sources[0]
    if conflict:
        duplicate = replace(
            duplicate, provenance=replace(duplicate.provenance, source_sha256="b" * 64)
        )
    inputs = replace(inputs, sources=(*inputs.sources, duplicate))
    assert assess(case, (inputs, ctx)).outcome is O.INVALID


@pytest.mark.parametrize(
    "field,value",
    [
        ("evaluated_at", START),
        ("evaluated_ns", 0),
        ("previous_at", NOW + timedelta(seconds=1)),
        ("previous_ns", 2 * 10**9),
    ],
)
def test_clock_rollback_and_future_evidence(case, bundle, field, value):
    inputs, ctx = bundle
    result = assess(case, (inputs, replace(ctx, **{field: value})))
    assert result.outcome in (O.INVALID, O.BLOCKED)


def test_expiry_equality(case, bundle):
    inputs, ctx = bundle
    ctx = replace(ctx, evaluated_at=NOW + timedelta(seconds=20), evaluated_ns=21 * 10**9)
    report = assess(case, (inputs, ctx))
    assert report.outcome is O.BLOCKED
    assert has(report, f.Code.STALE)


@pytest.mark.parametrize(
    "field,value",
    [
        ("restrictions_complete", None),
        ("borrowing_disabled", None),
        ("trading_allowed", False),
        ("currency", "EUR"),
    ],
)
def test_unsupported_account_status(case, bundle, field, value):
    case.evidence = replace(
        case.evidence, eligibility=replace(case.evidence.eligibility, **{field: value})
    )
    report = assess(case, bundle)
    assert report.outcome_for(f.Dimension.D2_SCOPE) is not O.CONSISTENT_UNVERIFIED
    assert report.outcome_for(f.Dimension.D4_SCOPE) is not O.CONSISTENT_UNVERIFIED


@pytest.mark.parametrize(
    "field,value",
    [
        ("selected_plan", f.FeePlan.UNKNOWN),
        ("observed_plan", f.FeePlan.TIERED),
        ("route", "OTHER"),
        ("sides", (Side.SELL,)),
        ("account_applicability", None),
        ("missing_or_delayed", True),
        ("finality_established", True),
        ("additional_categories_complete", None),
    ],
)
def test_fee_applicability_and_finality(case, bundle, field, value):
    inputs, ctx = bundle
    inputs = replace(inputs, fees=replace(inputs.fees, **{field: value}))
    assert (
        assess(case, (inputs, ctx)).outcome_for(f.Dimension.D4_SCOPE) is not O.CONSISTENT_UNVERIFIED
    )


def test_public_rates_cannot_prove_account_applicability(case, bundle):
    result = assess(case, change_source(bundle, index=1, form=f.SourceForm.PUBLIC_RATES))
    assert result.outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE
    assert has(result, f.Code.UNSUPPORTED)


@pytest.mark.parametrize("missing", list(FeeCategory))
def test_every_fee_category_required(case, bundle, missing):
    inputs, ctx = bundle
    inputs = replace(
        inputs,
        fees=replace(
            inputs.fees, terms=tuple(t for t in inputs.fees.terms if t.category is not missing)
        ),
    )
    assert assess(case, (inputs, ctx)).outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE
    case.evidence = replace(
        case.evidence,
        fees=replace(
            case.evidence.fees,
            bounds=tuple(b for b in case.evidence.fees.bounds if b.category is not missing),
        ),
    )
    assert assess(case, bundle).outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE


@pytest.mark.parametrize(
    "field,value",
    [
        ("per_order_covered", None),
        ("per_fill_covered", False),
        ("minimum_rule", None),
        ("rounding_rule", None),
        ("per_order_minimum", None),
        ("per_fill_minimum", None),
        ("max_executions", None),
        ("max_executions", 0),
        ("all_possible_executions", False),
        ("total_bound_supported", False),
        ("corrections_covered", False),
    ],
)
def test_unsupported_fee_upper_bound(case, bundle, field, value):
    inputs, ctx = bundle
    terms = list(inputs.fees.terms)
    terms[0] = replace(terms[0], **{field: value})
    inputs = replace(inputs, fees=replace(inputs.fees, terms=tuple(terms)))
    assert (
        assess(case, (inputs, ctx)).outcome_for(f.Dimension.D4_SCOPE) is not O.CONSISTENT_UNVERIFIED
    )


def test_partial_fills_raise_minimum_beyond_supplied_total(case, bundle):
    inputs, ctx = bundle
    terms = list(inputs.fees.terms)
    terms[0] = replace(terms[0], per_fill_minimum=D(".06"), max_executions=2)
    inputs = replace(inputs, fees=replace(inputs.fees, terms=tuple(terms)))
    report = assess(case, (inputs, ctx))
    assert report.outcome_for(f.Dimension.D4_SCOPE) is O.BLOCKED
    assert has(report, f.Code.CONFLICT)
    terms[0] = replace(terms[0], max_executions=1)
    inputs = replace(inputs, fees=replace(inputs.fees, terms=tuple(terms)))
    assert assess(case, (inputs, ctx)).outcome_for(f.Dimension.D4_SCOPE) is O.CONSISTENT_UNVERIFIED


def test_late_commission_correction_never_final(case, bundle):
    original = assess(case, bundle)
    inputs, ctx = bundle
    inputs = replace(inputs, fees=replace(inputs.fees, missing_or_delayed=True))
    updated = assess(case, (inputs, ctx))
    assert original.input_sha256 != updated.input_sha256
    assert updated.outcome_for(f.Dimension.D4_SCOPE) is O.BLOCKED
    case.evidence = replace(
        case.evidence, liabilities=replace(case.evidence.liabilities, existing_fees=D(".25"))
    )
    assert assess(case, (inputs, ctx)).outcome_for(f.Dimension.D2_SCOPE) is O.BLOCKED


@pytest.mark.parametrize(
    "field,value",
    [
        ("currency", "EUR"),
        ("security_type", "OPT"),
        ("exchange", "OTHER"),
        ("symbol", "BTC"),
        ("con_id", 0),
    ],
)
def test_unsupported_contract(case, bundle, field, value):
    case.candidate = replace(
        case.candidate, contract=replace(case.candidate.contract, **{field: value})
    )
    assert assess(case, bundle).outcome is O.BLOCKED


@pytest.mark.parametrize("field", [x.name for x in fields(e.Binding)])
@pytest.mark.parametrize("index,dimension", [(0, f.Dimension.D2_SCOPE), (1, f.Dimension.D4_SCOPE)])
def test_wrong_binding_on_sources(case, bundle, field, index, dimension):
    inputs, ctx = bundle
    source = inputs.sources[index]
    old = getattr(source.provenance.binding, field)
    binding = replace(
        source.provenance.binding, **{field: old + 1 if type(old) is int else old + "-other"}
    )
    changed = change_source(
        bundle, index=index, provenance=replace(source.provenance, binding=binding)
    )
    assert assess(case, changed).outcome_for(dimension) is O.BLOCKED


@pytest.mark.parametrize("index", [0, 1])
def test_synthetic_mislabeled_authenticated(case, bundle, index):
    result = assess(case, change_source(bundle, index=index, claims_authenticated=True))
    assert result.outcome is O.BLOCKED
    assert has(result, f.Code.UNSUPPORTED)


@pytest.mark.parametrize(
    "kind", [e.SourceKind.OPERATOR_ATTESTED, e.SourceKind.UNSUPPORTED, e.SourceKind.LOCAL_PERSISTED]
)
def test_wrong_source_role(case, bundle, kind):
    source = bundle[0].sources[0]
    assert (
        assess(
            case, change_source(bundle, provenance=replace(source.provenance, kind=kind))
        ).outcome
        is O.BLOCKED
    )


def test_missing_sources_never_zero_proof(case, bundle):
    inputs, ctx = bundle
    result = assess(case, (replace(inputs, sources=()), ctx))
    assert result.outcome_for(f.Dimension.D2_SCOPE) is O.INDETERMINATE
    assert result.outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE
    assert has(result, f.Code.MISSING)


@pytest.mark.parametrize("value", [True, 1.0, D("NaN"), D("Infinity"), D(-1)])
def test_malformed_money(case, bundle, value):
    inputs, ctx = bundle
    inputs = replace(inputs, liabilities=replace(inputs.liabilities, unpublished_obligations=value))
    assert assess(case, (inputs, ctx)).outcome is O.INVALID


def test_decimal_context_independence(case, bundle):
    expected = assess(case, bundle)
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.traps[Inexact] = True
        assert assess(case, bundle) == expected


def test_empty_or_forged_report_cannot_promote_proof():
    for findings in ((), (f.Finding(f.Dimension.D2_SCOPE, O.CONSISTENT_UNVERIFIED, f.Code.ZERO),)):
        report = f.CoverageReport(1, findings, "a" * 64)
        assert report.outcome is O.INDETERMINATE
        assert report.outcome_for(f.Dimension.D2_SCOPE) is O.INDETERMINATE
    for d in (f.Dimension.D2_PROOF, f.Dimension.D4_PROOF):
        report = f.CoverageReport(
            1, (f.Finding(d, O.CONSISTENT_UNVERIFIED, f.Code.COMPLETE),), "a" * 64
        )
        assert report.outcome is O.INVALID
        assert not report.funding_admitted
        assert not report.execution_authorized


def test_mutated_report_rejected(case, bundle):
    report = assess(case, bundle)
    object.__setattr__(report, "schema_version", True)
    with pytest.raises(ValueError):
        report.to_json()


def test_evaluator_does_not_read_files_or_clocks(case, bundle, monkeypatch):
    import builtins
    import time
    from pathlib import Path

    def forbidden(*args, **kwargs):
        raise AssertionError("evaluator attempted I/O or a clock read")

    with monkeypatch.context() as patch:
        for target, name in (
            (builtins, "open"),
            (Path, "open"),
            (time, "time"),
            (time, "monotonic"),
            (time, "monotonic_ns"),
        ):
            patch.setattr(target, name, forbidden)
        report = f.assess_financial_coverage(case.candidate, case.evidence, case.policy, *bundle)
    assert report.outcome is O.INDETERMINATE
    assert not report.execution_authorized


@pytest.mark.parametrize("field", ["schema_version", "evaluated_ns"])
def test_bool_impostors(case, bundle, field):
    inputs, ctx = bundle
    assert assess(case, (inputs, replace(ctx, **{field: True}))).outcome is O.INVALID


@pytest.mark.parametrize("field", ["previous_at", "previous_ns"])
def test_missing_clock_watermark(case, bundle, field):
    inputs, ctx = bundle
    report = assess(case, (inputs, replace(ctx, **{field: None})))
    assert report.outcome_for(f.Dimension.D2_SCOPE) is O.INDETERMINATE
    assert report.outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE


@pytest.mark.parametrize("field", ["liabilities", "fees"])
def test_missing_details(case, bundle, field):
    inputs, ctx = bundle
    inputs = replace(
        inputs,
        **{field: None},
        sources=tuple(s for s in inputs.sources if s.provenance.evidence_id != field),
    )
    assert has(assess(case, (inputs, ctx)), f.Code.MISSING)


def test_requested_scope_cannot_be_truncated(case, bundle):
    inputs, ctx = bundle
    later = NOW + timedelta(seconds=1)
    ctx = replace(ctx, required_through=later, evaluated_at=later, evaluated_ns=2 * 10**9)
    report = assess(case, (inputs, ctx))
    assert report.outcome_for(f.Dimension.D2_SCOPE) is O.INDETERMINATE
    assert report.outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE
    assert has(report, f.Code.INCOMPLETE)


def test_all_gaps_remain_serializable(case, bundle):
    inputs, ctx = bundle
    terms = tuple(
        replace(
            t,
            per_order_covered=None,
            per_fill_covered=None,
            minimum_rule=None,
            rounding_rule=None,
            per_order_minimum=None,
            per_fill_minimum=None,
            max_executions=None,
            all_possible_executions=None,
            total_bound_supported=None,
            corrections_covered=None,
        )
        for t in inputs.fees.terms
    )
    inputs = replace(inputs, fees=replace(inputs.fees, terms=terms))
    report = assess(case, (inputs, ctx))
    assert len(report.findings) > 20
    assert report.outcome_for(f.Dimension.D4_SCOPE) is O.INDETERMINATE


@pytest.mark.parametrize("value", [" " * 2, "x" * 513, "secret\nline"])
def test_bounded_private_strings(case, bundle, value):
    assert assess(case, change_source(bundle, limitations=value)).outcome is O.INVALID


def test_oversized_collections_not_truncated(case, bundle):
    inputs, ctx = bundle
    assert assess(case, (replace(inputs, sources=inputs.sources * 17), ctx)).outcome is O.INVALID


def test_subcent_minimum_cannot_skip_rounding(case, bundle):
    inputs, ctx = bundle
    terms = tuple(replace(t, per_fill_minimum=D(".006")) for t in inputs.fees.terms)
    inputs = replace(inputs, fees=replace(inputs.fees, terms=terms))
    assert assess(case, (inputs, ctx)).outcome is O.INVALID


def test_fee_publication_can_precede_applicability_observation(case, bundle):
    result = assess(case, change_source(bundle, index=1, published_at=START - timedelta(days=1)))
    assert result.outcome_for(f.Dimension.D4_SCOPE) is O.CONSISTENT_UNVERIFIED


def test_caller_cannot_override_authority_properties(case, bundle):
    report = assess(case, bundle)
    for field in (
        "authenticated",
        "identity_admitted",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
    ):
        with pytest.raises(AttributeError):
            object.__setattr__(report, field, True)
    with pytest.raises((ValueError, TypeError)):
        validate_contract(report, e.ExecutionEvidence)


def test_duplicate_report_completion_is_invalid():
    finding = f.Finding(f.Dimension.D2_SCOPE, O.CONSISTENT_UNVERIFIED, f.Code.COMPLETE)
    report = f.CoverageReport(1, (finding, finding), "a" * 64)
    assert report.outcome is O.INVALID
    assert not report.execution_authorized


def test_known_obligations_survive_other_missing_evidence(case, bundle):
    inputs, ctx = bundle
    case.evidence = replace(
        case.evidence,
        liabilities=replace(case.evidence.liabilities, existing_fees=D(1), pending_transfers=None),
        fees=None,
    )
    inputs = replace(inputs, liabilities=None, sources=inputs.sources[1:])
    report = assess(case, (inputs, ctx))
    assert report.outcome_for(f.Dimension.D2_SCOPE) is O.BLOCKED
    assert has(report, f.Code.EXPOSURE)
    assert has(report, f.Code.MISSING)


def test_coherently_forged_source_labels_cannot_authenticate(case, bundle):
    inputs, ctx = bundle
    for field in fields(case.evidence):
        if field.name == "schema_version":
            continue
        node = getattr(case.evidence, field.name)
        kind = {
            "session": e.SourceKind.OPERATOR_ATTESTED,
            "local": e.SourceKind.LOCAL_PERSISTED,
        }.get(field.name, e.SourceKind.BROKER_OBSERVED)
        case.evidence = replace(
            case.evidence,
            **{field.name: replace(node, provenance=replace(node.provenance, kind=kind))},
        )
    sources = tuple(
        replace(source, provenance=replace(source.provenance, kind=e.SourceKind.BROKER_OBSERVED))
        for source in inputs.sources
    )
    report = assess(case, (replace(inputs, sources=sources), ctx))
    assert report.outcome_for(f.Dimension.D2_SCOPE) is O.CONSISTENT_UNVERIFIED
    assert report.outcome_for(f.Dimension.D4_SCOPE) is O.CONSISTENT_UNVERIFIED
    assert report.outcome is O.INDETERMINATE
