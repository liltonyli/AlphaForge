"""One-shot synthetic IBKR read-only acquisition; no real transport capability.

Only the existing CallbackBridge and observation reducer interpret account/order
facts. This module owns handshake and request sequencing, never execution state.
"""

import hashlib
import inspect
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import count
from threading import RLock
from time import monotonic_ns
from typing import Literal

from alphaforge.ibkr import observations as obs
from alphaforge.ibkr.callback_bridge import (
    DEFAULT_LIMITS,
    FIELDS,
    CallbackBridge,
    Limits,
    Observation,
)

type Operation = Literal[
    "connect", "reqAccountSummary", "reqPositions", "reqAllOpenOrders", "disconnect"
]
type Stage = Literal[
    "new", "handshake", "handshake_ready", "summary", "positions", "orders", "complete", "invalid"
]
_GENERATIONS = count(1)
_GENERATION_LOCK = RLock()


@dataclass(frozen=True, slots=True)
class PaperEndpoint:
    """Required local configuration, not authentication of a TWS runtime.

    V1 deliberately supports only the standard IPv4 Paper TWS endpoint. No
    discovery, custom-port override, Gateway profile, or real socket path exists.
    """

    host: str
    port: int
    profile: str
    read_only_api_required: bool = True
    automatic_binding: bool = False

    def __post_init__(self) -> None:
        obs.require(type(self.host) is str and self.host == "127.0.0.1", "invalid_localhost")
        obs.require(type(self.port) is int and self.port == 7497, "unsupported_paper_port")
        obs.require(
            type(self.profile) is str and self.profile == "paper_tws", "invalid_paper_profile"
        )
        obs.require(self.read_only_api_required is True, "read_only_api_required")
        obs.require(self.automatic_binding is False, "binding_forbidden")


@dataclass(frozen=True, slots=True)
class CollectorConfig:
    endpoint: PaperEndpoint
    account: str = field(repr=False)
    client_id: int
    summary_req_id: int
    order_client_ids: tuple[int, ...]
    required_summary: tuple[tuple[str, str], ...] = (("NetLiquidation", "USD"),)
    max_events: int = 1024
    limits: Limits = DEFAULT_LIMITS

    def __post_init__(self) -> None:
        obs.require(type(self.endpoint) is PaperEndpoint, "invalid_endpoint")
        obs.integer(self.client_id, 1)
        obs.replay(self.policy(1), (), complete=False)

    def policy(self, generation: int) -> obs.Policy:
        return obs.Policy(
            self.account,
            generation,
            self.summary_req_id,
            self.order_client_ids,
            self.required_summary,
            self.max_events,
        )


@dataclass(frozen=True, slots=True)
class Request:
    """A recorded synthetic intent, never a callable or socket message."""

    generation: int
    sequence: int
    operation: Operation
    args: tuple[str | int, ...]
    after_callback: int
    recorded_ns: int


class SyntheticTransport:
    """Closed, bounded request recorder. It cannot execute SDK/network code.

    Exact-type admission excludes arbitrary injected transport implementations.
    Each recorder is claimed once; requests can only be recorded by that owner.
    """

    __slots__ = ("_lock", "_owner", "_requests")

    def __init__(self) -> None:
        self._owner: object | None = None
        self._requests: list[Request] = []
        self._lock = RLock()

    @property
    def requests(self) -> tuple[Request, ...]:
        with self._lock:
            return tuple(self._requests)

    def _claim(self, owner: object) -> None:
        with self._lock:
            obs.require(self._owner is None and not self._requests, "transport_already_owned")
            self._owner = owner

    def _record(self, owner: object, request: Request) -> None:
        with self._lock:
            obs.require(owner is self._owner, "transport_owner")
            obs.require(type(request) is Request, "invalid_request")
            obs.require(len(self._requests) < 5, "request_bound")
            obs.require(
                request.operation
                in {
                    "connect",
                    "reqAccountSummary",
                    "reqPositions",
                    "reqAllOpenOrders",
                    "disconnect",
                },
                "operation_forbidden",
            )
            self._requests.append(request)


@dataclass(frozen=True, slots=True)
class CollectorReport:
    """Public diagnostics contain no account fields, callback bodies, or permits."""

    status: Literal["COMPLETE", "INCOMPLETE"]
    stage: Stage
    generation: int
    client_id: int
    requests: tuple[Request, ...]
    problems: tuple[str, ...]
    capture_count: int
    evidence_sha256: str
    observed_ns: int
    summary_rows: int | None
    order_rows: int | None
    position_rows: int | None
    evidence_kind: Literal["synthetic"] = "synthetic"
    order_scope: Literal["api_all"] = "api_all"
    runtime_verified: Literal[False] = False


