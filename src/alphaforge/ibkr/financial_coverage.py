"""D2/D4 declared-scope diagnostics, never financial admission or authentication.

Compose the existing IBKR simulated-budget evaluator. No source is acquired,
no fee schedule is invented, and no declaration proves exhaustive liabilities
or final future fees. Independent D2/D4 verification is unsupported in V1.
"""

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr import execution_admission as admission
from alphaforge.ibkr import execution_evidence as e
from alphaforge.paper.financial_admission import AdmissionCode as C
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.financial_evidence import FeeCategory
from alphaforge.paper.models import amount
from alphaforge.paper.readonly_models import check
from alphaforge.paper.reconciliation import _hash

SEMANTICS = "ibkr_financial_evidence_coverage_v1"


class Dimension(StrEnum):
    EXISTING_CONTRACT = "existing_contract"
    D2_SCOPE = "d2_declared_scope"
    D4_SCOPE = "d4_declared_scope"
    D2_PROOF = "d2_independent_completeness"
    D4_PROOF = "d4_independent_applicability_and_bound"


class Code(StrEnum):
    COMPLETE = "COVERAGE_COMPLETE_WITHIN_DECLARED_SCOPE"
    INCOMPLETE = "COVERAGE_INCOMPLETE"
    APPLICABILITY = "APPLICABILITY_UNVERIFIED"
    STALE = "SOURCE_STALE"
    CONFLICT = "CONFLICTING_EVIDENCE"
    UNSUPPORTED = "UNSUPPORTED_REQUIREMENT"
    MISSING = "MISSING_EVIDENCE"
    UNKNOWN = "UNKNOWN_OBLIGATIONS"
    EXPOSURE = "KNOWN_OUTSTANDING_OBLIGATION"
    ZERO = "OBSERVED_ZERO_WITHIN_DECLARED_SCOPE"
    CLOCK = "CLOCK_ROLLBACK_OR_FUTURE_EVIDENCE"
    MALFORMED = "MALFORMED_EVIDENCE"


class SourceForm(StrEnum):
    HISTORICAL_STATEMENT = "HISTORICAL_STATEMENT"
    SNAPSHOT = "SNAPSHOT"
    LIABILITY_COVERAGE = "LIABILITY_COVERAGE"
    PUBLIC_RATES = "PUBLIC_RATES"
    ACCOUNT_FEE_TERMS = "ACCOUNT_FEE_TERMS"


class FeePlan(StrEnum):
    FIXED = "FIXED"
    TIERED = "TIERED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, repr=False)
class SourceDescription:
    """Original source scope and publication facts, all unauthenticated claims.

    correction_through is a claimed cutoff, never a finality certificate.
    A None publication/correction time stays unknown. The evaluator never opens
    source_reference or interprets a matching source hash as verification.
    """

    provenance: e.Provenance
    form: SourceForm
    covered_from: datetime
    covered_through: datetime
    published_at: datetime | None
    correction_through: datetime | None
    limitations: str
    claims_authenticated: bool


@dataclass(frozen=True, repr=False)
class LiabilityDetails:
    source_id: str
    publication_complete: bool | None
    unpublished_obligations: Decimal | None
    unresolved_obligations: bool | None
    external_activity_absent: bool | None
    last_external_activity_at: datetime | None
    corrections_complete: bool | None


@dataclass(frozen=True, repr=False)
class FeeTerms:
    """Coverage declarations for an existing total-candidate FeeBound.

    Text describes attributed minimum/rounding rules; it is not executable pricing.
    Numeric minima are declared disjoint additive charges, already rounded to
    cents. Overlapping or unmodeled charge rules must be marked unsupported.
    max_executions is a declared bound requiring all_possible_executions coverage,
    not a quantity-derived assumption. No affine Alpaca fee rule is imported.
    """

    category: FeeCategory
    per_order_covered: bool | None
    per_fill_covered: bool | None
    minimum_rule: str | None
    rounding_rule: str | None
    per_order_minimum: Decimal | None
    per_fill_minimum: Decimal | None
    max_executions: int | None
    all_possible_executions: bool | None
    total_bound_supported: bool | None
    corrections_covered: bool | None


