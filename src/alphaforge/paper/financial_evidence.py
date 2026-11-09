"""Offline review-bound fee/funds validation; no acquisition or execution authority."""

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from enum import StrEnum

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.evidence_bridge import (
    PaperEvidenceInputs,
    PaperEvidenceReport,
    bridge_paper_observations,
)
from alphaforge.paper.models import amount
from alphaforge.paper.readiness_models import (
    BrokerCapture,
    EvidenceKind,
    EvidenceStamp,
    FeeEvidence,
    FundsEvidence,
    ReadinessFinding,
    ReadinessPolicy,
    ReadinessRequest,
)
from alphaforge.paper.readiness_models import (
    ReadinessCode as C,
)
from alphaforge.paper.readiness_models import (
    ReadinessOutcome as O,
)
from alphaforge.paper.readonly_models import (
    SYMBOLS,
    AccountView,
    Endpoint,
    check,
    identity,
    text,
    utc_time,
)
from alphaforge.paper.reconciliation import _hash


class FeeCategory(StrEnum):
    COMMISSION = "commission"
    SEC = "sec"
    TAF = "taf"
    CAT = "cat"
    ROUTING = "routing"
    OTHER = "other"


@dataclass(frozen=True, repr=False)
class ReviewedSource:
    """Attributed source material, not a signature or broker authentication."""

    author: str
    reference: str
    sha256: str
    started_at: datetime
    completed_at: datetime

    def __post_init__(self):
        text(self.author)
        text(self.reference, maximum=512)
        check(type(self.sha256) is str and re.fullmatch(r"[0-9a-f]{64}", self.sha256))
        check(utc_time(self.started_at) <= utc_time(self.completed_at))


