"""One synthetic order slot over the existing canonical fake journal.

No real issuer, transport, account authentication or funding admission. Original
M1/M2/M3 evidence is retained by the caller; the journal commits its fingerprint,
exact PreparedOrder and approval digest. Restart is recovery-only, never resume.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, fields, is_dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event

from alphaforge.ibkr import config_evidence as config
from alphaforge.ibkr import execution_admission as admission
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import financial_coverage as coverage
from alphaforge.ibkr import paper_readiness as readiness
from alphaforge.ibkr import supervised_exposure as exposure
from alphaforge.paper.dispatch_control import DispatchControl
from alphaforge.paper.durable_execution import (
    PROFILE as LEGACY_PROFILE,
)
from alphaforge.paper.durable_execution import (
    DurableExecutionCore,
    ExecutionBinding,
    _JournalAdapter,
)
from alphaforge.paper.fake_execution import intent_digest
from alphaforge.paper.fake_models import (
    DispatchResult,
    FakeCode,
    FakeError,
    FakePermit,
    OperatorApproval,
    PreparedOrder,
    Reservation,
    check,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport
from alphaforge.paper.financial_admission import AdmissionOutcome as O
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.models import AccountState, Holding, Quote, identifier, utc
from alphaforge.paper.one_time_permit import OneTimePermit, _PermitRegistry
from alphaforge.paper.reconciliation import _hash

SCOPE = "offline-supervised-slot-v1"
JOURNAL_PROFILE = "offline-supervised-slot-admission-v1"


class _AdmissionAdapter(_JournalAdapter):
    """Fresh validation followed by shared Stop/admission arbitration, then emission."""

    def _admit_handoff(self, entry, request) -> None:
        # The legacy declaration is already durable. Revalidate after its I/O and
        # after _last_chance; no clock, callback or SQLite work runs under G.
        now = self._now()
        self._ready(now)
        check(now < self._owner.expires_at, FakeCode.OWNERSHIP)
        check(not self.coordinator._admission_denied(request.order.order_id), FakeCode.STOPPED)

    def _observe(self, entry, response):
        try:
            return super()._observe(entry, response)
        except FakeError:
            if self.coordinator._replaying:
                raise  # A replay mismatch is corruption, not a new live observation.
            # Emission already occurred. If its acquisition clock/evidence expired,
            # persist the same conservative outcome as a response-less fake timeout.
            # Never commit a DONE error with a claimed order but no result.
            return self._unknown(entry, FakeCode.UNCERTAIN)


class _SimulationCore(DurableExecutionCore):
    """Unchanged canonical ledger/markers, versioned final Stop trace semantics.

    This one-slot profile permanently fences on Stop; it has no ticket completion
    or resumed rearm promise. A final boolean in the existing Stop trace records
    the G decision. Replay consumes that bit, never today's live control state.
    No admission-decision commit is added: a declaration-only crash stays unknown.
    """

    _profile = JOURNAL_PROFILE
    _adapter_class = _AdmissionAdapter

    def _initialize_memory(self, binding, clock) -> None:
        super()._initialize_memory(binding, clock)
        self._dispatch_control = DispatchControl()

    def _load_history(self, header, entries, checkpoint):
        # Original M4 used the legacy fake profile. Preserve its exact replay;
        # never reinterpret old clocks/Stop traces under the new admission rules.
        if header.get("profile") == LEGACY_PROFILE:
            self._profile, self._adapter_class = LEGACY_PROFILE, _JournalAdapter
        return super()._load_history(header, entries, checkpoint)

    def _admission_denied(self, order_id: str) -> bool:
        if self._replaying:
            check(bool(self._stop_queue))
            denied = self._stop_queue.popleft()
            check(type(denied) is bool)
        else:
            denied = not self._dispatch_control.admit(order_id)[3]
        self._stops.append(denied)
        return denied

    def _request_stop(self) -> None:
        # Same G as admit; release it before the legacy latch and writer lock.
        self._dispatch_control.fence()
        super()._request_stop()

    def _fence(self) -> None:
        self._dispatch_control.fence()
        super()._fence()

    def _invoke(self, command, args):
        generation = self._dispatch_control.status[0]
        value = super()._invoke(command, args)
        if self._profile == JOURNAL_PROFILE and command == "kill" and args == (False,):
            if self._replaying:
                check(bool(self._rearm_queue))
                allowed = self._rearm_queue.popleft()
                check(type(allowed) is bool)
            else:
                allowed = self._dispatch_control.rearm(generation)
            self._rearms.append(allowed)
            if not allowed:
                self._adapter.set_kill_switch(True)
                self._stop.set()
            check(allowed, FakeCode.STOPPED)
        if command == "restart":
            self._dispatch_control.fence()
        return value


@dataclass(frozen=True, repr=False)
class SimulationPlan:
    exposure: exposure.ExposureContext
    exposure_policy: exposure.ExposurePolicy
    history: exposure.HistoryClaim
    evidence: e.ExecutionEvidence
    budget_policy: admission.SimulatedBudgetPolicy
    coverage_inputs: coverage.CoverageInputs
    coverage_context: coverage.CoverageContext
    readiness_bundle: readiness.EvidenceBundle
    readiness_policy: readiness.ReadinessPolicy
    readiness_context: readiness.AssessmentContext


@dataclass(frozen=True, repr=False)
class SyntheticApproval:
    """Supplied fictional consent; construction issues no capability."""

    operator_id: str
    claim: exposure.ApprovalClaim
    content_sha256: str


@dataclass(frozen=True, repr=False)
class SimulationChecks:
    exposure: exposure.ExposureReport
    admission: admission.AdmissionReport
    coverage: coverage.CoverageReport
    readiness: readiness.ReadinessReport
    expires_at: datetime
    expires_ns: int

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
        raise TypeError("Synthetic consistency is not execution authority")


def initial_binding(
    binding: ExecutionBinding,
    *,
    paper_account: str,
    session: str,
    client_id: int,
    policy_version: str,
) -> e.Binding:
    """Describe a fresh canonical fake owner, not a real lease/identity proof."""
    validate_contract(binding, ExecutionBinding)
    return e.Binding(
        paper_account,
        session,
        client_id,
        "incarnation-1",
        1,
        _hash((SCOPE, binding, "incarnation-1", 1)),
        binding.database_id,
        0,
        policy_version,
    )


def plan_sha256(plan: SimulationPlan) -> str:
    """Reuse canonical hashing; raw sources have explicit bounded hash projections."""
    check(type(plan) is SimulationPlan)
    bundle = plan.readiness_bundle
    cfg = bundle.configuration
    source_projection = tuple(
        (
            s.evidence_id,
            s.source_reference,
            None if s.content is None else hashlib.sha256(s.content).hexdigest(),
        )
        for s in bundle.sources
    )
    config_projection = (
        None
        if cfg is None
        else (cfg.stamp, cfg.claim, cfg.request_id, config.configuration_source_sha256(cfg.records))
    )
    return _hash(
        (
            SCOPE,
            tuple(getattr(plan, f.name) for f in fields(plan) if f.name != "readiness_bundle"),
            (bundle.schema_version, bundle.observations, source_projection, config_projection),
        )
    )


def approval_sha256(plan: SimulationPlan, order: PreparedOrder, approval: SyntheticApproval) -> str:
    """Pure content calculation; never validates consent or emits network traffic."""
    validate_contract(order, PreparedOrder)
    validate_contract(approval, SyntheticApproval)
    identifier(approval.operator_id)
    return _hash((SCOPE, plan_sha256(plan), order, approval.operator_id, approval.claim))


def _provenances(value: object) -> tuple[e.Provenance, ...]:
    if type(value) is e.Provenance:
        return (value,)
    if is_dataclass(value):
        return tuple(p for f in fields(value) for p in _provenances(getattr(value, f.name)))
    if type(value) is tuple:
        return tuple(p for item in value for p in _provenances(item))
    return ()


def assess_simulation(
    plan: SimulationPlan,
    *,
    schema: config.ConfigurationSchema | None,
    now: datetime,
    now_ns: int,
    approval: exposure.ApprovalClaim | None = None,
) -> SimulationChecks:
    """Require declared consistency, keeping all independent-proof gaps visible."""
    try:
        return _assess_simulation(plan, schema=schema, now=now, now_ns=now_ns, approval=approval)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        raise FakeError(FakeCode.INVALID) from None


def _assess_simulation(
    plan: SimulationPlan,
    *,
    schema: config.ConfigurationSchema | None,
    now: datetime,
    now_ns: int,
    approval: exposure.ApprovalClaim | None,
) -> SimulationChecks:
    check(type(plan) is SimulationPlan)
    utc(now)
    check(type(now_ns) is int and now_ns >= 0)
    x, p = plan.exposure, plan.exposure_policy
    b = x.candidate.binding
    # Explicit provenance gating is additional to, never a substitute for, each assessor.
    stamps = _provenances(plan)
    check(bool(stamps) and all(s.kind is e.SourceKind.SYNTHETIC for s in stamps))
    check(
        b == p.binding == plan.budget_policy.binding == plan.readiness_policy.runtime.binding,
        FakeCode.CONFLICT,
    )
    check(p.limits == plan.budget_policy.limits, FakeCode.CONFLICT)
    check(p.budget == plan.budget_policy.explicit_budget, FakeCode.CONFLICT)
    check(x.configuration == plan.readiness_bundle.configuration.claim, FakeCode.CONFLICT)
    check(x.quotation == plan.evidence.quotation, FakeCode.CONFLICT)
    check(x.minimum_tick == plan.evidence.contract.minimum_tick, FakeCode.CONFLICT)
    check(x.risk_equity == plan.evidence.financial.equity.value, FakeCode.CONFLICT)
    check(x.round.owned_shares == plan.evidence.position.quantity, FakeCode.CONFLICT)
    check(plan.readiness_context.unresolved_prior_attempt is False)
    check(plan.readiness_context.unknown_external_activity is False)
    financial_context = replace(plan.coverage_context, evaluated_at=now, evaluated_ns=now_ns)
    runtime_context = replace(plan.readiness_context, evaluated_at=now, evaluated_ns=now_ns)
    ar = admission.assess_execution_admission(
        x.candidate, plan.evidence, plan.budget_policy, evaluated_at=now
    )
    fr = coverage.assess_financial_coverage(
        x.candidate, plan.evidence, plan.budget_policy, plan.coverage_inputs, financial_context
    )
    rr = readiness.assess_readiness(
        plan.readiness_bundle, plan.readiness_policy, runtime_context, configuration_schema=schema
    )
    xr = exposure.evaluate_supervised_exposure(x, p, approval, plan.history, evaluated_at=now)
    check(ar.outcome is O.CONSISTENT_UNVERIFIED, FakeCode.RISK)
    for dimension in (
        coverage.Dimension.EXISTING_CONTRACT,
        coverage.Dimension.D2_SCOPE,
        coverage.Dimension.D4_SCOPE,
    ):
        check(fr.outcome_for(dimension) is O.CONSISTENT_UNVERIFIED, FakeCode.RISK)
    for dimension in (
        readiness.Dimension.ENVIRONMENT,
        readiness.Dimension.SESSION,
        readiness.Dimension.CONFIGURATION,
        readiness.Dimension.SOURCE,
        readiness.Dimension.FRESHNESS,
    ):
        check(rr.outcome_for(dimension) is readiness.Outcome.CONSISTENT_UNVERIFIED, FakeCode.STALE)
    check(
        not any(
            f.outcome in (readiness.Outcome.INVALID, readiness.Outcome.BLOCKED) for f in rr.findings
        ),
        FakeCode.STALE,
    )
    if approval is None:
        check(
            len(xr.findings) == 1
            and xr.findings[0].subject == "approval"
            and xr.findings[0].outcome is O.INDETERMINATE,
            FakeCode.RISK,
        )
    else:
        check(xr.outcome is O.CONSISTENT_UNVERIFIED, FakeCode.AUTHORIZATION)
    expiry = min(
        ar.expires_at,
        p.expires_at,
        plan.readiness_policy.expires_at,
        x.session_window.cutoff_at,
        x.quotation.event_at + p.max_age,
        *(s.expires_at for s in stamps),
        # M3 source_check: covered_from is an acquisition-age origin, NOT expiry.
        # The unchanged M3 evaluator remains authoritative (also at final dispatch).
        *(
            min(s.provenance.started_at, s.covered_from)
            + min(plan.budget_policy.max_age, plan.budget_policy.limits.max_state_age)
            for s in plan.coverage_inputs.sources
        ),
        *(
            s.started_at
            + min(
                p.max_age,
                p.limits.max_state_age,
                plan.readiness_policy.max_age,
                plan.budget_policy.max_age,
            )
            for s in stamps
        ),
    )
    check(now < expiry, FakeCode.STALE)
    runtime_stamps = tuple(r.stamp for r in plan.readiness_bundle.observations) + (
        plan.readiness_bundle.configuration.stamp,
    )
    age_ns = plan.readiness_policy.max_age // timedelta(microseconds=1) * 1000
    expiry_ns = min(
        now_ns + (expiry - now) // timedelta(microseconds=1) * 1000,
        plan.readiness_policy.expires_ns,
        *(s.expires_ns for s in runtime_stamps),
        *(s.started_ns + age_ns for s in runtime_stamps),
    )
    check(now_ns < expiry_ns, FakeCode.STALE)
    return SimulationChecks(xr, ar, fr, rr, expiry, expiry_ns)


class SupervisedSimulation:
    """One fresh journal, one exact slot, one consumed volatile permit.

    Private core ownership and the unchanged SQLite lease serialize operations.
    A frozen/deep-copied plan and its durable commitment are not authentication.
    Trusted local Python/filesystem only; no cross-database/global round fencing.
    """

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        binding: ExecutionBinding,
        plan: SimulationPlan,
        account: AccountState,
        operator_id: str,
        clock: Callable[[], datetime],
        monotonic: Callable[[], int],
        schema: config.ConfigurationSchema | None,
        transport: FakeExecutionTransport,
    ) -> SupervisedSimulation:
        check(type(transport) is FakeExecutionTransport, FakeCode.UNSUPPORTED)
        identifier(operator_id)
        check(callable(clock) and callable(monotonic))
        self = cls.__new__(cls)
        self._plan, self._schema = deepcopy(plan), schema
        self._clock, self._mono = clock, monotonic
        self._last_sample = None
        self._deadline = None
        self._stopping = Event()
        self._permits = _PermitRegistry()
        self._order = self._approval = self._fake_permit = None
        self._enabled = self._attempted = self._approved = False
        self._operator = operator_id
        self._fingerprint = plan_sha256(self._plan)
        x = self._plan.exposure
        check(
            x.candidate.binding
            == initial_binding(
                binding,
                paper_account=x.candidate.binding.account,
                session=x.session_window.session_id,
                client_id=x.candidate.binding.client_id,
                policy_version=x.candidate.binding.policy_version,
            ),
            FakeCode.OWNERSHIP,
        )
        now, ns = self._sample()
        self._checks = assess_simulation(self._plan, schema=schema, now=now, now_ns=ns)
        self._check_account(account)
        self._core = _SimulationCore.create(
            path,
            binding=binding,
            account=account,
            limits=plan.exposure_policy.limits,
            policy_version=self._fingerprint,
            session=x.session_window,
            clock=self._core_clock,
            transport=transport,
        )
        self._owner = self._core._adapter._owner
        return self

    def __init__(self) -> None:
        raise TypeError("use SupervisedSimulation.create")

    def _sample(self) -> tuple[datetime, int]:
        now, ns = self._clock(), self._mono()
        utc(now)
        check(type(ns) is int and ns >= 0, FakeCode.STALE)
        if self._last_sample is not None:
            before, mono = self._last_sample
            elapsed = (now - before) // timedelta(microseconds=1) * 1000
            check(
                now >= before and ns >= mono and abs(elapsed - (ns - mono)) <= 1_000_000,
                FakeCode.STALE,
            )
        self._last_sample = now, ns
        return now, ns

    def _core_clock(self) -> datetime:
        # Runs outside G, including in _admit_handoff after declaration persistence.
        now, ns = self._sample()
        if self._deadline is not None:
            self._check_scope()
            p = self._plan
            report = coverage.assess_financial_coverage(
                p.exposure.candidate,
                p.evidence,
                p.budget_policy,
                p.coverage_inputs,
                replace(p.coverage_context, evaluated_at=now, evaluated_ns=ns),
            )
            for dimension in (
                coverage.Dimension.EXISTING_CONTRACT,
                coverage.Dimension.D2_SCOPE,
                coverage.Dimension.D4_SCOPE,
            ):
                check(report.outcome_for(dimension) is O.CONSISTENT_UNVERIFIED, FakeCode.STALE)
            # Evaluation itself can take time. Final scalar checks use a NEW pair;
            # all source times remain original, with no tolerance or renewed TTL.
            now, ns = self._sample()
            previous = p.coverage_context
            check(previous.previous_at is not None and previous.previous_ns is not None)
            check(
                (now - previous.previous_at) // timedelta(microseconds=1) * 1000
                == ns - previous.previous_ns,
                FakeCode.STALE,
            )
            at, mono = self._deadline
            check(now < at and ns < mono, FakeCode.STALE)
        return now

    def _check_account(self, account: AccountState) -> None:
        validate_contract(account, AccountState)
        evidence = self._plan.evidence
        position, quote = evidence.position, evidence.quotation
        holdings = (
            ()
            if position.quantity == 0
            else (Holding(quote.contract.symbol, int(position.quantity)),)
        )
        check(
            account.cash == evidence.financial.cash.value
            and account.buying_power == self._checks.admission.simulated_cap
            and account.equity == evidence.financial.equity.value
            and account.holdings == holdings
            and account.quotes == (Quote(quote.contract.symbol, quote.ask, quote.event_at),)
            and account.observed_at == evidence.financial.provenance.completed_at,
            FakeCode.CONFLICT,
        )

    def _check_scope(self) -> None:
        check(self._core._adapter._owner is self._owner, FakeCode.OWNERSHIP)
        check(self._core._epoch == 1, FakeCode.OWNERSHIP)
        check(self._core._adapter._policy == self._fingerprint, FakeCode.CONFLICT)
        check(self._core._adapter._session == self._plan.exposure.session_window, FakeCode.CONFLICT)
        check(plan_sha256(self._plan) == self._fingerprint, FakeCode.CONFLICT)

    def _current(self, approval: exposure.ApprovalClaim | None = None) -> SimulationChecks:
        check(not self._stopping.is_set() and not self._core.kill_switch, FakeCode.STOPPED)
        self._check_scope()
        check(not self._core.recovery_required, FakeCode.OWNERSHIP)
        self._core._store.assert_revision()
        now, ns = self._sample()
        return assess_simulation(
            self._plan, schema=self._schema, now=now, now_ns=ns, approval=approval
        )

    def enable_simulation(self) -> None:
        with self._core._lock:
            check(not self._enabled and not self._stopping.is_set(), FakeCode.STOPPED)
            self._enabled = True
            self._core.set_kill_switch(False)

    def prepare(self) -> PreparedOrder:
        with self._core._lock:
            check(self._order is None and not self._core.orders, FakeCode.CONFLICT)
            self._checks = self._current()
            x = self._plan.exposure
            order = self._core.prepare(x.candidate.intent, x.idempotency_key)
            self._order = deepcopy(order)
            # The evidence preparation timestamp must describe the actual preparation.
            if order.prepared_at != x.prepared_at:
                self._stopping.set()
                self._core._fence()
                raise FakeError(FakeCode.STALE)
            return deepcopy(self._order)

    def approve(self, order: PreparedOrder, approval: SyntheticApproval) -> OneTimePermit:
        with self._core._lock:
            check(not self._approved and not self._attempted, FakeCode.AUTHORIZATION)
            validate_contract(order, PreparedOrder)
            validate_contract(approval, SyntheticApproval)
            check(
                order == self._order and approval.operator_id == self._operator,
                FakeCode.AUTHORIZATION,
            )
            check(
                approval.content_sha256 == approval_sha256(self._plan, order, approval),
                FakeCode.AUTHORIZATION,
            )
            self._checks = self._current(approval.claim)
            check(approval.claim.expires_at <= self._checks.expires_at, FakeCode.STALE)
            # A consumed approval is never reissued, even after an ambiguous local commit.
            self._approved = True
            self._approval = deepcopy(approval)
            inner = OperatorApproval(
                approval.content_sha256,
                self._core._binding.account_id,
                order.order_id,
                intent_digest(order.intent),
                self._fingerprint,
                self._plan.exposure.session_window.session_id,
                approval.claim.expires_at,
            )
            self._fake_permit = self._core.authorize(order, inner)
            return self._permits.issue(self._fake_permit)

    def dispatch(self, order: PreparedOrder, permit: OneTimePermit) -> DispatchResult:
        with self._core._lock:
            inner = self._permits.consume(permit)
            check(type(inner) is FakePermit and not self._attempted, FakeCode.AUTHORIZATION)
            self._attempted = True
            try:
                validate_contract(order, PreparedOrder)
                check(order == self._order, FakeCode.AUTHORIZATION)
                self._checks = self._current(self._approval.claim)
                check(
                    self._approval.content_sha256
                    == approval_sha256(self._plan, order, self._approval),
                    FakeCode.AUTHORIZATION,
                )
                now, ns = self._sample()
                expires = min(self._checks.expires_at, self._approval.claim.expires_at)
                self._deadline = (
                    expires,
                    min(
                        self._checks.expires_ns,
                        ns + (expires - now) // timedelta(microseconds=1) * 1000,
                    ),
                )
                return self._core.dispatch(order, inner)
            except BaseException:
                self._stopping.set()
                self._core._fence()
                raise
            finally:
                self._deadline = None

    def revoke(self, permit: OneTimePermit) -> None:
        # Priority STOP is raised before acquiring the durable operation lock.
        self.stop()
        with self._core._lock:
            inner = self._permits.consume(permit)
            check(type(inner) is FakePermit, FakeCode.AUTHORIZATION)
            self._core.revoke(inner)

    def stop(self) -> None:
        self._stopping.set()
        self._core.set_kill_switch(True)

    def invalidate(self) -> None:
        """Explicit reconnect/account/session/lease change: fence, never reconnect."""
        self._stopping.set()
        self._core.fence_owner()
        with self._core._lock:
            self._permits.clear()

    @property
    def checks(self) -> SimulationChecks:
        return self._checks

    @property
    def kill_switch(self) -> bool:
        return self._stopping.is_set() or self._core.kill_switch

    def result(self) -> DispatchResult | None:
        return None if self._order is None else self._core.result(self._order)

    def reservation(self) -> Reservation:
        check(self._order is not None)
        return self._core.reservation(self._order)

    def close(self) -> None:
        self._stopping.set()
        self._core._request_stop()
        try:
            with self._core._lock:
                self._permits.clear()
                self._core.close()
        finally:
            self._core._finish_stop()


class SimulationRecovery:
    """Read results after canonical replay; no prepare/approve/rearm/send API."""

    def __init__(
        self,
        path: Path,
        *,
        binding: ExecutionBinding,
        clock: Callable[[], datetime],
        transport: FakeExecutionTransport,
    ) -> None:
        check(type(transport) is FakeExecutionTransport, FakeCode.UNSUPPORTED)
        self._core = _SimulationCore.open(path, binding=binding, clock=clock, transport=transport)

    @property
    def orders(self) -> tuple[PreparedOrder, ...]:
        return deepcopy(self._core.orders)

    @property
    def kill_switch(self) -> bool:
        return self._core.kill_switch

    def result(self, order: PreparedOrder) -> DispatchResult | None:
        return self._core.result(order)

    def reservation(self, order: PreparedOrder) -> Reservation:
        return self._core.reservation(order)

    def close(self) -> None:
        self._core.close()