@dataclass(frozen=True, repr=False)
class FeeDetails:
    source_id: str
    selected_plan: FeePlan
    observed_plan: FeePlan
    contract: e.NativeContract
    route: str
    sides: tuple[Side, ...]
    account_applicability: bool | None
    additional_categories_complete: bool | None
    missing_or_delayed: bool | None
    finality_established: bool | None
    terms: tuple[FeeTerms, ...]


@dataclass(frozen=True, repr=False)
class CoverageInputs:
    schema_version: int
    sources: tuple[SourceDescription, ...]
    liabilities: LiabilityDetails | None
    fees: FeeDetails | None


@dataclass(frozen=True, repr=False)
class CoverageContext:
    """Explicit requested interval and caller-retained UTC/monotonic watermarks.

    These detect supplied clock disagreement, not coherent rollback of all inputs.
    No local or Broker clock is read or authenticated.
    """

    schema_version: int
    required_from: datetime
    required_through: datetime
    evaluated_at: datetime
    evaluated_ns: int
    previous_at: datetime | None
    previous_ns: int | None


@dataclass(frozen=True)
class Finding:
    dimension: Dimension
    outcome: O
    code: Code
    category: FeeCategory | None = None


@dataclass(frozen=True, repr=False)
class CoverageReport:
    schema_version: int
    findings: tuple[Finding, ...]
    input_sha256: str | None

    def outcome_for(self, dimension: Dimension) -> O:
        validate_contract(self, CoverageReport)
        check(self.schema_version == 1)
        if self.input_sha256 is not None:
            check(
                len(self.input_sha256) == 64
                and all(c in "0123456789abcdef" for c in self.input_sha256)
            )
        check(type(dimension) is Dimension)
        found = [f for f in self.findings if f.dimension is dimension]
        if len(set(found)) != len(found):
            return O.INVALID
        for finding in found:
            if finding.outcome is O.CONSISTENT_UNVERIFIED and (
                finding.code not in (Code.COMPLETE, Code.ZERO)
                or dimension in (Dimension.D2_PROOF, Dimension.D4_PROOF)
            ):
                return O.INVALID
        for outcome in (O.INVALID, O.BLOCKED, O.INDETERMINATE):
            if any(f.outcome is outcome for f in found):
                return outcome
        # A zero observation alone, an empty report or a hash cannot manufacture completion.
        if (
            self.input_sha256 is None
            or not any(f.code is Code.COMPLETE for f in found)
            or dimension in (Dimension.D2_PROOF, Dimension.D4_PROOF)
        ):
            return O.INDETERMINATE
        return O.CONSISTENT_UNVERIFIED

    @property
    def outcome(self) -> O:
        outcomes = [self.outcome_for(d) for d in Dimension]
        return next(o for o in (O.INVALID, O.BLOCKED, O.INDETERMINATE) if o in outcomes)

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
        raise TypeError("Financial coverage diagnostics are not authorization")

    def to_json(self) -> str:
        # Reads validate the whole schema; diagnostics never export caller strings or money.
        outcomes = {d.value: self.outcome_for(d).value for d in Dimension}
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcome": self.outcome.value,
                "outcomes": outcomes,
                "findings": [asdict(f) for f in self.findings],
                "authenticated": False,
                "identity_admitted": False,
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
            },
            sort_keys=True,
        )


