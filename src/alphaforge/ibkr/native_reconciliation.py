"""Offline native fill/fee projection over the existing journal replay.

No decoder, ledger, order state machine, network client or authority issuer.
Even a fully observed quantity is neither authenticated inventory nor settlement.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.callback_bridge import (
    DEFAULT_LIMITS,
    Limits,
    NativeObservation,
    replay_native_captures,
)
from alphaforge.ibkr.execution_admission import _shape
from alphaforge.ibkr.native_persistence import (
    NativeEvidenceJournal,
    NativeJournalBinding,
    RecoveryReport,
    _source_data,
    _utc,
    sell_echo_terms,
)
from alphaforge.ibkr.paper_sell_callbacks import SellEchoTerms
from alphaforge.paper.fake_models import Reservation, Transmission
from alphaforge.paper.financial_admission import AdmissionOutcome as Outcome
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.readonly_models import check
from alphaforge.paper.storage import StorageError

SEMANTICS = "ibkr_native_fill_fee_reconciliation_v1"
ZERO = Decimal(0)


class Dimension(StrEnum):
    EVIDENCE = "evidence_consistency"
    IDENTITY = "order_identity_consistency"
    FILLS = "observed_execution_coverage"
    CUMULATIVE = "reported_cumulative_consistency"
    COMMISSIONS = "commission_association"
    REMAINDER = "remaining_quantity_uncertainty"
    HISTORY = "source_history_completeness"
    STATUS = "status_quantity_comparison"
    PRICE = "native_price_semantics"
    FINALITY = "fee_finality"
    RESERVATIONS = "reservation_implications"
    SELL = "later_sell_eligibility"


class Code(StrEnum):
    CHECKED = "observed_claims_consistent"
    MISSING = "evidence_missing"
    INVALID = "invalid_input"
    JOURNAL = "journal_unavailable_or_replay_rejected"
    QUARANTINE = "source_quarantined"
    STALE = "source_history_missing_gapped_or_stale"
    IDENTITY = "exact_identity_or_intent_conflict"
    PARTIAL = "partial_observed_quantity"
    FULL = "original_quantity_observed"
    EXCESS = "observed_quantity_exceeds_original"
    OVERLAP = "cumulative_intervals_overlap"
    GAP = "cumulative_quantity_has_unobserved_gap"
    FEES_MISSING = "commission_missing"
    ORPHAN = "orphan_commission_unresolved"
    CORRECTION = "unsupported_commission_revision"
    UNKNOWN = "independent_verification_unavailable"
    STATUS = "native_status_is_identity_only"
    PRICE = "native_price_is_not_exact_executable_price"
    FINALITY = "observed_fees_are_not_final_or_all_fill_bounds"
    RETAIN = "retain_full_original_reservation_claim"
    TRANSMISSION = "network_transmission_outcome_unverified"
    OWNERSHIP = "independent_owned_shares_required"
    INVENTORY = "complete_current_reservation_inventory_required"
    OTHER = "other_orders_reserve_shares"
    EXTERNAL = "external_sale_or_adjustment_unresolved"
    EXTERNAL_UNKNOWN = "external_activity_unverified"
    INSUFFICIENT = "insufficient_claimed_unreserved_shares"
    APPROVAL = "fresh_independent_sell_approval_required"
    CONTRACT = "inventory_funding_fee_recovery_contract_not_accepted"
    BUY = "buy_execution_not_fully_observed"


@dataclass(frozen=True, slots=True)
class Finding:
    dimension: Dimension
    outcome: Outcome
    code: Code


@dataclass(frozen=True, repr=False)
class SellClaims:
    """Optional existing inventory claims, never proof or consent.

    requested_quantity describes a hypothetical later SELL. External activity is
    a diagnostic declaration only; even False cannot authenticate its absence.
    """

    requested_quantity: Decimal
    position: e.PositionOwnership | None = None
    local: e.LocalReservations | None = None
    external_activity: bool | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ReconciliationReport:
    schema_version: int
    findings: tuple[Finding, ...]
    native: NativeObservation | None = None
    observed_quantity: Decimal | None = None
    unobserved_order_quantity: Decimal | None = None
    observed_fee_total: Decimal | None = None
    associated_fees: int | None = None
    missing_fees: int | None = None
    orphan_fees: int | None = None
    reservation_claim: Reservation | None = None
    transmission_claim: Transmission | None = None

    # Private original-order scalar needed to validate FULL; never an authority.
    original_quantity: Decimal | None = None

    # Original replay context; private diagnostics, never authentication or JSON fields.
    replay_limits: Limits = DEFAULT_LIMITS
    replay_wrapper_type: type | None = None
    replay_sell_terms: SellEchoTerms | None = None

    def __post_init__(self) -> None:
        self._validated_outcomes()  # Same boundary as every subsequent read; no validity cache.

    def _validated_outcomes(self) -> tuple[bool, dict[Dimension, Outcome]]:
        # Preserve the established fixed exception for malformed public grammar.
        check(type(self) is ReconciliationReport)
        check(type(self.schema_version) is int and self.schema_version == 1)
        check(type(self.findings) is tuple and len(self.findings) <= 64)
        for f in self.findings:
            check(type(f) is Finding and type(f.dimension) is Dimension)
            check(type(f.outcome) is Outcome and type(f.code) is Code)
        valid = _report_invariants(self)
        outcomes = {}
        for dimension in Dimension:
            found = [f.outcome for f in self.findings if f.dimension is dimension]
            outcomes[dimension] = (
                _aggregate(found)
                if valid and found
                else Outcome.INDETERMINATE
                if valid
                else Outcome.INVALID
            )
        return valid, outcomes

    def outcome_for(self, dimension: Dimension) -> Outcome:
        check(type(dimension) is Dimension)
        return self._validated_outcomes()[1][dimension]

    @property
    def outcome(self) -> Outcome:
        return _aggregate(tuple(self._validated_outcomes()[1].values()))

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

    @property
    def reservation_released(self) -> bool:
        return False

    @property
    def sell_authorized(self) -> bool:
        return False

    @property
    def actual_remaining_quantity(self) -> None:
        return None

    @property
    def final_fee_total(self) -> None:
        return None

    @property
    def all_fill_fee_upper_bound(self) -> None:
        return None

    def __bool__(self) -> bool:
        raise TypeError("Native reconciliation is not financial or execution authority")

    def to_json(self) -> str:
        """Fixed enum diagnostics only; no identifiers, hashes, counts or amounts."""
        valid, outcomes = self._validated_outcomes()
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcome": _aggregate(tuple(outcomes.values())).value,
                "outcomes": {d.value: value.value for d, value in outcomes.items()},
                "report_valid": valid,
                "findings": [
                    {
                        "dimension": f.dimension.value,
                        "outcome": f.outcome.value,
                        "code": f.code.value,
                    }
                    for f in (self.findings if valid else ())
                ],
                "authenticated": False,
                "identity_admitted": False,
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
                "sell_authorized": False,
                "reservation_released": False,
                "history_coverage_verified": False,
                "fee_finality_verified": False,
                "inventory_verified": False,
                "settlement_verified": False,
                "execution_fenced": True,
                "recovery_required": True,
            },
            sort_keys=True,
        )


def _aggregate(outcomes: tuple[Outcome, ...] | list[Outcome]) -> Outcome:
    return next(
        (o for o in (Outcome.INVALID, Outcome.BLOCKED, Outcome.INDETERMINATE) if o in outcomes),
        Outcome.CONSISTENT_UNVERIFIED,
    )


# Closed report grammar, not another execution/reconciliation state machine.
_POSITIVE = {
    Dimension.EVIDENCE: Code.CHECKED,
    Dimension.IDENTITY: Code.CHECKED,
    Dimension.FILLS: Code.FULL,
    Dimension.CUMULATIVE: Code.CHECKED,
    Dimension.COMMISSIONS: Code.CHECKED,
}
_UNKNOWN = {
    Dimension.EVIDENCE: {Code.MISSING},
    Dimension.IDENTITY: {Code.MISSING},
    Dimension.FILLS: {Code.MISSING, Code.PARTIAL},
    Dimension.CUMULATIVE: {Code.MISSING, Code.GAP},
    Dimension.COMMISSIONS: {Code.MISSING, Code.FEES_MISSING, Code.ORPHAN},
    Dimension.REMAINDER: {Code.UNKNOWN},
    Dimension.HISTORY: {Code.UNKNOWN, Code.STALE},
    Dimension.STATUS: {Code.STATUS},
    Dimension.PRICE: {Code.PRICE},
    Dimension.FINALITY: {Code.FINALITY},
    Dimension.RESERVATIONS: {Code.RETAIN, Code.TRANSMISSION},
    Dimension.SELL: {
        Code.CONTRACT,
        Code.APPROVAL,
        Code.BUY,
        Code.FEES_MISSING,
        Code.OWNERSHIP,
        Code.INVENTORY,
        Code.EXTERNAL_UNKNOWN,
        Code.STALE,
    },
}
_BLOCKED = {
    Dimension.EVIDENCE: {Code.QUARANTINE},
    Dimension.IDENTITY: {Code.QUARANTINE, Code.IDENTITY},
    Dimension.FILLS: {Code.QUARANTINE, Code.EXCESS},
    Dimension.CUMULATIVE: {Code.QUARANTINE, Code.OVERLAP},
    Dimension.COMMISSIONS: {Code.QUARANTINE, Code.CORRECTION},
    Dimension.SELL: {
        Code.OWNERSHIP,
        Code.INVENTORY,
        Code.OTHER,
        Code.EXTERNAL,
        Code.INSUFFICIENT,
        Code.IDENTITY,
    },
}
_INVALID = {Dimension.EVIDENCE: {Code.INVALID, Code.JOURNAL}, Dimension.SELL: {Code.INVALID}}


def _same_replay_value(expected: object, supplied: object) -> bool:
    """Compare the bounded replay tree without coercion or NaN inequality.

    Walk only the shape produced by existing replay. Invalid numeric evidence must
    retain its quarantine diagnosis; float/Decimal representations remain exact.
    """
    if type(expected) is not type(supplied):
        return False
    if is_dataclass(expected):
        return all(
            _same_replay_value(getattr(expected, f.name), getattr(supplied, f.name))
            for f in fields(expected)
        )
    if type(expected) is tuple:
        return len(expected) == len(supplied) and all(
            _same_replay_value(a, b) for a, b in zip(expected, supplied, strict=True)
        )
    if type(expected) is float:
        return expected.hex() == supplied.hex()
    if type(expected) is Decimal:
        return expected.as_tuple() == supplied.as_tuple()
    return expected == supplied


@decimal_math
def _report_invariants(r: ReconciliationReport) -> bool:
    """Bounded internal agreement only; never authenticate a constructed report.

    Reuse native capture replay with the journal's limits and pinned wrapper context.
    Journal provenance validation remains exclusively at its original boundary.
    No positive finding is added and no caller's contradictory field is repaired.
    """
    try:
        check(len(set(r.findings)) == len(r.findings))
        for dimension in Dimension:
            found = [f for f in r.findings if f.dimension is dimension]
            if any(f.code is Code.MISSING for f in found):
                check(len(found) == 1)
            if dimension in (
                Dimension.EVIDENCE,
                Dimension.IDENTITY,
                Dimension.FILLS,
                Dimension.REMAINDER,
                Dimension.STATUS,
                Dimension.PRICE,
                Dimension.FINALITY,
            ):
                check(len(found) <= 1)
        positive = set()
        for f in r.findings:
            if f.outcome is Outcome.CONSISTENT_UNVERIFIED:
                check(_POSITIVE.get(f.dimension) is f.code)
                check(sum(x.dimension is f.dimension for x in r.findings) == 1)
                positive.add(f.dimension)
            else:
                allowed = {
                    Outcome.INDETERMINATE: _UNKNOWN,
                    Outcome.BLOCKED: _BLOCKED,
                    Outcome.INVALID: _INVALID,
                }[f.outcome]
                check(f.code in allowed.get(f.dimension, set()))
        for value in (r.observed_quantity, r.unobserved_order_quantity, r.original_quantity):
            if value is not None:
                check(type(value) is Decimal and o.number(value) <= 10**9)
        if r.original_quantity is not None:
            check(
                r.original_quantity > 0
                and r.original_quantity == r.original_quantity.to_integral_value()
            )
        if r.observed_fee_total is not None:
            value = r.observed_fee_total
            check(type(value) is Decimal and value.is_finite())
            check(not value.is_signed() and 0 <= value <= 4096 * Decimal("1e18"))
            check(-18 <= value.as_tuple().exponent <= 18 and len(value.as_tuple().digits) <= 42)
        counts = (r.associated_fees, r.missing_fees, r.orphan_fees)
        check(all(v is None or type(v) is int and 0 <= v <= 4096 for v in counts))
        check(all(v is None for v in counts) or all(v is not None for v in counts))
        if r.reservation_claim is not None:
            validate_contract(r.reservation_claim, Reservation)
        check(r.transmission_claim is None or type(r.transmission_claim) is Transmission)
        snapshot = None
        if r.native is not None:
            _source_data(r.native)  # Existing exact types, policy and capture byte/count bounds.
            source = r.native.observation
            check(source.status == "INCOMPLETE")  # Native mode never claims scoped COMPLETE.
            check(type(source.events) is tuple and len(source.events) <= 4096)
            check(type(source.problems) is tuple and len(source.problems) <= 4096)
            check(all(type(p) is str and len(p) <= 4096 for p in source.problems))
            replayed = replay_native_captures(
                source.policy,
                client_id=source.connection_client_id,
                limits=r.replay_limits,
                started_ns=source.started_ns,
                observed_ns=source.observed_ns,
                captures=source.captures,
                problems=source.problems,
                wrapper_type=r.replay_wrapper_type,
                sell_terms=r.replay_sell_terms,
            )
            # Compare, never repair: retain every capture and diagnosis. This checks
            # derived events/snapshot AND source scope, generation and time bounds.
            check(_same_replay_value(replayed.observation, source))
            snapshot = source.snapshot
            if snapshot is not None:
                check(type(snapshot) is o.Snapshot and snapshot.policy == source.policy)
                check(snapshot.events == source.events)
                check(o.replay(source.policy, source.events, complete=False) == snapshot)
        usable = snapshot is not None and r.native.status != "QUARANTINED"
        totals = (r.observed_quantity, r.unobserved_order_quantity, r.observed_fee_total)
        if not usable:
            check(not positive and all(v is None for v in (*totals, *counts)))
            return True
        source = r.native.observation
        if positive:
            check(
                bool(source.captures)
                and snapshot.connected
                and snapshot.managed
                and not snapshot.faulted
                and source.order_scope == "api_client"
            )
            check(len(source.policy.native_orders) == 1)
            check(
                type(source.connection_client_id) is int
                and source.connection_client_id == source.policy.native_orders[0].clientId
            )
            check(
                all(
                    type(t) is int and t >= 0
                    for t in (source.started_ns, source.observed_ns, source.deadline_ns)
                )
            )
            check(source.started_ns <= source.observed_ns < source.deadline_ns)
        executions = snapshot.executions
        fees = tuple(r.native.fee_for(x.execId) for x in executions)
        associated = tuple(f for f in fees if f is not None)
        expected_counts = (
            len(associated),
            len(r.native.missing_commissions),
            len(r.native.orphan_commissions),
        )
        if any(v is not None for v in counts):
            check(counts == expected_counts)
        expected_fee = (
            sum((o.number(f.commissionAndFees, price=True) for f in associated), ZERO)
            if associated
            else None
        )
        if r.observed_fee_total is not None:
            check(r.observed_fee_total == expected_fee)
            check(r.associated_fees == len(associated))
        if r.observed_quantity is not None or r.unobserved_order_quantity is not None:
            check(bool(executions) and r.original_quantity is not None)
            check(r.observed_quantity == sum((x.shares for x in executions), ZERO))
            check(r.unobserved_order_quantity == r.original_quantity - r.observed_quantity)
            check(all(x.cumQty <= r.original_quantity for x in executions))
        if positive - {Dimension.EVIDENCE}:
            check(Dimension.EVIDENCE in positive and bool(executions))
        if Dimension.IDENTITY in positive:
            check(all(x.identity == source.policy.native_orders[0] for x in executions))
        if Dimension.CUMULATIVE in positive:
            running = ZERO
            for x in sorted(executions, key=lambda x: x.cumQty):
                running += x.shares
                check(x.cumQty == running)
        if Dimension.FILLS in positive:
            check(Dimension.IDENTITY in positive and Dimension.CUMULATIVE in positive)
            check(r.original_quantity is not None and r.observed_quantity == r.original_quantity)
            check(r.unobserved_order_quantity == ZERO)
        if Dimension.COMMISSIONS in positive:
            check(Dimension.IDENTITY in positive and r.native.status == "CONSISTENT_UNVERIFIED")
            check(counts == (len(executions), 0, 0))
            check(r.observed_fee_total is not None and r.observed_fee_total == expected_fee)
            check(
                all(
                    f.execId.rpartition(".")[0] and f.execId.rpartition(".")[2] == "01"
                    for f in snapshot.commissions
                )
            )
        for f in r.findings:
            if f.dimension is Dimension.COMMISSIONS:
                if f.code is Code.FEES_MISSING:
                    check(r.missing_fees is not None and r.missing_fees > 0)
                elif f.code is Code.ORPHAN:
                    check(r.orphan_fees is not None and r.orphan_fees > 0)
                elif f.code is Code.MISSING:
                    check(not executions and not snapshot.commissions)
            if f.dimension is Dimension.FILLS and f.code is Code.PARTIAL:
                check(r.observed_quantity is not None and r.observed_quantity > 0)
                check(r.unobserved_order_quantity is not None and r.unobserved_order_quantity > 0)
        suppressed = any(
            f.dimension in _POSITIVE and f.outcome in (Outcome.BLOCKED, Outcome.INVALID)
            for f in r.findings
        )
        if suppressed:
            check(all(v is None for v in totals))
        return True
    except (ValueError, TypeError, AttributeError, ArithmeticError, KeyError):
        return False


def reconcile_native_journal(
    binding: NativeJournalBinding,
    policy: o.Policy,
    *,
    evaluated_at: datetime,
    limits: Limits = DEFAULT_LIMITS,
    wrapper_type: type | None = None,
    sell: SellClaims | None = None,
) -> ReconciliationReport:
    """Reopen/replay original sources under the registered journal's existing lease.

    No cached report/snapshot is accepted. No append, recovery retry, schema
    migration or financial booking occurs. Existing SQLite open/lease/recovery
    housekeeping still applies; this is not an OS read-only SQLite connection.
    """
    try:
        _utc(evaluated_at)
        with NativeEvidenceJournal.open(
            binding, policy, limits=limits, wrapper_type=wrapper_type
        ) as j:
            recovery = j.report(evaluated_at=evaluated_at)
            return _project(binding, recovery, evaluated_at, sell, limits, wrapper_type)
    except StorageError:
        return _unavailable(Code.JOURNAL)
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        return _unavailable(Code.INVALID)


def _unavailable(code: Code) -> ReconciliationReport:
    return ReconciliationReport(
        1,
        (
            Finding(Dimension.EVIDENCE, Outcome.INVALID, code),
            Finding(Dimension.RESERVATIONS, Outcome.INDETERMINATE, Code.RETAIN),
            Finding(Dimension.SELL, Outcome.INDETERMINATE, Code.CONTRACT),
        ),
    )


@decimal_math
def _project(
    binding: NativeJournalBinding,
    recovery: RecoveryReport,
    now: datetime,
    sell: SellClaims | None,
    limits: Limits,
    wrapper_type: type | None,
) -> ReconciliationReport:
    findings: list[Finding] = []

    def add(d: Dimension, c: Code, result: Outcome = Outcome.INDETERMINATE) -> None:
        f = Finding(d, result, c)
        if f not in findings:
            findings.append(f)

    native = recovery.native
    snapshot = None if native is None else native.observation.snapshot
    quantity = remainder = fees = associated = missing = orphan = None
    add(Dimension.HISTORY, Code.UNKNOWN)
    if recovery.incomplete:
        add(Dimension.HISTORY, Code.STALE)
    add(Dimension.REMAINDER, Code.UNKNOWN)
    add(Dimension.STATUS, Code.STATUS)
    add(Dimension.PRICE, Code.PRICE)
    add(Dimension.FINALITY, Code.FINALITY)
    add(Dimension.RESERVATIONS, Code.RETAIN)
    add(Dimension.RESERVATIONS, Code.TRANSMISSION)
    add(Dimension.SELL, Code.CONTRACT)
    add(Dimension.SELL, Code.APPROVAL)
    # Missing/stale evidence cannot be promoted through a positive fill subtotal.
    if recovery.quarantine or (native is not None and native.status == "QUARANTINED"):
        for d in (
            Dimension.EVIDENCE,
            Dimension.IDENTITY,
            Dimension.FILLS,
            Dimension.CUMULATIVE,
            Dimension.COMMISSIONS,
        ):
            add(d, Code.QUARANTINE, Outcome.BLOCKED)
    elif snapshot is None:
        for d in (
            Dimension.EVIDENCE,
            Dimension.IDENTITY,
            Dimension.FILLS,
            Dimension.CUMULATIVE,
            Dimension.COMMISSIONS,
        ):
            add(d, Code.MISSING)
    else:
        add(Dimension.EVIDENCE, Code.CHECKED, Outcome.CONSISTENT_UNVERIFIED)
        executions = snapshot.executions  # Existing reducer already deduplicated exact execId.
        expected_side = "BOT" if binding.prepared.intent.request.side is Side.BUY else "SLD"
        if any(x.identity != binding.native_order or x.side != expected_side for x in executions):
            add(Dimension.IDENTITY, Code.IDENTITY, Outcome.BLOCKED)
        elif executions:
            add(Dimension.IDENTITY, Code.CHECKED, Outcome.CONSISTENT_UNVERIFIED)
        else:
            add(Dimension.IDENTITY, Code.MISSING)
        if executions:
            quantity = sum((x.shares for x in executions), ZERO)
            total = Decimal(binding.prepared.intent.request.quantity)
            if quantity > total or any(x.cumQty > total for x in executions):
                add(Dimension.FILLS, Code.EXCESS, Outcome.BLOCKED)
            else:
                remainder = total - quantity  # Unobserved quantity, NOT remote open remainder.
                add(
                    Dimension.FILLS,
                    Code.FULL if remainder == 0 else Code.PARTIAL,
                    Outcome.CONSISTENT_UNVERIFIED if remainder == 0 else Outcome.INDETERMINATE,
                )
            # Intervals are an arithmetic compatibility test, not a new event order.
            # Original capture/execution ordering and representations stay untouched.
            upper = ZERO
            for x in sorted(executions, key=lambda x: x.cumQty):
                lower = x.cumQty - x.shares
                if lower < upper:
                    add(Dimension.CUMULATIVE, Code.OVERLAP, Outcome.BLOCKED)
                elif lower > upper:
                    add(Dimension.CUMULATIVE, Code.GAP)
                upper = x.cumQty
            if not any(f.dimension is Dimension.CUMULATIVE for f in findings):
                add(Dimension.CUMULATIVE, Code.CHECKED, Outcome.CONSISTENT_UNVERIFIED)
        else:
            add(Dimension.FILLS, Code.MISSING)
            add(Dimension.CUMULATIVE, Code.MISSING)
        missing = len(native.missing_commissions)
        orphan = len(native.orphan_commissions)
        attached = tuple(native.fee_for(x.execId) for x in executions)
        observed = tuple(f for f in attached if f is not None)
        associated = len(observed)
        correction = any(
            not f.execId.rpartition(".")[0] or f.execId.rpartition(".")[2] != "01"
            for f in snapshot.commissions
        )
        if correction:
            add(Dimension.COMMISSIONS, Code.CORRECTION, Outcome.BLOCKED)
        else:
            # Shortest-round-trip native representations, NOT exact fees or a bound.
            # None means no associated observation; explicit supported 0 remains 0.
            fees = (
                sum((o.number(f.commissionAndFees, price=True) for f in observed), ZERO)
                if observed
                else None
            )
        if missing:
            add(Dimension.COMMISSIONS, Code.FEES_MISSING)
        if orphan:
            add(Dimension.COMMISSIONS, Code.ORPHAN)
        if not executions and not orphan:
            add(Dimension.COMMISSIONS, Code.MISSING)
        if executions and not missing and not orphan and not correction:
            add(Dimension.COMMISSIONS, Code.CHECKED, Outcome.CONSISTENT_UNVERIFIED)
    if any(
        f.dimension
        in (Dimension.IDENTITY, Dimension.FILLS, Dimension.CUMULATIVE, Dimension.COMMISSIONS)
        and f.outcome in (Outcome.BLOCKED, Outcome.INVALID)
        for f in findings
    ):
        # Retain conflicting sources without presenting usable financial totals.
        quantity = remainder = fees = None
        # Suppression must also invalidate completion claims that require those totals.
        findings = [
            Finding(f.dimension, Outcome.BLOCKED, Code.QUARANTINE)
            if f.dimension in (Dimension.FILLS, Dimension.COMMISSIONS)
            and f.code in (Code.FULL, Code.PARTIAL, Code.CHECKED)
            else f
            for f in findings
        ]
    if missing:
        add(Dimension.SELL, Code.FEES_MISSING)
    if (
        binding.prepared.intent.request.side is not Side.BUY
        or quantity is None
        or remainder != 0
        or any(f.outcome in (Outcome.BLOCKED, Outcome.INVALID) for f in findings)
    ):
        add(Dimension.SELL, Code.BUY)
    _sell_findings(binding, sell, now, add)
    return ReconciliationReport(
        1,
        tuple(findings),
        native,
        quantity,
        remainder,
        fees,
        associated,
        missing,
        orphan,
        recovery.reservation_claim,
        recovery.transmission_claim,
        Decimal(binding.prepared.intent.request.quantity),
        limits,
        wrapper_type,
        sell_echo_terms(binding),
    )


def _sell_findings(
    binding: NativeJournalBinding, sell: SellClaims | None, now: datetime, add: Callable[..., None]
) -> None:
    add(Dimension.SELL, Code.OWNERSHIP)
    add(Dimension.SELL, Code.INVENTORY)
    add(Dimension.SELL, Code.EXTERNAL_UNKNOWN)
    if sell is None:
        return
    try:
        _shape(sell, SellClaims)
        check(0 < sell.requested_quantity <= 10**9)
        check(sell.requested_quantity == sell.requested_quantity.to_integral_value())
        position, local = sell.position, sell.local
        for value in (position, local):
            if value is None:
                continue
            p = value.provenance
            contract = (
                value.contract if type(value) is e.PositionOwnership else value.share_contract
            )
            if (
                p.binding != binding.owner
                or contract.con_id != binding.native_order.conId
                or contract.symbol != binding.native_order.symbol
                or contract.currency != "USD"
                or contract.security_type != "STK"
                or contract.multiplier != ""
            ):
                add(Dimension.SELL, Code.IDENTITY, Outcome.BLOCKED)
            if (
                not p.started_at <= p.completed_at <= now < p.expires_at
                or now - p.started_at >= binding.max_age
                or p.sdk_version != "1052.1"
            ):
                add(Dimension.SELL, Code.STALE)
        if sell.external_activity is True:
            add(Dimension.SELL, Code.EXTERNAL, Outcome.BLOCKED)
        if local is not None:
            if local.other_share_reservations_present is True or local.shares not in (None, ZERO):
                add(Dimension.SELL, Code.OTHER, Outcome.BLOCKED)
            if local.unresolved is True:
                add(Dimension.SELL, Code.INVENTORY, Outcome.BLOCKED)
        if position is not None:
            if position.ownership_supported is False:
                add(Dimension.SELL, Code.OWNERSHIP, Outcome.BLOCKED)
            q, free = position.quantity, position.unreserved_shares
            if q is not None and free is not None:
                check(free <= q)
                if free < sell.requested_quantity:
                    add(Dimension.SELL, Code.INSUFFICIENT, Outcome.BLOCKED)
                if local is not None and local.shares is not None:
                    check(q - local.shares == free)
            elif q is not None and q < sell.requested_quantity:
                add(Dimension.SELL, Code.INSUFFICIENT, Outcome.BLOCKED)
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        add(Dimension.SELL, Code.INVALID, Outcome.INVALID)
