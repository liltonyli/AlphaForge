"""Exclusive offline orchestration; unchanged HTTP-v2 journal and canonical risk."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from threading import Event
from time import monotonic_ns
from uuid import uuid4

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.coordination_models import (
    CoordinationApproval,
    CoordinationOutcome,
    CoordinationReport,
)
from alphaforge.paper.financial_admission import validate_contract
from alphaforge.paper.guarded_http import GuardedHTTPPaperCoordinator, _GuardedHTTPCore
from alphaforge.paper.http_coordination import FakePaperHTTP
from alphaforge.paper.models import AccountState
from alphaforge.paper.one_time_permit import OneTimePermit, _PermitRegistry
from alphaforge.paper.owner_session_models import (
    CanonicalBinding,
    OperatorChallenge,
    OwnerScope,
    SyntheticConfirmation,
    SyntheticSessionPlan,
    fingerprint,
    require,
)
from alphaforge.paper.owner_session_models import (
    SessionPhase as P,
)
from alphaforge.paper.pinned_storage import ExecutionOpenAnchor
from alphaforge.paper.readiness_models import EvidenceKind, EvidenceStamp, LocalReadinessEvidence
from alphaforge.paper.storage import StorageError

TTL = timedelta(seconds=15)
CLOCK_RESOLUTION = timedelta(milliseconds=1)


@dataclass(frozen=True)
class _Grant:
    challenge: OperatorChallenge
    mono_deadline: int


class OfflineOwnerSession:
    """One owned coordinator, one volatile grant, one synthetic attempt.

    Trusted local Python/clock/filesystem only. No adoption API, public coordinator,
    network backend, permit persistence or independently authenticated operator.
    """

    @classmethod
    def open(
        cls,
        anchor: ExecutionOpenAnchor,
        *,
        clock: Callable[[], datetime],
        transport: FakePaperHTTP,
        monotonic: Callable[[], int] = monotonic_ns,
    ) -> OfflineOwnerSession:
        require(type(transport) is FakePaperHTTP and callable(clock) and callable(monotonic))
        # The optional pre-handoff FakePause can fail before any recorded gate
        # sample. Its exception is not a replayable HTTP-v2 command. This bounded
        # Session rejects that test mode rather than changing historical replay.
        require(transport._before is None)
        validate_contract(anchor, ExecutionOpenAnchor)
        self = cls.__new__(cls)
        self._phase, self._clock, self._mono = P.OBSERVER, clock, monotonic
        self._last_time = None
        self._sampling = self._busy = False
        self._stopping = Event()
        self._permits, self._challenge, self._active = _PermitRegistry(), None, None
        self._dispatching = False
        self._plan = self._report = self._scope_context = None
        self._session_id = uuid4().hex
        self._coordinator = None
        self._transport_identity = transport
        try:
            self._transport_lease = transport._claim_session(anchor)
        except Exception:
            raise StorageError() from None
        try:
            self._sample()
            coordinator = GuardedHTTPPaperCoordinator.open_pinned(
                anchor,
                clock=self._core_clock,
                transport=transport,
                _session_lease=self._transport_lease,
            )
            self._coordinator = coordinator
            self._phase = P.PINNED_OWNER
            self._identity = (coordinator._core, coordinator._core._adapter._owner)
            transport._bind_session_owner(self._transport_lease, coordinator._core)
            self._expected = coordinator._core._store._expected
            self._phase = P.RECOVERY_ONLY
            return self
        except BaseException:
            if self._coordinator is not None:
                self._coordinator.close()
            transport._release_session(self._transport_lease)
            raise

    def __init__(self, *args, **kwargs):
        raise TypeError("use offline pinned Session.open")

    def __copy__(self):
        raise TypeError("offline Sessions cannot be copied")

    def __deepcopy__(self, memo):
        raise TypeError("offline Sessions cannot be copied")

    def __reduce_ex__(self, protocol):
        raise TypeError("offline Sessions cannot be serialized")

    @property
    def phase(self) -> P:
        return self._phase

    @property
    def control_status(self) -> tuple[int, bool, int, bool]:
        return self._coordinator.control_status

    @property
    def trading_authorized(self) -> bool:
        return False

    def inspect(self) -> CoordinationReport:
        return self._coordinator.inspect()

    def _sample(self):
        require(not self._sampling)
        self._sampling = True
        try:
            before, now, after = self._mono(), self._clock(), self._mono()
            from alphaforge.paper.models import utc

            require(type(before) is int and type(after) is int and 0 <= before <= after)
            require(type(now) is datetime)
            utc(now)
            if self._last_time is not None:
                previous, first, last = self._last_time
                require(now >= previous and before >= last)
                elapsed = now - previous
                margin = CLOCK_RESOLUTION
                require(timedelta(microseconds=(before - last) // 1000) - margin <= elapsed)
                require(elapsed <= timedelta(microseconds=(after - first) // 1000) + margin)
            self._last_time = now, before, after
            return now, after
        finally:
            self._sampling = False

    def _core_clock(self):
        try:
            if self._coordinator is not None:
                self._transport_identity._assert_session(
                    self._transport_lease, self._coordinator._core
                )
            now, mono = self._sample()
            admitted = (
                self._coordinator is not None
                and self._dispatching
                and self._coordinator._core._handoff_decisions
                and self._coordinator._core._handoff_decisions[-1][3]
            )
            if self._active is not None and not admitted:
                self._live(self._active, now, mono)
            return now
        except BaseException:
            # Adapter cleanup may catch this exception and sample again. Fence
            # first so _operate cannot commit incomplete Clock/Stop traces as
            # DONE. Existing prefix recovery owns the last committed boundary.
            core = (
                self._coordinator._core
                if self._coordinator is not None
                else self._transport_lease.host
            )
            if core is not None:
                core._fence()
            raise

    def _context(self):
        core = self._coordinator._core
        a = core._adapter
        require(type(core) is _GuardedHTTPCore and core._profile == "offline-single-order-http-v2")
        require(type(a._transport) is FakePaperHTTP and a._transport is self._transport_identity)
        a._transport._assert_session(self._transport_lease, core)
        require(a._transport._before is None)
        require((core, a._owner) == self._identity)
        require(not core._closed and not core._failed)
        require(dumps(core._header) == self._expected[0])
        require(core._binding_data() == loads(self._expected[0])["binding"])
        require(a._owner.account_id == core._binding.account_id)
        require(a._owner.database_id == core._binding.database_id)
        require(a._authority._owners.get(a._owner.account_id) is a._owner)
        require(a._owner.account_id not in a._authority._fenced)
        return dumps(
            (
                core._binding_data(),
                a._owner.owner_id,
                a._owner.epoch,
                a._owner.expires_at,
                a._policy,
                a._session,
                a._risk._account,
                a._risk._limits,
                core._header,
            )
        )

    def _binding(self):
        c = self._coordinator._core
        c._store.assert_revision(self._expected)
        require(dumps(c._snapshot()) == self._expected[1])
        self._context()
        return CanonicalBinding(
            c._binding.database_id,
            c._adapter._owner.owner_id,
            c._epoch,
            len(self._expected[2]),
            c._store._head,
            c._adapter._risk._account.revision,
            c._adapter._revision,
            c._dispatch_control.status,
            hashlib.sha256(self._expected[1].encode("ascii")).hexdigest(),
        )

    def _advance(self, command, args, kinds, action):
        c = self._coordinator._core
        before = self._expected
        self._binding()
        value = action()
        after = c._store._expected
        require(after[0] == before[0] and after[2][: len(before[2])] == before[2])
        suffix = after[2][len(before[2]) :]
        actual = tuple(row[1] for row in suffix)
        require(actual == kinds or actual in kinds)
        require(dumps(loads(suffix[0][2])) == dumps({"command": command, "args": args}))
        require(loads(suffix[-1][2])["outcome"]["error"] is None)
        # Reuse full canonical semantic replay and materialization validation.
        from alphaforge.paper.storage import validate_rows

        header, entries, checkpoint, _ = validate_rows(after)
        replica, pending = _GuardedHTTPCore._inspect_history(
            c._binding, header, entries, checkpoint
        )
        require(not pending and dumps(replica._snapshot()) == dumps(c._snapshot()))
        self._expected = after
        self._binding()
        return value

    def _invalidate(self):
        self._permits.clear()
        self._challenge = self._active = None
        self._phase = P.FENCED

    @contextmanager
    def _command(self, phase):
        c = self._coordinator._core
        with c._lock:
            if self._busy:
                self._invalidate()
                self._stopping.set()
                c._fence()
                require(False)
            self._busy = True
            try:
                require(self._phase is phase and not self._stopping.is_set())
                yield
                require(self._phase is not P.FENCED)
                if self._phase is not P.CONSUMED:
                    require(not self._stopping.is_set())
            except BaseException as error:
                self._invalidate()
                if isinstance(error, Exception):
                    try:
                        self.stop()  # Persists only a coherent canonical state.
                    except Exception:
                        pass  # Cleanup failure cannot restore authority or mask fencing.
                c._fence()
                if not isinstance(error, Exception):
                    raise
                from alphaforge.paper.owner_session_models import OwnerSessionError

                raise OwnerSessionError() from None
            finally:
                self._busy = False

    def validate_current(self, plan: SyntheticSessionPlan, account: AccountState) -> None:
        with self._command(P.RECOVERY_ONLY):
            validate_contract(plan, SyntheticSessionPlan)
            validate_contract(account, AccountState)
            for field in (
                "account",
                "orders",
                "positions",
                "asset",
                "quotation",
                "session",
                "fees",
                "funds",
                "local",
            ):
                evidence = getattr(plan.evidence, field)
                require(evidence is not None and evidence.stamp is not None)
                require(evidence.stamp.kind is EvidenceKind.SYNTHETIC)
            c = self._coordinator._core
            self._binding()
            require(c.kill_switch and c._dispatch_control.status[1:] == (True, 0, False))
            require(not c.orders and not c._coordination and not c._handles)
            require(not c._adapter._risk.orders and not account.holdings)
            # Break all caller object aliases. These remain explicit synthetic claims.
            self._plan = deepcopy(plan)
            self._advance(
                "account",
                (account,),
                ("START", "DONE"),
                lambda: self._coordinator.refresh_account(account),
            )
            require(not c.recovery_required)
            now, _ = self._sample()
            require(now < min(plan.expires_at, plan.financial_expires_at))
            # Readiness deliberately captures local Kill Switch ON before the
            # separately explicit rearm; this is evidence, never permission.
            stamp = EvidenceStamp(
                EvidenceKind.SYNTHETIC,
                "local-inventory",
                "offline-local-inventory",
                now,
                now,
                hashlib.sha256(self._expected[1].encode("ascii")).hexdigest(),
            )
            local = LocalReadinessEvidence(
                c._binding.account_id,
                c._adapter._risk._account.revision,
                True,
                True,
                True,
                (),
                (),
                Decimal(0),
                Decimal(0),
                (),
                (),
                stamp,
            )
            evidence = replace(self._plan.evidence, local=local)
            self._plan = replace(self._plan, evidence=evidence)
            self._report = c._validate_plan((self._plan.request, evidence, self._plan.policy), now)
            self._phase = P.CURRENT_STATE_VALIDATED

    def rearm(self) -> None:
        with self._command(P.CURRENT_STATE_VALIDATED):
            now, _ = self._sample()
            require(
                now
                < min(
                    self._report.expires_at, self._plan.expires_at, self._plan.financial_expires_at
                )
            )
            self._advance(
                "kill",
                (False,),
                ("START", "DONE"),
                lambda: self._coordinator.set_kill_switch(False),
            )
            c = self._coordinator._core
            now, _ = self._sample()
            require(
                now
                < min(
                    self._report.expires_at, self._plan.expires_at, self._plan.financial_expires_at
                )
            )
            c._validate_plan((self._plan.request, self._plan.evidence, self._plan.policy), now)
            self._scope_context = self._context()
            self._phase = P.EXPLICIT_REARM

    def challenge(self) -> OperatorChallenge:
        with self._command(P.EXPLICIT_REARM):
            now, mono = self._sample()
            binding = self._binding()
            require(not self._coordinator._core.kill_switch)
            require(binding.control[1:] == (False, 0, False))
            c, plan = self._coordinator._core, self._plan
            expires = min(
                now + TTL,
                plan.expires_at,
                plan.financial_expires_at,
                self._report.expires_at,
                plan.request.deadline,
                c._adapter._session.cutoff_at,
                c._adapter._owner.expires_at,
            )
            require(now < expires)
            scope = OwnerScope(
                c._binding.account_id,
                c._profile,
                c._header["operator"],
                self._session_id,
                binding,
                plan,
                self._report.expires_at,
                c._adapter._owner.expires_at,
                expires,
            )
            challenge = OperatorChallenge(uuid4().hex, fingerprint(scope), uuid4().hex, scope)
            self._challenge = _Grant(
                challenge, mono + (expires - now) // timedelta(microseconds=1) * 1000
            )
            self._phase = P.AWAIT_CONFIRMATION
            return deepcopy(challenge)  # Human work happens after W is released.

    def _live(self, grant, now, mono):
        scope = grant.challenge.scope
        require(not self._stopping.is_set() and self._phase is not P.FENCED)
        require(now < scope.expires_at and mono < grant.mono_deadline)
        require(self._session_id == scope.owner_session_id)
        require(fingerprint(scope) == grant.challenge.scope_sha256)
        require(fingerprint(self._plan) == fingerprint(scope.plan))
        require(self._context() == self._scope_context)
        require(self.control_status == scope.canonical.control)

    def confirm(self, response: SyntheticConfirmation) -> OneTimePermit:
        with self._command(P.AWAIT_CONFIRMATION):
            validate_contract(response, SyntheticConfirmation)
            grant = self._challenge
            require(grant is not None)
            challenge = grant.challenge
            require(
                (response.challenge_id, response.scope_sha256, response.nonce)
                == (challenge.challenge_id, challenge.scope_sha256, challenge.nonce)
            )
            now, mono = self._sample()
            self._live(grant, now, mono)
            require(self._binding() == challenge.scope.canonical)
            require(fingerprint(challenge.scope) == challenge.scope_sha256)
            self._coordinator._core._validate_plan(
                (self._plan.request, self._plan.evidence, self._plan.policy), now
            )
            now, mono = self._sample()
            self._live(grant, now, mono)
            require(self._binding() == challenge.scope.canonical)
            self._challenge = None
            permit = self._permits.issue(grant)
            self._phase = P.AUTHORIZED_ONCE
            return permit

    def run_once(self, permit: OneTimePermit) -> CoordinationReport:
        with self._command(P.AUTHORIZED_ONCE):
            grant = self._permits.get(permit)
            require(grant is not None)
            now, mono = self._sample()
            self._live(grant, now, mono)
            require(self._binding() == grant.challenge.scope.canonical)
            require(self._permits.consume(permit) is grant)
            self._phase, self._active = P.CONSUMED, grant
            try:
                plan = self._plan
                self._live(grant, *self._sample())
                prepared = self._advance(
                    "prepare",
                    (
                        plan.request.intent,
                        plan.idempotency_key,
                        (plan.request, plan.evidence, plan.policy),
                    ),
                    ("START", "PREPARED", "DONE"),
                    lambda: self._coordinator.prepare(
                        plan.request, plan.evidence, plan.policy, plan.idempotency_key
                    ),
                )
                binding = prepared.binding
                require(
                    binding is not None
                    and dumps(binding.order.intent) == dumps(plan.request.intent)
                )
                require(dumps(binding) == dumps(self._coordinator.binding))
                require(binding.order.idempotency_key == plan.idempotency_key)
                self._live(grant, *self._sample())
                now = self._last_time[0]
                approval = CoordinationApproval(
                    grant.challenge.scope.operator_id,
                    grant.challenge.nonce,
                    binding.fingerprint,
                    self._coordinator.owner_epoch,
                    now,
                    grant.challenge.scope.expires_at,
                    "offline_single_limit_day_buy",
                )
                result = self._advance(
                    "authorize",
                    (binding.order.order_id, approval),
                    ("START", "DONE"),
                    lambda: self._coordinator.authorize(binding, approval),
                )
                require(result.permit is not None)
                self._live(grant, *self._sample())
                c = self._coordinator._core
                self._dispatching = True
                report = self._advance(
                    "dispatch",
                    (binding.order.order_id, c._handle(result.permit)),
                    (
                        ("START", "DONE"),
                        ("START", "PREPARED", "DONE"),
                        ("START", "PREPARED", "PREPARED", "DONE"),
                        ("START", "PREPARED", "PREPARED", "BROKER", "DONE"),
                    ),
                    lambda: self._coordinator.dispatch(binding, result.permit),
                )
                require(report.outcome is not CoordinationOutcome.BLOCKED)
                return report
            finally:
                self._active = None
                self._dispatching = False

    def stop(self) -> bool:
        self._stopping.set()
        c = self._coordinator._core
        c._request_stop()  # Existing G → release → C path, before waiting for W.
        succeeded = False
        try:
            with c._lock:
                # Never append an untrusted volatile snapshot just to kill it.
                # Valid unrelated commands may have advanced the canonical store;
                # they invalidate this Session but do not prevent a durable Stop.
                c._store.assert_revision()
                require(dumps(c._header) == c._store._expected[0])
                require(dumps(c._snapshot()) == c._store._expected[1])
                c._operate("kill", (True,))
                succeeded = True
        except Exception:
            c._fence()
        finally:
            c._finish_stop()  # Existing durable ticket-completion attestation.
            with c._lock:
                self._invalidate()
        return succeeded and not c._failed

    def close(self) -> None:
        if self._coordinator is not None:
            try:
                self.stop()
            finally:
                self._coordinator.close()
                self._transport_identity._release_session(self._transport_lease)
