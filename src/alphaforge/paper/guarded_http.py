"""Offline HTTP profile v2: versioned stop/handoff arbitration, canonical reservations."""

from collections import deque
from dataclasses import replace
from datetime import datetime
from threading import local

from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.dispatch_control import DispatchControl
from alphaforge.paper.durable_execution import COMMANDS, _response_value
from alphaforge.paper.fake_execution import intent_digest
from alphaforge.paper.fake_models import (
    DispatchOutcome,
    DispatchResult,
    FakeCode,
    Transmission,
    check,
)
from alphaforge.paper.fake_transport import FakeFailure
from alphaforge.paper.http_coordination import (
    FakePaperHTTP,
    HTTPPaperCoordinator,
    _exchange_value,
    _HTTPAdapter,
    _HTTPCore,
)
from alphaforge.paper.models import utc
from alphaforge.paper.order_http_models import Operation
from alphaforge.paper.storage import StorageError


def _decision(value, order_id):
    check(type(value) is tuple and len(value) == 4)
    version, order, generation, admitted = value
    check(type(version) is int and version == 1 and type(order) is str and order == order_id)
    check(type(generation) is int and generation >= 0 and type(admitted) is bool)
    return value


_FRAME = frozenset({"state", "clocks", "stops"})
_ARITY = {
    "prepare": 3,
    "authorize": 2,
    "dispatch": 2,
    "refresh": 2,
    "kill": 1,
    "revoke": 1,
    "context": 2,
    "account": 1,
    "restart": 0,
    "fence_owner": 0,
}


def _fields(value, names):
    check(type(value) is dict and set(value) == names)


def _trace(value, name, kind):
    items = value[name]
    check(type(items) is tuple and all(type(item) is kind for item in items))
    if kind is datetime:
        for at in items:
            utc(at)


class _PrefixComplete(BaseException):
    """Private playback-only boundary: never a transport or journal outcome."""


def _group(start, markers, ending, state_fields):
    """Closed v2 grammar, checked BEFORE dropping/interpreting any marker.

    This validates journal framing, not a second order/risk state machine. The
    existing canonical replay still checks actual state, authorization and outcome.
    RECOVERY is a different core's record and is never emitted by this profile.
    """
    _fields(start, {"command", "args"})
    command, args = start["command"], start["args"]
    check(type(command) is str and command in COMMANDS)
    check(type(args) is tuple and len(args) == _ARITY[command])
    if command == "dispatch":
        check(type(args[0]) is str and type(args[1]) is int and args[1] > 0)
    if command == "refresh":
        check(type(args[0]) is str and (args[1] is None or type(args[1]) is datetime))
        if args[1] is not None:
            utc(args[1])
    check(type(markers) in (list, tuple))
    kinds = tuple(kind for kind, _ in markers)
    allowed = {
        "prepare": ((), ("PREPARED",)),
        "dispatch": (
            (),
            ("PREPARED",),
            ("PREPARED", "PREPARED"),
            ("PREPARED", "PREPARED", "BROKER"),
        ),
        "refresh": ((), ("BROKER",)),
    }.get(command, ((),))
    check(kinds in allowed)
    prior = None
    for index, (kind, payload) in enumerate(markers):
        decision = command == "dispatch" and index == 1
        extra = {"decision"} if decision else ({"response", "at"} if kind == "BROKER" else set())
        _fields(payload, _FRAME | extra)
        _fields(payload["state"], state_fields)
        _trace(payload, "clocks", datetime)
        _trace(payload, "stops", bool)
        check(payload["clocks"])
        if decision:
            record = _decision(payload["decision"], args[0])
            check(record[3] or len(markers) == 2)  # Denial cannot have a broker response.
        if kind == "BROKER":
            check(type(payload["at"]) is datetime)
            utc(payload["at"])
            _response_value(payload["response"])
            history = payload["state"]["http_history"]
            check(type(history) is tuple and history)
            expected = Operation.SUBMIT if command == "dispatch" else Operation.LOOKUP
            check(_exchange_value(history[-1]).operation is expected)
        if prior is not None:
            for name in ("clocks", "stops"):
                check(payload[name][: len(prior[name])] == prior[name])
        prior = payload
    if ending is not None:
        kind, payload = ending
        check(type(kind) is str and kind in ("DONE", "INTERRUPTED"))
        names = {"state"} if kind == "INTERRUPTED" else _FRAME | {"outcome", "rearms"}
        _fields(payload, names)
        _fields(payload["state"], state_fields)
        if kind == "DONE":
            _trace(payload, "clocks", datetime)
            _trace(payload, "stops", bool)
            _trace(payload, "rearms", bool)
            _fields(payload["outcome"], {"value", "error"})
            error = payload["outcome"]["error"]
            check(error is None or type(error) is FakeCode)
            if prior is not None:
                for name in ("clocks", "stops"):
                    check(payload[name][: len(prior[name])] == prior[name])


