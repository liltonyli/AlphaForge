"""Pure IBKR Paper simulated-budget consistency; no positive admission authority.

Source declarations, hashes and complete flags are claims. This module cannot
authenticate Paper identity, coverage, ownership, fees or review. Even its best
outcome is CONSISTENT_UNVERIFIED, never funding admission or execution permission.
Contract A/B, Alpaca admission, risk, durable execution and acquisition are unchanged.
"""

import json
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, DecimalException

from alphaforge.backtesting.models import UNIVERSE, Side, decimal_math
from alphaforge.ibkr import execution_evidence as e
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import FeeCategory
from alphaforge.paper.models import Holding, PaperError, PaperLimits, Quote, amount
from alphaforge.paper.readonly_models import check
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.risk import check_projection

SEMANTICS = "ibkr_paper_simulated_budget_v1"
FEE_SCOPE = "ibkr-paper-total-candidate-upper-bound-v1"
CENT = Decimal("0.01")
ZERO = Decimal("0")


@dataclass(frozen=True, repr=False)
class SimulatedBudgetPolicy:
    schema_version: int
    semantics: str
    binding: e.Binding
    environment: e.Environment
    currency: str
    explicit_budget: Decimal
    limits: PaperLimits
    effective_at: datetime
    expires_at: datetime
    max_age: timedelta
    max_collection_span: timedelta
    accept_non_atomic: bool
    revoked: bool


@dataclass(frozen=True)
class Finding:
    subject: str
    outcome: O
    code: C


@dataclass(frozen=True, repr=False)
class AdmissionReport:
    schema_version: int
    semantics: str
    evaluated_at: datetime | None
    expires_at: datetime | None
    input_sha256: str | None
    simulated_cap: Decimal | None
    fee_upper_bound: Decimal | None
    candidate_reservation: Decimal | None
    findings: tuple[Finding, ...]

    @property
    def outcome(self) -> O:
        for outcome in (O.INVALID, O.BLOCKED, O.INDETERMINATE):
            if any(f.outcome is outcome for f in self.findings):
                return outcome
        if any(
            value is None
            for value in (
                self.evaluated_at,
                self.expires_at,
                self.input_sha256,
                self.simulated_cap,
                self.fee_upper_bound,
                self.candidate_reservation,
            )
        ):
            return O.INDETERMINATE
        return O.CONSISTENT_UNVERIFIED

    @property
    def authenticated(self) -> bool:
        return False

    @property
    def identity_admitted(self) -> bool:
        return False

    @property
    def funding_admitted(self) -> bool:
        return False

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def trading_authorized(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("IBKR consistency reports are not authorization")

    def to_json(self) -> str:
        """Redacted diagnostics, not an evidence export or authorization token."""
        validate_contract(self, AdmissionReport)
        check(self.schema_version == 1 and self.semantics == SEMANTICS)
        check(all(f.subject in _SUBJECTS for f in self.findings))
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcome": self.outcome.value,
                "authenticated": False,
                "identity_admitted": False,
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
                "findings": [
                    {"subject": f.subject, "outcome": f.outcome.value, "code": f.code.value}
                    for f in self.findings
                ],
            },
            sort_keys=True,
        )


_SUBJECTS = frozenset(
    {"assessment", "policy", "candidate", *(f.name for f in fields(e.ExecutionEvidence))}
)


def _shape(value: object, expected: type) -> None:
    """Recheck exact declared types, bounded graphs and every nested constructor."""
    validate_contract(value, expected)

    def visit(node: object) -> None:
        if type(node) is str:
            check(0 < len(node) <= 512 and all(32 <= ord(c) <= 126 for c in node))
            check(bool(node.strip()))
        elif type(node) is tuple:
            check(len(node) <= 32)
            for item in node:
                visit(item)
        elif type(node) is datetime:
            check(node.utcoffset() == timedelta(0))
        elif is_dataclass(node):
            for field in fields(node):
                item = getattr(node, field.name)
                # Empty native STK multiplier is meaningful, not missing evidence.
                if type(node) is e.NativeContract and field.name == "multiplier" and item == "":
                    continue
                visit(item)
            if hasattr(node, "schema_version"):
                check(node.schema_version == e.SCHEMA_VERSION)
            if type(node) is e.Binding:
                check(0 < node.client_id < 2**31 and node.owner_epoch > 0)
                for field in fields(node):
                    item = getattr(node, field.name)
                    if type(item) is str:
                        check(len(item) <= 128)
            if type(node) is e.Provenance:
                check(
                    len(node.source_sha256) == 64
                    and all(c in "0123456789abcdef" for c in node.source_sha256)
                )
                check(len(node.evidence_id) <= 128)
            if type(node) is e.FeeCoverage:
                check(
                    len(node.context_sha256) == 64
                    and all(c in "0123456789abcdef" for c in node.context_sha256)
                )

    visit(value)


