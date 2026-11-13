"""Offline acquisition boundary for one initial IBKR callback snapshot.

No client, socket, request, execution permit, or SDK import exists here. Native
arrival order is evidence; only observations.replay decides consistency.
"""

import inspect
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from functools import wraps
from threading import RLock
from time import monotonic_ns
from types import SimpleNamespace
from typing import Literal

from alphaforge.ibkr import observations as obs
from alphaforge.ibkr.bootstrap import (
    PAIRS,
    ProtobufEvidence,
    bind_bootstrap,
    bootstrap_fields,
    bootstrap_types,
)

# Exact classic EWrapper 1052.1 parameter names, including its new errorTime.
FIELDS = {
    "connectAck": (),
    "nextValidId": ("orderId",),
    "managedAccounts": ("accountsList",),
    "accountSummary": ("reqId", "account", "tag", "value", "currency"),
    "accountSummaryEnd": ("reqId",),
    "openOrder": ("orderId", "contract", "order", "orderState"),
    "orderStatus": (
        "orderId",
        "status",
        "filled",
        "remaining",
        "avgFillPrice",
        "permId",
        "parentId",
        "lastFillPrice",
        "clientId",
        "whyHeld",
        "mktCapPrice",
    ),
    "openOrderEnd": (),
    "position": ("account", "contract", "position", "avgCost"),
    "positionEnd": (),
    "error": ("reqId", "errorTime", "errorCode", "errorString", "advancedOrderRejectJson"),
    "connectionClosed": (),
}
CONSTRUCTORS = {
    "connectAck": obs.ConnectAck,
    "managedAccounts": obs.ManagedAccounts,
    "accountSummary": obs.AccountSummary,
    "accountSummaryEnd": obs.AccountSummaryEnd,
    "orderStatus": obs.OrderStatus,
    "openOrderEnd": obs.OpenOrderEnd,
    "positionEnd": obs.PositionEnd,
    "error": obs.Error,
    "connectionClosed": obs.ConnectionClosed,
}


@dataclass(frozen=True, slots=True)
class Limits:
    timeout_ns: int = 10_000_000_000
    record_bytes: int = 65_536
    total_bytes: int = 2_097_152


DEFAULT_LIMITS = Limits()


@dataclass(frozen=True, slots=True)
class Capture:
    generation: int
    sequence: int
    received_ns: int
    name: str
    source: bytes
    problem: str | None = None
    packet_id: int | None = None
    message_id: int | None = None


@dataclass(frozen=True, slots=True)
class Observation:
    status: Literal["COMPLETE", "INCOMPLETE"]
    captures: tuple[Capture, ...]
    events: tuple[obs.Event, ...]
    snapshot: obs.Snapshot | None
    problems: tuple[str, ...]
    order_scope: Literal["api_client", "api_all"]
    started_ns: int
    deadline_ns: int
    observed_ns: int
    policy: obs.Policy
    connection_client_id: int


class _SourceBound(ValueError):
    pass


def _encode(value: object, limit: int) -> bytes:
    """Type-tagged immutable source, bounded before copying/formatting payloads.

    Full ordinary SDK instance dictionaries are retained, including unprojected
    fields. Unsupported objects are explicit evidence loss, never stringified.
    The byte, node, field and depth limits also bound temporary Python objects.
    """
    output = bytearray()
    nodes = 0

    def emit(token: str) -> None:
        if len(token) > limit - len(output):
            raise _SourceBound
        encoded = token.encode("utf-8")
        if len(encoded) > limit - len(output):
            raise _SourceBound
        output.extend(encoded)

    def string(token: str) -> None:
        if len(token) > limit - len(output):
            raise _SourceBound
        emit(json.dumps(token, ensure_ascii=True))

    def visit(item: object, depth: int) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > 4096 or depth > 10:
            raise _SourceBound
        kind = type(item)
        emit("[")
        if kind in (str, int, float, Decimal, bool, type(None), bytes):
            string(kind.__name__)
            emit(",")
            if kind is str:
                string(item)
            elif kind is bytes:
                if len(item) * 2 > limit - len(output):
                    raise _SourceBound
                string(item.hex())
            else:
                if sys.getsizeof(item) > limit or (kind is int and item.bit_length() > 256):
                    raise _SourceBound
                string(item.hex() if kind is float else str(item))
        elif kind in (tuple, list):
            if len(item) > 512:
                raise _SourceBound
            string(kind.__name__)
            for child in item:
                emit(",")
                visit(child, depth + 1)
        elif kind.__module__.endswith("_pb2"):
            # Presence-preserving source; only an owned wire opt-in checks known pairs.
            if item.ByteSize() * 2 > limit - len(output):
                raise _SourceBound
            string("protobuf")
            emit(",")
            string(kind.__module__ + "." + kind.__name__)
            emit(",")
            string(item.SerializeToString(deterministic=True).hex())
        else:
            if kind is dict:
                fields = item
                string("dict")
            else:
                # No getattr/property execution, recursive repr, or mutable alias.
                try:
                    fields = object.__getattribute__(item, "__dict__")
                except (AttributeError, TypeError):
                    raise _SourceBound from None
                string("object")
            if type(fields) is not dict or len(fields) > 512:
                raise _SourceBound
            if any(type(k) is not str or len(k) > 128 for k in fields):
                raise _SourceBound
            for key in sorted(fields):
                emit(",[")
                string(key)
                emit(",")
                visit(fields[key], depth + 1)
                emit("]")
        emit("]")

    visit(value, 0)
    return bytes(output)


