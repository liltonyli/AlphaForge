"""Synthetic, non-authorizing U6 Paper order-terms compatibility checks."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D

import pytest
import test_evidence_bridge as bridge_case
import test_readiness as base

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.evidence_bridge import (
    bridge_paper_observations,
    paper_evidence_is_current,
)
from alphaforge.paper.order_http_models import OrderHTTPError, PaperOrder
from alphaforge.paper.readiness import (
    ORDER_TERMS_RULE_REFERENCE,
    ORDER_TERMS_RULE_VERSION,
    ORDER_TERMS_SOURCE_SHA256,
    assess_readiness,
    order_terms_context_sha256,
    readiness_is_current,
)
from alphaforge.paper.readiness_models import (
    EvidenceKind,
    EvidenceStamp,
    OrderTermsEvidence,
)
from alphaforge.paper.readiness_models import (
    ReadinessCode as C,
)
from alphaforge.paper.readiness_models import (
    ReadinessOutcome as O,
)
from alphaforge.paper.readonly_models import ReadOnlyError


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    bridge_case.isolation.__wrapped__(monkeypatch)


def terms(request, policy, *, kind=EvidenceKind.SYNTHETIC):
    return OrderTermsEvidence(
        1,
        request.expected_account_id,
        base.ASSET,
        "synthetic-u6-order",
        request.intent.request.symbol,
        order_terms_context_sha256(request, policy),
        base.PAPER,
        "us_equity",
        "USD",
        False,
        False,
        ORDER_TERMS_RULE_VERSION,
        base.END,
        base.END + timedelta(seconds=20),
        EvidenceStamp(
            kind,
            "alpaca-trading-docs",
            ORDER_TERMS_RULE_REFERENCE,
            base.START,
            base.END,
            ORDER_TERMS_SOURCE_SHA256,
        ),
    )


def assessed(request, evidence, policy, claim, *, at=base.NOW):
    return assess_readiness(request, evidence, policy, evaluated_at=at, order_terms=claim)


def has(report, subject, outcome, code):
    return any(
        finding.subject == subject and finding.outcome is outcome and finding.code is code
        for finding in report.findings
    )


def test_valid_scoped_terms_are_diagnostic_and_do_not_change_asset_fields():
    request, evidence, policy = base.inputs.__wrapped__()
    asset = replace(evidence.asset, currency=None, price_increment=None)
    evidence = replace(evidence, asset=asset)
    claim = terms(request, policy)
    report = assessed(request, evidence, policy, claim)
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert not has(report, "asset", O.INDETERMINATE, C.MISSING)
    assert has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ASSET_TERMS_UNOBSERVED)
    assert has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)
    assert evidence.asset.currency is None and evidence.asset.price_increment is None
    assert not report.trading_authorized
    assert assessed(request, evidence, policy, None).outcome is O.INDETERMINATE


def test_u6_missing_asset_terms_without_supplement_remain_indeterminate():
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(evidence, asset=replace(evidence.asset, currency=None, price_increment=None))
    report = assessed(request, evidence, policy, None)
    assert report.outcome is O.INDETERMINATE
    assert has(report, "asset", O.INDETERMINATE, C.MISSING)


def test_u6_valid_supplement_removes_only_order_level_missing_finding():
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(evidence, asset=replace(evidence.asset, currency=None, price_increment=None))
    report = assessed(request, evidence, policy, terms(request, policy))
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert not has(report, "asset", O.INDETERMINATE, C.MISSING)
    assert has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)
    assert not report.trading_authorized


@pytest.mark.parametrize("missing_field", ["currency", "price_increment"])
def test_u6_each_missing_order_level_asset_field_can_be_scoped(missing_field):
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(evidence, asset=replace(evidence.asset, **{missing_field: None}))
    without = assessed(request, evidence, policy, None)
    with_terms = assessed(request, evidence, policy, terms(request, policy))
    assert without.outcome is O.INDETERMINATE
    assert has(without, "asset", O.INDETERMINATE, C.MISSING)
    assert with_terms.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert not has(with_terms, "asset", O.INDETERMINATE, C.MISSING)
    assert has(
        with_terms,
        "order_terms",
        O.READY_FOR_FUTURE_AUTHORIZATION,
        C.ASSET_TERMS_UNOBSERVED,
    )
    assert getattr(evidence.asset, missing_field) is None


def test_u6_supplement_does_not_populate_raw_asset_attributes():
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(evidence, asset=replace(evidence.asset, currency=None, price_increment=None))
    report = assessed(request, evidence, policy, terms(request, policy))
    assert evidence.asset.currency is None and evidence.asset.price_increment is None
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert report.trading_authorized is False


def test_u6_missing_currency_does_not_hide_conflicting_known_asset_increment():
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(
        evidence,
        asset=replace(evidence.asset, currency=None, price_increment=D("0.03")),
    )
    report = assessed(request, evidence, policy, terms(request, policy))
    assert report.outcome is O.BLOCKED
    assert has(report, "asset", O.BLOCKED, C.ORDER)
    assert has(report, "order_terms", O.BLOCKED, C.RESTRICTED)
    assert has(report, "asset", O.INDETERMINATE, C.MISSING)
    assert not has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)


@pytest.mark.parametrize(
    "contract",
    [
        {"order_type": "market"},
        {"time_in_force": "gtc"},
        {"order_class": "bracket"},
        {"extended_hours": True},
    ],
)
def test_u6_unsupported_order_contract_never_gets_positive_terms(contract):
    request, evidence, policy = base.inputs.__wrapped__()
    request = replace(request, **contract)
    report = assessed(request, evidence, policy, terms(request, policy))
    assert report.outcome is O.BLOCKED
    assert not has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)


@pytest.mark.parametrize(
    "change",
    [
        {"expires_at": base.NOW},
        {"account_id": base.OTHER},
        {"context_sha256": "f" * 64},
    ],
)
def test_u6_invalid_supplement_cannot_resolve_missing_order_terms(change):
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(evidence, asset=replace(evidence.asset, currency=None, price_increment=None))
    report = assessed(request, evidence, policy, replace(terms(request, policy), **change))
    assert report.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION
    assert has(report, "asset", O.INDETERMINATE, C.MISSING)
    assert not has(
        report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ASSET_TERMS_UNOBSERVED
    )


def test_u6_missing_unrelated_funds_still_blocks_full_readiness():
    request, evidence, policy = base.inputs.__wrapped__()
    evidence = replace(
        evidence,
        asset=replace(evidence.asset, currency=None, price_increment=None),
        funds=None,
    )
    report = assessed(request, evidence, policy, terms(request, policy))
    assert report.outcome is O.INDETERMINATE
    assert has(report, "funds", O.INDETERMINATE, C.MISSING)
    assert has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)
    assert not report.trading_authorized


def test_u6_wrong_account_context_and_unsupported_symbol_have_no_positive_terms():
    request, evidence, policy = base.inputs.__wrapped__()
    restricted = replace(policy, limits=replace(policy.limits, allowed_symbols=("QQQ",)))
    report = assessed(request, evidence, restricted, terms(request, restricted))
    assert report.outcome is O.BLOCKED
    assert not has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)
    wrong_account = replace(
        evidence,
        account=replace(
            evidence.account,
            observation=replace(evidence.account.observation, account_id=base.OTHER),
        ),
    )
    report = assessed(request, wrong_account, policy, terms(request, policy))
    assert report.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION
    assert not has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)


def test_complete_synthetic_legacy_readiness_remains_informational():
    request, evidence, policy = base.inputs.__wrapped__()
    claim = terms(request, policy)
    report = assessed(request, evidence, policy, claim)
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS)
    assert not report.trading_authorized
    assert readiness_is_current(
        report, request, evidence, policy, evaluated_at=base.NOW, order_terms=claim
    )
    assert not readiness_is_current(report, request, evidence, policy, evaluated_at=base.NOW)


def test_order_terms_diagnostic_cannot_skip_existing_risk_projection():
    request, evidence, policy = base.inputs.__wrapped__()
    limits = replace(policy.limits, max_order_notional=D("100"))
    restricted_policy = replace(policy, limits=limits)
    report = assessed(request, evidence, restricted_policy, terms(request, restricted_policy))
    assert report.outcome is O.BLOCKED
    assert has(report, "risk", O.BLOCKED, C.RISK)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"account_id": base.OTHER}, C.IDENTITY),
        ({"symbol": "QQQ"}, C.IDENTITY),
        ({"asset_id": base.OTHER}, C.IDENTITY),
        ({"origin": "https://api.alpaca.markets"}, C.ORDER),
        ({"product": "crypto"}, C.ORDER),
        ({"currency": "EUR"}, C.ORDER),
        ({"lct_enabled": True}, C.ORDER),
        ({"fx_conversion": True}, C.ORDER),
        ({"rule_version": "old-rule"}, C.PROVENANCE),
        ({"context_sha256": "f" * 64}, C.PROVENANCE),
        ({"applicable_from": base.END - timedelta(seconds=1)}, C.PROVENANCE),
        ({"expires_at": base.END + timedelta(seconds=31)}, C.PROVENANCE),
    ],
)
def test_wrong_scope_rule_or_binding_is_rejected(change, code):
    request, evidence, policy = base.inputs.__wrapped__()
    report = assessed(request, evidence, policy, replace(terms(request, policy), **change))
    assert report.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION
    assert has(report, "order_terms", O.BLOCKED, code)


@pytest.mark.parametrize("field", ["provider", "reference", "artifact_sha256"])
def test_caller_source_labels_and_digest_cannot_change_pinned_rule(field):
    request, evidence, policy = base.inputs.__wrapped__()
    claim = terms(request, policy)
    value = "f" * 64 if field == "artifact_sha256" else "forged-source"
    claim = replace(claim, stamp=replace(claim.stamp, **{field: value}))
    report = assessed(request, evidence, policy, claim)
    assert report.outcome is O.BLOCKED
    assert has(report, "order_terms", O.BLOCKED, C.PROVENANCE)


def test_expiry_and_effective_boundaries_fail_closed():
    request, evidence, policy = base.inputs.__wrapped__()
    claim = terms(request, policy)
    assert assessed(request, evidence, policy, claim, at=base.END).outcome is not O.ERROR
    report = assessed(request, evidence, policy, claim, at=claim.expires_at)
    assert report.outcome is O.BLOCKED
    assert has(report, "order_terms", O.BLOCKED, C.STALE)
    assert not readiness_is_current(
        assessed(request, evidence, policy, claim),
        request,
        evidence,
        policy,
        evaluated_at=claim.expires_at,
        order_terms=claim,
    )
    assert not readiness_is_current(
        assessed(request, evidence, policy, claim),
        request,
        evidence,
        policy,
        evaluated_at=base.NOW,
        order_terms=replace(
            claim,
            stamp=replace(claim.stamp, completed_at=base.END - timedelta(microseconds=1)),
        ),
    )


@pytest.mark.parametrize(
    ("price", "supported"),
    [
        ("1", True),
        ("1.00", True),
        ("1.01", True),
        ("1.001", False),
        ("0.9999", True),
        ("0.99999", False),
        ("0.0001", True),
        ("0.00001", False),
    ],
)
def test_exact_price_grid_reuses_paper_order_validator(price, supported):
    request, evidence, policy = base.inputs.__wrapped__()
    intent = replace(request.intent, limit_price=D(price))
    request = replace(request, intent=intent)
    if intent.limit_price < 1:
        evidence = replace(evidence, asset=replace(evidence.asset, price_increment=D(".0001")))
    claim = terms(request, policy)
    report = assessed(request, evidence, policy, claim)
    assert has(report, "order_terms", O.READY_FOR_FUTURE_AUTHORIZATION, C.ORDER_TERMS) is supported
    if not supported:
        assert has(report, "order_terms", O.BLOCKED, C.ORDER)
    if supported:
        PaperOrder(request.expected_account_id, claim.asset_id, claim.client_order_id, intent)
    else:
        with pytest.raises(OrderHTTPError):
            PaperOrder(request.expected_account_id, claim.asset_id, claim.client_order_id, intent)


@pytest.mark.parametrize("price", ["1.000", "1.010", "0.99990", "0.50000"])
def test_paper_terms_reject_excess_decimal_places_even_with_trailing_zero(price):
    request, evidence, policy = base.inputs.__wrapped__()
    request = replace(request, intent=replace(request.intent, limit_price=D(price)))
    claim = terms(request, policy)
    report = assessed(request, evidence, policy, claim)
    assert has(report, "order_terms", O.BLOCKED, C.ORDER)


def test_invalid_decimal_and_type_confusion_remain_rejected():
    request, evidence, policy = base.inputs.__wrapped__()
    for price in (D("NaN"), D("Infinity"), D("-1")):
        with pytest.raises(ValueError):
            replace(request.intent, limit_price=price)
    for change in (
        {"version": True},
        {"version": 2},
        {"lct_enabled": 0},
        {"expires_at": "later"},
    ):
        with pytest.raises((ReadOnlyError, TypeError)):
            replace(terms(request, policy), **change)
    assert (
        assessed(request, evidence, policy, terms(request, policy)).outcome
        is O.READY_FOR_FUTURE_AUTHORIZATION
    )


def test_replay_modified_context_and_known_asset_conflicts_fail():
    request, evidence, policy = base.inputs.__wrapped__()
    claim = terms(request, policy)
    changed_request = replace(request, intent=replace(request.intent, limit_price=D("101")))
    changed_policy = replace(policy, version="v2")
    for other_request, other_policy in (
        (changed_request, policy),
        (request, changed_policy),
        (replace(request, expected_account_id=base.OTHER), policy),
    ):
        report = assessed(other_request, evidence, other_policy, claim)
        assert report.outcome is not O.READY_FOR_FUTURE_AUTHORIZATION
        assert has(report, "order_terms", O.BLOCKED, C.PROVENANCE)
    for change in (
        {"currency": "EUR"},
        {"price_increment": D(".005")},
        {"asset_class": "crypto"},
        {"status": "inactive"},
        {"tradable": False},
        {"symbol": "QQQ"},
    ):
        altered = replace(evidence, asset=replace(evidence.asset, **change))
        report = assessed(request, altered, policy, claim)
        assert report.outcome is (O.ERROR if "symbol" in change else O.BLOCKED)
        assert has(report, "order_terms", O.BLOCKED, C.RESTRICTED)


def test_bridge_consumes_same_claim_but_never_authenticates_it():
    request, inputs, policy = bridge_case.case.__wrapped__()
    claim = terms(request, policy, kind=EvidenceKind.IMPORTED_UNVERIFIED)
    report = bridge_paper_observations(
        request, inputs, policy, evaluated_at=base.NOW, order_terms=claim
    )
    assert report.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert report.readiness.evidence_kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert not report.trading_authorized
    assert not report.approval_authenticated and not report.funds_source_authenticated
    assert paper_evidence_is_current(
        report, request, inputs, policy, evaluated_at=base.NOW, order_terms=claim
    )
    assert not paper_evidence_is_current(report, request, inputs, policy, evaluated_at=base.NOW)


def test_bridge_applies_scoped_terms_without_rewriting_raw_asset():
    request, inputs, policy = bridge_case.case.__wrapped__()
    inputs = replace(inputs, asset=replace(inputs.asset, currency=None, price_increment=None))
    without = bridge_paper_observations(request, inputs, policy, evaluated_at=base.NOW)
    with_terms = bridge_paper_observations(
        request,
        inputs,
        policy,
        evaluated_at=base.NOW,
        order_terms=terms(request, policy, kind=EvidenceKind.IMPORTED_UNVERIFIED),
    )
    assert without.outcome is O.INDETERMINATE
    assert with_terms.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert with_terms.evidence.asset.currency is None
    assert with_terms.evidence.asset.price_increment is None
    assert has(
        with_terms.readiness,
        "order_terms",
        O.READY_FOR_FUTURE_AUTHORIZATION,
        C.ASSET_TERMS_UNOBSERVED,
    )
    assert not with_terms.trading_authorized
    assert with_terms.readiness.evidence_kind is EvidenceKind.IMPORTED_UNVERIFIED


def test_scoped_terms_do_not_relax_sip_or_session_gates():
    request, evidence, policy = base.inputs.__wrapped__()
    claim = terms(request, policy)
    iex = replace(evidence, quotation=replace(evidence.quotation, feed="iex"))
    assert assessed(request, iex, policy, claim).outcome is O.BLOCKED
    closed = replace(evidence, session=replace(evidence.session, market_open=False))
    assert assessed(request, closed, policy, claim).outcome is O.BLOCKED


def test_report_currentness_rejects_changed_terms_and_missing_claim():
    request, evidence, policy = base.inputs.__wrapped__()
    claim = terms(request, policy)
    report = assessed(request, evidence, policy, claim)
    assert not readiness_is_current(
        report, request, evidence, policy, evaluated_at=base.NOW, order_terms=None
    )
    changed = replace(claim, client_order_id="different-synthetic-order")
    assert not readiness_is_current(
        report, request, evidence, policy, evaluated_at=base.NOW, order_terms=changed
    )


def test_legacy_codec_and_report_shape_unchanged():
    request, evidence, policy = base.inputs.__wrapped__()
    legacy = assessed(request, evidence, policy, None)
    assert loads(dumps(evidence)) == evidence
    assert loads(dumps(legacy)) == legacy
    assert loads(dumps(terms(request, policy))) == terms(request, policy)
    assert legacy == assess_readiness(request, evidence, policy, evaluated_at=base.NOW)
