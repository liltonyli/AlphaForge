"""M3-01 regression: fictional independent counterexamples and paired-source gaps.

The original audit functions below retain their fixtures, mutations and assertions.
The exact original audit file is also retained and run unchanged outside Git.
"""

import copy
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from itertools import permutations

import pytest
from test_ibkr_execution_admission import case, no_io
from test_ibkr_financial_coverage import bundle

from alphaforge.ibkr import financial_coverage as f
from alphaforge.paper.financial_admission import AdmissionOutcome as O

__all__ = ["case", "no_io", "bundle"]


def run(case, inputs, ctx):
    before = copy.deepcopy((case.candidate, case.evidence, case.policy, inputs, ctx))
    report = f.assess_financial_coverage(case.candidate, case.evidence, case.policy, inputs, ctx)
    assert before == (case.candidate, case.evidence, case.policy, inputs, ctx)
    assert report.outcome is not O.CONSISTENT_UNVERIFIED
    assert report.outcome_for(f.Dimension.D2_PROOF) is O.INDETERMINATE
    assert report.outcome_for(f.Dimension.D4_PROOF) is O.INDETERMINATE
    public = json.loads(report.to_json())
    for name in (
        "authenticated",
        "identity_admitted",
        "funding_admitted",
        "execution_authorized",
        "trading_authorized",
    ):
        assert getattr(report, name) is False
        assert public[name] is False
    assert getattr(report, "h1_admitted", False) is False
    assert report.input_sha256 not in report.to_json() if report.input_sha256 else True
    return report


@pytest.mark.parametrize(
    "field,value",
    [
        ("unpublished_obligations", D("0.01")),
        ("unresolved_obligations", True),
        ("external_activity_absent", False),
        ("last_external_activity_at", "now"),
    ],
)
@pytest.mark.parametrize("missing", [False, True])
def test_known_supplemental_liabilities_survive_missing_original(
    case, bundle, field, value, missing
):
    inputs, ctx = bundle
    if value == "now":
        value = ctx.evaluated_at
    details = replace(inputs.liabilities, **{field: value})
    if field == "last_external_activity_at":
        details = replace(details, external_activity_absent=False)
    inputs = replace(inputs, liabilities=details)
    if missing:
        case.evidence = replace(case.evidence, liabilities=None)
    result = run(case, inputs, ctx)
    assert result.outcome_for(f.Dimension.D2_SCOPE) is O.BLOCKED
    assert any(x.code is f.Code.EXPOSURE for x in result.findings)


@pytest.mark.parametrize(
    "field,value",
    [
        ("missing_or_delayed", True),
        ("observed_plan", f.FeePlan.TIERED),
        ("route", "WRONG"),
        ("finality_established", True),
    ],
)
@pytest.mark.parametrize("missing", [False, True])
def test_known_fee_blockers_survive_missing_original(case, bundle, field, value, missing):
    inputs, ctx = bundle
    inputs = replace(inputs, fees=replace(inputs.fees, **{field: value}))
    if missing:
        case.evidence = replace(case.evidence, fees=None)
    result = run(case, inputs, ctx)
    assert result.outcome_for(f.Dimension.D4_SCOPE) is O.BLOCKED


DIMENSIONS = [("liabilities", 0, f.Dimension.D2_SCOPE), ("fees", 1, f.Dimension.D4_SCOPE)]


def findings_for(report, dimension):
    return {(x.outcome, x.code) for x in report.findings if x.dimension is dimension}


def check_public(report, dimension, expected):
    public = json.loads(report.to_json())
    assert report.outcome_for(dimension) is expected
    assert public["outcomes"][dimension.value] == expected.value
    assert public["outcome"] == report.outcome.value
    assert public["findings"] == [
        {
            "dimension": x.dimension.value,
            "outcome": x.outcome.value,
            "code": x.code.value,
            "category": x.category.value if x.category else None,
        }
        for x in report.findings
    ]


@pytest.mark.parametrize("name,index,dimension", DIMENSIONS)
@pytest.mark.parametrize("missing_foundation", [False, True])
def test_paired_records_and_missing_foundation_only(
    case, bundle, name, index, dimension, missing_foundation
):
    inputs, ctx = bundle
    if missing_foundation:
        case.evidence = replace(case.evidence, **{name: None})
    report = run(case, inputs, ctx)
    expected = O.INDETERMINATE if missing_foundation else O.CONSISTENT_UNVERIFIED
    check_public(report, dimension, expected)
    diagnostics = findings_for(report, dimension)
    assert ((O.INDETERMINATE, f.Code.MISSING) in diagnostics) is missing_foundation
    assert ((O.CONSISTENT_UNVERIFIED, f.Code.COMPLETE) in diagnostics) is not missing_foundation
    if missing_foundation:
        assert (O.CONSISTENT_UNVERIFIED, f.Code.ZERO) not in diagnostics
        assert (O.BLOCKED, f.Code.CONFLICT) not in diagnostics