def _decode(source: bytes) -> object:
    def restore(node: list) -> object:
        kind, *values = node
        if kind in {"dict", "object"}:
            fields = {key: restore(value) for key, value in values}
            return fields if kind == "dict" else SimpleNamespace(**fields)
        if kind in {"tuple", "list"}:
            items = [restore(value) for value in values]
            return tuple(items) if kind == "tuple" else items
        if kind == "protobuf":
            return ProtobufEvidence(values[0], bytes.fromhex(values[1]))
        value = values[0]
        return {
            "str": lambda: value,
            "int": lambda: int(value),
            "float": lambda: float.fromhex(value),
            "Decimal": lambda: Decimal(value),
            "bool": lambda: value == "True",
            "NoneType": lambda: None,
            "bytes": lambda: bytes.fromhex(value),
        }[kind]()

    return restore(json.loads(source))


def _fields(name: str, source: bytes) -> dict:
    if name not in FIELDS:
        raise obs.ObservationError("unsupported_callback")
    args, kwargs = _decode(source)
    signature = inspect.Signature(
        inspect.Parameter(
            field,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            default="" if field == "advancedOrderRejectJson" else inspect.Parameter.empty,
        )
        for field in FIELDS[name]
    )
    bound = signature.bind(*args, **kwargs)
    bound.apply_defaults()
    return bound.arguments


def _project(name: str, source: bytes) -> obs.Callback | None:
    fields = _fields(name, source)
    if name == "nextValidId":
        obs.integer(fields["orderId"])
        return None  # Acquisition evidence only; never an execution capability.
    if name in {"openOrder", "position"}:
        contract = fields["contract"]
        fields["contract"] = obs.Contract(
            **{key: getattr(contract, key) for key in obs.Contract.__dataclass_fields__}
        )
    if name == "openOrder":
        order = fields["order"]
        obs.integer(order.orderId, 1)
        obs.require(order.orderId == fields["orderId"], "source_order_id_conflict")
        return obs.OpenOrder(
            fields["orderId"],
            order.clientId,
            order.permId,
            order.account,
            fields["contract"],
            fields["orderState"].status,
            order.totalQuantity,
            order.parentId,
        )
    if name == "position":
        return obs.Position(**fields)
    return CONSTRUCTORS[name](**fields)