@dataclass(frozen=True, repr=False)
class IndependentReview:
    """Separately trusted review registry entry; never read from the subject payload.

    The caller must establish the reviewer's authority out of band. Anyone who
    controls this registry can fabricate approval. No authentic entries ship here.
    """

    subject_sha256: str
    reviewer: str
    reference: str
    approved: bool
    reviewed_at: datetime
    expires_at: datetime

    def __post_init__(self):
        check(
            type(self.subject_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", self.subject_sha256)
        )
        text(self.reviewer)
        text(self.reference, maximum=512)
        check(type(self.approved) is bool)
        check(utc_time(self.reviewed_at) < utc_time(self.expires_at))


@dataclass(frozen=True, repr=False)
class FeeRule:
    """Reviewed nonnegative affine upper bound, rounded once per category/day.

    Zero coefficients require a documented inapplicability rationale. OTHER is
    an explicit completeness assertion; it is not a discretionary safety buffer.
    Per-fill minima, rebates, tier changes and contingent routing are unsupported.
    """

    category: FeeCategory
    per_share: Decimal | None
    per_dollar: Decimal | None
    fixed: Decimal | None
    rationale: str | None


@dataclass(frozen=True, repr=False)
class FeePolicy:
    version: str
    source: ReviewedSource
    account_id: str
    context_sha256: str
    reference: str
    effective_at: datetime
    expires_at: datetime
    environment: str
    asset_class: str
    account_program: str
    routing: str
    currency: str
    rounding: str
    categories_complete: bool | None
    rules: tuple[FeeRule, ...]
    total_upper_bound: Decimal | None


@dataclass(frozen=True, repr=False)
class FundsClaim:
    """An independently reviewed net claim, never a settlement calculation.

    All obligation fields must be explicitly zero in this first-order profile.
    They are scope checks, never values to subtract from broker buying power.
    """

    version: str
    source: ReviewedSource
    account_id: str
    context_sha256: str
    account_capture_sha256: str
    reference: str
    expires_at: datetime
    basis: str
    currency: str
    semantics: str
    as_of: datetime
    covered_through: datetime
    coverage_complete: bool | None
    spendable_cash: Decimal | None
    pending_transfer_in: Decimal | None
    pending_transfer_out: Decimal | None
    pending_adjustments: Decimal | None
    order_obligations: Decimal | None
    fee_liabilities: Decimal | None
    other_liabilities: Decimal | None
    local_reserved_cash: Decimal | None
    local_reserved_fees: Decimal | None


@dataclass(frozen=True, repr=False)
class FinancialValidation:
    subject: str
    evidence: FeeEvidence | FundsEvidence | None
    subject_sha256: str | None
    context_sha256: str | None
    expires_at: datetime | None
    findings: tuple[ReadinessFinding, ...]

    @property
    def supported(self) -> bool:
        return self.evidence is not None and not self.findings

    @property
    def trading_authorized(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("financial validations are not authorization")

    def to_json(self) -> str:
        # No caller strings, amounts, account IDs, references or exception bodies.
        return json.dumps(
            {
                "supported_unverified": self.supported,
                "trading_authorized": False,
                "findings": sorted({f.code.value for f in self.findings}),
                "limitations": ["separately_trusted_review_registry", "not_broker_authentication"],
            },
            sort_keys=True,
        )


def context_fingerprint(request: ReadinessRequest, policy: ReadinessPolicy) -> str:
    check(type(request) is ReadinessRequest and type(policy) is ReadinessPolicy)
    request.__post_init__()
    policy.__post_init__()
    return _hash(("financial-context-v1", request, policy))


def subject_fingerprint(subject: FeePolicy | FundsClaim) -> str:
    check(type(subject) in (FeePolicy, FundsClaim))
    return _hash(("financial-subject-v1", subject))


def _review(subject, digest, reviews, now, add):
    check(type(reviews) is tuple)
    for review in reviews:
        check(type(review) is IndependentReview)
        review.__post_init__()
    check(len({r.subject_sha256 for r in reviews}) == len(reviews))
    matches = [r for r in reviews if r.subject_sha256 == digest]
    if not matches:
        add(O.INDETERMINATE, C.PROVENANCE)
        return None
    review = matches[0]
    if (
        not review.approved
        or review.reviewer == subject.source.author
        or not (review.reviewed_at <= now < review.expires_at)
    ):
        add(O.BLOCKED, C.PROVENANCE)
        return None
    return review


def _common(request, policy, subject, reviews, now, add):
    context = context_fingerprint(request, policy)
    text(subject.version)
    text(subject.reference, maximum=512)
    check(type(subject.source) is ReviewedSource)
    subject.source.__post_init__()
    identity(subject.account_id)
    digest = subject_fingerprint(subject)
    review = _review(subject, digest, reviews, now, add)
    if subject.account_id != request.expected_account_id:
        add(O.BLOCKED, C.IDENTITY)
    if subject.context_sha256 != context:
        add(O.BLOCKED, C.CHANGED)
    if (
        request.intent.request.symbol not in SYMBOLS
        or request.intent.request.side is not Side.BUY
        or (request.order_type, request.time_in_force, request.order_class, request.extended_hours)
        != ("limit", "day", "simple", False)
    ):
        add(O.BLOCKED, C.ORDER)
    check(subject.source.completed_at <= now)
    expiry = min(
        utc_time(subject.expires_at),
        subject.source.started_at + policy.limits.max_state_age,
        request.deadline,
        review.expires_at if review else subject.expires_at,
    )
    if now >= expiry:
        add(O.BLOCKED, C.STALE)
    return context, digest, review, expiry


def _stamp(subject, review, request, policy, provider):
    return EvidenceStamp(
        EvidenceKind.IMPORTED_UNVERIFIED,
        provider,
        subject.reference,
        subject.source.started_at,
        subject.source.completed_at,
        _hash((subject, review, context_fingerprint(request, policy))),
    )


@decimal_math
def validate_fees(
    request: ReadinessRequest,
    policy: ReadinessPolicy,
    fee_policy: FeePolicy | None,
    *,
    reviews: tuple[IndependentReview, ...] = (),
    evaluated_at: datetime,
) -> FinancialValidation:
    findings = []
    evidence = context = digest = expiry = None

    def add(outcome, code):
        findings.append(ReadinessFinding("fees", outcome, code))

    try:
        now = utc_time(evaluated_at)
        context = context_fingerprint(request, policy)
        if fee_policy is None:
            add(O.INDETERMINATE, C.MISSING)
        else:
            check(type(fee_policy) is FeePolicy)
            p = fee_policy
            context, digest, review, expiry = _common(request, policy, p, reviews, now, add)
            check(utc_time(p.effective_at) < utc_time(p.expires_at))
            if now < p.effective_at:
                add(O.BLOCKED, C.STALE)
            if p.reference != policy.fee_policy_reference or (
                p.environment,
                p.asset_class,
                p.account_program,
                p.routing,
                p.currency,
                p.rounding,
            ) != (
                "alpaca-paper",
                "us_equity",
                "direct-retail",
                "standard",
                "USD",
                "daily_account_category_ceiling_cent",
            ):
                add(O.BLOCKED, C.FEES)
            check(p.categories_complete is None or type(p.categories_complete) is bool)
            if p.categories_complete is not True:
                add(O.INDETERMINATE, C.INCOMPLETE)
            check(type(p.rules) is tuple)
            check(all(type(r) is FeeRule and type(r.category) is FeeCategory for r in p.rules))
            check(len({r.category for r in p.rules}) == len(p.rules))
            if {r.category for r in p.rules} != set(FeeCategory):
                add(O.INDETERMINATE, C.INCOMPLETE)
            total = Decimal(0)
            calculable = {r.category for r in p.rules} == set(FeeCategory)
            for rule in p.rules:
                if any(
                    v is None for v in (rule.per_share, rule.per_dollar, rule.fixed, rule.rationale)
                ):
                    add(O.INDETERMINATE, C.MISSING)
                    calculable = False
                    continue
                text(rule.rationale, maximum=512)
                for value in (rule.per_share, rule.per_dollar, rule.fixed):
                    amount(value)
                raw = (
                    rule.per_share * request.intent.request.quantity
                    + rule.per_dollar * request.intent.limit_price * request.intent.request.quantity
                    + rule.fixed
                )
                total += raw.quantize(Decimal(".01"), rounding=ROUND_CEILING)
            amount(total, tick="cent")
            if p.total_upper_bound is None:
                add(O.INDETERMINATE, C.MISSING)
            else:
                amount(p.total_upper_bound, tick="cent")
                # No unexplained buffer, down-rounding, or unrelated accrued-fee input.
                if calculable:
                    check(total == p.total_upper_bound)
                if p.total_upper_bound > request.intent.fee_budget:
                    add(O.BLOCKED, C.FEES)
            if not findings:
                evidence = FeeEvidence(
                    total,
                    "USD",
                    "nonnegative_total_charge_upper_bound",
                    _stamp(p, review, request, policy, "approved-fee-policy"),
                )
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError):
        add(O.ERROR, C.INVALID)
    return FinancialValidation(
        "fees",
        evidence,
        digest,
        context,
        expiry,
        tuple(sorted(set(findings), key=lambda f: (f.outcome.value, f.code.value))),
    )


@decimal_math
def validate_funds(
    request: ReadinessRequest,
    policy: ReadinessPolicy,
    claim: FundsClaim | None,
    account: BrokerCapture | None,
    *,
    reviews: tuple[IndependentReview, ...] = (),
    evaluated_at: datetime,
) -> FinancialValidation:
    findings = []
    evidence = context = digest = expiry = None

    def add(outcome, code):
        findings.append(ReadinessFinding("funds", outcome, code))

    try:
        now = utc_time(evaluated_at)
        context = context_fingerprint(request, policy)
        if claim is None:
            add(O.INDETERMINATE, C.MISSING)
        else:
            check(type(claim) is FundsClaim)
            p = claim
            context, digest, review, expiry = _common(request, policy, p, reviews, now, add)
            if p.reference != policy.funds_reference or p.currency != "USD":
                add(O.BLOCKED, C.PROVENANCE)
            if (
                p.basis != "independent_settlement_record"
                or p.semantics != "settled_unlevered_available_cash"
            ):
                add(O.INDETERMINATE, C.PROVENANCE)
            check(p.coverage_complete is None or type(p.coverage_complete) is bool)
            if p.coverage_complete is not True:
                add(O.INDETERMINATE, C.INCOMPLETE)
            for value in (
                p.pending_transfer_in,
                p.pending_transfer_out,
                p.pending_adjustments,
                p.order_obligations,
                p.fee_liabilities,
                p.other_liabilities,
                p.local_reserved_cash,
                p.local_reserved_fees,
            ):
                if value is None:
                    add(O.INDETERMINATE, C.MISSING)
                else:
                    amount(value)
                    if value != 0:
                        add(O.BLOCKED, C.ACTIVITY)
            if p.spendable_cash is None:
                add(O.INDETERMINATE, C.MISSING)
            else:
                amount(p.spendable_cash)
            if account is None:
                add(O.INDETERMINATE, C.MISSING)
            else:
                check(type(account) is BrokerCapture)
                account.__post_init__()
                obs, stamp = account.observation, account.stamp
                check(obs.endpoint is Endpoint.ACCOUNT and obs.query is None)
                check(len(obs.records) == 1 and type(obs.records[0]) is AccountView)
                value = obs.records[0]
                value.__post_init__()
                check(obs.started_at <= value.retrieved_at <= obs.completed_at <= now)
                check(p.account_capture_sha256 == _hash(account))
                if (
                    obs.account_id != request.expected_account_id
                    or value.account_id != obs.account_id
                ):
                    add(O.BLOCKED, C.IDENTITY)
                if account.complete is not True or stamp is None:
                    add(O.INDETERMINATE, C.INCOMPLETE)
                else:
                    check(
                        (stamp.started_at, stamp.completed_at) == (obs.started_at, obs.completed_at)
                    )
                    if (
                        stamp.kind is not EvidenceKind.IMPORTED_UNVERIFIED
                        or stamp.provider != "alpaca-paper"
                        or stamp.reference != "https://paper-api.alpaca.markets/v2/account"
                        or stamp.artifact_sha256 is None
                    ):
                        add(O.INDETERMINATE, C.PROVENANCE)
                if value.restricted or value.transfers_blocked:
                    add(O.BLOCKED, C.RESTRICTED)
                if p.spendable_cash is not None and p.spendable_cash > value.cash:
                    add(O.ERROR, C.INVALID)
                check(
                    utc_time(p.as_of)
                    <= obs.started_at
                    <= obs.completed_at
                    <= utc_time(p.covered_through)
                    <= p.source.completed_at
                )
                expiry = min(
                    expiry,
                    obs.started_at + policy.limits.max_state_age,
                    p.as_of + policy.limits.max_state_age,
                )
                if now >= expiry:
                    add(O.BLOCKED, C.STALE)
            if not findings:
                evidence = FundsEvidence(
                    p.account_id,
                    p.spendable_cash,
                    "USD",
                    "settled_unlevered_available_cash",
                    _stamp(p, review, request, policy, "reviewed-cash-evidence"),
                )
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError):
        add(O.ERROR, C.INVALID)
    return FinancialValidation(
        "funds",
        evidence,
        digest,
        context,
        expiry,
        tuple(sorted(set(findings), key=lambda f: (f.outcome.value, f.code.value))),
    )


