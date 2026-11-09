"""Contract B: Paper simulated arithmetic, isolated from settled-funds Contract A."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import (
    FeePolicy,
    IndependentReview,
    ReviewedSource,
    validate_fees,
)
from alphaforge.paper.local_inventory import InventoryExpectation
from alphaforge.paper.models import PaperError, Quote, amount, identifier
from alphaforge.paper.readiness_models import (
    BrokerCapture,
    LocalReadinessEvidence,
    QuotationEvidence,
    ReadinessOutcome,
    ReadinessPolicy,
    ReadinessRequest,
)
from alphaforge.paper.readonly_models import Endpoint, OrderSelection, check, identity, utc_time
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.risk import check_projection

SEMANTICS = "paper_simulated_spending_cap_v1"
ACTIVITY_COVERAGE = "paper_activity_liability_coverage_v1"
ORIGIN = "https://paper-api.alpaca.markets"


@dataclass(frozen=True, repr=False)
class PaperSpendingPolicy:
    """All authority/source/registration fields are explicitly unverified claims."""

    version: str
    semantics: str
    environment: str
    account_id: str
    currency: str
    explicit_budget: Decimal
    risk_policy: ReadinessPolicy
    request_sha256: str
    fee_policy_version: str
    fee_policy_sha256: str
    inventory: InventoryExpectation
    local_evidence_sha256: str
    source: ReviewedSource
    effective_at: datetime
    expires_at: datetime
    revoked: bool


@dataclass(frozen=True, repr=False)
class PaperActivityCoverage:
    """Explicit coverage assertions, never authenticated activity or settlement.

    Amounts are gross pending obligations, not signed/net adjustments. Fees here
    are existing liabilities; prospective candidate fees remain FeePolicy's job.
    Empty holdings/orders and balances cannot manufacture any of these fields.
    """

    schema_version: int
    semantics: str
    account_id: str
    environment: str
    currency: str
    policy_sha256: str
    account_capture_sha256: str
    source: ReviewedSource | None
    covered_from: datetime
    covered_through: datetime
    expires_at: datetime
    complete: bool | None
    unresolved_activity: bool | None
    pending_transfer_in: Decimal | None
    pending_transfer_out: Decimal | None
    pending_adjustments: Decimal | None
    order_obligations: Decimal | None
    fee_liabilities: Decimal | None
    other_liabilities: Decimal | None
    revoked: bool


@dataclass(frozen=True, repr=False)
class PaperSpendingInputs:
    policy_sha256: str
    inventory: InventoryExpectation | None
    account: BrokerCapture | None
    orders: BrokerCapture | None
    positions: BrokerCapture | None
    local: LocalReadinessEvidence | None
    quotation: QuotationEvidence | None
    coverage: PaperActivityCoverage | None = None


@dataclass(frozen=True)
class SpendingFinding:
    subject: str
    outcome: O
    code: C


@dataclass(frozen=True, repr=False)
class PaperSpendingReport:
    schema_version: int
    semantics: str
    evaluated_at: datetime | None
    expires_at: datetime | None
    input_sha256: str | None
    headroom: Decimal | None
    modeled_fees: Decimal | None
    candidate_reservation: Decimal | None
    findings: tuple[SpendingFinding, ...]

    @property
    def outcome(self) -> O:
        for outcome in (O.INVALID, O.BLOCKED, O.INDETERMINATE):
            if any(f.outcome is outcome for f in self.findings):
                return outcome
        if any(
            v is None
            for v in (
                self.evaluated_at,
                self.expires_at,
                self.input_sha256,
                self.headroom,
                self.modeled_fees,
                self.candidate_reservation,
            )
        ):
            return O.INDETERMINATE
        return O.CONSISTENT_UNVERIFIED

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def approved(self) -> bool:
        return False

    @property
    def execution_ready(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    def __bool__(self):
        raise TypeError("simulated spending reports are not permits")

    def to_json(self) -> str:
        """Public diagnostics omit account, database, amounts and caller strings."""
        try:
            validate_contract(self, PaperSpendingReport)
            check(self.schema_version == 1 and self.semantics == SEMANTICS)
            check(
                all(
                    f.subject
                    in {
                        "assessment",
                        "policy",
                        "request",
                        "local",
                        "account",
                        "orders",
                        "positions",
                        "quotation",
                        "collection",
                        "fees",
                        "budget",
                        "risk",
                        "coverage",
                    }
                    for f in self.findings
                )
            )
            outcome = self.outcome.value
            findings = [
                {"subject": f.subject, "outcome": f.outcome.value, "code": f.code.value}
                for f in self.findings
            ]
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
            outcome, findings = O.INVALID.value, []
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcome": outcome,
                "authenticated": False,
                "approved": False,
                "execution_ready": False,
                "trading_authorized": False,
                "settled_funds_proven": False,
                "findings": findings,
            },
            sort_keys=True,
        )


def spending_policy_fingerprint(policy: PaperSpendingPolicy) -> str:
    validate_contract(policy, PaperSpendingPolicy)
    return _hash((SEMANTICS, policy))


def _activity_coverage(
    inputs: PaperSpendingInputs,
    policy: PaperSpendingPolicy,
    now: datetime,
    add: Callable[[str, O, C], None],
) -> datetime | None:
    """Check independent coverage facts without deriving them from inventory."""
    c = inputs.coverage
    if c is None:
        add("coverage", O.INDETERMINATE, C.MISSING)
        return None
    identity(c.account_id)
    if c.schema_version != 1 or c.semantics != ACTIVITY_COVERAGE:
        add("coverage", O.INDETERMINATE, C.SCOPE)
    if (
        c.account_id != policy.account_id
        or c.environment != "alpaca-paper"
        or c.currency != "USD"
        or c.policy_sha256 != spending_policy_fingerprint(policy)
    ):
        add("coverage", O.BLOCKED, C.BINDING)
    if c.revoked:
        add("coverage", O.BLOCKED, C.REVOKED)
    if c.complete is not True:
        add("coverage", O.INDETERMINATE, C.INCOMPLETE)
    if c.unresolved_activity is None:
        add("coverage", O.INDETERMINATE, C.MISSING)
    elif c.unresolved_activity:
        add("coverage", O.BLOCKED, C.EXPOSURE)
    for value in (
        c.pending_transfer_in,
        c.pending_transfer_out,
        c.pending_adjustments,
        c.order_obligations,
        c.fee_liabilities,
        c.other_liabilities,
    ):
        if value is None:
            add("coverage", O.INDETERMINATE, C.MISSING)
        elif value != 0:
            add("coverage", O.BLOCKED, C.EXPOSURE)
    check(c.covered_from <= c.covered_through <= now)
    expiry = min(c.expires_at, c.covered_from + policy.risk_policy.limits.max_state_age)
    if c.source is None:
        add("coverage", O.INDETERMINATE, C.PROVENANCE)
    else:
        check(c.covered_through <= c.source.completed_at <= now)
        expiry = min(expiry, c.source.started_at + policy.risk_policy.limits.max_state_age)
        if c.source.completed_at - c.source.started_at > policy.risk_policy.max_collection_span:
            add("coverage", O.INDETERMINATE, C.INCOMPLETE)
    if now >= expiry:
        add("coverage", O.INDETERMINATE, C.STALE)
    captures = (inputs.account, inputs.orders, inputs.positions)
    if any(v is None for v in captures):
        add("coverage", O.INDETERMINATE, C.MISSING)
    else:
        observations = [v.observation for v in captures]
        if c.account_capture_sha256 != _hash(inputs.account):
            add("coverage", O.BLOCKED, C.BINDING)
        if not (
            c.covered_from <= min(o.started_at for o in observations)
            and max(o.completed_at for o in observations) <= c.covered_through
        ):
            add("coverage", O.INDETERMINATE, C.INCOMPLETE)
    return expiry


@decimal_math
def assess_paper_spending_cap(
    request: ReadinessRequest,
    inputs: PaperSpendingInputs,
    policy: PaperSpendingPolicy,
    *,
    fee_policy: FeePolicy | None,
    reviews: tuple[IndependentReview, ...],
    evaluated_at: datetime,
) -> PaperSpendingReport:
    """INVALID > BLOCKED > INDETERMINATE > CONSISTENT_UNVERIFIED.

    Zero inventory avoids hold netting entirely. No readiness, funds projection,
    transport, storage or authorization operation is performed by this function.
    """
    findings = []
    now = expires = fingerprint = headroom = fees = reservation = None

    def add(subject, outcome, code):
        findings.append(SpendingFinding(subject, outcome, code))

    try:
        now = utc_time(evaluated_at)
        for value, cls in (
            (request, ReadinessRequest),
            (inputs, PaperSpendingInputs),
            (policy, PaperSpendingPolicy),
            (fee_policy, FeePolicy | None),
            (reviews, tuple[IndependentReview, ...]),
        ):
            validate_contract(value, cls)
        fingerprint = _hash((SEMANTICS, request, inputs, policy, fee_policy, reviews))
        identifier(policy.version)
        identifier(policy.fee_policy_version)
        identity(policy.account_id)
        amount(policy.explicit_budget, positive=True, tick="cent")
        risk, intent = policy.risk_policy, request.intent
        inventory = policy.inventory
        check(utc_time(policy.effective_at) < utc_time(policy.expires_at))
        check(policy.source.completed_at <= now)
        expires = min(policy.expires_at, request.deadline, now + risk.readiness_ttl)
        if not (policy.effective_at <= now < policy.expires_at) or now >= request.deadline:
            add("policy", O.BLOCKED, C.STALE)
        if policy.revoked:
            add("policy", O.BLOCKED, C.REVOKED)
        if (
            (policy.semantics, policy.environment, policy.currency)
            != (SEMANTICS, "alpaca-paper", "USD")
            or (
                request.order_type,
                request.time_in_force,
                request.order_class,
                request.extended_hours,
            )
            != ("limit", "day", "simple", False)
            or intent.request.side is not Side.BUY
            or intent.request.symbol not in risk.limits.allowed_symbols
        ):
            add("request", O.BLOCKED, C.SCOPE)
        if (
            policy.account_id != request.expected_account_id
            or inventory.binding.account_id != policy.account_id
            or inputs.policy_sha256 != spending_policy_fingerprint(policy)
            or policy.request_sha256 != _hash(request)
        ):
            add("policy", O.BLOCKED, C.BINDING)
        if policy.explicit_budget > risk.cash_budget:
            add("policy", O.BLOCKED, C.BUDGET)
        if inputs.inventory is None:
            add("local", O.INDETERMINATE, C.MISSING)
        elif inputs.inventory != inventory:
            add("local", O.BLOCKED, C.BINDING)
        # Reuse the reviewed HTTP tick contract without importing its transport.
        tick = Decimal(".01") if intent.limit_price >= 1 else Decimal(".0001")
        check(intent.limit_price % tick == 0)
        check(inventory.verified_at <= now)
        expires = min(expires, inventory.expires_at)
        if now >= inventory.expires_at:
            add("local", O.BLOCKED, C.STALE)

        stamps = []

        def stamp(subject, value, provider, reference):
            if value is None:
                add(subject, O.INDETERMINATE, C.PROVENANCE)
                return
            stamps.append(value)
            check(value.completed_at <= now)
            nonlocal expires
            expires = min(expires, value.started_at + risk.limits.max_state_age)
            if now >= value.started_at + risk.limits.max_state_age:
                add(subject, O.BLOCKED, C.STALE)
            if any(v is None for v in (value.provider, value.reference, value.artifact_sha256)):
                add(subject, O.INDETERMINATE, C.PROVENANCE)
            if value.provider not in (None, provider) or value.reference not in (None, reference):
                add(subject, O.BLOCKED, C.PROVENANCE)

        account = None
        for subject, endpoint in (
            ("account", Endpoint.ACCOUNT),
            ("orders", Endpoint.ORDERS),
            ("positions", Endpoint.POSITIONS),
        ):
            capture = getattr(inputs, subject)
            if capture is None:
                add(subject, O.INDETERMINATE, C.MISSING)
                continue
            obs = capture.observation
            check(obs.endpoint is endpoint)
            if subject != "orders":
                check(obs.query is None)
            for record in obs.records:
                check(obs.started_at <= record.retrieved_at <= obs.completed_at)
            if capture.complete is not True:
                add(subject, O.INDETERMINATE, C.INCOMPLETE)
            if obs.account_id != policy.account_id:
                add(subject, O.BLOCKED, C.BINDING)
            stamp(subject, capture.stamp, "alpaca-paper", ORIGIN + endpoint.value)
            if capture.stamp is not None:
                check(
                    (capture.stamp.started_at, capture.stamp.completed_at)
                    == (obs.started_at, obs.completed_at)
                )
            check(obs.completed_at <= now)
            if subject == "account":
                check(len(obs.records) == 1)
                account = obs.records[0]
                check(obs.started_at <= account.retrieved_at <= obs.completed_at)
                if account.account_id != policy.account_id:
                    add(subject, O.BLOCKED, C.BINDING)
                if account.restricted or account.transfers_blocked:
                    add(subject, O.BLOCKED, C.RESTRICTED)
            else:
                if obs.records:
                    add(subject, O.BLOCKED, C.EXPOSURE)
                if inputs.account is not None:
                    bracket = inputs.account.observation.page_hashes[0]
                    check(obs.identity_hashes == (bracket, bracket))
                if subject == "orders":
                    q = obs.query
                    if q is None:
                        add(subject, O.INDETERMINATE, C.INCOMPLETE)
                    elif (q.status, q.symbols, q.side, q.after, q.until) != (
                        OrderSelection.OPEN,
                        (),
                        None,
                        None,
                        None,
                    ):
                        add(subject, O.BLOCKED, C.SCOPE)

        local = inputs.local
        if local is None:
            add("local", O.INDETERMINATE, C.MISSING)
        else:
            if (
                local.account_id != policy.account_id
                or local.revision != inventory.journal_sequence + 1
                or _hash(local) != policy.local_evidence_sha256
            ):
                add("local", O.BLOCKED, C.BINDING)
            stamp("local", local.stamp, "local-inventory", "offline-local-inventory")
            if local.stamp is not None:
                check(inventory.verified_at <= local.stamp.started_at)
                check(local.stamp.completed_at < inventory.expires_at)
                if (
                    local.stamp.completed_at - local.stamp.started_at
                    > inventory.max_collection_span
                ):
                    add("local", O.BLOCKED, C.STALE)
            for flag in (
                local.inventory_complete,
                local.recovery_complete,
                local.kill_switch_enabled,
            ):
                if flag is None:
                    add("local", O.INDETERMINATE, C.MISSING)
                elif flag is not True:
                    add("local", O.BLOCKED, C.INCOMPLETE)
            for value in (
                local.outstanding_order_ids,
                local.unresolved_order_ids,
                local.reserved_cash,
                local.reserved_fees,
                local.reserved_shares,
                local.pending_adjustments,
            ):
                if value is None:
                    add("local", O.INDETERMINATE, C.MISSING)
                elif value:
                    add("local", O.BLOCKED, C.EXPOSURE)

        quote = inputs.quotation
        if quote is None:
            add("quotation", O.INDETERMINATE, C.MISSING)
        else:
            stamp(
                "quotation",
                quote.stamp,
                "alpaca-market-data",
                "https://data.alpaca.markets/v2/stocks/" + quote.symbol + "/quotes/latest",
            )
            if any(
                v is None
                for v in (
                    quote.ask,
                    quote.bid,
                    quote.quoted_at,
                    quote.feed,
                    quote.delayed,
                    quote.price_basis,
                )
            ):
                add("quotation", O.INDETERMINATE, C.MISSING)
            if quote.symbol != intent.request.symbol:
                add("quotation", O.BLOCKED, C.BINDING)
            if (risk.quote_provider, risk.quote_feed) != ("alpaca-market-data", "sip") or (
                quote.feed,
                quote.delayed,
                quote.price_basis,
            ) != ("sip", False, "unadjusted_current_quote"):
                add("quotation", O.BLOCKED, C.SCOPE)
            if quote.quoted_at is not None:
                check(quote.quoted_at <= now)
                if quote.stamp is not None:
                    check(quote.quoted_at <= quote.stamp.completed_at)
                expires = min(expires, quote.quoted_at + risk.max_quote_age)
                if now >= quote.quoted_at + risk.max_quote_age:
                    add("quotation", O.BLOCKED, C.STALE)

        if not risk.accept_quiescent_non_atomic:
            add("collection", O.INDETERMINATE, C.INCOMPLETE)
        if (
            stamps
            and max(s.completed_at for s in stamps) - min(s.started_at for s in stamps)
            > risk.max_collection_span
        ):
            add("collection", O.BLOCKED, C.STALE)
        coverage_expiry = _activity_coverage(inputs, policy, now, add)
        if coverage_expiry is not None:
            expires = min(expires, coverage_expiry)
        if fee_policy is not None and (
            fee_policy.version != policy.fee_policy_version
            or _hash(fee_policy) != policy.fee_policy_sha256
        ):
            add("fees", O.BLOCKED, C.BINDING)
        fee_result = validate_fees(request, risk, fee_policy, reviews=reviews, evaluated_at=now)
        for f in fee_result.findings:
            add(
                "fees",
                {
                    ReadinessOutcome.ERROR: O.INVALID,
                    ReadinessOutcome.BLOCKED: O.BLOCKED,
                    ReadinessOutcome.INDETERMINATE: O.INDETERMINATE,
                }[f.outcome],
                C.FEES,
            )
        if fee_result.expires_at is not None:
            expires = min(expires, fee_result.expires_at)
        if fee_result.supported:
            fees = fee_result.evidence.total_upper_bound
        if not findings:
            headroom = min(policy.explicit_budget, account.cash, account.buying_power).quantize(
                Decimal(".01"), rounding=ROUND_FLOOR
            )
            reservation = (
                intent.limit_price * intent.request.quantity + intent.fee_budget
            ).quantize(Decimal(".01"), rounding=ROUND_CEILING)
            # Whole-share sub-dollar ticks can yield sub-cent notional: round
            # the candidate UP, and headroom DOWN; never fabricate spendable cash.
            amount(reservation)
            if reservation > headroom:
                add("budget", O.BLOCKED, C.BUDGET)
            try:
                check_projection(
                    intent,
                    risk.limits,
                    positions=(),
                    pending=(),
                    quotations=(Quote(quote.symbol, quote.ask, quote.quoted_at),),
                    buying_power=headroom,
                    equity=account.cash,
                )
            except PaperError:
                add("risk", O.BLOCKED, C.RISK)
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
        add("assessment", O.INVALID, C.INVALID)
    return PaperSpendingReport(
        1,
        SEMANTICS,
        now,
        expires,
        fingerprint,
        headroom,
        fees,
        reservation,
        tuple(sorted(set(findings), key=lambda f: (f.subject, f.outcome.value, f.code.value))),
    )


def paper_spending_claims_are_current(
    report: PaperSpendingReport,
    request: ReadinessRequest,
    inputs: PaperSpendingInputs,
    policy: PaperSpendingPolicy,
    *,
    fee_policy: FeePolicy | None,
    reviews: tuple[IndependentReview, ...],
    evaluated_at: datetime,
) -> bool:
    """Recompute all actual content; true never authenticates claims or permits dispatch."""
    try:
        validate_contract(report, PaperSpendingReport)
        now = utc_time(evaluated_at)
        check(report.outcome is O.CONSISTENT_UNVERIFIED)
        check(report.evaluated_at <= now < report.expires_at)
        kwargs = {"fee_policy": fee_policy, "reviews": reviews}
        current = assess_paper_spending_cap(request, inputs, policy, evaluated_at=now, **kwargs)
        expected = assess_paper_spending_cap(
            request, inputs, policy, evaluated_at=report.evaluated_at, **kwargs
        )
        return current.outcome is O.CONSISTENT_UNVERIFIED and _hash(report) == _hash(expected)
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
        return False
