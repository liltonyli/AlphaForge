"""Offline acquisition boundary for one initial IBKR callback snapshot.

No client, socket, request, execution permit, or SDK import exists here. Native
arrival order is evidence; only observations.replay decides consistency.
"""

import inspect
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from functools import wraps
from threading import RLock
from time import monotonic_ns
from types import SimpleNamespace
from typing import Literal, NoReturn

from alphaforge.ibkr import observations as obs
from alphaforge.ibkr.bootstrap import (
    NATIVE,
    PAIRS,
    ProtobufEvidence,
    bind_bootstrap,
    bootstrap_fields,
    bootstrap_types,
    validate_native_classic_callback,
    validate_native_classic_fields,
)
from alphaforge.ibkr.paper_sell_callbacks import SELL_PROTO, SellEchoTerms, omitted_sell_projection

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
NATIVE_FIELDS = {
    "execDetails": ("reqId", "contract", "execution"),
    "execDetailsEnd": ("reqId",),
    "commissionAndFeesReport": ("commissionAndFeesReport",),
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


@dataclass(frozen=True, slots=True, repr=False)
class NativeObservation:
    """Private evidence view; never financial completeness or execution admission."""

    observation: Observation

    @property
    def missing_commissions(self) -> tuple[str, ...] | None:
        snapshot = self.observation.snapshot
        if snapshot is None:
            return None
        fees = {c.execId for c in snapshot.commissions}
        return tuple(x.execId for x in snapshot.executions if x.execId not in fees)

    @property
    def orphan_commissions(self) -> tuple[str, ...] | None:
        snapshot = self.observation.snapshot
        if snapshot is None:
            return None
        executions = {x.execId for x in snapshot.executions}
        return tuple(c.execId for c in snapshot.commissions if c.execId not in executions)

    @property
    def status(self) -> str:
        snapshot = self.observation.snapshot
        if self.observation.problems or (snapshot is not None and snapshot.native_quarantine):
            return "QUARANTINED"
        if (
            snapshot is None
            or not snapshot.executions
            or self.missing_commissions
            or self.orphan_commissions
        ):
            return "INCOMPLETE"
        return "CONSISTENT_UNVERIFIED"

    @property
    def execution_authorized(self) -> bool:
        return False

    def fee_for(self, exec_id: str) -> obs.NativeCommission | None:
        """An observed fee only; absence stays None, including orphan fees."""
        snapshot = self.observation.snapshot
        if snapshot is None or not any(x.execId == exec_id for x in snapshot.executions):
            return None
        return next((c for c in snapshot.commissions if c.execId == exec_id), None)

    @property
    def stream_complete(self) -> bool:
        return False

    def __bool__(self) -> bool:
        raise TypeError("native execution evidence is not authorization")

    def to_json(self) -> str:
        snapshot = self.observation.snapshot
        return json.dumps(
            {
                "schema_version": 1,
                "status": self.status,
                "execution_authorized": False,
                "stream_complete": False,
                "executions": len(snapshot.executions) if snapshot else None,
                "commission_observations": len(snapshot.commissions) if snapshot else None,
                "missing_commissions": len(self.missing_commissions) if snapshot else None,
                "orphan_commissions": len(self.orphan_commissions) if snapshot else None,
            },
            sort_keys=True,
        )


class _SourceBound(ValueError):
    pass


def _encode(value: object, limit: int, *, native: bool = False) -> bytes:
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
        elif native and isinstance(item, Enum):
            # Preserve the SDK execution option-lifecycle enum as data only.
            # No enum import/construction occurs on replay; readonly stays closed.
            string("enum")
            emit(",")
            string(kind.__module__ + "." + kind.__name__)
            emit(",")
            string(item.name)
            emit(",")
            visit(item.value, depth + 1)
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
    """Validate this encoder's entire bounded grammar before restoring objects.

    Member pairs remain lists until uniqueness is established. Numeric and byte
    strings must be exact encoder representations; no coercion, omitted payload,
    ignored trailing item or Boolean default can hide conflicting source data.
    """

    def invalid(*_args: object) -> NoReturn:
        raise obs.ObservationError("source_encoding_invalid")

    def require(condition: bool) -> None:
        if not condition:
            invalid()

    nodes = 0

    def validate(node: object, depth: int) -> None:
        nonlocal nodes
        nodes += 1
        require(nodes <= 4096 and depth <= 10 and type(node) is list and bool(node))
        kind, *values = node
        require(type(kind) is str)
        if kind in {"dict", "object"}:
            require(len(values) <= 512)
            names = set()
            for pair in values:
                require(type(pair) is list and len(pair) == 2)
                key, value = pair
                require(type(key) is str and len(key) <= 128 and key not in names)
                names.add(key)
                validate(value, depth + 1)
        elif kind in {"tuple", "list"}:
            require(len(values) <= 512)
            for value in values:
                validate(value, depth + 1)
        elif kind in {"protobuf", "enum"}:
            require(len(values) == (2 if kind == "protobuf" else 3))
            require(type(values[0]) is str and 0 < len(values[0]) <= 256)
            if kind == "protobuf":
                hex_string(values[1])
            else:
                require(type(values[1]) is str and 0 < len(values[1]) <= 128)
                validate(values[2], depth + 1)
        else:
            require(kind in {"str", "int", "float", "Decimal", "bool", "NoneType", "bytes"})
            require(len(values) == 1 and type(values[0]) is str)
            value = values[0]
            if kind == "int":
                require(len(value) <= 79 and re.fullmatch(r"0|-?[1-9][0-9]*", value) is not None)
                require(int(value).bit_length() <= 256)
            elif kind == "float":
                require(float.fromhex(value).hex() == value)
            elif kind == "Decimal":
                # Decimal.__str__ uses the thread's capitals setting. Both E/e
                # spellings can be genuine encoder output; preserve source bytes
                # and compare all other characters exactly, including precision.
                require(str(Decimal(value)).replace("E", "e") == value.replace("E", "e"))
            elif kind == "bool":
                require(value in {"True", "False"})
            elif kind == "NoneType":
                require(value == "None")
            elif kind == "bytes":
                hex_string(value)

    def hex_string(value: object) -> None:
        require(
            type(value) is str
            and len(value) % 2 == 0
            and re.fullmatch(r"[0-9a-f]*", value) is not None
        )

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
        if kind == "enum":
            return SimpleNamespace(type_name=values[0], name=values[1], value=restore(values[2]))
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

    try:
        require(type(source) is bytes and len(source) <= 262_144)
        # Encoder output is ASCII JSON with tagged arrays, never JSON objects or
        # bare numbers/constants. Reject those while parsing, before coercion.
        tree = json.loads(
            source.decode("ascii"),
            object_pairs_hook=invalid,
            parse_int=invalid,
            parse_float=invalid,
            parse_constant=invalid,
        )
        validate(tree, 0)
        return restore(tree)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        invalid()


def _arguments(source: bytes) -> tuple[tuple, dict]:
    value = _decode(source)
    obs.require(
        type(value) is tuple
        and len(value) == 2
        and type(value[0]) is tuple
        and type(value[1]) is dict,
        "source_encoding_invalid",
    )
    return value


def _fields(name: str, source: bytes, *, native: bool = False) -> dict:
    catalog = FIELDS | (NATIVE_FIELDS if native else {})
    if name not in catalog:
        raise obs.ObservationError("unsupported_callback")
    args, kwargs = _arguments(source)
    signature = inspect.Signature(
        inspect.Parameter(
            field,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            default="" if field == "advancedOrderRejectJson" else inspect.Parameter.empty,
        )
        for field in catalog[name]
    )
    bound = signature.bind(*args, **kwargs)
    bound.apply_defaults()
    return bound.arguments


def _project(name: str, source: bytes, *, native: bool = False) -> obs.Callback | None:
    fields = _fields(name, source, native=native)
    if native and name in NATIVE_FIELDS:
        return _project_native(name, fields)
    if native and name == "orderStatus":
        return obs.NativeStatusIdentity(fields["orderId"], fields["clientId"], fields["permId"])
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


def _project_native(name: str, fields: dict) -> obs.Callback:
    if name == "execDetailsEnd":
        return obs.NativeExecutionEnd(fields["reqId"])
    if name == "commissionAndFeesReport":
        fee = fields["commissionAndFeesReport"]
        obs.require(
            set(vars(fee))
            <= {
                "execId",
                "commissionAndFees",
                "currency",
                "realizedPNL",
                "yield_",
                "yieldRedemptionDate",
            },
            "native_fee_fields",
        )
        return obs.NativeCommission(fee.execId, fee.commissionAndFees, fee.currency)
    contract, execution = fields["contract"], fields["execution"]
    supported = {
        "orderId",
        "clientId",
        "permId",
        "execId",
        "time",
        "acctNumber",
        "exchange",
        "side",
        "shares",
        "price",
        "cumQty",
        "avgPrice",
        "orderRef",
        "liquidation",
        "evRule",
        "evMultiplier",
        "modelCode",
        "lastLiquidity",
        "pendingPriceRevision",
        "submitter",
        "optExerciseOrLapseType",
    }
    obs.require(set(vars(execution)) == supported, "native_execution_fields")
    obs.require(
        contract.secType == "STK"
        and contract.currency == "USD"
        and contract.exchange != ""
        and contract.lastTradeDateOrContractMonth == ""
        and contract.right == ""
        # Protobuf STK may omit strike. Preserve the SDK UNSET sentinel in
        # private source; do not reinterpret it as zero or a financial value.
        and type(contract.strike) is float
        and contract.strike in (0.0, sys.float_info.max)
        and contract.multiplier == "",
        "native_unsupported_contract",
    )
    obs.require(
        contract.comboLegs in (None, []) and contract.deltaNeutralContract is None,
        "native_unsupported_contract",
    )
    obs.require(
        type(execution.liquidation) is int
        and execution.liquidation == 0
        and execution.evRule == ""
        and type(execution.evMultiplier) is float
        and execution.evMultiplier == 0.0
        and execution.modelCode == ""
        and type(execution.pendingPriceRevision) is bool
        and not execution.pendingPriceRevision,
        "native_unsupported_execution",
    )
    obs.integer(execution.lastLiquidity)
    obs.require(execution.lastLiquidity <= 3, "native_unsupported_liquidity")
    obs.text(execution.submitter, empty=True)
    option = execution.optExerciseOrLapseType
    obs.require(
        option.type_name == "ibapi.execution.OptionExerciseType"
        and option.name == "NoneItem"
        and option.value == (-1, "None"),
        "native_option_lifecycle",
    )
    identity = obs.NativeOrderIdentity(
        execution.acctNumber,
        execution.clientId,
        execution.orderId,
        execution.permId,
        contract.conId,
        contract.symbol,
    )
    return obs.NativeExecution(
        fields["reqId"],
        identity,
        execution.execId,
        execution.time,
        execution.exchange,
        execution.side,
        execution.shares,
        execution.price,
        execution.cumQty,
        execution.avgPrice,
        execution.orderRef,
    )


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
        self._native = bool(policy.native_orders)
        self._pairs = PAIRS | (NATIVE if self._native else {})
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
        self._native_classic_seen = False
        self._sell_terms = None

    def _enable_bootstrap(self, wrapper_type: type, *, snapshot: bool = False) -> None:
        with self._lock:
            obs.require(not self._captures and not self._bootstrap_types, "bootstrap_already_used")
            self._bootstrap_types = bootstrap_types(
                wrapper_type, snapshot=snapshot, native=self._native
            )

    def _begin_packet(self, message_id: int) -> None:
        with self._lock:
            obs.require(self._active_packet is None, "bootstrap_packet_overlap")
            obs.integer(message_id, 1)
            self._packet_count += 1
            obs.require(self._packet_count <= self._policy.max_events, "bootstrap_packet_bound")
            self._active_packet = self._packet_count, message_id
            self._native_classic_seen = False

    def _native_classic_fields(
        self, message_id: int, fields: tuple[bytes, ...], version: int
    ) -> None:
        """Retain raw tokens and latch presence failure before SDK conversion.

        Let the SDK still expose its callback on a blank/defaulted packet for
        private evidence, but never permit that packet to certify consistency.
        """
        with self._lock:
            obs.require(self._native, "native_evidence_disabled")
            self.receive(self._policy.generation, "nativeClassicFields", version, fields)
            try:
                obs.require(
                    self._active_packet is not None
                    and self._active_packet[1] == message_id
                    and not self._native_classic_seen,
                    "native_classic_source_packet",
                )
                self._native_classic_seen = True
                validate_native_classic_fields(message_id, fields, version)
            except obs.ObservationError as exc:
                self._failures.add(str(exc))

    def _end_packet(self, *, validated: bool = False) -> None:
        with self._lock:
            obs.require(self._active_packet is not None, "bootstrap_packet_missing")
            if self._native and validated is not True:
                self._failures.add("native_packet_unvalidated")
            if (
                self._native
                and self._active_packet[1] in {3, 11, 55, 59}
                and not self._native_classic_seen
            ):
                self._failures.add("native_classic_source_missing")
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
                    native=self._native,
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
            if self._native:
                problems.extend(_native_classic_correspondence(captures))
            if self._native and self._active_packet is not None:
                problems.append("native_packet_inflight")
            events: list[obs.Event] = []
            next_id = False
            pending = None
            paired: set[int] = set()
            next_value = None
            sell_open_source = None
            sell_flat = False
            sell_status = None
            for capture in captures:
                if capture.problem:
                    problems.append(capture.problem)
                    continue
                if self._native and capture.name == "nativeClassicFields":
                    continue  # Original tokens, not a callback or financial event.
                try:
                    compatible = False
                    if capture.name in self._bootstrap_types:
                        wire_id, classic, _, _, _ = self._pairs[capture.name]
                        obs.require(
                            capture.packet_id is not None and capture.message_id == wire_id,
                            "bootstrap_packet_mismatch",
                        )
                        obs.require(
                            pending is None and capture.packet_id not in paired,
                            "bootstrap_pair_duplicate",
                        )
                        args, kwargs = _arguments(capture.source)
                        source = bind_bootstrap(capture.name, args, kwargs)
                        cls = self._bootstrap_types[capture.name]
                        projection = None
                        if self._sell_terms is not None and wire_id in SELL_PROTO:
                            projection = omitted_sell_projection(
                                capture.name,
                                source,
                                cls,
                                self._sell_terms,
                                self._policy.native_orders[0].permId,
                                previous_open=sell_open_source,
                            )
                        expected_source = (
                            None
                            if projection is None
                            else _encode((projection, {}), self._limits.record_bytes, native=True)
                        )
                        fields = (
                            bootstrap_fields(capture.name, source, cls)
                            if expected_source is None
                            else {}
                        )
                        pending = capture, classic, fields, expected_source, source.data
                        continue  # Source evidence only; the classic half folds once.
                    if pending is not None:
                        proto, classic, expected, expected_source, proto_source = pending
                        obs.require(
                            capture.name == classic
                            and capture.packet_id == proto.packet_id
                            and capture.message_id == proto.message_id,
                            "bootstrap_pair_mismatch",
                        )
                        compatible = expected_source is not None
                        if compatible:
                            obs.require(
                                capture.sequence == proto.sequence + 1
                                and capture.source == expected_source,
                                "sell_echo_sdk_correspondence",
                            )
                        fields = _fields(capture.name, capture.source, native=self._native)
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
                        self._pairs[name][0] for name in self._bootstrap_types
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
                    if self._native and capture.name in NATIVE_FIELDS:
                        classic_id = {
                            "execDetails": 11,
                            "execDetailsEnd": 55,
                            "commissionAndFeesReport": 59,
                        }[capture.name]
                        obs.require(
                            capture.packet_id is not None
                            and (
                                capture.message_id == classic_id
                                or (
                                    capture.packet_id in paired
                                    and capture.message_id == classic_id + 200
                                )
                            ),
                            "native_callback_packet",
                        )
                    callback = _project(capture.name, capture.source, native=self._native)
                    if self._sell_terms is not None and capture.name in {
                        "openOrder",
                        "orderStatus",
                    }:
                        fields = _fields(capture.name, capture.source, native=True)
                        status = (
                            fields["orderState"].status
                            if capture.name == "openOrder"
                            else fields["status"]
                        )
                        obs.require(status in obs.STATUSES, "sell_unknown_status")
                        if sell_status is not None:
                            obs._progress(sell_status, status)
                        sell_status = status
                    if compatible and capture.name == "openOrder":
                        if sell_open_source is not None:
                            # Repeated acknowledgments remain in the receipt. Fold
                            # their verified identity without registering a second order.
                            callback = obs.NativeStatusIdentity(
                                callback.orderId, callback.clientId, callback.permId
                            )
                        sell_open_source = proto_source
                    if compatible and capture.name == "position":
                        if sell_flat:
                            callback = None  # Same bound explicit flat advisory.
                        sell_flat = True
                    if callback is None:
                        if capture.name == "nextValidId":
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
            if not next_id and not self._native:
                problems.append("missing_next_valid_id")
            snapshot = None
            try:
                candidate = obs.replay(self._policy, events, complete=not self._native)
                if self._native:
                    obs.require(
                        candidate.connected and candidate.managed and not candidate.faulted,
                        "native_stream_unavailable",
                    )
                if not problems:
                    snapshot = candidate
            except obs.ObservationError as exc:
                problems.append("reducer:" + str(exc))
            return Observation(
                "COMPLETE" if snapshot is not None and not self._native else "INCOMPLETE",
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

    def native_observation(self) -> NativeObservation:
        obs.require(self._native, "native_evidence_disabled")
        return NativeObservation(self.observation())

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
        catalog = FIELDS | (NATIVE_FIELDS if self._native else {})
        for name, fields in catalog.items():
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
        if self._native:
            methods["_native_classic_fields"] = lambda _wrapper, message_id, fields, version: (
                self._native_classic_fields(message_id, fields, version)
            )
        return type("ReadOnlyCallbacks", (wrapper_type,), methods)()


def _native_classic_correspondence(captures: tuple[Capture, ...]) -> tuple[str, ...]:
    """One raw token capture then exactly one corresponding callback per packet."""
    packets: dict[int, list[Capture]] = {}
    problems = []
    for capture in captures:
        if capture.packet_id is not None:
            packets.setdefault(capture.packet_id, []).append(capture)
        elif capture.name in {*NATIVE_FIELDS, "orderStatus", "nativeClassicFields"}:
            problems.append("native_classic_packet_correspondence")
    for group in packets.values():
        if not any(
            c.message_id in {3, 11, 55, 59} or c.name == "nativeClassicFields" for c in group
        ):
            continue  # Protobuf uses the existing presence-preserving pair checks.
        try:
            obs.require(len(group) == 2, "native_classic_packet_correspondence")
            raw, callback = group
            obs.require(
                raw.name == "nativeClassicFields"
                and raw.message_id in {3, 11, 55, 59}
                and raw.message_id == callback.message_id
                and raw.packet_id == callback.packet_id
                and raw.generation == callback.generation
                and callback.sequence == raw.sequence + 1
                and raw.received_ns <= callback.received_ns,
                "native_classic_packet_correspondence",
            )
            args, kwargs = _arguments(raw.source)
            obs.require(not kwargs and len(args) == 2, "native_classic_packet_correspondence")
            validate_native_classic_callback(
                raw.message_id,
                args[1],
                args[0],
                callback.name,
                _fields(callback.name, callback.source, native=True),
            )
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError):
            # Retain every raw/callback byte; publish no source values or exception text.
            problems.append("native_classic_correspondence")
    return tuple(dict.fromkeys(problems))


def replay_native_captures(
    policy: obs.Policy,
    *,
    client_id: int,
    limits: Limits,
    started_ns: int,
    observed_ns: int,
    captures: tuple[Capture, ...],
    problems: tuple[str, ...],
    wrapper_type: type | None = None,
    sell_terms: SellEchoTerms | None = None,
) -> NativeObservation:
    """Replay immutable private source through the existing projection/reducer.

    This is an offline claim import, never acquisition or authentication. Decoder
    failure/packet validation findings must travel with the captures; omission is
    not proof of validation. No SDK decoder, client or transport is invoked.
    """
    obs.require(type(captures) is tuple and type(problems) is tuple, "native_replay_shape")
    bridge = CallbackBridge(policy, client_id=client_id, limits=limits, clock=lambda: started_ns)
    obs.require(bridge._native, "native_evidence_disabled")
    if sell_terms is not None:
        obs.require(
            type(sell_terms) is SellEchoTerms and len(policy.native_orders) == 1,
            "sell_echo_binding",
        )
        identity = policy.native_orders[0]
        obs.require(
            (sell_terms.account, sell_terms.client_id, sell_terms.order_id, 756733, "SPY")
            == (
                identity.account,
                identity.clientId,
                identity.orderId,
                identity.conId,
                identity.symbol,
            ),
            "sell_echo_binding",
        )
        bridge._sell_terms = sell_terms
    obs.require(
        type(observed_ns) is int and started_ns <= observed_ns < 2**63, "native_replay_clock"
    )
    obs.require(len(captures) <= policy.max_events and len(problems) <= 128, "native_replay_bound")
    if wrapper_type is not None:
        bridge._enable_bootstrap(wrapper_type, snapshot=True)
    for problem in problems:
        obs.text(problem, 128)
    bridge._failures.update(problems)  # Findings can only narrow the imported claim.
    total, last_time, last_packet = 0, started_ns, 0
    raw_packets: set[int] = set()
    packet_codes: dict[int, int] = {}
    for sequence, capture in enumerate(captures, 1):
        obs.require(
            type(capture) is Capture
            and type(capture.sequence) is int
            and capture.sequence == sequence,
            "native_replay_sequence",
        )
        obs.require(
            type(capture.generation) is int and abs(capture.generation) < 2**63,
            "native_replay_generation",
        )
        obs.require(
            type(capture.received_ns) is int and last_time <= capture.received_ns <= observed_ns,
            "native_replay_clock",
        )
        obs.require(
            type(capture.source) is bytes and len(capture.source) <= limits.record_bytes,
            "native_replay_source",
        )
        obs.text(capture.name, 128)
        total += len(capture.source)
        obs.require(total <= limits.total_bytes, "native_replay_bound")
        last_time = capture.received_ns
        if capture.generation != policy.generation:
            bridge._failures.add("stale_generation")
        if capture.problem is not None:
            obs.text(capture.problem, 128)
            bridge._failures.add(capture.problem)
        if capture.packet_id is None:
            obs.require(capture.message_id is None, "native_replay_packet")
        else:
            obs.require(
                type(capture.packet_id) is int
                and last_packet <= capture.packet_id < 2**31
                and capture.packet_id > 0,
                "native_replay_packet",
            )
            obs.integer(capture.message_id, 1)
            obs.require(
                packet_codes.setdefault(capture.packet_id, capture.message_id)
                == capture.message_id,
                "native_replay_packet",
            )
            last_packet = capture.packet_id
        if capture.name == "nativeClassicFields":
            try:
                args, kwargs = _arguments(capture.source)
                obs.require(
                    not kwargs and len(args) == 2 and capture.packet_id not in raw_packets,
                    "native_classic_source_packet",
                )
                validate_native_classic_fields(capture.message_id, args[1], args[0])
                raw_packets.add(capture.packet_id)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                bridge._failures.add("native_replay_classic_source")
        elif capture.name in {*NATIVE_FIELDS, "orderStatus"} and capture.message_id in {
            3,
            11,
            55,
            59,
        }:
            if capture.packet_id not in raw_packets:
                bridge._failures.add("native_classic_source_missing")
    bridge._captures = list(captures)
    bridge._bytes, bridge._last, bridge._packet_count = total, observed_ns, last_packet
    bridge._clock = lambda: observed_ns
    return bridge.native_observation()
