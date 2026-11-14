"""Pure M1 claim consistency, never funds, human authentication or a send permit.

All history/configuration/coverage inputs are caller claims. No issuer, durable
consumer, clock, SDK, transport, ledger, recovery or execution integration exists.
"""

import json
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal, DecimalException

from alphaforge.backtesting.models import UNIVERSE, Side, decimal_math
from alphaforge.ibkr import execution_evidence as e
from alphaforge.paper.fake_models import SessionWindow
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import FeeCategory
from alphaforge.paper.models import Holding, PaperError, PaperLimits, Quote, amount
from alphaforge.paper.readonly_models import check
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.risk import check_projection

SEMANTICS = "ibkr_supervised_paper_exposure_v1"
EVIDENCE_VERSION = "ibkr-supervised-exposure-claims-v1"
APPROVAL_CONTENT_VERSION = 2
CENT = Decimal("0.01")
ZERO = Decimal("0")


@dataclass(frozen=True, repr=False)
class ExposurePolicy:
    schema_version: int
    semantics: str
    binding: e.Binding
    environment: e.Environment
    budget: Decimal
    limits: PaperLimits
    effective_at: datetime
    expires_at: datetime
    max_age: timedelta
    approval_lifetime: timedelta
    revoked: bool


@dataclass(frozen=True, repr=False)
class ConfigurationClaim:
    provenance: e.Provenance
    tws_instance: str
    tws_build: str
    endpoint: str
    server_version: int
    request_id: int
    verified_at: datetime
    generation: int
    configuration_version: str
    maintain_and_resubmit: bool | None
    conflicting: bool
    restarted: bool
    reconnected: bool
    changed: bool


@dataclass(frozen=True, repr=False)
class FeeCommitment:
    """Disjoint side/category obligations; observed and unresolved never overlap.

    The initial allocation and history are unverified floors, not fee bounds.
    Unknown components remain None. SELL unresolved fees are counted in R_exit
    only; all observed charges and BUY unresolved reserves are counted in F.
    """

    obligation_id: str
    side: Side
    category: FeeCategory
    observed: Decimal | None
    unresolved: Decimal | None
    initial_allocation: Decimal | None


@dataclass(frozen=True, repr=False)
class RoundClaim:
    round_id: str
    buy_intent_id: str
    buy_limit_price: Decimal
    principal: Decimal | None
    buy_attempted: bool | None
    sell_attempted: bool | None
    owned_shares: Decimal | None
    buy_resolved: bool | None
    unresolved_order: bool | None


@dataclass(frozen=True, repr=False)
class CurrentClaims:
    provenance: e.Provenance
    environment: e.Environment
    financial_profile_complete: bool | None
    fee_coverage_complete: bool | None
    all_partial_fills_covered: bool | None
    restrictions_clear: bool | None
    contract_eligible: bool | None
    borrowing_disabled: bool | None
    external_activity_absent: bool | None
    ownership_complete: bool | None
    initial_clean: bool | None
    orders_absent: bool | None
    recovery_complete: bool | None
    commissions_complete: bool | None
    kill_switch_on: bool | None


@dataclass(frozen=True, repr=False)
class ExposureContext:
    schema_version: int
    candidate: e.Candidate
    intent_id: str
    idempotency_key: str
    slot: Side
    round: RoundClaim
    fees: tuple[FeeCommitment, ...]
    claims: CurrentClaims
    configuration: ConfigurationClaim
    expected_tws_instance: str
    expected_generation: int
    expected_configuration_version: str
    quotation: e.Quotation
    session_window: SessionWindow
    minimum_tick: Decimal | None
    risk_equity: Decimal | None
    evidence_version: str
    evidence_sha256: str
    prepared_at: datetime


@dataclass(frozen=True, repr=False)
class ApprovalClaim:
    """Supplied content/time assertion, never a human approval issuer or token."""

    schema_version: int
    approval_id: str
    content_sha256: str
    evaluated_at: datetime
    approved_at: datetime
    expires_at: datetime


@dataclass(frozen=True, repr=False)
class UsedClaim:
    round_id: str
    slot: Side
    approval_id: str
    intent_id: str
    idempotency_key: str
    content_sha256: str


@dataclass(frozen=True, repr=False)
class HistoryClaim:
    """Explicit caller floor and consumed-state claims, not global replay safety."""

    schema_version: int
    binding: e.Binding
    round_id: str
    evaluated_at: datetime
    minimum_database_revision: int
    principal: Decimal | None
    fees: tuple[FeeCommitment, ...]
    used: tuple[UsedClaim, ...]


