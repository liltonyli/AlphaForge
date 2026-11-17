"""SQLite coordination of the concrete offline fake adapter. No network capability.

Replay uses a private scripted transport, never the caller's simulated broker.
The reservation oracle and economic validation remain in the existing cores.
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event, RLock
from uuid import uuid4

from alphaforge.paper.codec import dumps
from alphaforge.paper.durable import DurablePaperCore
from alphaforge.paper.execution_trace import (
    SINGLE_DECLARATION_PROFILES,
    _group,
    _PrefixComplete,
    _verify_prefix,
)
from alphaforge.paper.fake_execution import FakeExecutionAdapter, FakeOwnershipAuthority
from alphaforge.paper.fake_models import (
    FakeCode,
    FakeError,
    FakeObservation,
    FakePermit,
    OperatorApproval,
    PreparedOrder,
    SessionWindow,
    check,
)
from alphaforge.paper.fake_transport import FakeExecutionTransport, FakeFailure, FakeStep
from alphaforge.paper.models import AccountState, OrderIntent, PaperLimits, utc
from alphaforge.paper.readonly_models import identity
from alphaforge.paper.storage import StateStore, StorageError

PROFILE = "offline-fake-execution-v1"
COMMANDS = frozenset(
    {
        "prepare",
        "authorize",
        "dispatch",
        "refresh",
        "kill",
        "revoke",
        "context",
        "account",
        "restart",
        "fence_owner",
    }
)


def _response_payload(response: FakeObservation | None) -> FakeObservation | dict:
    """A closed journal outcome, never an arbitrary transport response body."""
    if response is None:
        return {"kind": "malformed-response", "version": 1}
    check(type(response) is FakeObservation)
    return response


def _response_value(payload: object) -> FakeObservation | None:
    """Read schema-v2 responses, including its original fixed None marker.

    None is untrusted outcome evidence only in this BROKER field; it must never
    reach the fake transport, where None requests authored default acceptance.
    Unknown tags, versions and object shapes are corrupt journal records.
    """
    if payload is None:  # Legacy schema-v2 malformed-response encoding.
        return None
    if type(payload) is FakeObservation:
        payload.__post_init__()
        return payload
    check(
        type(payload) is dict
        and set(payload) == {"kind", "version"}
        and payload["kind"] == "malformed-response"
        and type(payload["version"]) is int
        and payload["version"] == 1
    )
    return None


@dataclass(frozen=True, repr=False)
class ExecutionBinding:
    """Operator-retained synthetic registration; never infer it from a copied DB.

    This is not account-wide fencing or an authenticated credential. The operator
    must retain one canonical binding and prohibit backups/clones as active owners.
    """

    account_id: str
    database_id: str
    path: str

    @classmethod
    def new(cls, path: Path, account_id: str) -> ExecutionBinding:
        return cls(account_id, uuid4().hex, str(Path(path).resolve()))

    def __post_init__(self) -> None:
        identity(self.account_id)
        check(type(self.database_id) is str and len(self.database_id) == 32)
        check(all(c in "0123456789abcdef" for c in self.database_id))
        check(type(self.path) is str and Path(self.path).is_absolute())


class _JournalAdapter(FakeExecutionAdapter):
    """Persistence/control seams only; all financial/lifecycle rules are inherited."""

    coordinator: DurableExecutionCore

    def _ready(self, now: datetime) -> None:
        check(not self.coordinator._stop_seen(), FakeCode.STOPPED)
        check(not self.coordinator._fresh_required, FakeCode.STALE)
        super()._ready(now)

    def _before_dispatch(self) -> None:
        # SQLite latency precedes the inherited last-chance clock/risk/stop checks.
        self.coordinator._barrier("PREPARED")

    def _observe(self, entry, response):
        host = self.coordinator
        safe = None
        if type(response) is FakeObservation:
            try:
                response.__post_init__()
                dumps(response)
                safe = response
            except Exception:
                pass  # Persist only the fixed malformed marker, never unsafe diagnostics.
        # Malformed arbitrary objects never enter the codec or diagnostics.
        at = host._read_clock()
        host._barrier("BROKER", response=_response_payload(safe), at=at)
        host._validation_at = at
        try:
            return self._apply_response(entry, safe)
        finally:
            host._validation_at = None  # Quarantined observations do not sample a clock.

    def _apply_response(self, entry, response):
        return super()._observe(entry, response)


class DurableExecutionCore:
    """One canonical local SQLite owner; fake-only, no cross-host fencing.

    SQLite profile v2 is deliberately incompatible with DurablePaperCore v1.
    A single journal/checkpoint/order-row transaction includes all reservations.
    No reservation is booked twice; the fake adapter's existing risk core is the
    only financial authority. External fake broker state is never reconstructed
    as if it survived a process crash.
    """

    _profile = PROFILE
    _adapter_class = _JournalAdapter
    _header_fields = frozenset(
        {"profile", "binding", "account", "limits", "policy", "session", "clocks", "initial"}
    )

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        binding: ExecutionBinding,
        account: AccountState,
        limits: PaperLimits,
        policy_version: str,
        session: SessionWindow,
        clock: Callable[[], datetime],
        transport: FakeExecutionTransport | None = None,
        timeout: float = 0.1,
    ) -> DurableExecutionCore:
        instance = cls(path, binding, clock, create=True, timeout=timeout)
        try:
            instance._header = {
                "profile": instance._profile,
                "binding": instance._binding_data(),
                "account": account,
                "limits": limits,
                "policy": policy_version,
                "session": session,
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

    @classmethod
    def open(
        cls,
        path: Path,
        *,
        binding: ExecutionBinding,
        clock: Callable[[], datetime],
        transport: FakeExecutionTransport | None = None,
        timeout: float = 0.1,
    ) -> DurableExecutionCore:
        instance = cls(path, binding, clock, create=False, timeout=timeout)
        try:
            header, entries, checkpoint = instance._store.read()
            pending = instance._load_history(header, entries, checkpoint)
            instance._replaying = False
            if pending is not None:
                instance._recover_interrupted(*pending)
            # The supplied broker is used ONLY by future explicit operations.
            real = transport or FakeExecutionTransport()
            instance._check_transport(real)
            instance._adapter._transport = real
            instance._ready = True
            instance._operate("restart", ())
            return instance
        except BaseException as error:
            instance.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def _load_history(self, header, entries, checkpoint):
        """Shared deterministic memory restoration; no baseline promotion or writes."""
        check(set(header) == self._header_fields)
        check(header["profile"] == self._profile and header["binding"] == self._binding_data())
        self._header = header
        self._replaying = True
        self._start_trace()
        self._clock_queue = deque(header["clocks"])
        self._construct(FakeExecutionTransport())
        check(not self._clock_queue)
        check(dumps(self._snapshot()) == dumps(header["initial"]))
        pending = self._replay(entries)
        check(dumps(self._persisted) == dumps(checkpoint))
        return pending

    @classmethod
    def open_pinned(cls, anchor, *, clock, transport=None, timeout=0.1):
        """Validate external pins and full replay under ONE writer-owned lease.

        No observer lease/owner is adopted. The store has no writable SQLite
        connection or expected baseline until the independent candidate passes.
        """
        from alphaforge.paper.storage import validate_rows

        store = StateStore.acquire_pinned(anchor, clock=clock, timeout=timeout)
        try:
            candidate = store.read_candidate()
            header, entries, checkpoint, _ = validate_rows(candidate.rows)
            binding = ExecutionBinding(anchor.account_id, anchor.database_id, anchor.path)
            replica = cls.__new__(cls)
            replica._initialize_memory(binding, clock)
            pending = replica._load_history(header, entries, checkpoint)
            check(replica._epoch == anchor.owner_epoch)
            check(replica._adapter._owner.owner_id == anchor.owner_id)
            if pending is not None:
                replica._apply_interrupted(*pending)  # Validate tail in memory, never write.
            actual = transport or FakeExecutionTransport()
            replica._check_transport(actual)
            store._accept_candidate(candidate)
            instance = cls.__new__(cls)
            instance._initialize_memory(binding, clock)
            instance._store = store
            pending = instance._load_history(header, entries, checkpoint)
            instance._replaying = False
            store.assert_revision()
            store._pinned._time()
            if pending is not None:
                instance._recover_interrupted(*pending)
            instance._adapter._transport = actual
            if hasattr(actual, "_host"):
                actual._host = instance
            instance._ready = True
            instance._operate("restart", ())
            store._pinned._time()
            return instance
        except BaseException as error:
            store.close()
            if not isinstance(error, Exception):
                raise
            raise StorageError() from None

    def __init__(self, path, binding, clock, *, create, timeout):
        check(type(binding) is ExecutionBinding and callable(clock))
        binding.__post_init__()
        check(Path(path).absolute() == Path(path).resolve())
        check(str(Path(path).resolve()) == binding.path)
        self._initialize_memory(binding, clock)
        self._store = StateStore(path, create=create, timeout=timeout, execution=True)

    def _initialize_memory(self, binding, clock):
        """Shared volatile replay state; never opens a store or registers a live owner."""
        self._binding, self._clock = binding, clock
        self._lock, self._stop = RLock(), Event()
        self._control, self._waiting_stops = RLock(), 0
        self._ready = self._failed = self._closed = self._replaying = False
        self._fresh_required = False
        self._epoch, self._next_handle = 1, 0
        self._handles: dict[int, FakePermit] = {}
        self._validation_at = None
        self._clock_queue, self._stop_queue = deque(), deque()
        self._rearm_queue = deque()
        self._store = None

    @classmethod
    def _inspect_history(cls, binding, header, entries, checkpoint):
        """Private, storeless historical verification, never open/restart/recovery.

        The caller must reject a pending tail. Its unvalidated marker checkpoint
        is not evidence of a complete inventory. Already committed INTERRUPTED
        records are checked by the existing replay rules, without appending any.
        The returned private replica is never ready for public operations and
        must not escape the read-only inventory mapper.
        """

        def no_clock():
            raise StorageError()

        instance = cls.__new__(cls)
        instance._initialize_memory(binding, no_clock)
        pending = instance._load_history(header, entries, checkpoint)
        return instance, pending is not None

    def _binding_data(self):
        return {
            "account": self._binding.account_id,
            "database": self._binding.database_id,
            "path": self._binding.path,
            "mode": "offline_canonical_single_instance",
        }

    def _check_transport(self, transport):
        check(type(transport) is FakeExecutionTransport)

    def _construct(self, transport):
        header = self._header
        self._check_transport(transport)
        authority = FakeOwnershipAuthority()
        owner = authority.claim(
            self._binding.account_id,
            self._binding.database_id,
            "incarnation-1",
            1,
            header["session"].cutoff_at,
        )
        adapter = self._adapter_class.__new__(self._adapter_class)
        adapter.coordinator = self
        adapter.__init__(
            authority=authority,
            owner=owner,
            account=header["account"],
            limits=header["limits"],
            namespace=self._binding.database_id[:16],
            policy_version=header["policy"],
            session=header["session"],
            clock=self._read_clock,
            transport=transport,
        )
        self._adapter = adapter
        self._persisted = self._snapshot()

    def _start_trace(self):
        self._clocks, self._stops = [], []
        self._rearms = []
        self._markers = []

    def _read_clock(self):
        if self._validation_at is not None:
            at, self._validation_at = self._validation_at, None
            if self._replaying:
                check(self._clock_queue and self._clock_queue.popleft() == at)
        elif self._replaying:
            check(bool(self._clock_queue))
            at = self._clock_queue.popleft()
        else:
            at = self._clock()
        utc(at)
        self._clocks.append(at)
        return at

    def _stop_seen(self):
        if self._replaying:
            check(bool(self._stop_queue))
            value = self._stop_queue.popleft()
        else:
            value = self._stop.is_set()
        self._stops.append(value)
        return value

    def _snapshot(self):
        a = self._adapter
        risk = DurablePaperCore._capture(a._risk, a._risk._broker, False)
        return {
            "orders": risk["orders"],
            "risk": risk,
            "entries": tuple(
                {
                    "prepared": e.prepared,
                    "risk_order": e.risk_order,
                    "claimed": e.claimed,
                    "result": e.result,
                    "handoff_at": e.handoff_at,
                    "evidence": e.evidence,
                    "quarantine": e.quarantine,
                }
                for e in a._entries.values()
            ),
            "handles": tuple(
                (
                    n,
                    a._permits[p].entry.prepared.idempotency_key,
                    a._permits[p].approval,
                    a._permits[p].revision,
                    p in a._revoked,
                )
                for n, p in self._handles.items()
            ),
            "consents": tuple(sorted(a._consents)),
            "next_handle": self._next_handle,
            "revision": a._revision,
            "killed": a._killed,
            "latched": a._stops.is_set(),
            "protocol": a._protocol_fault,
            "baseline": a._needs_baseline,
            "broker_ids": a._broker_ids.copy(),
            "seen": a._seen.copy(),
            "audit": tuple(a._audit),
            "last_at": a._last_at,
            "policy": a._policy,
            "session": a._session,
            "epoch": self._epoch,
            "fresh": self._fresh_required,
            "owner_fenced": a._owner.account_id in a._authority._fenced,
        }

    def _fence(self):
        self._failed = True
        self._stop.set()
        if hasattr(self, "_adapter"):
            self._adapter._killed = True
            self._adapter._stops.set()

    def _append(self, kind, payload):
        try:
            self._store.append(kind, payload, self._snapshot())
            self._persisted = self._snapshot()
        except BaseException:
            self._fence()
            raise

    def _barrier(self, kind, **fields):
        payload = {
            "state": self._snapshot(),
            "clocks": tuple(self._clocks),
            "stops": tuple(self._stops),
            **fields,
        }
        if self._replaying:
            check(bool(self._markers))
            expected_kind, expected = self._markers.pop(0)
            if expected_kind == "BROKER":
                # Compare legacy and explicit malformed encodings semantically;
                # retain the original persisted bytes and their existing hashes.
                expected = {
                    **expected,
                    "response": _response_payload(_response_value(expected["response"])),
                }
            check(kind == expected_kind and dumps(payload) == dumps(expected))
            self._persisted = self._snapshot()
        else:
            self._append(kind, payload)
        if getattr(self, "_verify_to_barrier", False) and not self._markers:
            check(not self._clock_queue and not self._stop_queue and not self._rearm_queue)
            self._prefix_complete = True
            raise _PrefixComplete()

    def _order(self, order_id):
        found = [
            e.prepared for e in self._adapter._entries.values() if e.prepared.order_id == order_id
        ]
        check(len(found) == 1, FakeCode.AUTHORIZATION)
        return found[0]

    def _invoke(self, command, args):
        a = self._adapter
        if command == "prepare":
            value = a.prepare(*args)
            self._barrier("PREPARED")  # Acceptance/key/reservations commit together.
            return value
        if command == "authorize":
            p = a.authorize(self._order(args[0]), args[1])
            self._next_handle += 1
            self._handles[self._next_handle] = p
            return self._next_handle
        if command == "dispatch":
            check(args[1] in self._handles, FakeCode.AUTHORIZATION)
            return a.dispatch(self._order(args[0]), self._handles[args[1]])
        if command == "refresh":
            p = self._order(args[0])
            entry = a._entry(p)
            if entry.claimed and entry.handoff_at is None:
                if args[1] is None:
                    return entry.result  # No trustworthy simulated handoff evidence: no query.
                utc(args[1])
                check(p.prepared_at <= args[1] <= self._read_clock())
                entry.handoff_at = args[1]
            return a.refresh(p)
        if command == "kill":
            check(args[0] is True or not self._fresh_required, FakeCode.STALE)
            with self._control:
                if not args[0]:
                    if self._replaying:
                        check(bool(self._rearm_queue))
                        allowed = self._rearm_queue.popleft()
                    else:
                        allowed = self._waiting_stops == 0
                    self._rearms.append(allowed)
                    check(allowed, FakeCode.STOPPED)
                a.set_kill_switch(args[0])
                if not args[0]:
                    self._stop.clear()
        elif command == "revoke":
            check(args[0] in self._handles, FakeCode.AUTHORIZATION)
            a.revoke(self._handles[args[0]])
            a.set_kill_switch(True)
        elif command == "context":
            a.change_context(policy_version=args[0], session=args[1])
        elif command == "fence_owner":
            a._authority.revoke(self._binding.account_id)
            a.set_kill_switch(True)
        elif command == "account":
            check(type(args[0]) is AccountState)
            old, new = a._risk._account, args[0]
            check(not a._needs_baseline and not a._protocol_fault, FakeCode.STOPPED)
            # This is freshness renewal, NOT a fill/balance reconciliation import.
            check(
                (old.cash, old.buying_power, old.holdings)
                == (new.cash, new.buying_power, new.holdings),
                FakeCode.INVALID,
            )
            a._risk.update_account(new)
            a._fresh(a._now())
            self._fresh_required = False
        elif command == "restart":
            self._epoch += 1
            self._handles.clear()
            a._permits.clear()
            a._revoked.clear()
            a._revision += 1
            self._fresh_required = True
            a.set_kill_switch(True)
            # A new process incarnation is never an old permit or owner lease.
            authority = FakeOwnershipAuthority()
            owner = authority.claim(
                self._binding.account_id,
                self._binding.database_id,
                f"incarnation-{self._epoch}",
                self._epoch,
                a._session.cutoff_at,
            )
            if a._owner.account_id in a._authority._fenced:
                authority.revoke(self._binding.account_id)
            authority._attach(owner)
            a._authority, a._owner = authority, owner
        else:
            check(False)
        return None

    def _run(self, command, args):
        try:
            return {"value": self._invoke(command, args), "error": None}
        except FakeError as error:
            return {"value": None, "error": error.code}

    def _operate(self, command, args):
        with self._lock:
            if not self._ready or self._failed or self._closed:
                raise StorageError()
            check(command in COMMANDS)
            self._start_trace()
            try:
                self._append("START", {"command": command, "args": args})
                outcome = self._run(command, args)
                if self._failed:
                    raise StorageError()
                self._append(
                    "DONE",
                    {
                        "outcome": outcome,
                        "state": self._snapshot(),
                        "clocks": tuple(self._clocks),
                        "stops": tuple(self._stops),
                        "rearms": tuple(self._rearms),
                    },
                )
            except BaseException as error:
                self._fence()
                if not isinstance(error, Exception):
                    raise
                raise StorageError() from None
            if outcome["error"] is not None:
                raise FakeError(outcome["error"])
            return outcome["value"]

    def _replay(self, entries):
        cursor = 0
        while cursor < len(entries):
            if self._profile in SINGLE_DECLARATION_PROFILES:
                self._preceding_entries = entries[:cursor]
            kind, start = entries[cursor]
            check(kind == "START" and set(start) == {"command", "args"})
            check(start["command"] in COMMANDS and type(start["args"]) is tuple)
            cursor += 1
            markers = []
            while cursor < len(entries) and entries[cursor][0] in ("PREPARED", "BROKER"):
                markers.append(entries[cursor])
                cursor += 1
            if self._profile in SINGLE_DECLARATION_PROFILES:
                ending = entries[cursor] if cursor < len(entries) else None
                _group(start, markers, ending, set(self._snapshot()), profile=self._profile)
            if cursor == len(entries):
                if self._profile in SINGLE_DECLARATION_PROFILES:
                    self._interrupted_scope(start)
                    # Only actual canonical execution can attest the last committed
                    # barrier. Raw marker state must not bootstrap its own checkpoint.
                    self._persisted = (
                        self._verify_interrupted_prefix(start, markers)
                        if markers
                        else self._snapshot()
                    )
                else:
                    self._persisted = markers[-1][1]["state"] if markers else self._snapshot()
                return start, markers
            kind, done = entries[cursor]
            cursor += 1
            if kind == "INTERRUPTED":
                self._apply_interrupted(start, markers)
                check(dumps(self._snapshot()) == dumps(done["state"]))
                self._persisted = self._snapshot()
                continue
            check(kind == "DONE" and set(done) == {"outcome", "state", "clocks", "stops", "rearms"})
            self._start_trace()
            self._clock_queue, self._stop_queue = deque(done["clocks"]), deque(done["stops"])
            self._rearm_queue = deque(done["rearms"])
            self._markers = markers.copy()
            broker = [p for k, p in markers if k == "BROKER"]
            # A separate private playback fake. Never submit to the caller's broker.
            response = _response_value(broker[0]["response"]) if broker else FakeFailure.TIMEOUT
            if broker and response is None:
                response = object()  # None is the concrete fake's default-acceptance sentinel.
            playback = self._playback_transport(response, broker)
            self._adapter._transport = playback
            actual = self._run(start["command"], start["args"])
            check(
                not self._clock_queue
                and not self._stop_queue
                and not self._rearm_queue
                and not self._markers
            )
            check(dumps(actual) == dumps(done["outcome"]))
            check(dumps(self._snapshot()) == dumps(done["state"]))
            self._persisted = self._snapshot()
        return None

    def _playback_transport(self, response, broker):
        return FakeExecutionTransport(
            (FakeStep(response),), (FakeStep(response if broker else None),)
        )

    def _restore_broker_context(self, evidence):
        """Profile-specific response evidence, validated before checkpoint comparison."""

    def _restore_handoff(self, entry, saved_entry, evidence):
        check(saved_entry["handoff_at"] is not None)
        check(entry.prepared.prepared_at <= saved_entry["handoff_at"] <= evidence["at"])
        entry.handoff_at = saved_entry["handoff_at"]

    def _verify_interrupted_prefix(self, start: dict, markers: list) -> dict:
        return _verify_prefix(self, start, markers)

    def _interrupted_scope(self, start: dict) -> None:
        """Identity of a pending command, never a new permit or approval."""
        command, args = start["command"], start["args"]
        if command == "dispatch":
            check(args[1] in self._handles)
            entry = self._adapter._entry(self._order(args[0]))
            permit = self._handles[args[1]]
            check(self._adapter._permits[permit].entry is entry)
        elif command == "refresh":
            self._order(args[0])

    def _apply_interrupted(self, start, markers):
        if self._profile in SINGLE_DECLARATION_PROFILES:
            _group(start, markers, None, set(self._snapshot()), profile=self._profile)
            self._interrupted_scope(start)
            if markers and not getattr(self, "_prefix_playback", False):
                self._verify_interrupted_prefix(start, markers)
        command, args = start["command"], start["args"]
        check(len(markers) <= 2)
        if not markers:
            if command == "refresh":
                # A query may have observed a change before its evidence commit.
                # Retain prior facts, but do not leave a stale confirmation usable.
                entry = self._adapter._entry(self._order(args[0]))
                self._adapter._unknown(entry, FakeCode.UNCERTAIN)
            return  # No acceptance or dispatch barrier committed; no external handoff possible.
        first_kind, first = markers[0]
        if command == "prepare":
            check(len(markers) == 1 and first_kind == "PREPARED")
            self._start_trace()
            self._clock_queue = deque(first["clocks"])
            self._stop_queue = deque(first["stops"])
            self._markers = markers.copy()
            result = self._run(command, args)
            check(
                result["error"] is None
                and not self._clock_queue
                and not self._stop_queue
                and not self._markers
            )
            return
        if command == "dispatch":
            check(first_kind == "PREPARED")
            entry = self._restore_dispatch_declaration(first, args)
        else:
            check(command == "refresh" and first_kind == "BROKER")
            entry = self._adapter._entry(self._order(args[0]))
        broker = [p for k, p in markers if k == "BROKER"]
        if broker:
            check(len(broker) == 1)
            evidence = broker[0]
            check(set(evidence) == {"state", "clocks", "stops", "response", "at"})
            response = _response_value(evidence["response"])
            saved_entry = next(
                e for e in evidence["state"]["entries"] if e["prepared"].order_id == args[0]
            )
            utc(evidence["at"])
            check(self._adapter._last_at <= evidence["state"]["last_at"] <= evidence["at"])
            self._restore_handoff(entry, saved_entry, evidence)
            self._adapter._last_at = evidence["state"]["last_at"]
            self._restore_broker_context(evidence)
            check(dumps(self._snapshot()) == dumps(evidence["state"]))
            self._start_trace()
            # Only a typed observation reaches the inherited clock check. A
            # malformed marker and an already quarantined entry return earlier.
            self._clock_queue = deque(
                [evidence["at"]] if response is not None and entry.quarantine is None else []
            )
            # The raw response was committed, but unvalidated: validate it now.
            self._adapter._apply_response(entry, response)
            check(not self._clock_queue)
        else:
            self._adapter._unknown(entry, FakeCode.UNCERTAIN)

    def _restore_dispatch_declaration(self, first, args):
        entry = self._adapter._entry(self._order(args[0]))
        check(first["clocks"] and first["clocks"][-1] == first["state"]["last_at"])
        prior = self._adapter._last_at
        for at in first["clocks"]:
            utc(at)
            check(prior is None or at >= prior)
            prior = at
        entry.claimed = True
        self._adapter._last_at = first["state"]["last_at"]
        check(dumps(self._snapshot()) == dumps(first["state"]))
        return entry

    def _recover_interrupted(self, start, markers):
        self._replaying = True
        self._apply_interrupted(start, markers)
        self._replaying = False
        self._append("INTERRUPTED", {"state": self._snapshot()})

    def prepare(self, intent: OrderIntent, idempotency_key: str) -> PreparedOrder:
        return self._operate("prepare", (intent, idempotency_key))

    def authorize(self, order: PreparedOrder, approval: OperatorApproval) -> FakePermit:
        with self._lock:
            number = self._operate("authorize", (order.order_id, approval))
            return self._handles[number]

    def _handle(self, permit):
        check(type(permit) is FakePermit, FakeCode.AUTHORIZATION)
        numbers = [n for n, p in self._handles.items() if p is permit]
        check(len(numbers) == 1, FakeCode.AUTHORIZATION)
        return numbers[0]

    def dispatch(self, order: PreparedOrder, permit: FakePermit):
        with self._lock:
            return self._operate("dispatch", (order.order_id, self._handle(permit)))

    def refresh(self, order: PreparedOrder):
        with self._lock:
            # Only the retained concrete fake's actual sent-list is handoff evidence.
            receipt = None
            for request in self._adapter._transport.requests:
                if request.account_id == self._binding.account_id and request.order == order:
                    check(receipt is None, FakeCode.CONFLICT)
                    receipt = request.at
            return self._operate("refresh", (order.order_id, receipt))

    def set_kill_switch(self, enabled: bool):
        check(type(enabled) is bool)
        if enabled:
            self._request_stop()
        try:
            self._operate("kill", (enabled,))
        finally:
            if enabled:
                self._finish_stop()

    def _request_stop(self):
        with self._control:
            self._waiting_stops += 1
            self._stop.set()

    def _finish_stop(self):
        with self._control:
            self._waiting_stops -= 1

    def revoke(self, permit: FakePermit):
        self._request_stop()
        try:
            with self._lock:
                self._operate("revoke", (self._handle(permit),))
        finally:
            self._finish_stop()

    def change_context(self, *, policy_version: str, session: SessionWindow):
        self._request_stop()
        try:
            self._operate("context", (policy_version, session))
        finally:
            self._finish_stop()

    def fence_owner(self):
        self._request_stop()
        try:
            self._operate("fence_owner", ())
        finally:
            self._finish_stop()

    def refresh_account(self, account: AccountState):
        self._operate("account", (account,))

    @property
    def orders(self) -> tuple[PreparedOrder, ...]:
        with self._lock:
            return tuple(e.prepared for e in self._adapter._entries.values())

    def result(self, order: PreparedOrder):
        with self._lock:
            return self._adapter._entry(self._order(order.order_id)).result

    def reservation(self, order: PreparedOrder):
        with self._lock:
            return self._adapter.reservation(self._order(order.order_id))

    @property
    def kill_switch(self) -> bool:
        return self._stop.is_set() or self._adapter.kill_switch or self._closed or self._failed

    @property
    def recovery_required(self) -> bool:
        with self._lock:
            return (
                self._closed
                or self._failed
                or not self._ready
                or self._fresh_required
                or self._adapter._blocked()
                or self._binding.account_id in self._adapter._authority._fenced
            )

    def audit_json(self) -> str:
        with self._lock:
            report = json.loads(self._adapter.audit_json())
            report["durable"] = True
            report["profile"] = self._profile
            report["recovery_required"] = self.recovery_required
            return json.dumps(report, sort_keys=True)

    def close(self):
        with self._lock:
            self._closed, self._ready = True, False
            self._stop.set()
            self._store.close()

    def __enter__(self):
        check(not self._closed)
        return self

    def __exit__(self, *args):
        self.close()