@dataclass(frozen=True, slots=True)
class CallbackSink:
    """One owner's callback route; never rebind it to another collection."""

    generation: int
    _receive: Callable = field(repr=False, compare=False)

    def emit(self, name: str, *args: object, **kwargs: object) -> None:
        self._receive(self.generation, name, *args, **kwargs)


class PaperReadOnlyCollector:
    """Default-offline, single-generation collector with an owned request set.

    start/receive/poll never create EClient, import ibapi or open a socket.
    No other transport type, reconnect/reset API or caller-selected request IDs
    are accepted. All native arrivals go to the unchanged bridge before routing.
    """

    def __init__(
        self,
        config: CollectorConfig,
        *,
        transport: SyntheticTransport | None = None,
        clock: Callable[[], int] = monotonic_ns,
        handshake_only: bool = False,
    ) -> None:
        obs.require(type(config) is CollectorConfig, "invalid_config")
        obs.require(type(handshake_only) is bool, "invalid_handshake_mode")
        self._handshake_only = handshake_only
        selected = SyntheticTransport() if transport is None else transport
        obs.require(type(selected) is SyntheticTransport, "synthetic_transport_required")
        with _GENERATION_LOCK:
            generation = next(_GENERATIONS)
        obs.integer(generation, 1)
        self._config = config
        self._generation = generation
        self._bridge = CallbackBridge(
            config.policy(generation),
            client_id=config.client_id,
            order_scope="api_all",
            limits=config.limits,
            clock=clock,
        )
        self._owner = object()
        selected._claim(self._owner)
        self._transport = selected
        self._stage: Stage = "new"
        self._started = False
        self._disconnected = False
        self._ack = self._next_id = self._managed = False
        self._faults: set[str] = set()
        self._lock = RLock()
        self._callbacks = CallbackSink(generation, self.receive)

    @property
    def callbacks(self) -> CallbackSink:
        return self._callbacks

    def _send(self, operation: Operation, raw: Observation) -> None:
        if self._handshake_only and operation not in {"connect", "disconnect"}:
            self._invalidate("handshake_query_forbidden", raw)
            raise obs.ObservationError("handshake_query_forbidden")
        args: tuple[str | int, ...] = ()
        if operation == "connect":
            endpoint = self._config.endpoint
            args = endpoint.host, endpoint.port, self._config.client_id
        elif operation == "reqAccountSummary":
            tags = ",".join(dict.fromkeys(tag for tag, _ in self._config.required_summary))
            args = self._config.summary_req_id, "All", tags
        self._transport._record(
            self._owner,
            Request(
                self._generation,
                len(self._transport.requests) + 1,
                operation,
                args,
                len(raw.captures),
                raw.observed_ns,
            ),
        )

    def _invalidate(self, code: str, raw: Observation) -> None:
        self._faults.add(code)
        self._stage = "invalid"
        if self._started and not self._disconnected:
            # A local disconnect intent is not a fabricated native callback.
            self._disconnected = True
            self._send("disconnect", raw)

    def _check(self) -> Observation:
        raw = self._bridge.observation()
        provisional = {"missing_next_valid_id", "reducer:incomplete_stream"}
        if self._bridge._active_packet is not None:
            provisional.add("bootstrap_pair_pending")
        for problem in raw.problems:
            if problem not in provisional:
                self._invalidate(problem, raw)
        # A fatal error/closure can produce only incomplete_stream in the bridge's
        # complete replay. Ask the original reducer for its partial fault flag;
        # do not duplicate or relax its native error policy in the collector.
        try:
            partial = obs.replay(raw.policy, raw.events, complete=False)
        except obs.ObservationError:
            return raw  # The bridge's precise diagnostic was already latched.
        if partial.faulted:
            last = raw.events[-1].callback
            code = "observation_faulted"
            if type(last) is obs.Error and last.errorCode in {1100, 1101, 1102}:
                code = "connectivity_evidence_invalid"
            elif type(last) is obs.ConnectionClosed:
                code = "connection_closed"
            self._invalidate(code, raw)
        return raw

    def start(self) -> None:
        with self._lock:
            obs.require(not self._started and self._stage == "new", "collection_already_used")
            raw = self._check()
            obs.require(not self._faults, "collection_invalid")
            self._started = True
            self._stage = "handshake"
            self._send("connect", raw)

    def receive(self, generation: int, name: str, *args: object, **kwargs: object) -> None:
        """Synthetic ingress. Original arguments are captured before any checks.

        Callback names are the actual EWrapper names, not normalized aliases.
        Unsupported observations remain evidence and block completion. Protobuf
        pairs require an owned wire opt-in; a stale route adds no projected facts.
        """
        with self._lock:
            self._bridge.receive(generation, name, *args, **kwargs)
            raw = self._check()
            if not self._started:
                self._invalidate("callback_before_start", raw)
            if self._faults:
                return
            if name in self._bridge._bootstrap_types:
                return  # Provisional evidence; only its validated classic half routes.
            # Only request-routing fields are inspected here. No order/financial
            # validation, event folding or callback reordering occurs here.
            if name not in FIELDS:
                self._invalidate("unsupported_callback", raw)
                return
            try:
                signature = inspect.Signature(
                    inspect.Parameter(
                        key,
                        inspect.Parameter.POSITIONAL_OR_KEYWORD,
                        default="" if key == "advancedOrderRejectJson" else inspect.Parameter.empty,
                    )
                    for key in FIELDS[name]
                )
                fields = signature.bind(*args, **kwargs).arguments
                self._route(name, fields, raw)
            except (TypeError, obs.ObservationError):
                self._invalidate("invalid_routing_fields", raw)

    def _route(self, name: str, fields: dict[str, object], raw: Observation) -> None:
        if self._handshake_only and name not in {
            "connectAck",
            "nextValidId",
            "managedAccounts",
            "error",
            "connectionClosed",
        }:
            self._invalidate("unexpected_handshake_callback", raw)
            return
        if name == "connectionClosed":
            self._invalidate("connection_closed", raw)
            return
        if name == "error":
            return  # Fatal/benign classification belongs to the original reducer.
        if name in {"connectAck", "nextValidId", "managedAccounts"}:
            if name == "connectAck":
                self._ack = True
            elif name == "nextValidId":
                obs.integer(fields["orderId"])
                self._next_id = True
            else:
                obs.require(fields["accountsList"] == self._config.account, "account_pin")
                self._managed = True
            if self._stage == "handshake" and self._ack and self._next_id and self._managed:
                if self._handshake_only:
                    self._stage = "handshake_ready"  # Never a complete financial snapshot.
                else:
                    self._stage = "summary"
                    self._send("reqAccountSummary", raw)
            return
        expected = {
            "accountSummary": "summary",
            "accountSummaryEnd": "summary",
            "position": "positions",
            "positionEnd": "positions",
            "openOrder": "orders",
            "orderStatus": "orders",
            "openOrderEnd": "orders",
        }
        if self._stage != expected[name]:
            self._invalidate("callback_outside_request", raw)
            return
        if name in {"accountSummary", "accountSummaryEnd"}:
            obs.require(
                type(fields["reqId"]) is int and fields["reqId"] == self._config.summary_req_id,
                "request_owner",
            )
        if name == "accountSummaryEnd":
            self._stage = "positions"
            self._send("reqPositions", raw)
        elif name == "positionEnd":
            self._stage = "orders"
            self._send("reqAllOpenOrders", raw)
        elif name == "openOrderEnd":
            if raw.status == "COMPLETE":
                self._stage = "complete"
            else:
                self._invalidate("incomplete_snapshot", raw)

    def disconnect(self) -> None:
        with self._lock:
            self._invalidate("local_disconnect", self._check())

    def poll(self) -> CollectorReport:
        """Redacted current report. No original account/body is returned or logged."""
        with self._lock:
            raw = self._check()
            complete = self._stage == "complete" and not self._faults and raw.status == "COMPLETE"
            if self._stage == "complete" and not complete:
                self._invalidate("incomplete_snapshot", raw)
            snapshot = raw.snapshot if complete else None
            digest = hashlib.sha256()
            for capture in raw.captures:
                header = json.dumps(
                    (
                        capture.generation,
                        capture.sequence,
                        capture.received_ns,
                        capture.name,
                        capture.problem,
                        capture.packet_id,
                        capture.message_id,
                    ),
                    separators=(",", ":"),
                ).encode()
                for part in (header, capture.source):
                    digest.update(len(part).to_bytes(8, "big"))
                    digest.update(part)
            problems = set(raw.problems) | self._faults
            if not complete and not problems:
                problems.add("collection_pending")
            return CollectorReport(
                "COMPLETE" if complete else "INCOMPLETE",
                self._stage,
                self._generation,
                self._config.client_id,
                self._transport.requests,
                tuple(sorted(problems)),
                len(raw.captures),
                digest.hexdigest(),
                raw.observed_ns,
                len(snapshot.summaries) if snapshot else None,
                len(snapshot.orders) if snapshot else None,
                len(snapshot.positions) if snapshot else None,
            )