def budget_context_sha256(candidate: e.Candidate, policy: SimulatedBudgetPolicy) -> str:
    """Bind actual intent/policy content, never authenticate it."""
    _shape(candidate, e.Candidate)
    _shape(policy, SimulatedBudgetPolicy)
    return _hash((candidate, policy))


@decimal_math
def assess_execution_admission(
    candidate: e.Candidate,
    evidence: e.ExecutionEvidence,
    policy: SimulatedBudgetPolicy,
    *,
    evaluated_at: datetime,
) -> AdmissionReport:
    """Assess claims at explicit time. Recompute with current inputs on every use.

    BUY requires zero holdings; SELL supports only the candidate's owned whole
    shares. Both require no outstanding orders, zero local reservations and zero
    covered liabilities. Capacity is floorCent(min(budget, USD cash, buying power));
    BUY reserves ceilCent(q*limit + full fee budget), SELL reserves full fee budget
    plus shares. No margin, proceeds, rebates or estimated future fills fund either.
    """
    findings: list[Finding] = []
    cap = fees = reservation = digest = expiry = now = None

    def add(subject: str, outcome: O, code: C) -> None:
        finding = Finding(subject, outcome, code)
        if finding not in findings:
            findings.append(finding)

    def complete(subject: str, value: bool | None) -> None:
        if value is not True:
            add(subject, O.INDETERMINATE, C.INCOMPLETE)

    def required(subject: str, value: bool | None, expected: bool) -> None:
        if value is None:
            add(subject, O.INDETERMINATE, C.MISSING)
        elif value is not expected:
            add(subject, O.BLOCKED, C.RESTRICTED)

    def zero(subject: str, value: Decimal | None) -> None:
        if value is None:
            add(subject, O.INDETERMINATE, C.MISSING)
        elif value != ZERO:
            add(subject, O.BLOCKED, C.EXPOSURE)

    try:
        _shape(candidate, e.Candidate)
        _shape(evidence, e.ExecutionEvidence)
        _shape(policy, SimulatedBudgetPolicy)
        validate_contract(evaluated_at, datetime)
        now = evaluated_at
        check(now.utcoffset() == timedelta(0))
        check(
            timedelta(0) < policy.max_age <= timedelta(minutes=5)
            and timedelta(0) < policy.max_collection_span <= timedelta(seconds=30)
            and policy.effective_at < policy.expires_at
        )
        if policy.semantics != SEMANTICS or policy.currency != "USD":
            add("policy", O.BLOCKED, C.SCOPE)
        if policy.explicit_budget <= ZERO:
            add("policy", O.BLOCKED, C.BUDGET)
        if policy.environment is not e.Environment.PAPER or not policy.accept_non_atomic:
            add("policy", O.BLOCKED, C.SCOPE)
        if policy.revoked:
            add("policy", O.BLOCKED, C.REVOKED)
        if not policy.effective_at <= now < policy.expires_at:
            add("policy", O.BLOCKED, C.STALE)
        if candidate.binding != policy.binding:
            add("candidate", O.BLOCKED, C.BINDING)
        contract, intent = candidate.contract, candidate.intent
        if (
            contract.symbol not in policy.limits.allowed_symbols
            or contract.symbol not in UNIVERSE
            or contract.security_type != "STK"
            or contract.currency != "USD"
            or contract.exchange != "SMART"
            or contract.primary_exchange not in {"NASDAQ", "NYSE", "ARCA", "AMEX"}
            or contract.multiplier != ""
            or not 0 < contract.con_id < 2**31
            or intent.request.symbol != contract.symbol
            or candidate.order_type != "LMT"
            or candidate.time_in_force != "DAY"
            or candidate.outside_rth
        ):
            add("candidate", O.BLOCKED, C.SCOPE)

        age_limit = min(policy.max_age, policy.limits.max_state_age)
        stamps = []
        identities: set[str] = set()
        roles = {"session": e.SourceKind.OPERATOR_ATTESTED, "local": e.SourceKind.LOCAL_PERSISTED}
        for field in fields(evidence):
            if field.name == "schema_version":
                continue
            item = getattr(evidence, field.name)
            if item is None:
                add(field.name, O.INDETERMINATE, C.MISSING)
                continue
            stamp = item.provenance
            check(stamp.evidence_id not in identities)
            identities.add(stamp.evidence_id)
            stamps.append(stamp)
            check(stamp.started_at <= stamp.completed_at <= now)
            check(stamp.completed_at < stamp.expires_at)
            if stamp.binding != policy.binding:
                add(field.name, O.BLOCKED, C.BINDING)
            role = roles.get(field.name, e.SourceKind.BROKER_OBSERVED)
            if stamp.kind is e.SourceKind.UNSUPPORTED:
                add(field.name, O.INDETERMINATE, C.PROVENANCE)
            elif stamp.kind not in {role, e.SourceKind.SYNTHETIC}:
                add(field.name, O.BLOCKED, C.PROVENANCE)
            if stamp.sdk_version != "1052.1":
                add(field.name, O.BLOCKED, C.SCOPE)
            if now >= stamp.expires_at or now - stamp.started_at >= age_limit:
                add(field.name, O.BLOCKED, C.STALE)
        # Mixed synthetic/observed facts cannot strengthen each other's provenance.
        if stamps and any(s.kind is e.SourceKind.SYNTHETIC for s in stamps):
            if not all(s.kind is e.SourceKind.SYNTHETIC for s in stamps):
                add("assessment", O.BLOCKED, C.PROVENANCE)
        if stamps:
            first, last = min(s.started_at for s in stamps), max(s.completed_at for s in stamps)
            if last - first > policy.max_collection_span:
                add("assessment", O.BLOCKED, C.STALE)
            expiry = min(
                policy.expires_at,
                *(s.expires_at for s in stamps),
                *(s.started_at + age_limit for s in stamps),
            )

        if (session := evidence.session) is not None:
            if session.environment is e.Environment.LIVE:
                add("session", O.BLOCKED, C.SCOPE)
            elif session.environment is e.Environment.UNKNOWN:
                add("session", O.INDETERMINATE, C.MISSING)
            required("session", session.account_confirmed, True)
            required("session", session.automatic_binding_disabled, True)
        if (identity := evidence.identity) is not None:
            check(len(set(identity.managed_accounts)) == len(identity.managed_accounts))
            if identity.account != policy.binding.account or identity.managed_accounts != (
                policy.binding.account,
            ):
                add("identity", O.BLOCKED, C.BINDING)
        if (eligibility := evidence.eligibility) is not None:
            complete("eligibility", eligibility.restrictions_complete)
            required("eligibility", eligibility.trading_allowed, True)
            required("eligibility", eligibility.account_restricted, False)
            required("eligibility", eligibility.borrowing_disabled, True)
            zero("eligibility", eligibility.borrowed_cash)
            if eligibility.currency != "USD":
                add("eligibility", O.BLOCKED, C.SCOPE)
        if (terms := evidence.contract) is not None:
            if terms.contract != contract:
                add("contract", O.BLOCKED, C.BINDING)
            required("contract", terms.eligible, True)
            if terms.minimum_tick is None:
                add("contract", O.INDETERMINATE, C.MISSING)
            else:
                check(terms.minimum_tick > ZERO)
                if intent.limit_price % terms.minimum_tick:
                    add("candidate", O.BLOCKED, C.SCOPE)
        if (financial := evidence.financial) is not None:
            complete("financial", financial.complete)
            for native_amount, tag in (
                (financial.cash, "TotalCashValue"),
                (financial.buying_power, "BuyingPower"),
                (financial.equity, "NetLiquidation"),
            ):
                if native_amount.tag != tag or native_amount.currency != "USD":
                    add("financial", O.BLOCKED, C.SCOPE)
                if native_amount.value is None:
                    add("financial", O.INDETERMINATE, C.MISSING)
            if financial.cash.value is not None and financial.buying_power.value is not None:
                cap = min(
                    policy.explicit_budget, financial.cash.value, financial.buying_power.value
                ).quantize(CENT, rounding=ROUND_FLOOR)
        if (orders := evidence.orders) is not None:
            complete("orders", orders.all_clients_and_accounts_covered)
            complete("orders", orders.end_observed)
            required("orders", orders.unresolved, False)
            check(len({(o.client_id, o.order_id) for o in orders.orders}) == len(orders.orders))
            if orders.orders:
                add("orders", O.BLOCKED, C.EXPOSURE)
        if (local := evidence.local) is not None:
            complete("local", local.complete)
            complete("local", local.recovery_complete)
            required("local", local.unresolved, False)
            required("local", local.other_share_reservations_present, False)
            if local.share_contract != contract:
                add("local", O.BLOCKED, C.BINDING)
            for value in (local.cash, local.fees, local.shares):
                zero("local", value)
        if (coverage := evidence.liabilities) is not None:
            complete("liabilities", coverage.complete)
            required("liabilities", coverage.unresolved, False)
            check(
                coverage.covered_from
                <= coverage.covered_through
                <= coverage.provenance.completed_at
            )
            others = [s for s in stamps if s is not coverage.provenance]
            if any(
                s.started_at < coverage.covered_from or s.completed_at > coverage.covered_through
                for s in others
            ):
                add("liabilities", O.INDETERMINATE, C.INCOMPLETE)
            for value in (
                coverage.pending_transfers,
                coverage.gross_adjustments,
                coverage.order_obligations,
                coverage.existing_fees,
                coverage.other_liabilities,
            ):
                zero("liabilities", value)
        if (fee := evidence.fees) is not None:
            complete("fees", fee.complete)
            complete("fees", fee.all_fills_covered)
            if fee.context_sha256 != budget_context_sha256(candidate, policy):
                add("fees", O.BLOCKED, C.BINDING)
            if fee.schedule != FEE_SCOPE or fee.currency != "USD":
                add("fees", O.BLOCKED, C.FEES)
            check(len({b.category for b in fee.bounds}) == len(fee.bounds))
            if {b.category for b in fee.bounds} != set(FeeCategory):
                add("fees", O.INDETERMINATE, C.FEES)
            if any(b.upper_bound is None for b in fee.bounds):
                add("fees", O.INDETERMINATE, C.MISSING)
            elif {b.category for b in fee.bounds} == set(FeeCategory):
                fees = sum(
                    (b.upper_bound.quantize(CENT, rounding=ROUND_CEILING) for b in fee.bounds), ZERO
                )
                amount(fees)
                if intent.fee_budget < fees:
                    add("fees", O.BLOCKED, C.FEES)
        shares = None
        if (position := evidence.position) is not None:
            if position.contract != contract:
                add("position", O.BLOCKED, C.BINDING)
            complete("position", position.all_positions_covered)
            complete("position", position.end_observed)
            required("position", position.ownership_supported, True)
            required("position", position.other_positions_present, False)
            shares = position.quantity
            if shares is None or position.unreserved_shares is None:
                add("position", O.INDETERMINATE, C.MISSING)
            else:
                check(position.unreserved_shares <= shares)
                if evidence.local is not None and evidence.local.shares is not None:
                    check(shares - evidence.local.shares == position.unreserved_shares)
                if shares != shares.to_integral_value() or shares > 10**9:
                    add("position", O.BLOCKED, C.SCOPE)
                if intent.request.side is Side.BUY and shares != ZERO:
                    add("position", O.BLOCKED, C.EXPOSURE)
                if (
                    intent.request.side is Side.SELL
                    and intent.request.quantity > position.unreserved_shares
                ):
                    add("position", O.BLOCKED, C.EXPOSURE)
        if (quote := evidence.quotation) is not None:
            if quote.contract != contract:
                add("quotation", O.BLOCKED, C.BINDING)
            required("quotation", quote.non_delayed, True)
            required("quotation", quote.regular_session, True)
            check(quote.event_at <= quote.provenance.completed_at)
            if now - quote.event_at >= age_limit:
                add("quotation", O.BLOCKED, C.STALE)
            expiry = min(expiry, quote.event_at + age_limit)
            if quote.bid is None or quote.ask is None:
                add("quotation", O.INDETERMINATE, C.MISSING)
            else:
                check(ZERO < quote.bid <= quote.ask)
        reservation = (
            (
                intent.request.quantity * intent.limit_price
                if intent.request.side is Side.BUY
                else ZERO
            )
            + intent.fee_budget
        ).quantize(CENT, rounding=ROUND_CEILING)
        amount(reservation)
        if cap is not None and reservation > cap:
            add("candidate", O.BLOCKED, C.BUDGET)
        # Never feed unknown, contradictory or unsupported inputs into the risk oracle.
        if not findings:
            holdings = () if shares == ZERO else (Holding(contract.symbol, int(shares)),)
            try:
                check_projection(
                    intent,
                    policy.limits,
                    positions=holdings,
                    quotations=(
                        Quote(contract.symbol, evidence.quotation.ask, evidence.quotation.event_at),
                    ),
                    pending=(),
                    buying_power=cap,
                    equity=evidence.financial.equity.value,
                )
            except PaperError:
                add("candidate", O.BLOCKED, C.RISK)
        digest = _hash((candidate, evidence, policy))
    except (ValueError, TypeError, AttributeError, DecimalException, OverflowError):
        add("assessment", O.INVALID, C.INVALID)
        cap = fees = reservation = digest = expiry = None
    return AdmissionReport(
        1, SEMANTICS, now, expiry, digest, cap, fees, reservation, tuple(findings)
    )
