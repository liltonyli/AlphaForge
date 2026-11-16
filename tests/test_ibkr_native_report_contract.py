"""Fictional M5-AUD-01 report contracts; no broker, credentials or authority."""

import json
from dataclasses import replace
from decimal import Decimal as D
from decimal import localcontext

import pytest
from test_ibkr_native_execution import fee, fill, make
from test_ibkr_native_persistence import registration
from test_ibkr_native_reconciliation import assert_no_authority, assess, full_bridge, record

from alphaforge.ibkr import native_reconciliation as m
from alphaforge.paper.readonly_models import ReadOnlyError


# Original four independent counterexamples: bodies/assertions preserved.
@pytest.mark.parametrize("dimension", [m.Dimension.IDENTITY, m.Dimension.COMMISSIONS])
def test_wrong_positive_code_is_rejected(dimension):
    # FULL describes observed quantity, never identity or commission evidence.
    r = m.ReconciliationReport(
        1, (m.Finding(dimension, m.Outcome.CONSISTENT_UNVERIFIED, m.Code.FULL),)
    )
    public = json.loads(r.to_json())
    print(json.dumps(public, sort_keys=True))
    assert public["outcomes"][dimension.value] == m.Outcome.INVALID.value
    assert r.outcome_for(dimension) is m.Outcome.INVALID


@pytest.mark.parametrize("missing", [None, 1])
def test_direct_report_cannot_turn_missing_fee_status_into_consistent(missing):
    r = m.ReconciliationReport(
        1,
        (m.Finding(m.Dimension.COMMISSIONS, m.Outcome.CONSISTENT_UNVERIFIED, m.Code.CHECKED),),
        associated_fees=0,
        missing_fees=missing,
        observed_fee_total=None,
    )
    public = json.loads(r.to_json())
    print(json.dumps(public, sort_keys=True))
    assert (
        public["outcomes"][m.Dimension.COMMISSIONS.value] != m.Outcome.CONSISTENT_UNVERIFIED.value
    )
    assert r.outcome_for(m.Dimension.COMMISSIONS) is not m.Outcome.CONSISTENT_UNVERIFIED


@pytest.fixture
def valid(tmp_path):
    binding = registration(tmp_path)
    record(binding, full_bridge())
    return assess(binding)


def assert_invalid(report):
    assert report.outcome is m.Outcome.INVALID
    assert all(report.outcome_for(d) is m.Outcome.INVALID for d in m.Dimension)
    public = json.loads(report.to_json())
    assert public["outcome"] == "INVALID" and public["report_valid"] is False
    assert set(public["outcomes"].values()) == {"INVALID"}
    assert public["findings"] == []  # No contradictory positive findings are exported.
    assert_no_authority(report)


@pytest.mark.parametrize(
    "changes",
    [
        {"missing_fees": 1, "associated_fees": 0, "observed_fee_total": None},
        {"missing_fees": None},
        {"orphan_fees": 1},
        {"associated_fees": 0},
        {"observed_fee_total": None},
        {"observed_fee_total": D(0)},
        {"native": None},
        {"original_quantity": None},
        {"original_quantity": D(3)},
        {"observed_quantity": None},
        {"observed_quantity": D(1)},
        {"unobserved_order_quantity": None},
        {"unobserved_order_quantity": D(1)},
        {"associated_fees": True},
        {"associated_fees": -1},
        {"associated_fees": 4097},
        {"observed_quantity": D("NaN")},
        {"observed_fee_total": D("Infinity")},
        {"observed_fee_total": -0.0},
        {"original_quantity": D("0.5")},
    ],
)
def test_replacement_rechecks_completion_and_numbers(valid, changes):
    assert_invalid(replace(valid, **changes))