@dataclass(frozen=True)
class Finding:
    subject: str
    outcome: O
    code: C


@dataclass(frozen=True, repr=False)
class ExposureReport:
    findings: tuple[Finding, ...]
    principal: Decimal | None
    fees: Decimal | None
    exit_reserve: Decimal | None
    total: Decimal | None
    content_sha256: str | None

    @property
    def outcome(self) -> O:
        for outcome in (O.INVALID, O.BLOCKED, O.INDETERMINATE):
            if any(f.outcome is outcome for f in self.findings):
                return outcome
        return O.CONSISTENT_UNVERIFIED

    @property
    def funding_admitted(self) -> bool:
        return False

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    @property
    def authenticated(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("Local consistency reports are not authorization")

    def to_json(self) -> str:
        """Fixed diagnostics only; no amounts, identity, evidence or digest export."""
        validate_contract(self, ExposureReport)
        check(all(f.subject in _SUBJECTS for f in self.findings))
        return json.dumps(
            {
                "semantics": SEMANTICS,
                "outcome": self.outcome.value,
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
                "authenticated": False,
                "findings": [
                    {"subject": f.subject, "outcome": f.outcome.value, "code": f.code.value}
                    for f in self.findings
                ],
            },
            sort_keys=True,
        )


_SUBJECTS = frozenset(
    {
        "assessment",
        "policy",
        "candidate",
        "round",
        "claims",
        "configuration",
        "quotation",
        "fees",
        "history",
        "approval",
        "budget",
        "risk",
    }
)


def _shape(value: object, expected: type) -> None:
    validate_contract(value, expected)

    def visit(node: object) -> None:
        if type(node) is str:
            check(0 < len(node) <= 128 and all(32 <= ord(c) <= 126 for c in node))
            check(bool(node.strip()))
        elif type(node) is tuple:
            check(len(node) <= 32)
            for item in node:
                visit(item)
        elif is_dataclass(node):
            if hasattr(node, "schema_version"):
                check(node.schema_version == 1)
            if type(node) is e.Binding:
                check(0 < node.client_id < 2**31 and node.owner_epoch > 0)
            for field in fields(node):
                item = getattr(node, field.name)
                if type(node) is e.NativeContract and field.name == "multiplier" and item == "":
                    continue
                visit(item)

    visit(value)


def _digest(value: str) -> None:
    check(len(value) == 64 and all(c in "0123456789abcdef" for c in value))


def approval_content_sha256(
    context: ExposureContext, policy: ExposurePolicy, approval: ApprovalClaim
) -> str:
    """Bind complete content/identity/timing, never human consent or authority.

    A supplied claim may use a well-formed placeholder digest while calculating
    this value. The digest field itself is excluded to avoid circular hashing.
    No approval claim is issued or consumed by this pure content function.
    """
    _shape(context, ExposureContext)
    _shape(policy, ExposurePolicy)
    _shape(approval, ApprovalClaim)
    _digest(approval.content_sha256)
    check(
        all(
            value.utcoffset() == timedelta(0)
            for value in (approval.evaluated_at, approval.approved_at, approval.expires_at)
        )
    )
    return _hash(
        (
            "ibkr-supervised-paper-approval-content",
            APPROVAL_CONTENT_VERSION,
            SEMANTICS,
            context,
            policy,
            (
                approval.schema_version,
                approval.approval_id,
                approval.evaluated_at,
                approval.approved_at,
                approval.expires_at,
            ),
        )
    )


def _ceil(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_CEILING)


@decimal_math
def evaluate_supervised_exposure(
    context: ExposureContext,
    policy: ExposurePolicy,
    approval: ApprovalClaim | None,
    history: HistoryClaim | None,
    *,
    evaluated_at: datetime,
) -> ExposureReport:
    """Recompute explicit claims without mutation or positive admission.

    History floors cannot prove completeness or defeat a coherent forged/rolled
    back caller history. Expiry/currentness is relative to supplied time only.
    No sale-proceeds input exists; no reservation is released or booked here.
    """
    findings: list[Finding] = []
    p = f = exit_reserve = total = digest = None

    def add(subject: str, outcome: O, code: C) -> None:
        finding = Finding(subject, outcome, code)
        if finding not in findings:
            findings.append(finding)

    def require_claim(subject: str, value: bool | None, expected: bool = True) -> None:
        if value is None:
            add(subject, O.INDETERMINATE, C.MISSING)
        elif value is not expected:
            add(subject, O.BLOCKED, C.INCOMPLETE)

    def stamp(subject: str, provenance: e.Provenance) -> None:
        check(provenance.started_at <= provenance.completed_at < provenance.expires_at)
        check(provenance.completed_at <= context.prepared_at <= evaluated_at)
        _digest(provenance.source_sha256)
        if provenance.binding != policy.binding:
            add(subject, O.BLOCKED, C.BINDING)
        if provenance.sdk_version != "1052.1":
            add(subject, O.BLOCKED, C.SCOPE)
        if provenance.kind is not e.SourceKind.SYNTHETIC:
            # M1 has no real acquisition/authentication authority.
            add(subject, O.INDETERMINATE, C.PROVENANCE)
        if (
            evaluated_at >= provenance.expires_at
            or evaluated_at - provenance.started_at >= policy.max_age
            or evaluated_at - provenance.started_at >= policy.limits.max_state_age
        ):
            add(subject, O.BLOCKED, C.STALE)

    def fee_map(values: tuple[FeeCommitment, ...]) -> dict[tuple[Side, FeeCategory], FeeCommitment]:
        check(len({v.obligation_id for v in values}) == len(values))
        result = {(v.side, v.category): v for v in values}
        check(len(result) == len(values))
        if set(result) != {(s, c) for s in Side for c in FeeCategory}:
            add("fees", O.INDETERMINATE, C.MISSING)
        for v in values:
            if None in (v.observed, v.unresolved, v.initial_allocation):
                add("fees", O.INDETERMINATE, C.MISSING)
            elif _ceil(v.observed) + _ceil(v.unresolved) < _ceil(v.initial_allocation):
                add("fees", O.BLOCKED, C.EXPOSURE)
        return result

    try:
        _shape(context, ExposureContext)
        _shape(policy, ExposurePolicy)
        validate_contract(evaluated_at, datetime)
        check(timedelta(0) < policy.max_age <= timedelta(minutes=5))
        check(timedelta(0) < policy.approval_lifetime <= timedelta(seconds=30))
        check(policy.effective_at < policy.expires_at)
        check(context.prepared_at <= evaluated_at)
        amount(policy.budget, positive=True, tick="cent")
        if policy.budget > Decimal("2000"):
            add("policy", O.BLOCKED, C.BUDGET)
        if policy.semantics != SEMANTICS or policy.environment is not e.Environment.PAPER:
            add("policy", O.BLOCKED, C.SCOPE)
        if policy.revoked:
            add("policy", O.BLOCKED, C.REVOKED)
        if not policy.effective_at <= context.prepared_at <= evaluated_at < policy.expires_at:
            add("policy", O.BLOCKED, C.STALE)
        candidate = context.candidate
        contract, intent = candidate.contract, candidate.intent
        r = context.round
        if candidate.binding != policy.binding:
            add("candidate", O.BLOCKED, C.BINDING)
        if (
            contract.symbol not in UNIVERSE
            or contract.symbol not in policy.limits.allowed_symbols
            or intent.request.symbol != contract.symbol
            or contract.security_type != "STK"
            or contract.currency != "USD"
            or contract.exchange != "SMART"
            or contract.primary_exchange not in {"ARCA", "NASDAQ", "NYSE", "ISLAND"}
            or contract.multiplier != ""
            or contract.con_id <= 0
            or intent.request.quantity != 1
            or candidate.order_type != "LMT"
            or candidate.time_in_force != "DAY"
            or candidate.outside_rth
            or context.slot is not intent.request.side
        ):
            add("candidate", O.BLOCKED, C.SCOPE)
        _digest(context.evidence_sha256)
        if context.evidence_version != EVIDENCE_VERSION:
            add("claims", O.BLOCKED, C.SCOPE)
        window = context.session_window
        if window.session_id != policy.binding.session:
            add("candidate", O.BLOCKED, C.BINDING)
        if not window.opens_at <= context.prepared_at <= evaluated_at < window.cutoff_at:
            add("candidate", O.BLOCKED, C.STALE)
        if context.minimum_tick is None:
            add("candidate", O.INDETERMINATE, C.MISSING)
        else:
            amount(context.minimum_tick, positive=True)
            if intent.limit_price % context.minimum_tick != ZERO:
                add("candidate", O.BLOCKED, C.SCOPE)
        require_claim("round", r.sell_attempted, False)
        require_claim("round", r.unresolved_order, False)
        if context.slot is Side.BUY:
            require_claim("round", r.buy_attempted, False)
            require_claim("round", r.buy_resolved, False)
            require_claim("round", context.claims.initial_clean)
            if r.buy_intent_id != context.intent_id or r.buy_limit_price != intent.limit_price:
                add("round", O.BLOCKED, C.BINDING)
            if r.owned_shares is not None and r.owned_shares != ZERO:
                add("round", O.BLOCKED, C.EXPOSURE)
        else:
            require_claim("round", r.buy_attempted)
            require_claim("round", r.buy_resolved)
            require_claim("claims", context.claims.commissions_complete)
            if r.owned_shares is not None and r.owned_shares != Decimal(1):
                add("round", O.BLOCKED, C.EXPOSURE)
            if context.intent_id == r.buy_intent_id:
                add("round", O.BLOCKED, C.BINDING)
        if r.owned_shares is None or r.principal is None:
            add("round", O.INDETERMINATE, C.MISSING)
        amount(r.buy_limit_price, positive=True, tick="price")
        if r.principal is not None and r.principal < _ceil(r.buy_limit_price):
            add("round", O.BLOCKED, C.EXPOSURE)
        claims = context.claims
        if claims.environment is not e.Environment.PAPER:
            add("claims", O.BLOCKED, C.SCOPE)
        for name in (
            "financial_profile_complete",
            "fee_coverage_complete",
            "all_partial_fills_covered",
            "restrictions_clear",
            "contract_eligible",
            "borrowing_disabled",
            "external_activity_absent",
            "ownership_complete",
            "orders_absent",
            "recovery_complete",
        ):
            require_claim("claims", getattr(claims, name))
        require_claim("claims", claims.kill_switch_on, False)
        stamp("claims", claims.provenance)
        cfg = context.configuration
        stamp("configuration", cfg.provenance)
        check(cfg.provenance.started_at <= cfg.verified_at <= cfg.provenance.completed_at)
        if not 219 <= cfg.server_version <= 226:
            add("configuration", O.BLOCKED, C.SCOPE)
        if (
            cfg.tws_instance != context.expected_tws_instance
            or cfg.generation != context.expected_generation
            or cfg.configuration_version != context.expected_configuration_version
            or cfg.generation <= 0
        ):
            add("configuration", O.BLOCKED, C.BINDING)
        require_claim("configuration", cfg.maintain_and_resubmit, False)
        if cfg.conflicting or cfg.restarted or cfg.reconnected or cfg.changed:
            add("configuration", O.BLOCKED, C.REVOKED)
        q = context.quotation
        stamp("quotation", q.provenance)
        if q.contract != contract:
            add("quotation", O.BLOCKED, C.BINDING)
        require_claim("quotation", q.non_delayed)
        require_claim("quotation", q.regular_session)
        check(q.event_at <= q.provenance.completed_at)
        if q.event_at < window.opens_at:
            add("quotation", O.BLOCKED, C.SCOPE)
        if evaluated_at - q.event_at >= min(policy.max_age, policy.limits.max_state_age):
            add("quotation", O.BLOCKED, C.STALE)
        if q.bid is None or q.ask is None:
            add("quotation", O.INDETERMINATE, C.MISSING)
        else:
            amount(q.bid, positive=True, tick="price")
            amount(q.ask, positive=True, tick="price")
            check(q.bid <= q.ask)
        fees = fee_map(context.fees)
        if context.slot is Side.BUY and any(
            v.observed is not None and v.observed != ZERO for v in context.fees
        ):
            add("fees", O.BLOCKED, C.EXPOSURE)
        if context.slot is Side.SELL and any(
            v.side is Side.SELL and v.observed is not None and v.observed != ZERO
            for v in context.fees
        ):
            add("fees", O.BLOCKED, C.EXPOSURE)
        if history is None:
            add("history", O.INDETERMINATE, C.MISSING)
        else:
            _shape(history, HistoryClaim)
            check(history.evaluated_at <= context.prepared_at <= evaluated_at)
            if (
                history.binding != policy.binding
                or history.round_id != r.round_id
                or policy.binding.database_revision < history.minimum_database_revision
            ):
                add("history", O.BLOCKED, C.BINDING)
            for name in ("approval_id", "intent_id", "idempotency_key", "slot"):
                values = [getattr(v, name) for v in history.used]
                check(len(values) == len(set(values)))
            for used in history.used:
                _digest(used.content_sha256)
                if used.round_id != r.round_id:
                    add("history", O.BLOCKED, C.BINDING)
                if used.slot is context.slot:
                    add("history", O.BLOCKED, C.EXPOSURE)
            if context.slot is Side.SELL and not any(
                v.slot is Side.BUY and v.intent_id == r.buy_intent_id for v in history.used
            ):
                add("history", O.INDETERMINATE, C.MISSING)
            previous = fee_map(history.fees)
            if history.principal is None:
                add("history", O.INDETERMINATE, C.MISSING)
            elif r.principal is not None and r.principal < history.principal:
                add("history", O.BLOCKED, C.EXPOSURE)
            for key in fees.keys() & previous.keys():
                current, prior = fees[key], previous[key]
                if (current.obligation_id, current.initial_allocation) != (
                    prior.obligation_id,
                    prior.initial_allocation,
                ):
                    add("history", O.BLOCKED, C.BINDING)
                if None not in (
                    current.observed,
                    current.unresolved,
                    prior.observed,
                    prior.unresolved,
                ):
                    if (
                        current.observed < prior.observed
                        or current.unresolved < prior.unresolved
                        or _ceil(current.observed) + _ceil(current.unresolved)
                        < _ceil(prior.observed) + _ceil(prior.unresolved)
                    ):
                        add("history", O.BLOCKED, C.EXPOSURE)
        if approval is None:
            add("approval", O.INDETERMINATE, C.MISSING)
        else:
            _shape(approval, ApprovalClaim)
            _digest(approval.content_sha256)
            digest = approval_content_sha256(context, policy, approval)
            check(context.prepared_at == approval.evaluated_at)
            check(approval.evaluated_at <= approval.approved_at < approval.expires_at)
            check(approval.approved_at <= evaluated_at)
            if approval.content_sha256 != digest:
                add("approval", O.BLOCKED, C.BINDING)
            if (
                evaluated_at >= approval.expires_at
                or approval.expires_at - approval.approved_at > policy.approval_lifetime
                or approval.expires_at > policy.expires_at
                or approval.expires_at > window.cutoff_at
                or any(
                    approval.expires_at
                    > min(
                        p.expires_at,
                        p.started_at + min(policy.max_age, policy.limits.max_state_age),
                    )
                    for p in (claims.provenance, cfg.provenance, q.provenance)
                )
                or approval.expires_at
                > q.event_at + min(policy.max_age, policy.limits.max_state_age)
            ):
                add("approval", O.BLOCKED, C.STALE)
            if history is not None:
                for used in history.used:
                    _digest(used.content_sha256)
                    if (
                        used.approval_id == approval.approval_id
                        or used.intent_id == context.intent_id
                        or used.idempotency_key == context.idempotency_key
                    ):
                        add("approval", O.BLOCKED, C.EXPOSURE)
        if context.risk_equity is None:
            add("risk", O.INDETERMINATE, C.MISSING)
        else:
            amount(context.risk_equity, positive=True)
        if not any(v.outcome in (O.INVALID, O.BLOCKED, O.INDETERMINATE) for v in findings):
            p = _ceil(r.principal)
            f = sum((_ceil(v.observed) for v in context.fees), ZERO) + sum(
                (_ceil(v.unresolved) for v in context.fees if v.side is Side.BUY), ZERO
            )
            exit_reserve = sum(
                (_ceil(v.unresolved) for v in context.fees if v.side is Side.SELL), ZERO
            )
            total = p + f + exit_reserve
            for value in (p, f, exit_reserve, total):
                amount(value)
            if total > policy.budget:
                add("budget", O.BLOCKED, C.BUDGET)
            candidate_fees = sum(
                (
                    _ceil(v.observed) + _ceil(v.unresolved)
                    for v in context.fees
                    if v.side is context.slot
                ),
                ZERO,
            )
            if intent.fee_budget != candidate_fees:
                add("fees", O.BLOCKED, C.FEES)
            # Capacity here is local budget less already-retained commitments,
            # never a claim of broker cash. Risk checks only these supplied inputs.
            capacity = policy.budget - (
                total
                - (
                    (_ceil(intent.limit_price) if context.slot is Side.BUY else ZERO)
                    + candidate_fees
                )
            )
            try:
                check_projection(
                    intent,
                    policy.limits,
                    positions=() if context.slot is Side.BUY else (Holding(contract.symbol, 1),),
                    quotations=(Quote(contract.symbol, q.ask, q.event_at),),
                    pending=(),
                    buying_power=capacity,
                    equity=context.risk_equity,
                )
            except PaperError:
                add("risk", O.BLOCKED, C.RISK)
    except (ValueError, TypeError, AttributeError, DecimalException, OverflowError):
        add("assessment", O.INVALID, C.INVALID)
        p = f = exit_reserve = total = digest = None
    return ExposureReport(tuple(findings), p, f, exit_reserve, total, digest)