@pytest.mark.parametrize("missing", [False, True])
def test_conflicting_external_activity_declaration(case, bundle, missing):
    inputs, ctx = bundle
    if missing:
        case.evidence = replace(case.evidence, liabilities=None)
    inputs = replace(
        inputs,
        liabilities=replace(
            inputs.liabilities,
            external_activity_absent=True,
            last_external_activity_at=ctx.evaluated_at,
        ),
    )
    report = run(case, inputs, ctx)
    check_public(report, f.Dimension.D2_SCOPE, O.INVALID)
    diagnostics = findings_for(report, f.Dimension.D2_SCOPE)
    assert (O.BLOCKED, f.Code.EXPOSURE) in diagnostics
    assert (O.INVALID, f.Code.CONFLICT) in diagnostics
    if missing:
        assert (O.INDETERMINATE, f.Code.MISSING) in diagnostics
    assert report.outcome is O.INVALID


@pytest.mark.parametrize("missing", [False, True])
def test_multiple_d2_d4_blockers_and_unknowns_survive_missing(case, bundle, missing):
    inputs, ctx = bundle
    if missing:
        case.evidence = replace(case.evidence, liabilities=None, fees=None)
    inputs = replace(
        inputs,
        liabilities=replace(
            inputs.liabilities,
            unpublished_obligations=D(1),
            unresolved_obligations=True,
            external_activity_absent=False,
        ),
        fees=replace(
            inputs.fees,
            missing_or_delayed=True,
            observed_plan=f.FeePlan.TIERED,
            route="WRONG",
            finality_established=True,
        ),
    )
    sources = list(inputs.sources)
    sources[0] = replace(
        sources[0],
        correction_through=None,
        provenance=replace(
            sources[0].provenance,
            binding=replace(sources[0].provenance.binding, account="fictional-other"),
        ),
    )
    inputs = replace(inputs, sources=tuple(sources))
    report = run(case, inputs, ctx)
    for dimension, blockers in (
        (f.Dimension.D2_SCOPE, {f.Code.EXPOSURE, f.Code.CONFLICT}),
        (f.Dimension.D4_SCOPE, {f.Code.INCOMPLETE, f.Code.CONFLICT, f.Code.UNSUPPORTED}),
    ):
        check_public(report, dimension, O.BLOCKED)
        diagnostics = findings_for(report, dimension)
        assert {(O.BLOCKED, code) for code in blockers} <= diagnostics
        if missing:
            assert (O.INDETERMINATE, f.Code.MISSING) in diagnostics
    assert (O.INDETERMINATE, f.Code.UNKNOWN) in findings_for(report, f.Dimension.D2_SCOPE)
    assert report.outcome is O.BLOCKED


@pytest.mark.parametrize("name,index,dimension", DIMENSIONS)
@pytest.mark.parametrize("missing_foundation", [False, True])
@pytest.mark.parametrize(
    "source_fault,expected,code",
    [
        ("missing", O.INDETERMINATE, f.Code.MISSING),
        ("binding", O.BLOCKED, f.Code.CONFLICT),
        ("expired", O.BLOCKED, f.Code.STALE),
        ("unsupported_sdk", O.BLOCKED, f.Code.UNSUPPORTED),
        ("unsupported_form", O.INDETERMINATE, f.Code.UNSUPPORTED),
        ("future", O.INVALID, f.Code.MALFORMED),
        ("authenticated", O.BLOCKED, f.Code.UNSUPPORTED),
    ],
)
def test_supplementary_source_validation_without_foundation(
    case, bundle, name, index, dimension, missing_foundation, source_fault, expected, code
):
    inputs, ctx = bundle
    if missing_foundation:
        case.evidence = replace(case.evidence, **{name: None})
    sources = list(inputs.sources)
    source = sources[index]
    if source_fault == "missing":
        sources.pop(index)
    else:
        p = source.provenance
        if source_fault == "binding":
            p = replace(p, binding=replace(p.binding, session="fictional-other-session"))
        elif source_fault == "expired":
            p = replace(p, started_at=p.started_at - timedelta(seconds=30))
        elif source_fault == "unsupported_sdk":
            p = replace(p, sdk_version="unsupported")
        elif source_fault == "unsupported_form":
            source = replace(source, form=f.SourceForm.PUBLIC_RATES)
        elif source_fault == "future":
            p = replace(p, completed_at=ctx.evaluated_at + timedelta(seconds=1))
        elif source_fault == "authenticated":
            source = replace(source, claims_authenticated=True)
        sources[index] = replace(source, provenance=p)
        # Keep paired provenance equal when present to isolate source-local checks.
        if not missing_foundation:
            node = getattr(case.evidence, name)
            case.evidence = replace(case.evidence, **{name: replace(node, provenance=p)})
    report = run(case, replace(inputs, sources=tuple(sources)), ctx)
    check_public(report, dimension, expected)
    assert (expected, code) in findings_for(report, dimension)