@pytest.mark.parametrize(
    "dimension,code",
    [
        (m.Dimension.EVIDENCE, m.Code.CHECKED),
        (m.Dimension.IDENTITY, m.Code.CHECKED),
        (m.Dimension.FILLS, m.Code.FULL),
        (m.Dimension.CUMULATIVE, m.Code.CHECKED),
        (m.Dimension.COMMISSIONS, m.Code.CHECKED),
    ],
)
def test_no_underlying_execution_history_cannot_support_positive(dimension, code):
    assert_invalid(
        m.ReconciliationReport(1, (m.Finding(dimension, m.Outcome.CONSISTENT_UNVERIFIED, code),))
    )


@pytest.mark.parametrize("mode", ["missing", "orphan", "conflict", "correction"])
def test_bad_native_fee_evidence_cannot_support_positive(tmp_path, mode):
    binding = registration(tmp_path)
    b = make()
    fill(b, shares=D(2), cumQty=D(2))
    if mode != "missing":
        fee(b)
    if mode == "orphan":
        fee(b, exec_id="orphan.01")
    elif mode == "conflict":
        fee(b, value=0.99)
    elif mode == "correction":
        fee(b, exec_id="fictional.fill.02")
    record(binding, b)
    r = assess(binding)
    assert json.loads(r.to_json())["report_valid"] is True
    fs = tuple(f for f in r.findings if f.dimension is not m.Dimension.COMMISSIONS)
    fs += (m.Finding(m.Dimension.COMMISSIONS, m.Outcome.CONSISTENT_UNVERIFIED, m.Code.CHECKED),)
    assert_invalid(
        replace(
            r,
            findings=fs,
            associated_fees=1,
            missing_fees=0,
            orphan_fees=0,
            observed_fee_total=D("0.12"),
        )
    )


@pytest.mark.parametrize(
    "mode",
    [
        "duplicate",
        "conflict",
        "wrong_code",
        "wrong_severity",
        "missing_completion",
        "double_missing",
    ],
)
def test_finding_grammar_cannot_manufacture_success(valid, mode):
    fs = valid.findings
    f = next(f for f in fs if f.dimension is m.Dimension.COMMISSIONS)
    if mode == "duplicate":
        fs += (f,)
    elif mode == "conflict":
        fs += (m.Finding(m.Dimension.COMMISSIONS, m.Outcome.INDETERMINATE, m.Code.FEES_MISSING),)
    elif mode == "wrong_code":
        fs = tuple(
            replace(x, code=m.Code.CHECKED) if x.dimension is m.Dimension.FILLS else x for x in fs
        )
    elif mode == "wrong_severity":
        fs = tuple(replace(x, outcome=m.Outcome.INDETERMINATE) if x is f else x for x in fs)
    elif mode == "missing_completion":
        fs = tuple(x for x in fs if x.dimension is not m.Dimension.EVIDENCE)
    else:
        fs = (
            m.Finding(m.Dimension.FILLS, m.Outcome.INDETERMINATE, m.Code.MISSING),
            m.Finding(m.Dimension.FILLS, m.Outcome.INDETERMINATE, m.Code.PARTIAL),
        )
    assert_invalid(replace(valid, findings=fs))


@pytest.mark.parametrize(
    "field",
    [
        "native",
        "observed_quantity",
        "observed_fee_total",
        "missing_fees",
        "reservation_claim",
        "transmission_claim",
    ],
)
def test_mutation_is_revalidated_and_redacted(valid, field):
    object.__setattr__(valid, field, "PRIVATE-SENTINEL")
    assert_invalid(valid)
    assert "PRIVATE-SENTINEL" not in valid.to_json()


@pytest.mark.parametrize("mode", ["events", "snapshot", "captures"])
def test_missing_or_contradictory_native_projection(valid, mode):
    source = valid.native.observation
    if mode == "events":
        source = replace(source, events=())
    elif mode == "snapshot":
        source = replace(source, snapshot=replace(source.snapshot, executions=()))
    else:
        source = replace(source, captures=())
    assert_invalid(replace(valid, native=replace(valid.native, observation=source)))


