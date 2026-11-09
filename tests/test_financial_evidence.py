"""Synthetic reviewed claims; independent arithmetic and hostile capability traps."""

import copy
import hashlib
import http.client
import json
import socket
import sqlite3
from dataclasses import FrozenInstanceError, fields, is_dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from decimal import localcontext
from enum import Enum
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_evidence_bridge as bridge_fixture

from alphaforge.paper.coordination import _CoordinationCore
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.durable_execution import DurableExecutionCore
from alphaforge.paper.evidence_bridge import bridge_paper_observations, observation_fingerprint
from alphaforge.paper.fake_execution import FakeExecutionAdapter
from alphaforge.paper.fake_models import FakeCode, FakeError
from alphaforge.paper.financial_evidence import (
    FeeCategory,
    FeePolicy,
    FeeRule,
    FundsClaim,
    IndependentReview,
    ReviewedSource,
    bridge_with_financial_evidence,
    context_fingerprint,
    subject_fingerprint,
    validate_fees,
    validate_funds,
)
from alphaforge.paper.order_http import PaperOrderHTTPTransport
from alphaforge.paper.readiness import readiness_is_current
from alphaforge.paper.readiness_models import EvidenceKind
from alphaforge.paper.readiness_models import ReadinessCode as C
from alphaforge.paper.readiness_models import ReadinessOutcome as O
from alphaforge.verification import alpaca

NOW = datetime(2026, 11, 10, 16, tzinfo=UTC)
START = NOW - timedelta(seconds=2)


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("credentials, network, storage or execution reached")

    for obj, name in (
        (socket, "create_connection"),
        (socket.socket, "connect"),
        (socket.socket, "connect_ex"),
        (http.client, "HTTPSConnection"),
        (sqlite3, "connect"),
        (alpaca, "load_credentials"),
        (DurablePaperCore, "open"),
        (DurableExecutionCore, "open"),
        (FakeExecutionAdapter, "authorize"),
        (FakeExecutionAdapter, "dispatch"),
        (FakeExecutionAdapter, "set_kill_switch"),
        (PaperOrderHTTPTransport, "exchange"),
    ):
        monkeypatch.setattr(obj, name, forbidden)
    original = Path.open

    def guarded(path, *args, **kwargs):
        if path.name.startswith(".env"):
            forbidden()
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)