def bridge_with_financial_evidence(
    request: ReadinessRequest,
    inputs: PaperEvidenceInputs,
    policy: ReadinessPolicy,
    *,
    fee_policy: FeePolicy | None = None,
    funds_claim: FundsClaim | None = None,
    reviews: tuple[IndependentReview, ...] = (),
    evaluated_at: datetime,
) -> PaperEvidenceReport:
    """Revalidate every time; cap readiness expiry without changing legacy schemas.

    Bare projections lack policy expiry/scope fields: callers must use this entry
    point for E4A evidence. Public records, review labels and hashes are not a
    capability boundary. No review registry is loaded or authenticated here.
    """
    if type(inputs) is not PaperEvidenceInputs:
        return bridge_paper_observations(request, inputs, policy, evaluated_at=evaluated_at)
    base = bridge_paper_observations(
        request,
        replace(inputs, fees=None, funds=None),
        policy,
        evaluated_at=evaluated_at,
    )
    fees = validate_fees(request, policy, fee_policy, reviews=reviews, evaluated_at=evaluated_at)
    funds = validate_funds(
        request,
        policy,
        funds_claim,
        base.evidence.account if base.evidence else None,
        reviews=reviews,
        evaluated_at=evaluated_at,
    )
    mapped = replace(inputs, fees=fees.evidence, funds=funds.evidence)
    report = bridge_paper_observations(request, mapped, policy, evaluated_at=evaluated_at)
    findings = tuple(
        sorted(
            set((*report.readiness.findings, *fees.findings, *funds.findings)),
            key=lambda f: (f.subject, f.outcome.value, f.code.value),
        )
    )
    expirations = [v for v in (report.readiness.expires_at, fees.expires_at, funds.expires_at) if v]
    return replace(
        report,
        readiness=replace(
            report.readiness,
            findings=findings,
            expires_at=min(expirations) if expirations else None,
        ),
    )