class _GuardedAdapter(_HTTPAdapter):
    def _denied(self, entry, code):
        if not self.coordinator._handoff_decisions:
            return super()._denied(entry, code)
        # A v2 admission denial is certain NOT_SENT, but does not perform the
        # separate accounting/release workflow. Keep the canonical reservation.
        result = DispatchResult(
            DispatchOutcome.DENIED, Transmission.NOT_SENT, code, None, self._reservation(entry)
        )
        entry.result = result
        self._audit.append((self._last_at, code))
        return result

    def _admit_handoff(self, entry, request):
        host = self.coordinator
        if host._replaying:
            check(host._markers and host._markers[0][0] == "PREPARED")
            record = _decision(host._markers[0][1]["decision"], request.order.order_id)
        else:
            # W/T/A/O remain held by the inherited adapter. No callbacks, clock,
            # SQLite, serialization or transport operation happens under G.
            record = host._dispatch_control.admit(request.order.order_id)
        check(not host._handoff_decisions)
        host._handoff_decisions += (record,)
        if record[3]:
            entry.handoff_at = request.at  # Admission is already potentially sent.
        host._barrier("PREPARED", decision=record)  # Outside G, before fake emission.
        check(record[3], FakeCode.STOPPED)


class _GuardedHTTPCore(_HTTPCore):
    _profile = "offline-single-order-http-v2"
    _adapter_class = _GuardedAdapter

    def _construct(self, transport):
        self._dispatch_control = DispatchControl()
        self._tickets = local()
        self._handoff_decisions = ()
        self._first_declaration = None
        self._operating = False
        super()._construct(transport)

    def _snapshot(self):
        return {**super()._snapshot(), "handoff_decisions": self._handoff_decisions}

    def _replay(self, entries):
        # Preflight the ENTIRE relevant history before inherited replay consumes
        # even a valid prefix. Pinned startup then performs storeless semantic
        # replay/tail validation before accepting any writable baseline.
        cursor, groups = 0, []
        fields = set(self._snapshot())
        while cursor < len(entries):
            began = cursor
            kind, start = entries[cursor]
            check(type(kind) is str and kind == "START")
            cursor += 1
            markers = []
            while cursor < len(entries) and entries[cursor][0] in ("PREPARED", "BROKER"):
                markers.append(entries[cursor])
                cursor += 1
            ending = entries[cursor] if cursor < len(entries) else None
            _group(start, markers, ending, fields)
            cursor += ending is not None
            groups.append((began, cursor))
        for began, ended in groups:
            self._preceding_entries = entries[:began]
            pending = super()._replay(entries[began:ended])
            if pending is not None:
                return pending
        return None

    def _barrier(self, kind, **fields):
        super()._barrier(kind, **fields)
        if getattr(self, "_verify_to_barrier", False) and not self._markers:
            # Check at the exact recorded boundary, before exception cleanup can
            # alter the disposable replica. Every sample must have been consumed.
            check(not self._clock_queue and not self._stop_queue and not self._rearm_queue)
            self._prefix_complete = True
            raise _PrefixComplete()

    def _verify_interrupted_prefix(self, start, markers):
        """Run the actual command to its final committed barrier, in memory only.

        Earlier groups have already passed this check in order. Reconstruct them
        with the canonical replay, without recursively repeating their verifiers.
        No live clock, control decision, caller transport, store or owner escapes.
        """

        def no_clock():
            raise StorageError()

        replica = type(self).__new__(type(self))
        replica._initialize_memory(self._binding, no_clock)
        replica._prefix_playback = True
        replica._load_history(self._header, self._preceding_entries, self._snapshot())
        replica._start_trace()
        last = markers[-1][1]
        replica._clock_queue = deque(last["clocks"])
        replica._stop_queue = deque(last["stops"])
        replica._rearm_queue = deque()
        replica._markers = markers.copy()
        broker = [p for k, p in markers if k == "BROKER"]
        response = _response_value(broker[0]["response"]) if broker else FakeFailure.TIMEOUT
        replica._adapter._transport = replica._playback_transport(response, broker)
        replica._verify_to_barrier = True
        replica._prefix_complete = False
        try:
            replica._run(start["command"], start["args"])
        except _PrefixComplete:
            check(replica._prefix_complete)
            return
        # Returning early, denying at an impossible Stop sample, or exhausting a
        # queue before reaching the recorded barrier cannot validate that history.
        check(False)

    def _dispatch_scope(self, args, *, declaration=True):
        check(type(args[0]) is str and type(args[1]) is int and args[1] > 0)
        check(args[1] in self._handles)
        entry = self._adapter._entry(self._order(args[0]))
        permit = self._handles[args[1]]
        grant = self._adapter._permits[permit]
        check(grant.entry is entry)
        if declaration:
            check(not entry.claimed and entry.result is None)
        check(grant.approval.account_id == self._binding.account_id)
        check(grant.approval.order_id == args[0])
        check(grant.approval.intent_digest == intent_digest(entry.prepared.intent))
        check(self._coordination is not None)
        binding = self._coordination["binding"]
        check(binding.account_id == self._binding.account_id)
        check(binding.database_id == self._binding.database_id)
        check(binding.prepared_epoch <= self._epoch and binding.order == entry.prepared)
        check(binding.prepared_owner == f"incarnation-{binding.prepared_epoch}")
        return entry, permit, grant

    def _operate(self, command, args):
        with self._lock:
            if self._operating:
                self._fence()
                raise StorageError()
            self._operating = True
            try:
                result = super()._operate(command, args)
                if getattr(self._tickets, "stack", []) and (
                    (command == "kill" and args == (True,))
                    or command in ("context", "revoke", "fence_owner")
                ):
                    self._tickets.persisted = True
                return result
            finally:
                self._operating = False

    def _fence(self):
        super()._fence()
        if hasattr(self, "_dispatch_control"):
            self._dispatch_control.fence()

    def _request_stop(self):
        ticket = self._dispatch_control.register_stop()
        stack = getattr(self._tickets, "stack", [])
        stack.append(ticket)
        self._tickets.stack = stack
        self._tickets.persisted = False
        super()._request_stop()

    def _finish_stop(self):
        ticket = self._tickets.stack.pop()
        try:
            # The checkpoint was committed by the one canonical store. A stop
            # ticket never substitutes for this durable completion evidence.
            persisted = (
                self._tickets.persisted
                and not self._failed
                and loads(self._store._expected[1])["killed"] is True
            )
        except Exception:
            persisted = False
        self._dispatch_control._complete_stop(ticket, persisted=persisted)
        super()._finish_stop()

    def _invoke(self, command, args):
        generation = self._dispatch_control.status[0]
        value = super()._invoke(command, args)
        if command == "context":
            self._adapter.set_kill_switch(True)
        if command == "kill" and args == (False,):
            if self._replaying:
                check(self._rearm_queue)
                allowed = self._rearm_queue.popleft()
            else:
                allowed = self._dispatch_control.rearm(generation)
            self._rearms.append(allowed)
            if not allowed:
                # A stop may register in G during the legacy rearm validations.
                # Restore killed state before DONE, without holding G over I/O.
                self._adapter.set_kill_switch(True)
                self._stop.set()
            check(allowed, FakeCode.STOPPED)
        return value

    def _restore_dispatch_declaration(self, first, args):
        if self._first_declaration is None:
            _fields(first, _FRAME)
            self._dispatch_scope(args)
            return super()._restore_dispatch_declaration(first, args)
        _fields(first, _FRAME | {"decision"})
        _fields(self._first_declaration, _FRAME)
        _, permit, grant = self._dispatch_scope(args)
        at = first["state"]["last_at"]
        a = self._adapter
        check(permit not in a._revoked and grant.revision == a._revision)
        check(at < grant.approval.expires_at and at < a._owner.expires_at)
        check(grant.approval.policy_version == a._policy)
        check(grant.approval.session_id == a._session.session_id)
        self._check_approval(self._coordination["binding"], self._coordination["approval"], at)
        self._validate_plan(self._coordination["plan"], at)
        entry = super()._restore_dispatch_declaration(self._first_declaration, args)
        record = _decision(first["decision"], args[0])
        check(not self._handoff_decisions)
        old = self._first_declaration
        check(first["clocks"][: len(old["clocks"])] == old["clocks"])
        check(first["stops"][: len(old["stops"])] == old["stops"])
        prior = entry.prepared.prepared_at
        for at in first["clocks"]:
            utc(at)
            check(at >= prior)
            prior = at
        check(first["clocks"][-1] == first["state"]["last_at"])
        self._adapter._last_at = first["state"]["last_at"]
        self._handoff_decisions += (record,)
        if record[3]:
            entry.handoff_at = self._adapter._last_at
        check(dumps(self._snapshot()) == dumps(first["state"]))
        return entry

    def _apply_interrupted(self, start, markers):
        _group(start, markers, None, set(self._snapshot()))
        if markers and not getattr(self, "_prefix_playback", False):
            self._verify_interrupted_prefix(start, markers)
        dispatch = start["command"] == "dispatch"
        if dispatch:
            # Even a START-only tail must name an actually issued handle/order.
            # A genuine duplicate attempt can have no markers and a prior result.
            self._dispatch_scope(start["args"], declaration=bool(markers))
        elif start["command"] == "refresh":
            self._order(start["args"][0])
        decision = dispatch and len(markers) > 1
        if decision:
            check(len(markers) <= 3 and markers[1][0] == "PREPARED")
            self._first_declaration = markers[0][1]
        try:
            super()._apply_interrupted(start, markers[1:] if decision else markers)
        finally:
            self._first_declaration = None
        if decision and not self._handoff_decisions[-1][3]:
            check(len(markers) == 2)  # Denied handoff cannot have broker evidence.
            entry = self._adapter._entry(self._order(start["args"][0]))
            # Preserve full reservations after interruption; the durable denial
            # establishes no fake handoff, not that accounting was completed.
            entry.result = replace(
                entry.result,
                outcome=DispatchOutcome.DENIED,
                transmission=Transmission.NOT_SENT,
                code=FakeCode.STOPPED,
            )


class GuardedHTTPPaperCoordinator(HTTPPaperCoordinator):
    """New opt-in fake-only profile. No Owner Session or new operator permit API."""

    @classmethod
    def create(cls, path, *, transport, **kwargs):
        check(type(transport) is FakePaperHTTP, FakeCode.UNSUPPORTED)
        with transport._session_access():
            return cls(_GuardedHTTPCore.create(path, transport=transport, **kwargs))

    @classmethod
    def open(cls, *args, **kwargs):
        # New profile has no unpinned startup shortcut.
        check(False, FakeCode.OWNERSHIP)

    @classmethod
    def open_pinned(cls, anchor, *, transport, _session_lease=None, **kwargs):
        check(type(transport) is FakePaperHTTP, FakeCode.UNSUPPORTED)
        with transport._session_access(_session_lease):
            return cls(_GuardedHTTPCore.open_pinned(anchor, transport=transport, **kwargs))

    def __init__(self, core):
        check(type(core) is _GuardedHTTPCore)
        self._core = core

    @property
    def control_status(self):
        """Generation, stopped, pending-ticket count, fenced; does not wait for W."""
        return self._core._dispatch_control.status