def oracle(value):
    """Separate test-side hash encoder; pins are not made by the production helpers."""
    if isinstance(value, Enum):
        return [type(value).__name__, value.value]
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is D:
        return ["decimal", str(value)]
    if type(value) is datetime:
        return ["datetime", value.astimezone(UTC).isoformat()]
    if type(value) is timedelta:
        return ["timedelta_microseconds", value // timedelta(microseconds=1)]
    if type(value) is tuple:
        return list(map(oracle, value))
    assert is_dataclass(value)
    return [type(value).__name__, {f.name: oracle(getattr(value, f.name)) for f in fields(value)}]


def digest(value):
    return hashlib.sha256(
        json.dumps(
            oracle(value),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("ascii")
    ).hexdigest()


def approval(subject, **changes):
    return IndependentReview(
        digest(("financial-subject-v1", subject)),
        "independent-reviewer",
        "synthetic-review-record",
        True,
        START,
        NOW + timedelta(seconds=60),
        **changes,
    )


@pytest.fixture
def case():
    request, inputs, policy = bridge_fixture.case.__wrapped__()
    account = bridge_paper_observations(
        request,
        inputs,
        policy,
        evaluated_at=NOW,
    ).evidence.account
    context = digest(("financial-context-v1", request, policy))
    source = ReviewedSource("policy-author", "synthetic-official-shape", "a" * 64, START, NOW)
    rules = tuple(
        FeeRule(
            c,
            D(".000003") if c is FeeCategory.CAT else D(0),
            D(0),
            D(0),
            "authored-applicability-and-rounding-evidence",
        )
        for c in FeeCategory
    )
    fees = FeePolicy(
        "v1",
        source,
        request.expected_account_id,
        context,
        policy.fee_policy_reference,
        START,
        NOW + timedelta(seconds=60),
        "alpaca-paper",
        "us_equity",
        "direct-retail",
        "standard",
        "USD",
        "daily_account_category_ceiling_cent",
        True,
        rules,
        D(".01"),
    )
    funds = FundsClaim(
        "v1",
        source,
        request.expected_account_id,
        context,
        digest(account),
        policy.funds_reference,
        NOW + timedelta(seconds=60),
        "independent_settlement_record",
        "USD",
        "settled_unlevered_available_cash",
        START,
        NOW,
        True,
        D(2000),
        *(D(0) for _ in range(8)),
    )
    return SimpleNamespace(
        request=request, inputs=inputs, policy=policy, account=account, fees=fees, funds=funds
    )


def fee(case, value=None, *, reviews=None, now=NOW):
    value = case.fees if value is None else value
    return validate_fees(
        case.request,
        case.policy,
        value,
        reviews=(approval(value),) if reviews is None else reviews,
        evaluated_at=now,
    )


def funds(case, value=None, *, reviews=None, account=None, now=NOW):
    value = case.funds if value is None else value
    return validate_funds(
        case.request,
        case.policy,
        value,
        case.account if account is None else account,
        reviews=(approval(value),) if reviews is None else reviews,
        evaluated_at=now,
    )


def integrated(case, *, fees=None, claim=None, reviews=None, now=NOW):
    p = case.fees if fees is None else fees
    c = case.funds if claim is None else claim
    return bridge_with_financial_evidence(
        case.request,
        case.inputs,
        case.policy,
        fee_policy=p,
        funds_claim=c,
        reviews=(approval(p), approval(c)) if reviews is None else reviews,
        evaluated_at=now,
    )


def test_exact_fee_bound_and_independent_hashes(case):
    r = fee(case)
    assert r.supported and r.evidence.total_upper_bound == D(".01")
    # Two shares * 0.000003 = 0.000006, rounded UP once => 0.01, never 0.00.
    assert r.evidence.total_upper_bound > D(".000006")
    assert context_fingerprint(case.request, case.policy) == case.fees.context_sha256
    assert subject_fingerprint(case.fees) == digest(("financial-subject-v1", case.fees))
    assert r.evidence.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert r.evidence.stamp.started_at == START and not r.trading_authorized


@pytest.mark.parametrize("category", list(FeeCategory))
def test_every_category_must_be_explicit(case, category):
    r = fee(
        case,
        replace(case.fees, rules=tuple(r for r in case.fees.rules if r.category is not category)),
    )
    assert not r.supported and any(f.code is C.INCOMPLETE for f in r.findings)
    assert not any(f.outcome is O.ERROR for f in r.findings)


@pytest.mark.parametrize("field", ["per_share", "per_dollar", "fixed", "rationale"])
def test_missing_rate_or_basis_is_incomplete_not_an_invented_zero(case, field):
    rules = (replace(case.fees.rules[0], **{field: None}), *case.fees.rules[1:])
    r = fee(case, replace(case.fees, rules=rules))
    assert not r.supported and any(f.code is C.MISSING for f in r.findings)
    assert not any(f.outcome is O.ERROR for f in r.findings)


@pytest.mark.parametrize(
    "field,value",
    [
        ("environment", "alpaca-live"),
        ("asset_class", "crypto"),
        ("account_program", "unknown"),
        ("routing", "elite"),
        ("currency", "EUR"),
        ("rounding", "nearest_cent"),
        ("reference", "different-policy"),
    ],
)
def test_unsupported_fee_contract(case, field, value):
    r = fee(case, replace(case.fees, **{field: value}))
    assert not r.supported and any(f.code is C.FEES for f in r.findings)


@pytest.mark.parametrize("value", [D(0), D(".02"), D(10), D(".001")])
def test_no_down_rounding_or_arbitrary_buffer(case, value):
    r = fee(case, replace(case.fees, total_upper_bound=value))
    assert not r.supported and any(f.outcome is O.ERROR for f in r.findings)


def test_budget_and_per_category_rounding(case):
    rules = tuple(replace(r, per_share=D(".250001")) for r in case.fees.rules)
    # Six categories, each ceil(2 * .250001) = .51 => 3.06, not ceil(3.000012).
    p = replace(case.fees, rules=rules, total_upper_bound=D("3.06"))
    r = fee(case, p)
    assert not r.supported and any(f.code is C.FEES for f in r.findings)
    req = replace(case.request, intent=replace(case.request.intent, fee_budget=D("3.06")))
    p = replace(p, context_sha256=context_fingerprint(req, case.policy))
    r = validate_fees(req, case.policy, p, reviews=(approval(p),), evaluated_at=NOW)
    assert r.supported and r.evidence.total_upper_bound == D("3.06")


@pytest.mark.parametrize(
    "bad", [D("NaN"), D("Infinity"), D("-1"), D("1e999999"), D("1e-999999"), 0.000003, True]
)
def test_invalid_decimal_coefficients_fail_closed(case, bad):
    p = replace(case.fees, rules=(replace(case.fees.rules[0], per_share=bad), *case.fees.rules[1:]))
    # Nonfinite fingerprints themselves cannot be approved by the type-preserving encoder.
    r = validate_fees(case.request, case.policy, p, evaluated_at=NOW)
    assert not r.supported and any(f.outcome is O.ERROR for f in r.findings)


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize(
    "change", ["none", "self", "rejected", "expired", "future", "forged", "duplicate"]
)
def test_review_must_be_separate_current_and_exact(case, which, change):
    subject = getattr(case, which)
    review = approval(subject)
    if change == "none":
        reviews = ()
    else:
        review = replace(
            review,
            **{
                "self": {"reviewer": subject.source.author},
                "rejected": {"approved": False},
                "expired": {"expires_at": NOW},
                "future": {"reviewed_at": NOW + timedelta(seconds=1)},
                "forged": {"subject_sha256": "f" * 64},
                "duplicate": {},
            }[change],
        )
        reviews = (review, review) if change == "duplicate" else (review,)
    r = (fee if which == "fees" else funds)(case, reviews=reviews)
    assert not r.supported and r.evidence is None


@pytest.mark.parametrize("which", ["fees", "funds"])
def test_edited_payload_cannot_reuse_review(case, which):
    subject = getattr(case, which)
    old_review = approval(subject)
    modified = replace(subject, version="forged-v2")
    r = (fee if which == "fees" else funds)(case, modified, reviews=(old_review,))
    assert not r.supported and any(f.code is C.PROVENANCE for f in r.findings)


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": NOW},
        {"context_sha256": "f" * 64},
        {"account_id": "00000000-0000-0000-0000-000000000099"},
    ],
)
def test_expiry_order_and_account_binding(case, which, changes):
    subject = replace(getattr(case, which), **changes)
    assert not (fee if which == "fees" else funds)(case, subject).supported


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize("field", ["reference", "sha256", "author"])
def test_missing_provenance_never_becomes_supported(case, which, field):
    subject = getattr(case, which)
    # Deliberately bypass constructor to exercise validation of already supplied objects.
    bad = copy.copy(subject.source)
    object.__setattr__(bad, field, None)
    subject = replace(subject, source=bad)
    assert not (fee if which == "fees" else funds)(case, subject).supported