class CallbackBridge:
    """Single generation, single initial request set; no restart or request API.

    wrapper() intercepts *every* public SDK EWrapper method so unsupported
    account-bearing callbacks cannot fall through inherited logging/no-op hooks.
    A wrapper belongs to this bridge forever; never reuse it for a reconnect.
    """

    def __init__(
        self,
        policy: obs.Policy,
        *,
        client_id: int,
        order_scope: Literal["api_client", "api_all"] = "api_client",
        limits: Limits = DEFAULT_LIMITS,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        obs.replay(policy, (), complete=False)
        obs.integer(client_id, 1)  # A connecting clientId=0 is forbidden.
        obs.require(order_scope in {"api_client", "api_all"}, "invalid_order_scope")
        obs.require(type(limits) is Limits, "invalid_limits")
        obs.require(
            type(limits.timeout_ns) is int and 0 < limits.timeout_ns <= 60_000_000_000,
            "invalid_deadline",
        )
        obs.require(
            type(limits.record_bytes) is int and 256 <= limits.record_bytes <= 262_144,
            "invalid_record_bound",
        )
        obs.require(
            type(limits.total_bytes) is int
            and limits.record_bytes <= limits.total_bytes <= 8_388_608,
            "invalid_total_bound",
        )
        self._policy = policy
        self._client_id = client_id
        self._scope = order_scope
        self._limits = limits
        self._clock = clock
        self._started = clock()
        obs.require(type(self._started) is int and self._started >= 0, "invalid_clock")
        self._last = self._started
        self._captures: list[Capture] = []
        self._bytes = 0
        self._failures: set[str] = set()  # Fixed internal codes, never payload text.
        self._lock = RLock()
        self._bootstrap_types: dict[str, type] = {}
        self._active_packet: tuple[int, int] | None = None
        self._packet_count = 0

    def _enable_bootstrap(self, wrapper_type: type, *, snapshot: bool = False) -> None:
        with self._lock:
            obs.require(not self._captures and not self._bootstrap_types, "bootstrap_already_used")
            self._bootstrap_types = bootstrap_types(wrapper_type, snapshot=snapshot)

    def _begin_packet(self, message_id: int) -> None:
        with self._lock:
            obs.require(self._active_packet is None, "bootstrap_packet_overlap")
            obs.integer(message_id, 1)
            self._packet_count += 1
            obs.require(self._packet_count <= self._policy.max_events, "bootstrap_packet_bound")
            self._active_packet = self._packet_count, message_id

    def _end_packet(self) -> None:
        with self._lock:
            obs.require(self._active_packet is not None, "bootstrap_packet_missing")
            self._active_packet = None

    def _time(self) -> int:
        now = self._clock()
        if type(now) is not int or now < self._last:
            self._failures.add("invalid_clock")
            return self._last
        self._last = now
        if now >= self._started + self._limits.timeout_ns:
            self._failures.add("deadline")
        return now

    def receive(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        """Record one local arrival, including unsupported or stale evidence.

        On capacity exhaustion latch evidence_loss and stop retaining payloads;
        COMPLETE is permanently impossible. Never evict older source evidence.
        """
        with self._lock:
            now = self._time()
            if len(self._captures) >= self._policy.max_events:
                self._failures.add("event_bound_evidence_loss")
                return
            problem = None
            if type(generation) is not int or generation.bit_length() > 63:
                self._failures.add("invalid_generation_evidence_loss")
                return
            if generation != self._policy.generation:
                problem = "stale_generation"
                self._failures.add(problem)
            if type(name) is not str or not name.isidentifier() or len(name) > 128:
                self._failures.add("invalid_callback_name_evidence_loss")
                return
            try:
                source = _encode(
                    (args, kwargs),
                    min(
                        self._limits.record_bytes,
                        self._limits.total_bytes - self._bytes,
                    ),
                )
            except _SourceBound:
                source = b""
                problem = "source_bound_or_unsupported_evidence_loss"
            if name in self._bootstrap_types:
                try:
                    message = bind_bootstrap(name, args, kwargs)
                    obs.require(
                        type(message) is self._bootstrap_types[name], "bootstrap_message_type"
                    )
                except (TypeError, obs.ObservationError):
                    problem = problem or "bootstrap_message_type"
            if problem:
                self._failures.add(problem)
            self._bytes += len(source)
            self._captures.append(
                Capture(
                    generation,
                    len(self._captures) + 1,
                    now,
                    name,
                    source,
                    problem,
                    *(self._active_packet or (None, None)),
                )
            )

    def observation(self) -> Observation:
        """Fresh bounded report; COMPLETE is scoped synthetic evidence only.

        Late callbacks/disconnects invalidate subsequent reports. A previously
        returned immutable report describes only its own captured prefix.
        """
        with self._lock:
            now = self._time()
            captures = tuple(self._captures)
            problems = sorted(self._failures)
            events: list[obs.Event] = []
            next_id = False
            pending = None
            paired: set[int] = set()
            next_value = None
            for capture in captures:
                if capture.problem:
                    problems.append(capture.problem)
                    continue
                try:
                    if capture.name in self._bootstrap_types:
                        wire_id, classic, _, _, _ = PAIRS[capture.name]
                        obs.require(
                            capture.packet_id is not None and capture.message_id == wire_id,
                            "bootstrap_packet_mismatch",
                        )
                        obs.require(
                            pending is None and capture.packet_id not in paired,
                            "bootstrap_pair_duplicate",
                        )
                        args, kwargs = _decode(capture.source)
                        source = bind_bootstrap(capture.name, args, kwargs)
                        fields = bootstrap_fields(
                            capture.name, source, self._bootstrap_types[capture.name]
                        )
                        pending = capture, classic, fields
                        continue  # Source evidence only; the classic half folds once.
                    if pending is not None:
                        proto, classic, expected = pending
                        obs.require(
                            capture.name == classic
                            and capture.packet_id == proto.packet_id
                            and capture.message_id == proto.message_id,
                            "bootstrap_pair_mismatch",
                        )
                        fields = _fields(capture.name, capture.source)
                        for key, value in expected.items():
                            path = key.split(".")
                            actual = fields[path[0]]
                            for attribute in path[1:]:
                                actual = getattr(actual, attribute)
                            same = type(actual) is type(value) and actual == value
                            if same and type(value) is Decimal:
                                same = actual.as_tuple() == value.as_tuple()
                            elif same and type(value) is float:
                                same = actual.hex() == value.hex()
                            obs.require(
                                same,
                                "bootstrap_representation_conflict",
                            )
                        paired.add(proto.packet_id)
                        pending = None
                    elif self._bootstrap_types and capture.message_id in {
                        PAIRS[name][0] for name in self._bootstrap_types
                    }:
                        obs.require(
                            capture.name == "connectionClosed", "bootstrap_unpaired_callback"
                        )
                    if self._bootstrap_types and capture.name == "nextValidId":
                        value = _fields(capture.name, capture.source)["orderId"]
                        obs.require(
                            next_value is None or next_value == value, "bootstrap_next_id_conflict"
                        )
                        next_value = value
                    callback = _project(capture.name, capture.source)
                    if callback is None:
                        next_id = True
                    else:
                        events.append(
                            obs.Event(
                                self._policy.generation,
                                len(events) + 1,
                                callback,
                            )
                        )
                except (
                    obs.ObservationError,
                    AttributeError,
                    TypeError,
                    ValueError,
                    ArithmeticError,
                    KeyError,
                ) as exc:
                    code = (
                        str(exc)
                        if type(exc) is obs.ObservationError
                        else "missing_or_invalid_fields"
                    )
                    problems.append(code)
            if pending is not None:
                problems.append(
                    "bootstrap_pair_pending"
                    if self._active_packet == (pending[0].packet_id, pending[0].message_id)
                    else "bootstrap_pair_missing"
                )
            if not next_id:
                problems.append("missing_next_valid_id")
            snapshot = None
            try:
                candidate = obs.replay(self._policy, events)
                if not problems:
                    snapshot = candidate
            except obs.ObservationError as exc:
                problems.append("reducer:" + str(exc))
            return Observation(
                "COMPLETE" if snapshot is not None else "INCOMPLETE",
                captures,
                tuple(events),
                snapshot,
                tuple(dict.fromkeys(problems)),
                self._scope,
                self._started,
                self._started + self._limits.timeout_ns,
                now,
                self._policy,
                self._client_id,
            )

    def wrapper(self, wrapper_type: type) -> object:
        """Adapt an explicitly supplied EWrapper class without importing the SDK.

        All public callback methods, including protobuf and future additions,
        forward to capture; no inherited callback is silently ignored. This is
        not a transport adapter and must never be mixed with EClient inheritance.
        """
        obs.require(
            wrapper_type.__name__ == "EWrapper" and wrapper_type.__bases__ == (object,),
            "incompatible_wrapper",
        )
        for name, fields in FIELDS.items():
            method = getattr(wrapper_type, name, None)
            obs.require(callable(method), "incompatible_wrapper")
            obs.require(
                tuple(inspect.signature(method).parameters) == ("self", *fields),
                "incompatible_signature",
            )

        def forward(name: str, original: Callable) -> Callable:
            @wraps(original)
            def callback(_wrapper: object, *args: object, **kwargs: object) -> None:
                self.receive(self._policy.generation, name, *args, **kwargs)

            return callback

        methods = {
            name: forward(name, method)
            for name, method in inspect.getmembers(wrapper_type, inspect.isfunction)
            if not name.startswith("_")
        }
        obs.require(set(FIELDS) <= methods.keys(), "incompatible_wrapper")
        # No EWrapper constructor, SDK logging hook, or client constructor runs.
        methods["__init__"] = lambda _wrapper: None
        return type("ReadOnlyCallbacks", (wrapper_type,), methods)()
