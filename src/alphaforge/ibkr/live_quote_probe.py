"""Default-disabled, SPY-only Paper market-data observation. Never grants BUY authority.

Trusted local owner/official SDK model, not a sandbox for hostile Python. All
physical I/O uses the existing owned transport, independent of the BUY boundary.
"""

import hashlib
import inspect
import json
import re
import socket
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns, sleep
from types import MethodType

from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence
from alphaforge.ibkr.bootstrap import ALL_PAIRS, bind_bootstrap, bootstrap_fields, bootstrap_types
from alphaforge.ibkr.callback_bridge import Capture, _arguments, _encode
from alphaforge.ibkr.execution_evidence import NativeContract
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SOURCE_HASH
from alphaforge.ibkr.wire import SDKBindings, _WireBoundary
from alphaforge.ibkr.wire_transport import Packet

PROFILE = "ibkr-spy-live-readonly-probe-v1"
CONTRACT_REQUEST = 9101
QUOTE_REQUEST = 9102
SIGNATURES = {
    "startApi": (),
    "reqContractDetails": ("reqId", "contract"),
    "reqMarketDataType": ("marketDataType",),
    "reqMktData": (
        "reqId",
        "contract",
        "genericTickList",
        "snapshot",
        "regulatorySnapshot",
        "mktDataOptions",
    ),
    "cancelMktData": ("reqId",),
    "disconnect": (),
}
MESSAGE_IDS = {
    "startApi": 71,
    "reqContractDetails": 9,
    "reqMarketDataType": 59,
    "reqMktData": 1,
    "cancelMktData": 2,
}


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def source_digest(root: Path) -> str:
    """Same protected inventory as BUY; additions invalidate historical approvals."""
    paths = sorted(
        [
            *root.glob("src/**/*.py"),
            *root.glob("tools/**/*.py"),
            root / "uv.lock",
            root / "pyproject.toml",
        ]
    )
    return digest(
        {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    )


@dataclass(frozen=True)
class Endpoint:
    host: str = "127.0.0.1"
    port: int = 7497


@dataclass(frozen=True)
class ProbeConfig:
    account: str
    client_id: int
    contract: NativeContract
    observation_seconds: int = 5
    endpoint: Endpoint = Endpoint()

    def validate(self) -> None:
        require(type(self) is ProbeConfig, "probe_config_type")
        require(
            type(self.account) is str and re.fullmatch(r"DU(?:R)?[0-9]{1,28}", self.account),
            "probe_paper_account",
        )
        require(
            type(self.client_id) is int and 1 <= self.client_id <= 2_147_483_647, "probe_client_id"
        )
        require(type(self.endpoint) is Endpoint and self.endpoint == Endpoint(), "probe_endpoint")
        c = self.contract
        require(
            type(c) is NativeContract and type(c.con_id) is int and c.con_id > 0, "probe_contract"
        )
        require(
            (c.symbol, c.security_type, c.currency, c.exchange, c.primary_exchange)
            == ("SPY", "STK", "USD", "SMART", "ARCA")
            and c.multiplier in {"", "1"},
            "probe_contract",
        )
        require(
            type(self.observation_seconds) is int and 1 <= self.observation_seconds <= 15,
            "probe_window",
        )


def _contract(identity: NativeContract) -> object:
    from ibapi.contract import Contract

    c = Contract()
    c.conId, c.symbol, c.secType, c.currency = (
        identity.con_id,
        identity.symbol,
        identity.security_type,
        identity.currency,
    )
    c.exchange, c.primaryExchange, c.multiplier = (
        identity.exchange,
        identity.primary_exchange,
        identity.multiplier,
    )
    return c


class _ProbeActivation:
    """Single socket, obtained only after fresh scope-bound terminal consent."""

    def __init__(self, check: Callable[[], None]) -> None:
        self.check = check
        self.opened = False

    def open_socket(self) -> socket.socket:
        self.check()
        require(not self.opened, "probe_socket_reuse")
        self.opened = True
        return socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    @contextmanager
    def authorized_io(self) -> Iterator[None]:
        self.check()
        yield


class _ProbeBoundary(_WireBoundary):
    """Closed five-frame allowlist; no account, order or purchase method inherits."""

    _signatures = SIGNATURES
    _message_ids = MESSAGE_IDS
    _frame_limit = 5

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.config.validate()
        for name, operation in (
            ("reqContractDataProtoBuf", "reqContractDetails"),
            ("reqMarketDataProtoBuf", "reqMktData"),
            ("cancelMarketDataProtoBuf", "cancelMktData"),
        ):
            original = getattr(self.sdk.client, name)

            def alias(client, *args, _original=original, _operation=operation, **kwargs):
                require(self._active == _operation, "probe_sdk_alias")
                return _original(client, *args, **kwargs)

            setattr(self._client, name, MethodType(alias, self._client))
        c = _contract(self.config.contract)
        self.requests = {
            "startApi": (),
            "reqContractDetails": (CONTRACT_REQUEST, c),
            "reqMarketDataType": (1,),
            "reqMktData": (QUOTE_REQUEST, c, "", False, False, []),
            "cancelMktData": (QUOTE_REQUEST,),
        }
        # Pin official encoder output before exposing mutable SDK objects.
        helpers = {
            "startApi": ("createStartApiRequestProto", (self.config.client_id, "")),
            "reqContractDetails": (
                "createContractDataRequestProto",
                self.requests["reqContractDetails"],
            ),
            "reqMarketDataType": ("createMarketDataTypeRequestProto", (1,)),
            "reqMktData": ("createMarketDataRequestProto", self.requests["reqMktData"]),
            "cancelMktData": ("createCancelMarketDataProto", (QUOTE_REQUEST,)),
        }
        self.payloads = {
            operation: getattr(self.sdk.client, operation)
            .__globals__[name](*values)
            .SerializeToString()
            for operation, (name, values) in helpers.items()
        }

    def invoke(self, operation: str, args: tuple = ()) -> None:
        try:
            self.activation.check()
            require(
                operation in self.requests and args == self.requests[operation],
                "probe_request_denied",
            )
            super().invoke(operation, args)
        except BaseException:
            self.fail("probe_dispatch_failed")
            raise

    def _capture(self, message_id: int, payload: str | bytes, protobuf: bool) -> None:
        try:
            self.activation.check()
            require(
                self.negotiated_version is not None and 219 <= self.negotiated_version <= 226,
                "probe_server_version",
            )
            require(
                protobuf is True
                and type(payload) is bytes
                and payload == self.payloads.get(self._active),
                "probe_payload_denied",
            )
            super()._capture(message_id, payload, protobuf)
        except BaseException:
            self.fail("probe_payload_failed")
            raise

    def record_lifecycle(self, operation: str, *, complete: bool = True) -> None:
        self.trace.add("lifecycle", operation, b"", complete=complete)


class _CaptureSession:
    """CallbackBridge sources, native decoder provenance and fail-closed projection."""

    def __init__(
        self,
        sdk: SDKBindings,
        config: ProbeConfig,
        lease: LocalClientLease,
        generation: str,
        clock: Callable[[], int] = monotonic_ns,
    ) -> None:
        self.sdk, self.config, self.lease, self.generation, self.clock = (
            sdk,
            config,
            lease,
            generation,
            clock,
        )
        self.epoch = lease.epoch
        self.boundary: _ProbeBoundary | None = None
        self.captures: list[Capture] = []
        self.packet_id = 0
        self.message_id: int | None = None
        self.packet: Packet | None = None
        self.pending: tuple | None = None
        self.types = bootstrap_types(sdk.wrapper)
        self.total_bytes = 0
        self.failed = False
        self.accounts = False
        self.next_id: int | None = None
        self.details = 0
        self.contract_done = False
        self.market_type: int | None = None
        self.prices: dict[int, dict] = {}
        self.quote_deadline: int | None = None
        self.native_close_seen = False
        self.closed = False

    def check_binding(self) -> None:
        self.lease.check()
        require(
            self.lease.epoch == self.epoch
            and self.boundary is not None
            and self.boundary.lease is self.lease
            and self.boundary.config is self.config
            and self.boundary.generation == self.generation
            and (
                self.boundary._client.clientId == self.config.client_id
                or (self.boundary.closed and self.native_close_seen)
            ),
            "probe_binding_changed",
        )

    def wrapper(self) -> object:
        def forward(name):
            return lambda _wrapper, *args, **kwargs: self.receive(name, args, kwargs)

        methods = {
            name: forward(name)
            for name, method in inspect.getmembers(self.sdk.wrapper, inspect.isfunction)
            if not name.startswith("_")
        }
        methods["__init__"] = lambda _: None
        return type("ProbeCallbacks", (self.sdk.wrapper,), methods)()

    def receive(self, name: str, args: tuple, kwargs: dict) -> None:
        try:
            self.check_binding()
            b = self.boundary
            lifecycle = (name == "connectAck" and b.connecting) or (
                name == "connectionClosed" and b.closing
            )
            require(
                not self.closed and (lifecycle or (self.packet is not None and b._decoding)),
                "probe_callback_without_packet",
            )
            source = _encode((args, kwargs), 262_144, native=True)
            self.total_bytes += len(source)
            require(
                len(self.captures) < 2048 and self.total_bytes <= 4_000_000, "probe_capture_bound"
            )
            self.captures.append(
                Capture(
                    1,
                    len(self.captures) + 1,
                    self.clock(),
                    name,
                    source,
                    None,
                    self.packet_id or None,
                    self.message_id,
                )
            )
            if name in self.types:
                fields = bootstrap_fields(
                    name, bind_bootstrap(name, *_arguments(source)), self.types[name]
                )
                require(
                    self.pending is None and self.message_id == ALL_PAIRS[name][0],
                    "probe_proto_pair",
                )
                self.pending = ALL_PAIRS[name][1], fields
                return
            if name.endswith("ProtoBuf"):
                self._proto(name, args)
                return
            if self.pending is not None:
                expected, fields = self.pending
                require(name == expected, "probe_proto_pair")
                bound = (
                    inspect.signature(getattr(self.sdk.wrapper, name))
                    .bind(None, *args, **kwargs)
                    .arguments
                )
                for path, value in fields.items():
                    parts = path.split(".")
                    actual = bound[parts[0]]
                    for part in parts[1:]:
                        actual = getattr(actual, part)
                    require(
                        type(actual) is type(value) and actual == value,
                        "probe_proto_correspondence",
                    )
                self.pending = None
            self._project(name, args)
        except BaseException:
            self.failed = True
            raise

    def _proto(self, name: str, args: tuple) -> None:
        # SDK uses sentinel defaults for absent fields; never accept those as quotes.
        definitions = {
            "contractDataProtoBuf": (
                210,
                "contractDetails",
                ("reqId", "contract", "contractDetails"),
            ),
            "contractDataEndProtoBuf": (252, "contractDetailsEnd", ("reqId",)),
            "updateMarketDataTypeProtoBuf": (258, "marketDataType", ("reqId", "marketDataType")),
            "tickPriceProtoBuf": (
                201,
                "tickPrice",
                ("reqId", "tickType", "price", "attrMask", "size"),
            ),
            "tickSizeProtoBuf": (202, "tickSize", ("reqId", "tickType", "size")),
            "tickGenericProtoBuf": (245, "tickGeneric", ("reqId", "tickType", "value")),
            "tickStringProtoBuf": (246, "tickString", ("reqId", "tickType", "value")),
            "tickReqParamsProtoBuf": (281, "tickReqParams", ("reqId",)),
            "errorProtoBuf": (204, "error", ("id", "errorCode", "errorMsg")),
        }
        require(name in definitions and self.pending is None, "probe_proto_scope")
        code, expected, required = definitions[name]
        p = args[0]
        require(
            self.message_id == code and all(p.HasField(key) for key in required),
            "probe_proto_fields",
        )
        fields = {}
        if name == "contractDataProtoBuf":
            require(
                all(
                    p.contract.HasField(key)
                    for key in ("conId", "symbol", "secType", "currency", "exchange", "primaryExch")
                ),
                "probe_contract_fields",
            )
        elif name == "tickPriceProtoBuf":
            fields = {"reqId": p.reqId, "tickType": p.tickType, "price": p.price}
        elif name == "updateMarketDataTypeProtoBuf":
            fields = {"reqId": p.reqId, "marketDataType": p.marketDataType}
        self.pending = expected, fields

    def _project(self, name: str, args: tuple) -> None:
        if name == "connectAck":
            return
        if name == "connectionClosed":
            require(not self.native_close_seen, "probe_duplicate_close")
            self.native_close_seen = True
        elif name == "managedAccounts":
            require(not self.accounts and args == (self.config.account,), "probe_account")
            self.accounts = True
        elif name == "nextValidId":
            require(
                self.next_id is None and type(args[0]) is int and args[0] > 0, "probe_session_id"
            )
            self.next_id = args[0]  # Handshake observation only; never an order allocation.
        elif name == "contractDetails":
            req, details = args
            c = details.contract
            require(
                req == CONTRACT_REQUEST and not self.contract_done and self.details == 0,
                "probe_contract_request",
            )
            require(
                NativeContract(
                    c.conId,
                    c.symbol,
                    c.secType,
                    c.currency,
                    c.exchange,
                    c.primaryExchange,
                    c.multiplier,
                )
                == self.config.contract,
                "probe_contract_identity",
            )
            self.details += 1
        elif name == "contractDetailsEnd":
            require(
                args == (CONTRACT_REQUEST,) and self.details == 1 and not self.contract_done,
                "probe_contract_end",
            )
            self.contract_done = True
        elif name == "marketDataType":
            self._quote_request(args[0])
            require(args == (QUOTE_REQUEST, 1), "probe_non_live_market_data")
            self.market_type = 1
        elif name in {"tickPrice", "tickSize", "tickGeneric", "tickString", "tickReqParams"}:
            self._quote_request(args[0])
            if name != "tickReqParams":
                require(type(args[1]) is int and not 66 <= args[1] <= 76, "probe_delayed_tick")
            if name == "tickPrice" and args[1] in {1, 2}:
                require(self.market_type == 1, "probe_price_before_live_type")
                value = Decimal(str(args[2]))
                require(
                    type(args[2]) in {int, float}
                    and value.is_finite()
                    and 0 < value < Decimal("1e100")
                    and args[3].preOpen is False
                    and args[3].pastLimit is False,
                    "probe_invalid_price",
                )
                now = self.clock()
                if now >= self.quote_deadline:
                    return  # Retain/validate tail; never refresh the observed pair.
                self.prices[args[1]] = {
                    "value": str(value),
                    "callback_received_at_utc": datetime.now(UTC).isoformat(),
                    "callback_received_ns": now,
                    "packet_id": self.packet_id,
                    "request_id": QUOTE_REQUEST,
                    "generation": self.generation,
                    "lease_epoch": self.epoch,
                }
        elif name == "error":
            require(args[0] == -1 and args[2] in {2104, 2106, 2158}, "probe_broker_error")
        else:
            raise ValueError("probe_callback_out_of_scope")

    def _quote_request(self, request: int) -> None:
        require(
            type(request) is int
            and request == QUOTE_REQUEST
            and self.accounts
            and self.next_id is not None
            and self.contract_done
            and self.quote_deadline is not None,
            "probe_quote_request",
        )

    def ready(self) -> bool:
        return (
            not self.failed
            and self.accounts
            and self.next_id is not None
            and self.contract_done
            and self.market_type == 1
            and set(self.prices) == {1, 2}
            and Decimal(self.prices[1]["value"]) <= Decimal(self.prices[2]["value"])
        )


def _pump(boundary: _ProbeBoundary, capture: _CaptureSession) -> bool:
    try:
        capture.check_binding()
        require(
            not boundary.problems and not boundary.violated and not capture.failed,
            "probe_session_fault",
        )
        packet = boundary.queue.take()
        if packet is None:
            return False
        capture.packet_id += 1
        capture.message_id = boundary._message(packet)[0]
        allowed = {1, 2, 4, 9, 10, 15, 45, 46, 52, 58, 81}
        require(
            capture.message_id in allowed | {code + 200 for code in allowed},
            "probe_inbound_message_denied",
        )
        code = capture.message_id - 200 if capture.message_id > 200 else capture.message_id
        operation = {
            9: "startApi",
            15: "startApi",
            10: "reqContractDetails",
            52: "reqContractDetails",
            1: "reqMktData",
            2: "reqMktData",
            45: "reqMktData",
            46: "reqMktData",
            58: "reqMktData",
            81: "reqMktData",
        }.get(code)
        require(operation is not None or code == 4, "probe_inbound_message_denied")
        if operation:
            receipt = boundary.connection.writes.get(operation)
            require(
                receipt is not None
                and receipt.completed_record is not None
                and packet.first_record > receipt.completed_record,
                "probe_response_before_request",
            )
        capture.packet = packet
        before = len(capture.captures)
        try:
            boundary.decode(packet)
            require(len(capture.captures) > before, "probe_packet_without_callback")
            require(capture.pending is None, "probe_incomplete_callback_pair")
        finally:
            capture.packet = None
            capture.message_id = None
        require(not capture.failed and not boundary.problems, "probe_session_fault")
        return True
    except BaseException:
        capture.failed = True
        boundary.fail("probe_receive_failed")
        raise


def _wait(
    boundary: _ProbeBoundary, capture: _CaptureSession, predicate: Callable[[], bool], deadline: int
) -> None:
    while not predicate():
        require(monotonic_ns() < deadline, "probe_observation_timeout")
        if not _pump(boundary, capture):
            sleep(0.005)


def run_once(
    config: ProbeConfig,
    sdk: SDKBindings,
    *,
    evidence: PrivateEvidence,
    terminal: OperatorTerminal,
    source_sha256: str,
    deployment_sha256: str,
    source_check: Callable[[], None],
) -> dict:
    """One fresh consent, lease, connection and bounded full observation window.

    The launcher is the authorized entry. Tests substitute terminal/socket only
    in a socket-denied process. No environment/file/CLI boolean grants consent.
    """
    config.validate()
    require(
        type(terminal) is OperatorTerminal and type(evidence) is PrivateEvidence,
        "probe_owner_entry_required",
    )
    for value in (source_sha256, deployment_sha256):
        require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value), "probe_digest")
    source_check()
    generation = uuid.uuid4().hex
    lease = LocalClientLease(config.client_id)
    boundary = capture = None
    faults: set[str] = set()
    cancel_completed = False
    try:
        scope = {
            "profile": PROFILE,
            "config": asdict(config),
            "generation": generation,
            "lease_epoch": lease.epoch,
            "source_sha256": source_sha256,
            "deployment_sha256": deployment_sha256,
            "sdk_source_sha256": SOURCE_HASH,
            "sdk_version": "1052.1",
            "protobuf_version": "7.36.2",
            "python_version": "3.12.16",
            "execution_authorized": False,
        }
        evidence.write("intent.json", scope)
        phrase = "OBSERVE SPY READ ONLY " + digest(scope)
        answer = terminal.read(
            json.dumps(scope, sort_keys=True)
            + "\nConfirm Owner separately approved this audited source/deployment. "
            "Inspect current Paper TWS login/account at 127.0.0.1:7497, Read-Only API enabled, "
            "automatic order binding disabled, and this dedicated client ID unused. "
            "Existing market-data entitlement only; no settings or purchases. "
            "Paper identity is operator-attested, not cryptographically authenticated. "
            "No BUY permission. Type exactly: " + phrase + "\n",
            secret=True,
            deadline_ns=monotonic_ns() + 60_000_000_000,
        )
        require(answer == phrase, "probe_owner_denied")
        approved_ns = monotonic_ns()
        approved_at = datetime.now(UTC)
        evidence.write(
            "approval.json",
            {
                "scope_sha256": digest(scope),
                "approved_at_utc": approved_at.isoformat(),
                "paper_session": "OPERATOR_ATTESTED",
                "readonly_api": "OPERATOR_ATTESTED",
                "execution_authorized": False,
            },
        )
        deadline = approved_ns + 30_000_000_000
        epoch = lease.epoch

        def check() -> None:
            lease.check()
            require(lease.epoch == epoch, "probe_lease_changed")
            source_check()
            now = monotonic_ns()
            elapsed = (datetime.now(UTC) - approved_at).total_seconds()
            require(
                approved_ns <= now < deadline
                and 0 <= elapsed < 30
                and abs(elapsed - (now - approved_ns) / 1e9) < 0.5,
                "probe_approval_expired",
            )

        capture = _CaptureSession(sdk, config, lease, generation)
        boundary = _ProbeBoundary(
            sdk,
            capture.wrapper(),
            lease,
            config=config,
            activation=_ProbeActivation(check),
            deadline_ns=deadline,
            clock=monotonic_ns,
        )
        boundary.generation = generation
        capture.boundary = boundary
        boundary.invoke("startApi")
        _wait(
            boundary,
            capture,
            lambda: capture.accounts and capture.next_id is not None,
            monotonic_ns() + 3_000_000_000,
        )
        boundary.invoke("reqContractDetails", boundary.requests["reqContractDetails"])
        _wait(boundary, capture, lambda: capture.contract_done, monotonic_ns() + 3_000_000_000)
        boundary.invoke("reqMarketDataType", (1,))
        boundary.invoke("reqMktData", boundary.requests["reqMktData"])
        # Start the full window only after the owned transport completed the request.
        # The main thread does not decode queued callbacks before this point.
        capture.quote_deadline = monotonic_ns() + config.observation_seconds * 1_000_000_000
        while monotonic_ns() < capture.quote_deadline:
            if not _pump(boundary, capture):
                sleep(0.005)
        require(capture.ready(), "probe_live_quote_missing")
    except BaseException:
        faults.add("probe_observation_failed")
    finally:
        if boundary is not None:
            # Attempt cancellation even after failure; never reopen a violated boundary.
            if "reqMktData" in boundary._invoked:
                try:
                    boundary.invoke("cancelMktData", (QUOTE_REQUEST,))
                    receipt = boundary.connection.writes.get("cancelMktData")
                    cancel_completed = receipt is not None and receipt.completed_record is not None
                    # Drain already queued tail signals. New bid/ask after the window
                    # cannot turn a failed observation into a successful one.
                    tail_deadline = monotonic_ns() + 100_000_000
                    while monotonic_ns() < tail_deadline:
                        if not _pump(boundary, capture):
                            sleep(0.005)
                except BaseException:
                    faults.add("probe_cancel_or_tail_failed")
            try:
                boundary.close()
            except BaseException:
                faults.add("probe_disconnect_failed")
            faults.update(boundary.problems)
        try:
            if boundary is not None:
                try:
                    capture.check_binding()
                    source_check()
                except BaseException:
                    faults.add("probe_final_binding_or_source_failed")
                counts = {
                    name: sum(r.operation == name for r in boundary.trace.records)
                    for name in (
                        "physical_close_attempt",
                        "physical_close_confirmed",
                        "physical_close_failed",
                    )
                }
                cleanup = (
                    boundary.closed
                    and (boundary.reader is None or not boundary.reader.is_alive())
                    and capture.native_close_seen
                    and counts["physical_close_confirmed"] >= 1
                    and counts["physical_close_attempt"] == counts["physical_close_confirmed"]
                    and counts["physical_close_failed"] == 0
                    and not boundary.queue.pending()
                    and not boundary.connection.has_buffered_bytes
                )
                if not cleanup or not cancel_completed or capture.failed:
                    faults.add("probe_cleanup_or_capture_unproven")
                capture.closed = True
                raw = {
                    "scope": scope,
                    "callbacks": [asdict(c) | {"source": c.source.hex()} for c in capture.captures],
                    "wire": [asdict(r) | {"data": r.data.hex()} for r in boundary.trace.records],
                    "problems": sorted(faults),
                    "cancel_write_completed": cancel_completed,
                    "cleanup_complete": cleanup,
                    "close_counts": counts,
                }
                evidence.write("raw.json", raw)
                result = {
                    "profile": PROFILE,
                    "status": "LIVE_QUOTE_OBSERVED"
                    if not faults and capture.ready()
                    else "NOT_OBSERVED",
                    "generation": generation,
                    "lease_epoch": epoch,
                    "request_id": QUOTE_REQUEST,
                    "prices": capture.prices,
                    "raw_sha256": digest(raw),
                    "wire_sha256": boundary.trace.digest(),
                    "problems": sorted(faults),
                    "cancel_write_completed": cancel_completed,
                    "cleanup_complete": cleanup,
                    "paper_identity": "OPERATOR_ATTESTED_AND_CALLBACK_MATCHED"
                    if capture.accounts
                    else "UNCONFIRMED",
                    "exchange_timestamp": None,
                    "order_freshness_established": False,
                    "execution_authorized": False,
                    "finished_at_utc": datetime.now(UTC).isoformat(),
                }
            else:
                result = {
                    "profile": PROFILE,
                    "status": "NOT_OBSERVED",
                    "problems": sorted(faults),
                    "execution_authorized": False,
                }
        finally:
            if boundary is None or (
                boundary.closed and (boundary.reader is None or not boundary.reader.is_alive())
            ):
                lease.close()
    # A failed durable write raises; there is no successful return before fsync.
    evidence.write("result.json", result)
    return result