def test_funds_source_is_a_net_claim_not_an_account_formula(case):
    r = funds(case)
    assert r.supported and r.evidence.spendable_cash == D(2000)
    assert r.evidence.stamp.kind is EvidenceKind.IMPORTED_UNVERIFIED
    smaller = replace(case.funds, spendable_cash=D("201.00"))
    assert funds(case, smaller).evidence.spendable_cash == D("201.00")


@pytest.mark.parametrize(
    "basis",
    [
        "cash",
        "buying_power",
        "non_marginable_buying_power",
        "initial_paper_balance",
        "operator_assertion",
        "empty_positions",
        "empty_open_orders",
    ],
)
def test_account_substitution_cannot_establish_settled_funds(case, basis):
    r = funds(case, replace(case.funds, basis=basis))
    assert not r.supported and any(f.code is C.PROVENANCE for f in r.findings)


@pytest.mark.parametrize("semantics", ["unsettled_cash", "margin_buying_power", "unknown"])
def test_unsettled_or_ambiguous_semantics_remain_missing(case, semantics):
    assert not funds(case, replace(case.funds, semantics=semantics)).supported


@pytest.mark.parametrize(
    "field",
    [
        "pending_transfer_in",
        "pending_transfer_out",
        "pending_adjustments",
        "order_obligations",
        "fee_liabilities",
        "other_liabilities",
        "local_reserved_cash",
        "local_reserved_fees",
    ],
)
@pytest.mark.parametrize("value", [None, D(".01"), D("-.01")])
def test_unknown_or_nonzero_obligations_never_net_or_disappear(case, field, value):
    r = funds(case, replace(case.funds, **{field: value}))
    assert not r.supported and r.evidence is None
    expected = O.INDETERMINATE if value is None else O.BLOCKED if value > 0 else O.ERROR
    assert any(f.outcome is expected for f in r.findings)


