"""Offline native fill/fee projection over the existing journal replay.

No decoder, ledger, order state machine, network client or authority issuer.
Even a fully observed quantity is neither authenticated inventory nor settlement.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS, Limits, NativeObservation
from alphaforge.ibkr.execution_admission import _shape
from alphaforge.ibkr.native_persistence import (
    NativeEvidenceJournal,
    NativeJournalBinding,
    RecoveryReport,
    _utc,
)
from alphaforge.paper.fake_models import Reservation, Transmission
from alphaforge.paper.financial_admission import AdmissionOutcome as Outcome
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

    def outcome_for(self, dimension: Dimension) -> Outcome:
        check(type(dimension) is Dimension)
        check(type(self.schema_version) is int and self.schema_version == 1)
        check(type(self.findings) is tuple and len(self.findings) <= 64)
        for f in self.findings:
            check(type(f) is Finding and type(f.dimension) is Dimension)
            check(type(f.outcome) is Outcome and type(f.code) is Code)
        found = [f for f in self.findings if f.dimension is dimension]
        if not found:
            return Outcome.INDETERMINATE
        if len(set(found)) != len(found):
            return Outcome.INVALID
        positives = {Code.CHECKED, Code.FULL}
        if any(
            (f.outcome is Outcome.CONSISTENT_UNVERIFIED) != (f.code in positives) for f in found
        ):
            return Outcome.INVALID
        # These dimensions have no accepted positive verifier in this module.
        if dimension not in {
            Dimension.EVIDENCE,
            Dimension.IDENTITY,
            Dimension.FILLS,
            Dimension.CUMULATIVE,
            Dimension.COMMISSIONS,
        } and any(f.outcome is Outcome.CONSISTENT_UNVERIFIED for f in found):
            return Outcome.INVALID
        for outcome in (Outcome.INVALID, Outcome.BLOCKED, Outcome.INDETERMINATE):
            if any(f.outcome is outcome for f in found):
                return outcome
        return Outcome.CONSISTENT_UNVERIFIED

    @property
    def outcome(self) -> Outcome:
        outcomes = tuple(self.outcome_for(d) for d in Dimension)
        return next(
            o for o in (Outcome.INVALID, Outcome.BLOCKED, Outcome.INDETERMINATE) if o in outcomes
        )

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
        outcomes = {d.value: self.outcome_for(d).value for d in Dimension}
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcome": self.outcome.value,
                "outcomes": outcomes,
                "findings": [
                    {
                        "dimension": f.dimension.value,
                        "outcome": f.outcome.value,
                        "code": f.code.value,
                    }
                    for f in self.findings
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
            return _project(binding, recovery, evaluated_at, sell)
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