@decimal_math
def assess_financial_coverage(
    candidate: e.Candidate,
    evidence: e.ExecutionEvidence,
    policy: admission.SimulatedBudgetPolicy,
    inputs: CoverageInputs,
    context: CoverageContext,
) -> CoverageReport:
    """Recompute existing-contract and D2/D4 diagnostics from original supplied claims.

    No report is accepted as input. Complete scope declarations remain unverified;
    independent proof dimensions can never pass, including for synthetic fixtures.
    """
    findings: list[Finding] = []
    digest = None

    def add(d: Dimension, o: O, c: Code, category: FeeCategory | None = None) -> None:
        finding = Finding(d, o, c, category)
        if finding not in findings:
            findings.append(finding)

    def require(d: Dimension, value: bool | None, category: FeeCategory | None = None) -> None:
        if value is not True:
            add(d, O.INDETERMINATE, Code.INCOMPLETE, category)

    try:
        for value, expected in (
            (candidate, e.Candidate),
            (evidence, e.ExecutionEvidence),
            (policy, admission.SimulatedBudgetPolicy),
            (inputs, CoverageInputs),
            (context, CoverageContext),
        ):
            admission._shape(value, expected)
        now = context.evaluated_at
        check(context.required_from <= context.required_through <= now)
        clock_bad = False
        if context.previous_at is None or context.previous_ns is None:
            for d in (Dimension.D2_SCOPE, Dimension.D4_SCOPE):
                add(d, O.INDETERMINATE, Code.MISSING)
        else:
            clock_bad = (
                now < context.previous_at
                or context.evaluated_ns < context.previous_ns
                or (now - context.previous_at) // timedelta(microseconds=1) * 1000
                != context.evaluated_ns - context.previous_ns
            )
        if clock_bad:
            for d in (Dimension.D2_SCOPE, Dimension.D4_SCOPE):
                add(d, O.BLOCKED, Code.CLOCK)

        base = admission.assess_execution_admission(candidate, evidence, policy, evaluated_at=now)
        mapping = {
            C.MISSING: Code.MISSING,
            C.INCOMPLETE: Code.INCOMPLETE,
            C.STALE: Code.STALE,
            C.BINDING: Code.CONFLICT,
            C.EXPOSURE: Code.EXPOSURE,
            C.INVALID: Code.MALFORMED,
        }
        if base.outcome is O.CONSISTENT_UNVERIFIED:
            add(Dimension.EXISTING_CONTRACT, base.outcome, Code.COMPLETE)
        else:
            add(Dimension.EXISTING_CONTRACT, base.outcome, Code.INCOMPLETE)
        for finding in base.findings:
            dimensions = {
                "liabilities": (Dimension.D2_SCOPE,),
                "orders": (Dimension.D2_SCOPE,),
                "fees": (Dimension.D4_SCOPE,),
                "eligibility": (Dimension.D2_SCOPE, Dimension.D4_SCOPE),
                "candidate": (Dimension.D2_SCOPE, Dimension.D4_SCOPE),
                "policy": (Dimension.D2_SCOPE, Dimension.D4_SCOPE),
                "assessment": (Dimension.D2_SCOPE, Dimension.D4_SCOPE),
            }.get(finding.subject, ())
            for d in dimensions:
                add(d, finding.outcome, mapping.get(finding.code, Code.UNSUPPORTED))

        sources: dict[str, SourceDescription] = {}
        references: dict[str, str] = {}
        for source in inputs.sources:
            p = source.provenance
            if p.evidence_id in sources or p.source_reference in references:
                # Even identical copies do not count as independent corroboration.
                for d in (Dimension.D2_SCOPE, Dimension.D4_SCOPE):
                    add(d, O.INVALID, Code.CONFLICT)
            sources[p.evidence_id] = source
            references[p.source_reference] = p.source_sha256
        expected_ids = {
            detail.source_id for detail in (inputs.liabilities, inputs.fees) if detail is not None
        }
        if set(sources) - expected_ids:
            for d in (Dimension.D2_SCOPE, Dimension.D4_SCOPE):
                add(d, O.BLOCKED, Code.CONFLICT)
        if len(expected_ids) != sum(x is not None for x in (inputs.liabilities, inputs.fees)):
            for d in (Dimension.D2_SCOPE, Dimension.D4_SCOPE):
                add(d, O.BLOCKED, Code.CONFLICT)

        def source_check(
            d: Dimension, source_id: str, original: e.Provenance | None, form: SourceForm
        ) -> SourceDescription | None:
            source = sources.get(source_id)
            if source is None:
                add(d, O.INDETERMINATE, Code.MISSING)
                return None
            p = source.provenance
            if original is None:
                # Source-local validation still applies; paired equality is unverified.
                add(d, O.INDETERMINATE, Code.MISSING)
            elif p != original:
                add(d, O.BLOCKED, Code.CONFLICT)
            check(p.started_at <= p.completed_at <= now)
            check(p.completed_at < p.expires_at)
            check(source.covered_from <= source.covered_through <= p.completed_at)
            if source.published_at is None:
                add(d, O.INDETERMINATE, Code.MISSING)
            else:
                check(source.published_at <= p.completed_at)
                if source.form in (SourceForm.LIABILITY_COVERAGE, SourceForm.HISTORICAL_STATEMENT):
                    check(source.covered_through <= source.published_at)
            if source.correction_through is None:
                add(d, O.INDETERMINATE, Code.UNKNOWN)
            else:
                check(source.covered_from <= source.correction_through <= p.completed_at)
                if source.correction_through < context.required_through:
                    add(d, O.INDETERMINATE, Code.INCOMPLETE)
            if p.binding != policy.binding:
                add(d, O.BLOCKED, Code.CONFLICT)
            if p.sdk_version != "1052.1":
                add(d, O.BLOCKED, Code.UNSUPPORTED)
            if source.claims_authenticated:
                add(d, O.BLOCKED, Code.UNSUPPORTED)
            if p.kind not in (e.SourceKind.SYNTHETIC, e.SourceKind.BROKER_OBSERVED):
                add(d, O.INDETERMINATE, Code.UNSUPPORTED)
            if source.form is not form:
                add(d, O.INDETERMINATE, Code.UNSUPPORTED)
            if (
                source.covered_from > context.required_from
                or source.covered_through < context.required_through
            ):
                add(d, O.INDETERMINATE, Code.INCOMPLETE)
            if (
                now >= p.expires_at
                or now - min(p.started_at, source.covered_from)
                >= min(policy.max_age, policy.limits.max_state_age)
                or p.completed_at - p.started_at > policy.max_collection_span
            ):
                add(d, O.BLOCKED, Code.STALE)
            return source

        d = Dimension.D2_SCOPE
        liability, details = evidence.liabilities, inputs.liabilities
        if liability is None or details is None:
            add(d, O.INDETERMINATE, Code.MISSING)
        # Missing foundational coverage cannot suppress independent detail findings.
        if details is not None:
            source = source_check(
                d,
                details.source_id,
                liability.provenance if liability is not None else None,
                SourceForm.LIABILITY_COVERAGE,
            )
            if (
                source is not None
                and liability is not None
                and (
                    source.covered_from != liability.covered_from
                    or source.covered_through != liability.covered_through
                )
            ):
                add(d, O.BLOCKED, Code.CONFLICT)
            require(d, details.publication_complete)
            require(d, details.corrections_complete)
            if details.unpublished_obligations is None or details.unresolved_obligations is None:
                add(d, O.INDETERMINATE, Code.UNKNOWN)
            if (
                details.unpublished_obligations not in (None, Decimal(0))
                or details.unresolved_obligations is True
            ):
                add(d, O.BLOCKED, Code.EXPOSURE)
            if details.external_activity_absent is None:
                add(d, O.INDETERMINATE, Code.UNKNOWN)
            elif details.external_activity_absent is False:
                add(d, O.BLOCKED, Code.EXPOSURE)
            if details.last_external_activity_at is not None:
                check(details.last_external_activity_at <= now)
                add(d, O.BLOCKED, Code.EXPOSURE)
                if details.external_activity_absent is True:
                    add(d, O.INVALID, Code.CONFLICT)
            if liability is not None:
                values = (
                    liability.pending_transfers,
                    liability.gross_adjustments,
                    liability.order_obligations,
                    liability.existing_fees,
                    liability.other_liabilities,
                )
                if all(v == Decimal(0) for v in values):
                    # An observation is not completeness; missing/unsupported source still fails.
                    add(d, O.CONSISTENT_UNVERIFIED, Code.ZERO)

        d = Dimension.D4_SCOPE
        fee, details = evidence.fees, inputs.fees
        if fee is None or details is None:
            add(d, O.INDETERMINATE, Code.MISSING)
        if details is not None:
            source = source_check(
                d,
                details.source_id,
                fee.provenance if fee is not None else None,
                SourceForm.ACCOUNT_FEE_TERMS,
            )
            if source is None or source.form is not SourceForm.ACCOUNT_FEE_TERMS:
                add(d, O.INDETERMINATE, Code.APPLICABILITY)
            if FeePlan.UNKNOWN in (details.selected_plan, details.observed_plan):
                add(d, O.INDETERMINATE, Code.APPLICABILITY)
            elif details.selected_plan is not details.observed_plan:
                add(d, O.BLOCKED, Code.CONFLICT)
            if (
                details.contract != candidate.contract
                or details.route != candidate.contract.exchange
            ):
                add(d, O.BLOCKED, Code.CONFLICT)
            check(len(set(details.sides)) == len(details.sides))
            if (
                candidate.intent.request.side not in details.sides
                or details.account_applicability is not True
            ):
                add(d, O.INDETERMINATE, Code.APPLICABILITY)
            require(d, details.additional_categories_complete)
            if details.missing_or_delayed is None:
                add(d, O.INDETERMINATE, Code.UNKNOWN)
            elif details.missing_or_delayed:
                add(d, O.BLOCKED, Code.INCOMPLETE)
            # A claimed finality certificate has no accepted verifier. False is an
            # honest limitation, never an assumption that correction fees are zero.
            if details.finality_established is True:
                add(d, O.BLOCKED, Code.UNSUPPORTED)
            elif details.finality_established is None:
                add(d, O.INDETERMINATE, Code.UNKNOWN)
            check(len({t.category for t in details.terms}) == len(details.terms))
            if {t.category for t in details.terms} != set(FeeCategory):
                add(d, O.INDETERMINATE, Code.INCOMPLETE)
            bounds = {b.category: b.upper_bound for b in fee.bounds} if fee is not None else None
            for term in details.terms:
                category = term.category
                for flag in (
                    term.per_order_covered,
                    term.per_fill_covered,
                    term.all_possible_executions,
                    term.corrections_covered,
                ):
                    require(d, flag, category)
                if term.total_bound_supported is not True:
                    add(d, O.INDETERMINATE, Code.UNSUPPORTED, category)
                if term.minimum_rule is None or term.rounding_rule is None:
                    add(d, O.INDETERMINATE, Code.MISSING, category)
                if term.per_order_minimum is None or term.per_fill_minimum is None:
                    add(d, O.INDETERMINATE, Code.MISSING, category)
                if term.max_executions is None:
                    add(d, O.INDETERMINATE, Code.INCOMPLETE, category)
                elif not 1 <= term.max_executions <= 2**31 - 1:
                    add(d, O.BLOCKED, Code.UNSUPPORTED, category)
                elif term.per_order_minimum is not None and term.per_fill_minimum is not None:
                    amount(term.per_order_minimum, tick="cent")
                    amount(term.per_fill_minimum, tick="cent")
                    # Necessary floor only, never a derivation of an upper bound.
                    floor = term.per_order_minimum + term.max_executions * term.per_fill_minimum
                    amount(floor)
                    # Comparing to a total bound requires the actual foundational node.
                    if bounds is not None:
                        bound = bounds.get(category)
                        if bound is not None and bound < floor:
                            add(d, O.BLOCKED, Code.CONFLICT, category)

        for d in (Dimension.D2_SCOPE, Dimension.D4_SCOPE):
            if not any(
                f.dimension is d and f.outcome is not O.CONSISTENT_UNVERIFIED for f in findings
            ):
                add(d, O.CONSISTENT_UNVERIFIED, Code.COMPLETE)
        digest = _hash((SEMANTICS, candidate, evidence, policy, inputs, context))
    except (ValueError, TypeError, AttributeError, ArithmeticError, OverflowError):
        for d in (Dimension.EXISTING_CONTRACT, Dimension.D2_SCOPE, Dimension.D4_SCOPE):
            add(d, O.INVALID, Code.MALFORMED)
        digest = None
    # Fixed architecture boundary; caller flags and consistent arithmetic cannot close it.
    for d in (Dimension.D2_PROOF, Dimension.D4_PROOF):
        add(d, O.INDETERMINATE, Code.UNSUPPORTED)
    return CoverageReport(1, tuple(findings), digest)