@pytest.mark.parametrize(
    "changes",
    [
        {"coverage_complete": None},
        {"coverage_complete": False},
        {"spendable_cash": None},
        {"currency": "EUR"},
        {"spendable_cash": D("2000.01")},
        {"as_of": NOW - timedelta(seconds=31)},
        {"covered_through": START - timedelta(seconds=1)},
        {"covered_through": NOW + timedelta(seconds=1)},
        {"account_capture_sha256": "0" * 64},
    ],
)
def test_funds_coverage_contradictions_and_staleness(case, changes):
    assert not funds(case, replace(case.funds, **changes)).supported


@pytest.mark.parametrize(
    "flag", ["trading_blocked", "account_blocked", "transfers_blocked", "trade_suspended_by_user"]
)
def test_account_restrictions_are_not_hidden_by_a_review(case, flag):
    obs = case.account.observation
    account = replace(
        case.account, observation=replace(obs, records=(replace(obs.records[0], **{flag: True}),))
    )
    claim = replace(case.funds, account_capture_sha256=digest(account))
    assert not funds(case, claim, account=account).supported


def test_changed_account_capture_cannot_reuse_old_claim(case):
    obs = case.account.observation
    account = replace(
        case.account, observation=replace(obs, records=(replace(obs.records[0], cash=D(1500)),))
    )
    assert not funds(case, account=account).supported


def test_reviewed_sources_remain_unverified_and_no_authority(case):
    before = copy.deepcopy(case)
    r = integrated(case)
    assert r.outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    assert r.readiness.evidence_kind is EvidenceKind.IMPORTED_UNVERIFIED
    assert not r.trading_authorized and case == before
    with pytest.raises(FakeError) as caught:
        _CoordinationCore._validate_plan(
            SimpleNamespace(),
            (case.request, r.evidence, case.policy),
            NOW,
        )
    assert caught.value.code is FakeCode.UNSUPPORTED
    for report in (fee(case), funds(case)):
        with pytest.raises(TypeError):
            bool(report)
        with pytest.raises(FrozenInstanceError):
            report.evidence = None


def test_missing_funds_cannot_be_ready_even_when_inputs_contain_a_legacy_claim(case):
    r = bridge_with_financial_evidence(
        case.request,
        case.inputs,
        case.policy,
        fee_policy=case.fees,
        reviews=(approval(case.fees),),
        evaluated_at=NOW,
    )
    assert r.evidence.funds is None and r.outcome is O.INDETERMINATE
    assert any(f.subject == "funds" and f.code is C.MISSING for f in r.readiness.findings)


