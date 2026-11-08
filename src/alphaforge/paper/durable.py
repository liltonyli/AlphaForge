"""Durable offline facade: reuse the Phase 3A risk/state machine, never submit online."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from threading import RLock

from alphaforge.paper.broker import FailureMode, MockBroker
from alphaforge.paper.codec import dumps
from alphaforge.paper.core import OfflinePaperCore
from alphaforge.paper.models import (
    AccountState,
    AuditEntry,
    BrokerEvent,
    Code,
    OrderIntent,
    OrderRecord,
    OrderState,
    PaperError,
    PaperLimits,
    RecoveryPolicy,
    require,
    synchronized,
    utc,
)
from alphaforge.paper.storage import StateStore, StorageError

COMMANDS = frozenset(
    {"initialize_fresh", "update_account", "set_kill_switch", "submit", "cancel", "receive"}
)


class _CheckpointCore(OfflinePaperCore):
    prepare: Callable[[], None]

    def _before_transport(self) -> None:
        self.prepare()


class DurablePaperCore:
    """One owned SQLite file, one concrete offline mock and serialized public calls.

    Open reconstructs *memory* by deterministic historical replay, then reconciles
    only already committed mock events. It never sends a new broker submission
    during recovery. Every reopened session is killed and needs fresh account input.
    """

    @classmethod
    def create(
        cls,
        path: Path,
        limits: PaperLimits,
        *,
        session_id: str,
        clock: Callable[[], datetime],
        failure: FailureMode = FailureMode.NONE,
        timeout: float = 0.1,
    ) -> DurablePaperCore:
        store = StateStore(path, create=True, timeout=timeout)
        try:
            instance = cls(store, clock)
            at = clock()
            utc(at)
            instance._construct(limits, session_id, at, failure)
            instance._header = {
                "limits": limits,
                "session_id": session_id,
                "at": at,
                "failure": failure,
                "initial": instance._snapshot(),
            }
            store.initialize(instance._header, instance._snapshot())
            instance._ready = True
            return instance
        except BaseException as error:
            store.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    @classmethod
    def open(
        cls,
        path: Path,
        *,
        clock: Callable[[], datetime],
        timeout: float = 0.1,
    ) -> DurablePaperCore:
        store = StateStore(path, create=False, timeout=timeout)
        try:
            instance = cls(store, clock)
            header, entries, checkpoint = store.read()
            require(set(header) == {"limits", "session_id", "at", "failure", "initial"})
            instance._construct(
                header["limits"], header["session_id"], header["at"], header["failure"]
            )
            require(dumps(instance._snapshot()) == dumps(header["initial"]))
            instance._header = header
            instance._entries, instance._cursor = entries, 0
            instance._replaying = True
            interrupted = instance._replay()
            require(not instance._replay_invalid)
            # Incomplete START may have reached transport. Compare the checkpoint
            # at the last durable boundary, not the just-reconstructed final state.
            require(dumps(instance._last_persisted) == dumps(checkpoint))
            instance._replaying = False
            if interrupted is not None:
                store.append("INTERRUPTED", interrupted, instance._snapshot())
            instance._at = clock()
            instance._reconcile()
            store.append(
                "RECOVERY",
                {
                    "at": instance._at,
                    "state": instance._snapshot(),
                    "policy": RecoveryPolicy.CLASSIFIED_V1,
                },
                instance._snapshot(),
            )
            instance._ready = True
            return instance
        except BaseException as error:
            store.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def __init__(self, store: StateStore, clock: Callable[[], datetime]) -> None:
        require(callable(clock))
        self._lock = RLock()
        self._store, self._clock = store, clock
        self._ready, self._failed, self._closed = False, False, False
        self._replaying = False
        self._replay_invalid = False

    def _construct(self, limits, session_id, at, failure) -> None:
        self._at = at
        self._unresolved_transport = False
        self._broker = MockBroker(failure)
        self._core = _CheckpointCore(
            self._broker, limits, session_id=session_id, clock=lambda: self._at
        )
        self._core.prepare = self._prepare
        self._raw = {name: getattr(self._broker, name) for name in ("submit", "cancel", "fill")}
        for name in ("submit", "cancel"):
            setattr(self._broker, name, self._broker_method(name))
        self._last_persisted = self._snapshot()

    def _broker_method(self, name):
        return lambda *args: self._broker_call(name, args)

    def _snapshot(self) -> dict:
        return self._capture(self._core, self._broker, self._unresolved_transport)

    @staticmethod
    def _capture(core: OfflinePaperCore, broker: MockBroker, unresolved: bool) -> dict:
        """Shared exact risk/Mock checkpoint; contains no execution transport state."""
        return {
            "orders": core.orders,
            "audit": core.audit,
            "account": core._account,
            "account_valid": core._account_valid,
            "initialized": core._initialized,
            "halted": core._halted,
            "killed": core._killed,
            "keys": core._keys.copy(),
            "seen": core._seen.copy(),
            "sequence": core._last_sequence,
            "last_now": core._last_now,
            "last_event_at": core._last_event_at,
            "mock_orders": broker._orders.copy(),
            "mock_keys": broker._keys.copy(),
            "mock_cancels": broker._cancels.copy(),
            "mock_events": broker.events,
            "mock_submit_calls": broker.submit_calls,
            "mock_failure": broker._failure,
            "unresolved_transport": unresolved,
        }

    def _append(self, kind: str, payload: dict) -> None:
        try:
            self._store.append(kind, payload, self._snapshot())
        except BaseException:
            self._fence()
            raise

    def _fence(self) -> None:
        self._failed = True
        self._core._halted, self._core._killed, self._core._account_valid = True, True, False

    def _peek(self) -> str | None:
        return self._entries[self._cursor][0] if self._cursor < len(self._entries) else None

    def _take(self, kind: str) -> dict:
        self._verify(self._peek() == kind)
        payload = self._entries[self._cursor][1]
        self._cursor += 1
        return payload

    def _compare(self, expected: dict, actual: dict) -> None:
        self._verify(dumps(expected) == dumps(actual))
        self._last_persisted = self._snapshot()

    def _verify(self, condition: bool) -> None:
        if not condition:
            self._replay_invalid = True
            raise StorageError()

    def _prepare(self) -> None:
        if self._replaying:
            if self._peek() in (None, "INTERRUPTED"):
                return  # No evidence that the attempt crossed this durable boundary.
            self._compare(self._take("PREPARED"), {"state": self._snapshot()})
        else:
            self._append("PREPARED", {"state": self._snapshot()})

    def _broker_call(self, name: str, args: tuple):
        expected = None
        if self._replaying:
            if self._peek() in (None, "INTERRUPTED"):
                self._unresolved_transport = True
                raise PaperError(Code.BROKER_UNCERTAIN)  # Never retry a missing broker record.
            expected = self._take("BROKER")
            self._verify(set(expected) == {"method", "args", "result", "error", "state"})
            self._verify(expected["method"] == name and dumps(expected["args"]) == dumps(args))
        result, error = None, None
        try:
            result = self._raw[name](*args)
        except PaperError as failure:
            error = failure.code
        except BaseException:
            if self._replaying:
                self._replay_invalid = True
            else:
                self._fence()
            raise
        payload = {
            "method": name,
            "args": args,
            "result": result,
            "error": error,
            "state": self._snapshot(),
        }
        if self._replaying:
            self._compare(expected, payload)
        else:
            self._append("BROKER", payload)
        if error is not None:
            raise PaperError(error)
        return result

    def _run(self, command: str, args: tuple) -> dict:
        require(command in COMMANDS and type(args) is tuple)
        try:
            value = getattr(self._core, command)(*args)
            outcome = {"value": value, "error": None}
        except PaperError as error:
            outcome = {"value": None, "error": error.code}
        return {"outcome": outcome, "state": self._snapshot()}

    def _replay(self) -> dict | None:
        while self._peek() is not None:
            kind = self._peek()
            if kind == "BROKER":
                payload = self._entries[self._cursor][1]
                require(payload["method"] == "fill")
                try:
                    self._broker_call("fill", payload["args"])
                except PaperError:
                    pass  # The recorded fixed failure and unchanged state were compared.
            elif kind == "RECOVERY":
                payload = self._take("RECOVERY")
                legacy = set(payload) == {"at", "state"}
                if not legacy:
                    require(set(payload) == {"at", "state", "policy"})
                    require(payload["policy"] is RecoveryPolicy.CLASSIFIED_V1)
                policy = RecoveryPolicy.LEGACY_V1 if legacy else RecoveryPolicy.CLASSIFIED_V1
                self._at = payload["at"]
                self._reconcile(policy)
                actual = {"at": self._at, "state": self._snapshot()}
                if not legacy:
                    actual["policy"] = policy
                self._compare(payload, actual)
            else:
                payload = self._take("START")
                require(set(payload) == {"command", "args", "at"})
                self._at = payload["at"]
                result = self._run(payload["command"], payload["args"])
                # Core's transport handler intentionally catches all exceptions.
                # Evidence errors must remain fatal outside that handler.
                require(not self._replay_invalid)
                if self._peek() is None:
                    return result
                require(self._peek() in ("DONE", "INTERRUPTED"))
                self._compare(self._take(self._peek()), result)
        return None

    def _reconcile(self, policy: RecoveryPolicy = RecoveryPolicy.CLASSIFIED_V1) -> None:
        """Consume committed mock events, never call submit/cancel during reconciliation."""
        core = self._core
        # Only a lost response with durable matching mock evidence can clear its
        # uncertain fence. Protocol/clock faults remain permanently fail-closed.
        require(type(policy) is RecoveryPolicy)
        if policy is RecoveryPolicy.LEGACY_V1:
            # Reproduce old checkpoints byte-for-byte; never rewrite their history.
            hard_fault = any(e.code in (Code.INVALID_EVENT, Code.STALE_STATE) for e in core.audit)
        else:
            hard_fault = any(e.recovery_fault.blocks_recovery for e in core.audit)
            if hard_fault:
                core._halted = True  # Ambiguous legacy provenance cannot inherit a safe flag.
        for event in self._broker.events[core._last_sequence :]:
            core.receive(event)
        unresolved = any(
            o.state == OrderState.SUBMITTED and not o.acknowledged for o in core.orders
        )
        if (
            not hard_fault
            and not unresolved
            and not self._unresolved_transport
            and core._initialized
        ):
            core._halted = False
        core.set_kill_switch(True)
        core._account_valid = False
        core._record(self._at, Code.RECOVERY_REQUIRED if core.recovery_required else Code.RECOVERED)

    def _guard(self) -> None:
        if not self._ready or self._failed or self._closed:
            raise StorageError()

    @synchronized
    def _operate(self, command: str, args: tuple):
        self._guard()
        try:
            self._at = self._clock()
            utc(self._at)
            self._append("START", {"command": command, "args": args, "at": self._at})
            result = self._run(command, args)
            require(not self._failed)
            self._append("DONE", result)
        except BaseException as error:
            self._fence()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None
        outcome = result["outcome"]
        if outcome["error"] is not None:
            raise PaperError(outcome["error"])
        return outcome["value"]

    def initialize_fresh(self, account: AccountState) -> None:
        self._operate("initialize_fresh", (account,))

    def update_account(self, account: AccountState) -> None:
        self._operate("update_account", (account,))

    def set_kill_switch(self, enabled: bool) -> None:
        self._operate("set_kill_switch", (enabled,))

    def submit(self, intent: OrderIntent, idempotency_key: str) -> OrderRecord:
        return self._operate("submit", (intent, idempotency_key))

    def cancel(self, order_id: str) -> OrderRecord:
        return self._operate("cancel", (order_id,))

    def receive(self, event: BrokerEvent) -> OrderRecord:
        return self._operate("receive", (event,))

    @synchronized
    def mock_fill(
        self, order_id: str, shares: int, execution_price: Decimal, fee: Decimal, at: datetime
    ) -> BrokerEvent:
        """Author a durable mock event. receive() consumes it separately."""
        self._guard()
        try:
            return self._broker_call("fill", (order_id, shares, execution_price, fee, at))
        except PaperError as error:
            if error.code != Code.STORAGE_FAILURE and not self._failed:
                raise
            self._fence()
            raise StorageError() from None
        except BaseException as error:
            self._fence()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    @property
    @synchronized
    def orders(self) -> tuple[OrderRecord, ...]:
        return self._core.orders

    @property
    @synchronized
    def mock_events(self) -> tuple[BrokerEvent, ...]:
        return self._broker.events

    @property
    @synchronized
    def mock_submit_calls(self) -> int:
        return self._broker.submit_calls

    @property
    @synchronized
    def kill_switch(self) -> bool:
        return self._core.kill_switch

    @property
    @synchronized
    def recovery_required(self) -> bool:
        return self._failed or self._closed or not self._ready or self._core.recovery_required

    @property
    @synchronized
    def audit(self) -> tuple[AuditEntry, ...]:
        return self._core.audit

    @synchronized
    def audit_json(self) -> str:
        return self._core.audit_json()

    @synchronized
    def close(self) -> None:
        self._closed = True
        self._ready = False
        self._core._killed = True
        self._store.close()

    def __enter__(self) -> DurablePaperCore:
        self._guard()
        return self

    def __exit__(self, *args) -> None:
        self.close()