@pytest.mark.parametrize("name,index,dimension", DIMENSIONS)
@pytest.mark.parametrize("missing", [False, True])
def test_pair_equality_is_only_checked_when_both_exist(
    case, bundle, name, index, dimension, missing
):
    inputs, ctx = bundle
    sources = list(inputs.sources)
    sources[index] = replace(
        sources[index], provenance=replace(sources[index].provenance, source_sha256="b" * 64)
    )
    inputs = replace(inputs, sources=tuple(sources))
    if missing:
        case.evidence = replace(case.evidence, **{name: None})
    report = run(case, inputs, ctx)
    check_public(report, dimension, O.INDETERMINATE if missing else O.BLOCKED)
    assert ((O.BLOCKED, f.Code.CONFLICT) in findings_for(report, dimension)) is not missing


@pytest.mark.parametrize("missing", [False, True])
def test_fee_bound_comparison_requires_foundation(case, bundle, missing):
    inputs, ctx = bundle
    terms = (replace(inputs.fees.terms[0], per_fill_minimum=D(".06")), *inputs.fees.terms[1:])
    inputs = replace(inputs, fees=replace(inputs.fees, terms=terms))
    if missing:
        case.evidence = replace(case.evidence, fees=None)
    report = run(case, inputs, ctx)
    check_public(report, f.Dimension.D4_SCOPE, O.INDETERMINATE if missing else O.BLOCKED)
    assert (
        (O.BLOCKED, f.Code.CONFLICT) in findings_for(report, f.Dimension.D4_SCOPE)
    ) is not missing


@pytest.mark.parametrize("name,index,dimension", DIMENSIONS)
@pytest.mark.parametrize("missing_foundation", [False, True])
def test_missing_supplementary_record_never_completes(
    case, bundle, name, index, dimension, missing_foundation
):
    inputs, ctx = bundle
    if missing_foundation:
        case.evidence = replace(case.evidence, **{name: None})
    inputs = replace(
        inputs, **{name: None}, sources=tuple(s for i, s in enumerate(inputs.sources) if i != index)
    )
    report = run(case, inputs, ctx)
    check_public(report, dimension, O.INDETERMINATE)
    assert (O.INDETERMINATE, f.Code.MISSING) in findings_for(report, dimension)


@pytest.mark.parametrize("missing", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        "money",
        "future_event",
        "duplicate_sides",
        "duplicate_terms",
        "subcent_minimum",
        "oversized_executions",
    ],
)
def test_malformed_or_unsupported_details(case, bundle, missing, fault):
    inputs, ctx = bundle
    if missing:
        case.evidence = replace(case.evidence, liabilities=None, fees=None)
    if fault == "money":
        inputs = replace(
            inputs, liabilities=replace(inputs.liabilities, unpublished_obligations=True)
        )
    elif fault == "future_event":
        inputs = replace(
            inputs,
            liabilities=replace(
                inputs.liabilities,
                last_external_activity_at=ctx.evaluated_at + timedelta(seconds=1),
            ),
        )
    elif fault == "duplicate_sides":
        inputs = replace(inputs, fees=replace(inputs.fees, sides=inputs.fees.sides * 2))
    else:
        terms = inputs.fees.terms
        if fault == "duplicate_terms":
            terms = terms * 2
        else:
            update = (
                {"per_fill_minimum": D(".001")}
                if fault == "subcent_minimum"
                else {"max_executions": 2**31}
            )
            terms = (replace(terms[0], **update), *terms[1:])
        inputs = replace(inputs, fees=replace(inputs.fees, terms=terms))
    report = run(case, inputs, ctx)
    assert report.outcome is (O.BLOCKED if fault == "oversized_executions" else O.INVALID)


@pytest.mark.parametrize("name,index,dimension", DIMENSIONS)
def test_unknown_details_remain_unknown_without_foundation(case, bundle, name, index, dimension):
    inputs, ctx = bundle
    case.evidence = replace(case.evidence, **{name: None})
    update = (
        {"unpublished_obligations": None} if name == "liabilities" else {"missing_or_delayed": None}
    )
    inputs = replace(inputs, **{name: replace(getattr(inputs, name), **update)})
    report = run(case, inputs, ctx)
    check_public(report, dimension, O.INDETERMINATE)
    assert (O.INDETERMINATE, f.Code.UNKNOWN) in findings_for(report, dimension)
    assert (O.CONSISTENT_UNVERIFIED, f.Code.ZERO) not in findings_for(report, dimension)


@pytest.mark.parametrize("dimension", [f.Dimension.D2_SCOPE, f.Dimension.D4_SCOPE])
@pytest.mark.parametrize("include_invalid", [False, True])
def test_public_precedence_is_order_independent(dimension, include_invalid):
    findings = [
        f.Finding(dimension, O.INDETERMINATE, f.Code.MISSING),
        f.Finding(dimension, O.BLOCKED, f.Code.EXPOSURE),
    ]
    if include_invalid:
        findings.append(f.Finding(dimension, O.INVALID, f.Code.CONFLICT))
    for ordered in permutations(findings):
        report = f.CoverageReport(1, ordered, "a" * 64)
        expected = O.INVALID if include_invalid else O.BLOCKED
        check_public(report, dimension, expected)
        assert report.outcome is expected
        assert report.funding_admitted is False
        assert report.execution_authorized is False
