"""Offline assessment of canonical lifecycle and native evidence journals.

Every public read reacquires the local leases and replays original committed
sources. No cached verdict, owner restart, repair, transport or financial action.
Caller-retained expectations are local consistency pins, not authentication.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from alphaforge.ibkr import native_reconciliation as fees
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.activation_io import _private_directory
from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS, Limits
from alphaforge.ibkr.native_persistence import NativeEvidenceJournal, NativeJournalBinding, _utc
from alphaforge.ibkr.supervised_lifecycle import JOURNAL_PROFILE, _SimulationCore, initial_binding
from alphaforge.paper.codec import dumps
from alphaforge.paper.durable_execution import PROFILE, ExecutionBinding
from alphaforge.paper.fake_models import Reservation, Transmission, check
from alphaforge.paper.financial_admission import AdmissionOutcome as Outcome
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.local_inventory import _file_info
from alphaforge.paper.storage import StateStore

SEMANTICS = "ibkr_crash_recovery_assessment_v1"


class Dimension(StrEnum):
    JOURNAL = "local_journal_integrity"
    TRANSACTION = "local_transaction_completeness"
    BINDING = "lifecycle_native_correspondence"
    OWNER = "local_owner_expectations"
    EVIDENCE = "committed_native_evidence"
    FILLS = "fill_coverage"
    FEES = "commission_coverage"
    STATUS = "order_status_consistency"
    TRANSMISSION = "remote_transmission_uncertainty"
    FRESHNESS = "original_evidence_freshness"
    HISTORY = "account_history_completeness"
    FINANCIAL = "financial_inventory_uncertainty"
    FENCE = "persisted_kill_switch"
    EXTERNAL = "external_fencing_limitations"
    REVIEW = "independent_recovery_authorization"


class Code(StrEnum):
    VERIFIED = "local_replay_verified"
    INTERRUPTED = "interrupted_transaction_retained"
    MISSING = "required_evidence_missing"
    REJECTED = "registration_or_replay_rejected"
    MATCHED = "supplied_evidence_corresponds"
    CONFLICT = "supplied_evidence_conflicts"
    COVERAGE = "native_coverage_assessed"
    STALE = "original_evidence_incomplete_or_stale"
    UNKNOWN = "independent_broker_outcome_unknown"
    RETAIN = "no_booking_credit_or_reservation_release"
    KILLED = "committed_kill_switch_on"
    STOP_REQUIRED = "durable_stop_not_established"
    LOCAL_ONLY = "clone_rollback_external_client_not_excluded"
    AUTHORIZATION = "separate_contract_and_authorization_required"
    STATUS = "native_status_does_not_prove_fills_or_fees"


@dataclass(frozen=True, slots=True)
class Finding:
    dimension: Dimension
    outcome: Outcome
    code: Code


@dataclass(frozen=True, repr=False)
class RecoveryContext:
    """Retain independently of journals; do not derive replacement pins on failure.

    expected_epoch is the CURRENT committed lifecycle incarnation, not the native
    acquisition owner. native.owner retains its original initial_binding. Optional
    tips detect changes relative to caller-held history; they are not a trusted
    monotonic authority and cannot disprove a coherent rollback of all inputs.
    """

    schema_version: int
    local: ExecutionBinding
    private_root: str
    expected_epoch: int
    expected_policy_sha256: str
    evaluated_at: datetime
    native: NativeJournalBinding | None = None
    native_policy: o.Policy | None = None
    expected_local_tip: str | None = None
    expected_native_tip: str | None = None
    expected_profile: str = JOURNAL_PROFILE
    limits: Limits = DEFAULT_LIMITS
    wrapper_type: type | None = None


@dataclass(frozen=True, repr=False)
class _Assessment:
    findings: tuple[Finding, ...]
    transmission: Transmission | None = None
    reservation: Reservation | None = None
    native: fees.ReconciliationReport | None = None


def _aggregate(findings: tuple[Finding, ...]) -> Outcome:
    values = tuple(f.outcome for f in findings)
    return next(
        (x for x in (Outcome.INVALID, Outcome.BLOCKED, Outcome.INDETERMINATE) if x in values),
        Outcome.CONSISTENT_UNVERIFIED if values else Outcome.INDETERMINATE,
    )


def _unknowns() -> tuple[Finding, ...]:
    return tuple(
        Finding(d, Outcome.INDETERMINATE, c)
        for d, c in (
            (Dimension.TRANSMISSION, Code.UNKNOWN),
            (Dimension.STATUS, Code.STATUS),
            (Dimension.HISTORY, Code.UNKNOWN),
            (Dimension.FINANCIAL, Code.RETAIN),
            (Dimension.EXTERNAL, Code.LOCAL_ONLY),
            (Dimension.REVIEW, Code.AUTHORIZATION),
        )
    )


def _failed(*, possible_send: bool = False) -> _Assessment:
    return _Assessment(
        tuple(Finding(d, Outcome.INVALID, Code.REJECTED) for d in Dimension) + _unknowns(),
        # A readable but invalid journal cannot establish NOT_SENT. This is a
        # conservative risk classification, never a recovered transmission fact.
        Transmission.POTENTIALLY_SENT if possible_send else None,
    )


def _digest(value: str) -> None:
    check(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None)


def _private_path(path: str, root: str) -> None:
    check(type(root) is str and type(path) is str)
    p, r = Path(path), Path(root)
    check(p.is_absolute() and r.is_absolute() and p == p.resolve() and r == r.resolve())
    check(p.parent == r and p.suffix == ".sqlite3")
    check(100 <= p.stat().st_size <= 64 * 1024 * 1024)
    fd = _private_directory(r)
    os.close(fd)
    for file in (p, p.with_name(p.name + ".lock")):
        fd = os.open(file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            _file_info(file, fd)
        finally:
            os.close(fd)


def _assess(context: RecoveryContext) -> _Assessment:
    try:
        return _assess_sources(context)
    except Exception:
        return _failed()


def _assess_sources(context: RecoveryContext) -> _Assessment:
    """No exceptions containing private source text escape this boundary."""
    store = None
    possible_send = False
    try:
        check(type(context) is RecoveryContext)
        check(type(context.schema_version) is int and context.schema_version == 1)
        validate_contract(context.local, ExecutionBinding)
        check(type(context.expected_epoch) is int and context.expected_epoch > 0)
        _digest(context.expected_policy_sha256)
        _utc(context.evaluated_at)
        for tip in (context.expected_local_tip, context.expected_native_tip):
            if tip is not None:
                _digest(tip)
        _private_path(context.local.path, context.private_root)
        store = StateStore(Path(context.local.path), create=False, timeout=0.1, execution=True)
        header, entries, checkpoint = store.read()
        possible_send = True
        check(context.expected_profile in (JOURNAL_PROFILE, PROFILE))
        check(header["profile"] == context.expected_profile)
        check(header["policy"] == context.expected_policy_sha256)
        if context.expected_local_tip is not None:
            check(store._head == context.expected_local_tip)
        # The existing canonical replay owns all financial and lifecycle semantics.
        # Its historical private playback is never a live or caller transport.
        replica = _SimulationCore.__new__(_SimulationCore)
        replica._initialize_memory(context.local, lambda: context.evaluated_at)
        pending = replica._load_history(header, entries, checkpoint)
        # _load_history now proves the actual incomplete prefix before accepting
        # its checkpoint. Do not use post-recovery volatile state as a Stop receipt.
        verified = replica._persisted
        check(verified["epoch"] == context.expected_epoch)
        check(verified["last_at"] <= context.evaluated_at)
        if pending is not None:
            replica._apply_interrupted(*pending)  # Memory only; no INTERRUPTED append.
        check(len(replica.orders) <= 1)
        findings = list(_unknowns())
        findings.extend(
            (
                Finding(Dimension.JOURNAL, Outcome.CONSISTENT_UNVERIFIED, Code.VERIFIED),
                Finding(Dimension.OWNER, Outcome.CONSISTENT_UNVERIFIED, Code.MATCHED),
                Finding(
                    Dimension.TRANSACTION,
                    Outcome.INDETERMINATE if pending else Outcome.CONSISTENT_UNVERIFIED,
                    Code.INTERRUPTED if pending else Code.VERIFIED,
                ),
                Finding(
                    Dimension.FENCE,
                    Outcome.CONSISTENT_UNVERIFIED if verified["killed"] else Outcome.BLOCKED,
                    Code.KILLED if verified["killed"] else Code.STOP_REQUIRED,
                ),
            )
        )
        order = replica.orders[0] if replica.orders else None
        result = replica.result(order) if order is not None else None
        reservation = replica.reservation(order) if order is not None else None
        transmission = None if result is None else result.transmission
        native = None
        if context.native is None:
            check(context.native_policy is None and context.expected_native_tip is None)
            findings.extend(
                Finding(d, Outcome.INDETERMINATE, Code.MISSING)
                for d in (
                    Dimension.BINDING,
                    Dimension.EVIDENCE,
                    Dimension.FILLS,
                    Dimension.FEES,
                    Dimension.FRESHNESS,
                )
            )
        else:
            b = context.native
            check(type(b) is NativeJournalBinding and type(context.native_policy) is o.Policy)
            _private_path(b.path, context.private_root)
            check(b.path != context.local.path and order is not None)
            check(dumps(b.prepared) == dumps(order))
            # M4 defines this fictional UUID/Paper-account association; never infer
            # it from orderRef, orderStatus, account aliases or a recovered epoch.
            check(
                b.owner
                == initial_binding(
                    context.local,
                    paper_account=b.owner.account,
                    session=header["session"].session_id,
                    client_id=b.owner.client_id,
                    policy_version=b.owner.policy_version,
                )
            )
            check(context.expected_epoch >= b.owner.owner_epoch)
            with NativeEvidenceJournal.open(
                b, context.native_policy, limits=context.limits, wrapper_type=context.wrapper_type
            ) as journal:
                if context.expected_native_tip is not None:
                    check(journal._store._head == context.expected_native_tip)
                recovery = journal.report(evaluated_at=context.evaluated_at)
                native = fees._project(
                    b, recovery, context.evaluated_at, None, context.limits, context.wrapper_type
                )
                # Local NOT_SENT or zeroed legacy reservations cannot erase a native
                # transmission claim. They produce a conflict, never a release.
                correspondence = (
                    transmission is b.transmission_claim
                    and reservation == b.reservation
                    and not recovery.quarantine
                )
                findings.append(
                    Finding(
                        Dimension.BINDING,
                        Outcome.CONSISTENT_UNVERIFIED if correspondence else Outcome.BLOCKED,
                        Code.MATCHED if correspondence else Code.CONFLICT,
                    )
                )
                findings.append(
                    Finding(
                        Dimension.FRESHNESS,
                        Outcome.INDETERMINATE
                        if recovery.incomplete
                        else Outcome.CONSISTENT_UNVERIFIED,
                        Code.STALE if recovery.incomplete else Code.VERIFIED,
                    )
                )
                for dimension, source in (
                    (Dimension.EVIDENCE, fees.Dimension.EVIDENCE),
                    (Dimension.FILLS, fees.Dimension.FILLS),
                    (Dimension.FEES, fees.Dimension.COMMISSIONS),
                ):
                    findings.append(
                        Finding(
                            dimension,
                            native.outcome_for(source) if correspondence else Outcome.BLOCKED,
                            Code.COVERAGE if correspondence else Code.CONFLICT,
                        )
                    )
                journal._store.assert_revision()
                if not correspondence:
                    native = None
        store.assert_revision()
        _private_path(context.local.path, context.private_root)
        return _Assessment(tuple(findings), transmission, reservation, native)
    except Exception:
        return _failed(possible_send=possible_send)
    finally:
        if store is not None:
            store.close()


@dataclass(frozen=True, slots=True, repr=False)
class CrashRecoveryReport:
    """A revalidated assessment request, never a serialized authority or cached fact.

    Repeated reads are deterministic for identical journal bytes, registrations
    and explicit evaluation time. Each read may fail after files change/disappear
    or another cooperating owner acquires a lease. It is not a live monitor.
    """

    context: RecoveryContext | None = None

    @property
    def findings(self) -> tuple[Finding, ...]:
        return _assess(self.context).findings

    @property
    def outcome(self) -> Outcome:
        return _aggregate(self.findings)

    def outcome_for(self, dimension: Dimension) -> Outcome:
        check(type(dimension) is Dimension)
        return _aggregate(tuple(f for f in self.findings if f.dimension is dimension))

    @property
    def local_transmission(self) -> Transmission | None:
        return _assess(self.context).transmission

    @property
    def local_reservation(self) -> Reservation | None:
        return _assess(self.context).reservation

    @property
    def native_reconciliation(self) -> fees.ReconciliationReport | None:
        return _assess(self.context).native

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def execution_fenced(self) -> bool:
        return True  # This interface has no execution capability; not a global fence.

    @property
    def reservation_released(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("Recovery assessment is not execution authority")

    def to_json(self) -> str:
        assessed = _assess(self.context)
        return json.dumps(
            {
                "schema_version": 1,
                "semantics": SEMANTICS,
                "outcome": _aggregate(assessed.findings).value,
                "outcomes": {
                    d.value: _aggregate(
                        tuple(f for f in assessed.findings if f.dimension is d)
                    ).value
                    for d in Dimension
                },
                "findings": [
                    {
                        "dimension": f.dimension.value,
                        "outcome": f.outcome.value,
                        "code": f.code.value,
                    }
                    for f in assessed.findings
                ],
                "authenticated": False,
                "funding_admitted": False,
                "execution_authorized": False,
                "trading_authorized": False,
                "sell_authorized": False,
                "reservation_released": False,
                "inventory_credited": False,
                "broker_outcome_verified": False,
                "history_coverage_verified": False,
                "fee_finality_verified": False,
                "account_wide_fenced": False,
                "execution_fenced": True,
                "human_review_required": True,
                "recovery_required": True,
                "automatic_recovery_allowed": False,
            },
            sort_keys=True,
        )


def assess_crash_recovery(context: RecoveryContext) -> CrashRecoveryReport:
    """Construct a request; every result access verifies the underlying evidence."""
    return CrashRecoveryReport(context)