def test_empty_and_conservative_partial_reports_do_not_gain_findings(valid):
    empty = m.ReconciliationReport(1, ())
    assert empty.outcome is m.Outcome.INDETERMINATE
    assert json.loads(empty.to_json())["findings"] == []
    partial = replace(
        valid, findings=tuple(f for f in valid.findings if f.dimension is m.Dimension.EVIDENCE)
    )
    assert partial.outcome_for(m.Dimension.EVIDENCE) is m.Outcome.CONSISTENT_UNVERIFIED
    assert all(
        partial.outcome_for(d) is m.Outcome.INDETERMINATE
        for d in m.Dimension
        if d is not m.Dimension.EVIDENCE
    )
    assert len(json.loads(partial.to_json())["findings"]) == 1
    unknown = m.ReconciliationReport(
        1, (m.Finding(m.Dimension.COMMISSIONS, m.Outcome.INDETERMINATE, m.Code.MISSING),)
    )
    assert unknown.outcome is m.Outcome.INDETERMINATE


@pytest.mark.parametrize(
    "mode",
    [
        "full",
        "partial",
        "zero",
        "missing",
        "orphan",
        "conflict",
        "correction",
        "gap",
        "overlap",
        "sell",
    ],
)
def test_normal_evaluator_contract_compatibility(tmp_path, mode):
    from alphaforge.backtesting.models import Side
    from alphaforge.paper.fake_models import Reservation

    binding = registration(tmp_path)
    b = make()
    if mode == "sell":
        intent = binding.prepared.intent
        binding = replace(
            binding,
            prepared=replace(
                binding.prepared,
                intent=replace(intent, request=replace(intent.request, side=Side.SELL)),
            ),
            reservation=Reservation(D(0), 2, D(1)),
        )
    if mode != "orphan":
        fill(
            b,
            shares=D(2) if mode == "full" else D(1),
            cumQty=D(2) if mode in ("full", "gap") else D(1),
            side="SLD" if mode == "sell" else "BOT",
        )
    if mode != "missing":
        fee(b, value=0.0 if mode == "zero" else 0.12)
    if mode == "overlap":
        fill(b, execId="overlap.01")
    elif mode == "conflict":
        fee(b, value=0.99)
    elif mode == "correction":
        fee(b, exec_id="fictional.fill.02")
    record(binding, b, coverage=False)
    with localcontext() as ctx:
        ctx.prec = 1
        r = assess(binding)
        public = json.loads(r.to_json())
    assert public["report_valid"] is True
    assert public["outcome"] == r.outcome.value
    assert all(public["outcomes"][d.value] == r.outcome_for(d).value for d in m.Dimension)
    assert r.outcome_for(m.Dimension.HISTORY) is m.Outcome.INDETERMINATE
    assert r.outcome is (
        m.Outcome.BLOCKED
        if mode in ("conflict", "correction", "overlap")
        else m.Outcome.INDETERMINATE
    )
    assert_no_authority(r)
    if mode == "zero":
        assert r.observed_fee_total == 0
        assert r.outcome_for(m.Dimension.COMMISSIONS) is m.Outcome.CONSISTENT_UNVERIFIED
    assert "original_quantity" not in public
    for private in (binding.path, binding.owner.account, "fictional"):
        assert private not in r.to_json()


def test_malformed_public_shape_has_fixed_exception():
    with pytest.raises(ReadOnlyError, match="^invalid_data$"):
        m.ReconciliationReport(1, ("PRIVATE-SENTINEL",))
    with pytest.raises(ReadOnlyError, match="^invalid_data$"):
        m.ReconciliationReport(
            1, (m.Finding(m.Dimension.HISTORY, m.Outcome.INDETERMINATE, m.Code.UNKNOWN),) * 65
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "COMPLETE"},
        {"order_scope": "api_all"},
        {"connection_client_id": 6},
        {"connection_client_id": 5.0},
        {"observed_ns": "PRIVATE-TIME"},
        {"observed_ns": -1},
        {"deadline_ns": 100},
    ],
)
def test_native_status_scope_and_time_cannot_support_positive(valid, changes):
    source = replace(valid.native.observation, **changes)
    assert_invalid(replace(valid, native=replace(valid.native, observation=source)))
