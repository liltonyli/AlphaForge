"""One durable, synthetic Limit/DAY attempt; no HTTP or real Paper capability.

The private subclass adds evidence bindings to the existing journal/checkpoint.
All orders, risk reservations, lifecycle and crash repair use the audited cores.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from alphaforge.backtesting.models import decimal_math
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.coordination_models import (
    AuthorizationResult,
    CoordinationApproval,
    CoordinationBinding,
    CoordinationOutcome,
    CoordinationReport,
    PreparationResult,
)
from alphaforge.paper.durable_execution import DurableExecutionCore, _JournalAdapter
from alphaforge.paper.fake_execution import intent_digest
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    FakeCode,
    FakeError,
    OperatorApproval,
    Reservation,
    Transmission,
    check,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport
from alphaforge.paper.models import identifier
from alphaforge.paper.readiness import assess_readiness, readiness_is_current
from alphaforge.paper.readiness_models import (
    EvidenceKind,
    ReadinessEvidence,
    ReadinessOutcome,
    ReadinessPolicy,
    ReadinessRequest,
)
from alphaforge.paper.reconciliation import _hash
from alphaforge.paper.storage import StorageError


class _ReadinessAdapter(_JournalAdapter):
    def _before_acceptance(self, now: datetime) -> datetime:
        host = self.coordinator
        host._validate_plan(host._preparation_plan, now)
        now = self._now()
        self._ready(now)
        check(now < host._preparation_report.expires_at, FakeCode.STALE)
        return now

    def _last_chance(self, now: datetime) -> datetime:
        host = self.coordinator
        host._validate_plan(host._coordination["plan"], now)
        # Calendar/evidence work can take time. Sample again AFTER it and after
        # every dispatch lock and SQLite barrier, before the inherited handoff.
        now = self._now()
        scope = host._coordination
        check(
            readiness_is_current(scope["report"], *scope["plan"], evaluated_at=now),
            FakeCode.STALE,
        )
        # Reassessment above may itself take time; the final scalar checks never
        # reacquire locks or perform storage/calendar work.
        now = self._now()
        approval = scope["approval"]
        check(approval is not None and now < approval.expires_at, FakeCode.AUTHORIZATION)
        check(now < scope["binding"].readiness_expires_at, FakeCode.STALE)
        host._check_approval(scope["binding"], approval, now)
        return super()._last_chance(now)


class _CoordinationCore(DurableExecutionCore):
    _profile = "offline-single-order-coordination-v1"
    _adapter_class = _ReadinessAdapter
    _header_fields = DurableExecutionCore._header_fields | {"operator", "deployment"}

    @classmethod
    def create(
        cls,
        path,
        *,
        operator_id,
        deployment_mode,
        binding,
        account,
        limits,
        policy_version,
        session,
        clock,
        transport=None,
        timeout=0.1,
    ):
        identifier(operator_id)
        check(deployment_mode == "trusted_mac_single_operator_canonical_db", FakeCode.OWNERSHIP)
        instance = cls(path, binding, clock, create=True, timeout=timeout)
        try:
            instance._header = {
                "profile": instance._profile,
                "binding": instance._binding_data(),
                "account": account,
                "limits": limits,
                "policy": policy_version,
                "session": session,
                "operator": operator_id,
                "deployment": deployment_mode,
            }
            instance._start_trace()
            instance._construct(transport or FakeExecutionTransport())
            instance._header["clocks"] = tuple(instance._clocks)
            instance._header["initial"] = instance._snapshot()
            instance._store.initialize(instance._header, instance._snapshot())
            instance._ready = True
            return instance
        except BaseException:
            instance.close()
            raise

    def _construct(self, transport):
        identifier(self._header["operator"])
        check(self._header["deployment"] == "trusted_mac_single_operator_canonical_db")
        self._coordination = None
        super()._construct(transport)

    def _snapshot(self):
        return {**super()._snapshot(), "coordination": self._coordination}

    def _validate_plan(self, plan, now):
        check(type(plan) is tuple and len(plan) == 3)
        request, evidence, policy = plan
        check(type(request) is ReadinessRequest and type(evidence) is ReadinessEvidence)
        check(type(policy) is ReadinessPolicy)
        report = assess_readiness(request, evidence, policy, evaluated_at=now)
        check(report.outcome is ReadinessOutcome.READY_FOR_FUTURE_AUTHORIZATION, FakeCode.STALE)
        # There is no trusted broker acquisition/authentication path in this phase.
        check(report.evidence_kind is EvidenceKind.SYNTHETIC, FakeCode.UNSUPPORTED)
        a, h = self._adapter, self._header
        check(request.expected_account_id == self._binding.account_id, FakeCode.CONFLICT)
        check(policy.limits == h["limits"] and policy.version == a._policy, FakeCode.CONFLICT)
        check(
            a._session.opens_at == evidence.session.opens_at
            and a._session.cutoff_at == evidence.session.closes_at - policy.session_buffer,
            FakeCode.CONFLICT,
        )
        account = a._risk._account
        observed = evidence.account.observation.records[0]
        available = min(
            observed.cash, observed.buying_power, evidence.funds.spendable_cash, policy.cash_budget
        )
        check(
            account.cash == observed.cash
            and account.buying_power == available
            and not account.holdings
            and len(account.quotes) == 1
            and account.quotes[0].symbol == request.intent.request.symbol
            and account.quotes[0].price == evidence.quotation.ask
            and account.quotes[0].observed_at == evidence.quotation.quoted_at
            and account.observed_at >= observed.retrieved_at,
            FakeCode.CONFLICT,
        )
        # The only allowed change since the captured zero-inventory proof is this
        # coordinator's ONE known local preparation and explicit rearm. No remote
        # order, foreign local work, balance import, or second deduction is inferred.
        check(len(a._entries) <= 1, FakeCode.CONFLICT)
        if self._coordination is not None:
            scope = self._coordination
            check(plan == scope["plan"], FakeCode.CONFLICT)
            check(
                report.context_fingerprint == scope["binding"].readiness_fingerprint,
                FakeCode.CONFLICT,
            )
            check(now < scope["binding"].readiness_expires_at, FakeCode.STALE)
            entry = a._entry(a._entries[scope["binding"].order.idempotency_key].prepared)
            check(entry.risk_order.intent == request.intent, FakeCode.CONFLICT)
            check(entry.quarantine is None and not a._blocked(), FakeCode.STOPPED)
        return report

    def _check_approval(self, binding, approval, now):
        check(type(approval) is CoordinationApproval, FakeCode.AUTHORIZATION)
        approval.__post_init__()
        check(
            approval.operator_id == self._header["operator"]
            and approval.binding_fingerprint == binding.fingerprint
            and approval.owner_epoch == self._epoch
            and approval.issued_at <= now < approval.expires_at
            and approval.expires_at <= binding.readiness_expires_at,
            FakeCode.AUTHORIZATION,
        )

    def _invoke(self, command, args):
        if command == "prepare":
            check(len(args) == 3)
            intent, key, plan = args
            if self._coordination is not None:
                binding = self._coordination["binding"]
                check(
                    (intent, key, plan)
                    == (
                        binding.order.intent,
                        binding.order.idempotency_key,
                        self._coordination["plan"],
                    ),
                    FakeCode.CONFLICT,
                )
                return self._adapter.prepare(intent, key)
            check(not self._adapter._entries, FakeCode.CONFLICT)
            report = self._validate_plan(plan, self._read_clock())
            check(intent == plan[0].intent, FakeCode.CONFLICT)
            self._preparation_plan, self._preparation_report = plan, report
            try:
                order = self._adapter.prepare(intent, key)
            finally:
                self._preparation_plan = self._preparation_report = None
            owner = self._adapter._owner
            binding = CoordinationBinding(
                self._binding.account_id,
                self._binding.database_id,
                owner.owner_id,
                self._epoch,
                self._adapter._session.session_id,
                order,
                plan[0].order_type,
                plan[0].time_in_force,
                report.context_fingerprint,
                _hash(plan[2]),
                plan[2].version,
                report.expires_at,
                plan[0].deadline,
                plan[2].limits,
                plan[2].cash_budget,
                plan[1].fees.total_upper_bound,
            )
            self._coordination = {
                "plan": plan,
                "report": report,
                "binding": binding,
                "approval": None,
            }
            self._barrier("PREPARED")
            return order
        if command == "authorize":
            check(self._coordination is not None, FakeCode.AUTHORIZATION)
            check(
                not self._handles
                or all(p in self._adapter._revoked for p in self._handles.values()),
                FakeCode.AUTHORIZATION,
            )
            binding = self._coordination["binding"]
            check(args[0] == binding.order.order_id, FakeCode.AUTHORIZATION)
            now = self._read_clock()
            self._validate_plan(self._coordination["plan"], now)
            self._check_approval(binding, args[1], now)
            approval = args[1]
            value = super()._invoke(
                command,
                (
                    args[0],
                    OperatorApproval(
                        approval.nonce,
                        binding.account_id,
                        binding.order.order_id,
                        intent_digest(binding.order.intent),
                        binding.policy_version,
                        binding.session_id,
                        approval.expires_at,
                    ),
                ),
            )
            self._coordination = {**self._coordination, "approval": approval}
            return value
        return super()._invoke(command, args)


class PaperCoordinator:
    """Simulation only; one attempt per DB until a future audited release contract.

    Public constructors/reports cannot issue opaque permits. Same-process Python
    and the operator's canonical account/database registration remain trusted.
    """

    @classmethod
    def create(cls, path: Path, **kwargs):
        return cls(_CoordinationCore.create(path, **kwargs))

    @classmethod
    def open(cls, path: Path, **kwargs):
        return cls(_CoordinationCore.open(path, **kwargs))

    def __init__(self, core):
        check(type(core) is _CoordinationCore)
        self._core = core

    @property
    def binding(self):
        with self._core._lock:
            scope = self._core._coordination
            return scope["binding"] if scope else None

    @property
    def owner_epoch(self):
        return self._core._epoch

    def _bound(self, binding):
        check(type(binding) is CoordinationBinding, FakeCode.AUTHORIZATION)
        binding.__post_init__()
        check(binding == self.binding, FakeCode.AUTHORIZATION)

    @decimal_math
    def inspect(self, outcome=None, code=None) -> CoordinationReport:
        core = self._core
        with core._lock:
            scope = core._coordination
            recovery = core.recovery_required
            result = None
            if scope is not None and not core._failed:
                result = core.result(scope["binding"].order)
            if outcome is None:
                if core._failed or (result and result.outcome is DispatchOutcome.MALFORMED):
                    outcome = CoordinationOutcome.ERROR
                elif result and result.outcome is DispatchOutcome.DENIED:
                    outcome = CoordinationOutcome.BLOCKED
                elif recovery:
                    outcome = CoordinationOutcome.INDETERMINATE
                else:
                    outcome = CoordinationOutcome.COMPLETED
            if code is None:
                code = result.code if result else FakeCode.OBSERVED
            if scope is None:
                return CoordinationReport(
                    outcome,
                    code,
                    None if core._failed else False,
                    False,
                    Transmission.NOT_SENT,
                    False,
                    None,
                    None,
                    recovery,
                    core.kill_switch,
                    False,
                    None,
                )
            binding = scope["binding"]
            entry = core._adapter._entry(core._order(binding.order.order_id))
            result = None if core._failed else entry.result
            transmission = (
                result.transmission
                if result
                else (Transmission.POTENTIALLY_SENT if entry.claimed else Transmission.NOT_SENT)
            )
            reached = (
                True
                if entry.handoff_at is not None
                else (None if transmission is Transmission.POTENTIALLY_SENT else False)
            )
            reservation = core.reservation(binding.order)
            if core._failed:
                # A failed commit cannot certify a volatile confirmation/release.
                # Inspect after reopen for durable truth; retain the full bound.
                intent = binding.order.intent
                reservation = Reservation(
                    intent.limit_price * intent.request.quantity, 0, intent.fee_budget
                )
            return CoordinationReport(
                outcome,
                code,
                None if core._failed else True,
                any(p not in core._adapter._revoked for p in core._handles.values())
                and not entry.claimed
                and not core._fresh_required
                and not core._failed,
                transmission,
                reached,
                reservation,
                result,
                recovery,
                core.kill_switch,
                entry.quarantine is not None
                or (
                    result is not None
                    and result.outcome in (DispatchOutcome.UNCERTAIN, DispatchOutcome.MALFORMED)
                ),
                binding.fingerprint,
            )

    def _operation(self, action):
        try:
            return action(), self.inspect()
        except FakeError as error:
            return None, self.inspect(CoordinationOutcome.BLOCKED, error.code)
        except StorageError:
            return None, self.inspect(CoordinationOutcome.ERROR, FakeCode.STOPPED)
        except (ValueError, TypeError, AttributeError, ArithmeticError):
            return None, self.inspect(CoordinationOutcome.ERROR, FakeCode.INVALID)

    def prepare(
        self,
        request: ReadinessRequest,
        evidence: ReadinessEvidence,
        policy: ReadinessPolicy,
        idempotency_key: str,
    ) -> PreparationResult:
        def prepare():
            check(type(request) is ReadinessRequest)
            check(type(evidence) is ReadinessEvidence and type(policy) is ReadinessPolicy)
            # Never journal an input that the closed codec cannot replay. This
            # validates every nested constructor before START can commit.
            loads(dumps((request, evidence, policy)))
            identifier(idempotency_key)
            self._core._operate(
                "prepare", (request.intent, idempotency_key, (request, evidence, policy))
            )
            return self.binding

        value, report = self._operation(prepare)
        return PreparationResult(value, report)

    def authorize(
        self,
        binding: CoordinationBinding,
        approval: CoordinationApproval,
    ) -> AuthorizationResult:
        def authorize():
            self._bound(binding)
            check(type(approval) is CoordinationApproval, FakeCode.AUTHORIZATION)
            approval.__post_init__()
            return self._core.authorize(binding.order, approval)

        value, report = self._operation(authorize)
        return AuthorizationResult(value, report)

    def dispatch(self, binding: CoordinationBinding, permit) -> CoordinationReport:
        def dispatch():
            self._bound(binding)
            return self._core.dispatch(binding.order, permit)

        _, report = self._operation(dispatch)
        return report

    def refresh(self, binding: CoordinationBinding) -> CoordinationReport:
        def refresh():
            self._bound(binding)
            return self._core.refresh(binding.order)

        # Keep the durable refresh and its report in the same per-core W scope.
        # On success, DONE commits before inspect; close or another operation may
        # acquire W only after this snapshot, never in the action/report gap.
        # Do not move this lock into _operation: stop/revoke must signal before
        # waiting for W. HTTP CLOSING admission and transport locks are unchanged.
        with self._core._lock:
            _, report = self._operation(refresh)
            return report

    def set_kill_switch(self, enabled):
        _, report = self._operation(lambda: self._core.set_kill_switch(enabled))
        return report

    def revoke(self, permit):
        _, report = self._operation(lambda: self._core.revoke(permit))
        return report

    def change_context(self, *, policy_version, session):
        _, report = self._operation(
            lambda: self._core.change_context(policy_version=policy_version, session=session)
        )
        return report

    def fence_owner(self):
        _, report = self._operation(self._core.fence_owner)
        return report

    def refresh_account(self, account):
        _, report = self._operation(lambda: self._core.refresh_account(account))
        return report

    def close(self):
        self._core.close()