@pytest.mark.parametrize("which", ["fees", "funds", "review"])
def test_expiry_is_carried_to_readiness_and_revalidated(case, which):
    end = NOW + timedelta(seconds=1)
    p, c = case.fees, case.funds
    if which == "fees":
        p = replace(p, expires_at=end)
    if which == "funds":
        c = replace(c, expires_at=end)
    reviews = (approval(p), approval(c))
    if which == "review":
        reviews = (replace(reviews[0], expires_at=end), reviews[1])
    r = integrated(case, fees=p, claim=c, reviews=reviews)
    assert r.outcome is O.READY_FOR_FUTURE_AUTHORIZATION and r.readiness.expires_at == end
    assert not readiness_is_current(
        r.readiness, case.request, r.evidence, case.policy, evaluated_at=end
    )
    later = integrated(case, fees=p, claim=c, reviews=reviews, now=end)
    assert later.outcome is O.BLOCKED


def test_decimal_context_and_fractional_rate_math_are_independent(case):
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.Emax = 2
        ctx.Emin = -2
        assert fee(case).evidence.total_upper_bound == D(".01")
        assert funds(case).evidence.spendable_cash == D(2000)


def test_public_output_has_no_values_and_hashes_do_not_authenticate(case):
    for result in (fee(case, reviews=()), funds(case, reviews=())):
        assert not result.supported
        output = result.to_json() + repr(result)
        for sensitive in (
            case.request.expected_account_id,
            "policy-author",
            "synthetic-official-shape",
            "2000",
            "a" * 64,
        ):
            assert sensitive not in output
    # A copied, caller-authored hash is explicitly insufficient without the trusted registry.
    assert not fee(case, reviews=()).supported
    assert not funds(case, reviews=()).supported


def test_supplied_existing_reservations_still_block_after_financial_validation(case):
    inputs = replace(case.inputs, local=replace(case.inputs.local, reserved_cash=D(1)))
    r = bridge_with_financial_evidence(
        case.request,
        inputs,
        case.policy,
        fee_policy=case.fees,
        funds_claim=case.funds,
        reviews=(approval(case.fees), approval(case.funds)),
        evaluated_at=NOW,
    )
    assert r.outcome is O.BLOCKED
    assert any(f.code is C.OVERLAP for f in r.readiness.findings)


def test_exact_201_cash_budget_no_double_deduction(case):
    claim = replace(case.funds, spendable_cash=D(201))
    assert integrated(case, claim=claim).outcome is O.READY_FOR_FUTURE_AUTHORIZATION
    claim = replace(claim, spendable_cash=D("200.99"))
    assert integrated(case, claim=claim).outcome is O.BLOCKED


def test_missing_and_known_blocking_facts_are_both_retained(case):
    claim = replace(case.funds, coverage_complete=None, pending_transfer_out=D(5))
    r = integrated(case, claim=claim)
    assert r.evidence.funds is None and r.outcome is O.BLOCKED
    assert {C.INCOMPLETE, C.ACTIVITY, C.MISSING} <= {f.code for f in r.readiness.findings}


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize(
    "changes",
    [
        {"order_type": "market"},
        {"time_in_force": "gtc"},
        {"extended_hours": True},
        {"order_class": "bracket"},
    ],
)
def test_scope_is_checked_even_when_review_is_current(case, which, changes):
    req = replace(case.request, **changes)
    subject = replace(getattr(case, which), context_sha256=context_fingerprint(req, case.policy))
    if which == "fees":
        r = validate_fees(req, case.policy, subject, reviews=(approval(subject),), evaluated_at=NOW)
    else:
        r = validate_funds(
            req, case.policy, subject, case.account, reviews=(approval(subject),), evaluated_at=NOW
        )
    assert not r.supported and any(f.code is C.ORDER for f in r.findings)


@pytest.mark.parametrize(
    "changes",
    [
        {"effective_at": NOW + timedelta(seconds=1)},
        {"total_upper_bound": None},
        {"categories_complete": None},
        {"categories_complete": False},
        {"rules": ()},
    ],
)
def test_unknown_contingent_applicability_or_future_policy_never_supported(case, changes):
    assert not fee(case, replace(case.fees, **changes)).supported


