"""Shared durable trace framing and storeless prefix proof, not a lifecycle engine.

HTTP-v2 retains its declaration/decision grammar. Legacy/M4 profiles retain one
PREPARED declaration and their original command, adapter and financial semantics.
"""

from collections import deque
from datetime import datetime
from typing import TYPE_CHECKING

from alphaforge.paper.fake_models import FakeCode, check
from alphaforge.paper.fake_transport import FakeFailure
from alphaforge.paper.models import utc
from alphaforge.paper.storage import StorageError

if TYPE_CHECKING:
    from alphaforge.paper.durable_execution import DurableExecutionCore

SINGLE_DECLARATION_PROFILES = frozenset(
    {
        "offline-fake-execution-v1",
        "offline-single-order-coordination-v1",
        "offline-single-order-http-v1",
        "offline-supervised-slot-admission-v1",
    }
)


def _decision(value: object, order_id: str) -> tuple:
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


def _fields(value: object, names: set[str] | frozenset[str]) -> None:
    check(type(value) is dict and set(value) == names)


def _trace(value: dict, name: str, kind: type) -> None:
    items = value[name]
    check(type(items) is tuple and all(type(item) is kind for item in items))
    if kind is datetime:
        for at in items:
            utc(at)


class _PrefixComplete(BaseException):
    """Private playback-only boundary: never a transport or journal outcome."""


def _group(
    start: dict,
    markers: list | tuple,
    ending: tuple | None,
    state_fields: set[str],
    *,
    profile: str = "offline-single-order-http-v2",
) -> None:
    """Original profile grammar, checked BEFORE interpreting any marker.

    This validates journal framing, not a second order/risk state machine. The
    existing canonical replay still checks actual state, authorization and outcome.
    RECOVERY is a different core's record and is never emitted by this profile.
    """
    from alphaforge.paper.durable_execution import _response_value

    check(profile in SINGLE_DECLARATION_PROFILES or profile == "offline-single-order-http-v2")
    decision_profile = profile == "offline-single-order-http-v2"
    _fields(start, {"command", "args"})
    command, args = start["command"], start["args"]
    check(type(command) is str and command in _ARITY)
    arity = (
        2
        if command == "prepare"
        and profile in ("offline-fake-execution-v1", "offline-supervised-slot-admission-v1")
        else _ARITY[command]
    )
    check(type(args) is tuple and len(args) == arity)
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
    if command == "dispatch" and not decision_profile:
        allowed = ((), ("PREPARED",), ("PREPARED", "BROKER"))
    check(kinds in allowed)
    prior = None
    for index, (kind, payload) in enumerate(markers):
        decision = decision_profile and command == "dispatch" and index == 1
        extra = {"decision"} if decision else ({"response", "at"} if kind == "BROKER" else set())
        _fields(payload, _FRAME | extra)
        _fields(payload["state"], state_fields)
        _trace(payload, "clocks", datetime)
        _trace(payload, "stops", bool)
        # Fake/M4 idempotent prepare can emit its acceptance barrier without a
        # fresh clock read. Actual prefix replay, not a minimum sample count,
        # establishes whether that empty trace is legal for this recorded command.
        check(payload["clocks"] or (not decision_profile and command == "prepare"))
        if decision:
            record = _decision(payload["decision"], args[0])
            check(record[3] or len(markers) == 2)  # Denial cannot have a broker response.
        if kind == "BROKER":
            check(type(payload["at"]) is datetime)
            utc(payload["at"])
            _response_value(payload["response"])
            if profile in ("offline-single-order-http-v1", "offline-single-order-http-v2"):
                from alphaforge.paper.http_coordination import _exchange_value
                from alphaforge.paper.order_http_models import Operation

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


def _verify_prefix(self: "DurableExecutionCore", start: dict, markers: list) -> dict:
    """Run the actual command to its final committed barrier, in memory only.

    Earlier groups have already passed this check in order. Reconstruct them
    with the canonical replay, without recursively repeating their verifiers.
    No live clock, control decision, caller transport, store or owner escapes.
    """

    from alphaforge.paper.durable_execution import _response_value

    def no_clock() -> datetime:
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
    if broker and response is None:
        response = object()  # Native fake None means default acceptance, not malformed evidence.
    replica._adapter._transport = replica._playback_transport(response, broker)
    replica._verify_to_barrier = True
    replica._prefix_complete = False
    try:
        replica._run(start["command"], start["args"])
    except _PrefixComplete:
        check(replica._prefix_complete)
        return replica._persisted
    # Returning early, denying at an impossible Stop sample, or exhausting a
    # queue before reaching the recorded barrier cannot validate that history.
    check(False)