def test_duplicate_or_unknown_fee_categories_are_invalid(case):
    for rules in (
        (*case.fees.rules, case.fees.rules[0]),
        (replace(case.fees.rules[0], category="contingent-charge"), *case.fees.rules[1:]),
    ):
        r = fee(case, replace(case.fees, rules=rules))
        assert not r.supported and any(f.outcome is O.ERROR for f in r.findings)


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize("time", ["old", "future"])
def test_source_collection_time_cannot_be_fabricated_or_stale(case, which, time):
    subject = getattr(case, which)
    source = replace(
        subject.source,
        started_at=NOW + timedelta(seconds=1) if time == "future" else NOW - timedelta(seconds=31),
        completed_at=NOW + timedelta(seconds=1) if time == "future" else NOW,
    )
    subject = replace(subject, source=source)
    assert not (fee if which == "fees" else funds)(case, subject).supported


@pytest.mark.parametrize("which", ["fees", "funds"])
@pytest.mark.parametrize("change", ["policy", "quantity", "limit", "side"])
def test_changed_context_cannot_reuse_a_pinned_subject(case, which, change):
    request, policy = case.request, case.policy
    if change == "policy":
        policy = replace(policy, version="new-policy")
    else:
        intent = request.intent
        if change == "quantity":
            intent = replace(intent, request=replace(intent.request, quantity=3))
        elif change == "limit":
            intent = replace(intent, limit_price=D(101))
        else:
            intent = replace(
                intent, request=replace(intent.request, side=type(intent.request.side).SELL)
            )
        request = replace(request, intent=intent)
    subject = getattr(case, which)
    if which == "fees":
        r = validate_fees(request, policy, subject, reviews=(approval(subject),), evaluated_at=NOW)
    else:
        r = validate_funds(
            request, policy, subject, case.account, reviews=(approval(subject),), evaluated_at=NOW
        )
    assert not r.supported and any(f.code is C.CHANGED for f in r.findings)


def test_fees_missing_and_legacy_zero_claim_are_not_a_default(case):
    r = bridge_with_financial_evidence(
        case.request,
        case.inputs,
        case.policy,
        funds_claim=case.funds,
        reviews=(approval(case.funds),),
        evaluated_at=NOW,
    )
    assert r.outcome is O.INDETERMINATE and r.evidence.fees is None
    assert any(f.subject == "fees" and f.code is C.MISSING for f in r.readiness.findings)


def test_missing_or_malformed_account_never_establishes_funds(case):
    r = validate_funds(
        case.request,
        case.policy,
        case.funds,
        None,
        reviews=(approval(case.funds),),
        evaluated_at=NOW,
    )
    assert not r.supported
    malformed = bridge_with_financial_evidence(
        case.request,
        None,
        case.policy,
        evaluated_at=NOW,
    )
    assert malformed.outcome is O.ERROR and malformed.evidence is None


@pytest.mark.parametrize("complete", [None, False])
def test_account_capture_must_be_complete(case, complete):
    a = replace(case.account, complete=complete)
    c = replace(case.funds, account_capture_sha256=digest(a))
    assert not funds(case, c, account=a).supported


def test_positive_notional_rate_and_fixed_charge_have_exact_independent_total(case):
    # 200 * .00123456 + 2 * .000003 + .000001 = .246919 => .25.
    first = replace(
        case.fees.rules[0], per_share=D(".000003"), per_dollar=D(".00123456"), fixed=D(".000001")
    )
    rules = (first, *(replace(r, per_share=D(0)) for r in case.fees.rules[1:]))
    r = fee(case, replace(case.fees, rules=rules, total_upper_bound=D(".25")))
    assert r.supported and r.evidence.total_upper_bound == D(".25")


def test_legacy_evidence_codec_and_hashes_are_unchanged(case):
    from alphaforge.paper.codec import dumps, loads

    old = case.inputs.fees
    encoded = dumps(old)
    assert loads(encoded) == old
    assert {f.name for f in fields(old)} == {"total_upper_bound", "currency", "semantics", "stamp"}
    assert {f.name for f in fields(case.inputs.funds)} == {
        "account_id",
        "spendable_cash",
        "currency",
        "semantics",
        "stamp",
    }
    assert observation_fingerprint(case.inputs.remote) == case.inputs.source.artifact_sha256
