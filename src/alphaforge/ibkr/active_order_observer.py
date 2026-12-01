"""Single-request Paper TWS observation using the existing bounded SDK transport."""

import inspect
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from time import monotonic_ns, sleep

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.bootstrap import PAIRS, ProtobufEvidence, bootstrap_fields, bootstrap_types
from alphaforge.ibkr.live_quote_probe import Endpoint
from alphaforge.ibkr.observations import ObservationError, integer, number, require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.sdk_source import SOURCE_HASH
from alphaforge.ibkr.wire import SDKBindings, _bound, _WireBoundary
from alphaforge.ibkr.wire_transport import FramedConnection, Packet

QUERY = "reqAllOpenOrders"
HELLO = b"API\0\0\0\0\x09v100..226"
LIMITATIONS = (
    "Manual TWS and other client IDs may have orders outside this API view.",
    "Other accounts are outside scope. A foreign account in the response rejects the observation.",
    "Activity before, during or after the request can change the visible set.",
    "T0 admission needs independent account, positions, funds, historical obligations "
    "and external-client checks.",
)
_ALLOWED = {
    PAIRS[name][0]: name
    for name in (
        "nextValidIdProtoBuf",
        "managedAccountsProtoBuf",
        "errorProtoBuf",
        "openOrderProtoBuf",
        "orderStatusProtoBuf",
        "openOrdersEndProtoBuf",
    )
}
_ACTIVE = {"ApiPending", "PendingSubmit", "PreSubmitted", "Submitted", "PendingCancel"}
_CALLBACK_NAMES = {name: name for proto in _ALLOWED.values() for name in (proto, PAIRS[proto][1])}
_CALLBACK_NAMES.update(connectAck="connectAck", connectionClosed="connectionClosed")
# ibapi.errors in the pinned 1052.1 source. Never inspect the SDK message string.
_SDK_ERROR_BRANCHES = {504: "NOT_CONNECTED", 516: "FAIL_SEND_OORDER"}
_CLEANUP_FAULTS = {
    "wire_pending_ingress_at_close": "RESIDUAL_INGRESS",
    "wire_socket_close_failed": "SOCKET_FENCE",
    "wire_reader_not_joined": "READER",
    "wire_reader_failed": "READER",
    "observer_unexpected_close": "CLOSE_CALLBACK",
}


# Only literal public codes can cross stderr, including failures from SDK and I/O helpers.
_PUBLIC_CODES = frozenset(
    """
    observer_account_mismatch observer_before_request observer_broker_error
    observer_callback_fields observer_callback_pair observer_connect_ack observer_consent_denied
    observer_consent_expired observer_disabled observer_duplicate_conflict
    observer_early_handshake observer_endpoint observer_fill_price_conflict
    observer_filled_conflict observer_inactive_or_invalid observer_incomplete_close
    observer_next_id_conflict observer_order_account_or_allocation observer_order_identity
    observer_order_status_conflict observer_packet_correspondence observer_paper_account
    observer_perm_conflict observer_perm_id observer_remaining observer_scope
    observer_sdk_denied observer_sdk_payload observer_source_changed
    observer_terminal_or_rejected_order observer_timeout observer_transport_fault
    observer_unapproved_source observer_unexpected_callback observer_unexpected_close
    observer_unexpected_packet observer_unpaired_order observer_wire_extra observer_wire_frame
    bootstrap_message_type bootstrap_missing_field bootstrap_representation_conflict
    bootstrap_unknown_fields incompatible_bootstrap_signature incompatible_bootstrap_type
    incompatible_bootstrap_wrapper invalid_integer invalid_number negative_zero
    operator_approval_expired operator_approval_missing operator_input_bound
    lease_directory_changed lease_inode_changed lease_not_owned unsafe_lease_directory
    unsafe_lease_file probe_socket_reuse isolated_mac_required python_version protobuf_version
    sdk_already_imported sdk_import_origin sdk_runtime_version sdk_setup_hash sdk_source_bound
    sdk_source_count sdk_source_hash sdk_source_path sdk_stage_integrity incompatible_sdk_client
    incompatible_sdk_signature invalid_sdk_deadline outbound_bound outbound_deadline_or_clock
    outbound_message_denied outbound_operation_denied sdk_dispatch_incomplete
    sdk_handshake_not_started sdk_method_forbidden sdk_operation_denied sdk_process_changed
    sdk_unexpected_connection unsupported_offline_server_version wire_api_hello_denied
    wire_buffer_bound wire_clock_invalid wire_connect_incomplete wire_connect_reuse
    wire_connect_signature wire_connection_reuse wire_deadline wire_decode_overlap
    wire_dispatch_during_decode wire_endpoint_conflict wire_evidence_bound wire_frame_length
    wire_handshake_shape wire_lifecycle_evidence_failed wire_message_id wire_no_connection
    wire_no_negotiation wire_not_connected wire_overlapping_write wire_packet_source
    wire_queue_closed wire_queue_session_fault wire_read_shape wire_sdk_types wire_sdk_version
    wire_server_version wire_short_write_failure wire_socket_not_fenced wire_unapproved_packet
""".split()
)


def public_refusal_code(exc: ObservationError) -> str | None:
    if len(exc.args) == 1 and type(exc.args[0]) is str and exc.args[0] in _PUBLIC_CODES:
        return exc.args[0]
    return None


class ObserverRefusal(ObservationError):
    """A fixed code and a snapshot of categories taken before SDK or cleanup unwinding."""

    def __init__(self, code, events, *, actual, arity, wire_pair, cleanup, sdk_error_code):
        super().__init__(code)
        b = events.boundary
        receipt = b.connection.writes.get(QUERY) if b and b.connection else None
        if receipt and receipt.completed_record is not None:
            query = "COMPLETE"
        elif receipt or (
            b
            and any(r.direction == "write_begin" and r.operation == QUERY for r in b.trace.records)
        ):
            query = "UNCERTAIN"
        else:
            query = "NOT_STARTED"
        if cleanup or (b and b.closing):
            phase = "CLEANUP"
        elif not events.ack or b.connecting:
            phase = "HANDSHAKE"
        elif query == "COMPLETE":
            phase = "AFTER_QUERY"
        elif b._active == QUERY or query == "UNCERTAIN":
            phase = "QUERY_SEND"
        else:
            phase = "BEFORE_QUERY"
        decoding = bool(b and b._decoding)
        expected = _CALLBACK_NAMES.get(events.expected[0], "OTHER") if events.expected else "NONE"
        name = _CALLBACK_NAMES.get(actual, "OTHER") if actual is not None else "NONE"
        dispatch = "ACTIVE" if decoding else "OUTSIDE"
        if wire_pair:
            # _record validates the already matched pair after the decoder has returned.
            expected = name
            dispatch = "VERIFIED_PAIR"
        shape = "NONE"
        if name == "error":
            shape = {4: "FOUR", 5: "FIVE"}.get(arity, "OTHER")
        if decoding or wire_pair:
            origin = "WIRE_DISPATCH"
        elif name == "error" and shape == "FOUR":
            origin = "SDK_LOCAL_ERROR"
        elif name in {"connectAck", "connectionClosed"}:
            origin = "LIFECYCLE"
        else:
            origin = "UNATTRIBUTED"
        self.detail = (
            f"phase={phase} query={query} origin={origin} "
            f"decode={dispatch} actual={name} "
            f"expected={expected} error_shape={shape}"
        )
        if origin == "SDK_LOCAL_ERROR":
            branch = (
                _SDK_ERROR_BRANCHES.get(sdk_error_code, "OTHER")
                if type(sdk_error_code) is int
                else "OTHER"
            )
            self.detail += f" SDK_ERROR_BRANCH={branch}"
        self.cleanup_failed = False
        self.cleanup_reasons: set[str] = set()


@dataclass(frozen=True, slots=True)
class ObserverScope:
    account: str = field(repr=False)
    client_id: int
    endpoint: Endpoint = field(default_factory=Endpoint, init=False)

    def __post_init__(self):
        require(
            type(self.account) is str and re.fullmatch(r"DUR?[0-9]{1,28}", self.account),
            "observer_paper_account",
        )
        integer(self.client_id, 1)


class _Connection(FramedConnection):
    """Check the whole framed packet independently of SDK encoding and expect()."""

    def recvMsg(self) -> bytes:
        try:
            return super().recvMsg()
        except BaseException as exc:
            # EReader can swallow exceptions. Latch failures even when a recv
            # racing local shutdown exceeds the framing or trace budget.
            if not self.owner.reported_cleanup_exception(exc):
                self.owner.fail("observer_receive_failed")
            raise

    def stop_reading(self) -> None:
        self._connected = False

    def ingress_drained(self) -> bool:
        return (
            self.owner.events.last_packet is self.last_packet
            and not self.has_buffered_bytes
            and not self.owner.queue.pending()
        )

    def disconnect(self) -> None:
        try:
            super().disconnect()
        except Exception as exc:
            # Keep the original exception type for the SDK. The physical failure
            # was recorded by the transport before it propagated here.
            self.owner.note_cleanup_exception(exc)
            raise

    def sendMsg(self, packet: bytes) -> int:
        b = self.owner
        try:
            with self._ordered_io(writing=True):
                stage = len(self.writes)
                require(not b.violated and not b.closing and stage < 3, "observer_wire_extra")
                operation = ("api_hello", "startApi", QUERY)[stage]
                expected = b.packets[operation]
                require(
                    type(packet) is bytes
                    and packet == expected
                    and b._active == ("startApi" if stage < 2 else QUERY)
                    and (
                        self._pending is None
                        if stage == 0
                        else self._pending == (operation, expected)
                    )
                    and (stage != 2 or (b.events.ready and self.ingress_drained())),
                    "observer_wire_frame",
                )
                return super().sendMsg(packet)
        except BaseException:
            b.fail("observer_wire_rejected")
            raise


@dataclass(frozen=True, slots=True)
class _OrderReport:
    perm_id: int
    parent_id: int
    status: str
    total: Decimal
    filled: Decimal | None
    payload: bytes = field(repr=False)

    def agrees_with(self, other: "_OrderReport") -> bool:
        return (self.perm_id, self.parent_id, self.status, self.total) == (
            other.perm_id,
            other.parent_id,
            other.status,
            other.total,
        ) and (self.filled is None or other.filled is None or self.filled == other.filled)


class _Callbacks:
    """Only the two local lifecycle events can occur outside owned decoder dispatch."""

    _native_classic_fields = None

    def __init__(self, sdk: SDKBindings, scope: ObserverScope):
        self.sdk, self.scope = sdk, scope
        self.types = bootstrap_types(sdk.wrapper, snapshot=True)
        self.boundary = None
        self.expected = ()
        self.calls = []
        self.ack = self.closed = self.accounts = self.end = False
        self.next_id = None
        self.last_packet = None
        self.orders = {}
        self.statuses = {}
        self.identities = {}
        self.first_refusal = None

    def refusal(
        self, code, *, actual=None, arity=None, wire_pair=False, cleanup=False, sdk_error_code=None
    ):
        b = self.boundary
        if self.first_refusal is None:
            self.first_refusal = ObserverRefusal(
                code,
                self,
                actual=actual,
                arity=arity,
                wire_pair=wire_pair,
                cleanup=cleanup,
                sdk_error_code=sdk_error_code,
            )
        if cleanup or (b and b.closing):
            self.first_refusal.cleanup_failed = True
        if b is not None:
            b.fail(code)
            b.note_cleanup_exception(self.first_refusal)
        return self.first_refusal

    def cleanup_refusal(self, *, residual=False):
        # Attempt failures remain diagnostic facts even after a successful fence.
        b = self.boundary
        reasons = b.cleanup_reasons.copy()
        if residual or b.queue.pending() or (b.connection and b.connection.has_buffered_bytes):
            reasons.add("RESIDUAL_INGRESS")
        if b.connection and not b.connection.fenced:
            reasons.add("SOCKET_FENCE")
        if b.reader and not b.reader_joined:
            reasons.add("READER")
        if b.connection and not self.closed:
            reasons.add("CLOSE_CALLBACK")
        refusal = self.refusal("observer_incomplete_close", cleanup=True)
        refusal.cleanup_reasons.update(reasons or {"OTHER"})
        return refusal

    @property
    def ready(self):
        return self.ack and self.accounts and self.next_id is not None

    def connectAck(self):
        if not self.boundary.connecting or self.ack:
            raise self.refusal("observer_connect_ack", actual="connectAck")
        self.ack = True

    def connectionClosed(self):
        if not self.boundary.closing or self.closed:
            raise self.refusal("observer_unexpected_close", actual="connectionClosed")
        self.closed = True

    def __getattr__(self, name):
        def receive(*args):
            if (
                not self.expected
                or self.expected[0] != name
                or not self.boundary._decoding
                or (name == "error" and len(args) != 5)
            ):
                raise self.refusal(
                    "observer_unexpected_callback",
                    actual=name,
                    arity=len(args),
                    sdk_error_code=args[2] if name == "error" and len(args) == 4 else None,
                )
            self.expected = self.expected[1:]
            self.calls.append(args)

        return receive

    def decode(self, packet: Packet):
        b = self.boundary
        code, payload = b._message(packet)
        require(code in _ALLOWED and not self.end, "observer_unexpected_packet")
        name = _ALLOWED[code]
        classic = PAIRS[name][1]
        operation = "startApi" if code in {209, 215, 204} else QUERY
        receipt = b.connection.writes.get(operation)
        require(
            receipt and receipt.completed_record and packet.first_record > receipt.completed_record,
            "observer_before_request",
        )
        self.expected = (name, classic)
        self.calls = []
        b.decode(packet)
        require(not self.expected and len(self.calls) == 2, "observer_callback_pair")
        (message,), args = self.calls
        cls = self.types[name]
        require(
            type(message) is cls and message.SerializeToString(deterministic=True) == payload,
            "observer_packet_correspondence",
        )
        fields = bootstrap_fields(
            name, ProtobufEvidence(cls.__module__ + "." + cls.__name__, payload), cls
        )
        bound = inspect.signature(getattr(self.sdk.wrapper, classic)).bind(None, *args).arguments
        for path, value in fields.items():
            key, *rest = path.split(".")
            actual = bound[key]
            for key in rest:
                actual = getattr(actual, key)
            require(type(actual) is type(value) and actual == value, "observer_callback_fields")
        try:
            self._record(code, args, payload, message)
        except ObservationError as exc:
            reason = public_refusal_code(exc)
            if reason is None:
                raise
            raise self.refusal(reason, actual=classic, arity=len(args), wire_pair=True) from None
        self.last_packet = packet

    def _record(self, code, args, payload, message):
        if code == 215:
            require(args == (self.scope.account,), "observer_account_mismatch")
            self.accounts = True
        elif code == 209:
            (value,) = args
            integer(value, 1)
            require(self.next_id in {None, value}, "observer_next_id_conflict")
            self.next_id = value
        elif code == 204:
            require(
                args[0] == -1 and args[2] in {2104, 2106, 2158} and not args[4],
                "observer_broker_error",
            )
        elif code == 253:
            require(self.orders.keys() == self.statuses.keys(), "observer_unpaired_order")
            self.end = True
        else:
            self._order(code, args, payload, message)

    @decimal_math
    def _order(self, code, args, payload, message):
        if code == 205:
            oid, contract, order, state = args
            require(
                order.account == self.scope.account
                and not (order.faGroup or order.faMethod or order.faPercentage)
                and not state.orderAllocations
                and not order.whatIf
                and all(
                    x in {"", self.scope.account}
                    for x in (
                        order.clearingAccount,
                        order.deltaNeutralClearingAccount,
                        order.customerAccount,
                    )
                ),
                "observer_order_account_or_allocation",
            )
            require(
                not (state.completedStatus or state.completedTime or state.rejectReason),
                "observer_terminal_or_rejected_order",
            )
            integer(contract.conId, 1)
            require(contract.symbol and order.orderId == oid, "observer_order_identity")
            cid, perm, parent = order.clientId, order.permId, order.parentId
            status, total = state.status, number(order.totalQuantity)
            filled = None
            if message.order.HasField("filledQuantity"):
                filled = number(message.order.filledQuantity)
                require(
                    filled == order.filledQuantity and filled < total, "observer_filled_conflict"
                )
            table, other = self.orders, self.statuses
        else:
            oid, status, filled, remaining, avg, perm, parent, last, cid, _, cap = args
            for price in (avg, last, cap):
                number(price, price=True, signed=True)
            filled = number(filled)
            require(filled or (avg == 0 and last == 0), "observer_fill_price_conflict")
            total = filled + number(remaining)
            require(remaining > 0, "observer_remaining")
            table, other = self.statuses, self.orders
        integer(cid)
        integer(oid)
        integer(parent)
        require(type(perm) is int and 0 < perm < 2**63 - 1, "observer_perm_id")
        require(status in _ACTIVE and total > 0, "observer_inactive_or_invalid")
        key = (cid, oid)
        require(self.identities.setdefault(perm, key) == key, "observer_perm_conflict")
        report = _OrderReport(perm, parent, status, total, filled, payload)
        require(
            key not in other or report.agrees_with(other[key]), "observer_order_status_conflict"
        )
        require(
            table.setdefault(key, report) == report,
            "observer_duplicate_conflict",
        )


class _Boundary(_WireBoundary):
    _signatures = {"startApi": (), QUERY: (), "disconnect": ()}
    _message_ids = {"startApi": 71, QUERY: 16}
    _frame_limit = 2

    def __init__(self, sdk, events, lease, *, config, activation, deadline_ns):
        super().__init__(
            sdk,
            events,
            lease,
            config=config,
            activation=activation,
            deadline_ns=deadline_ns,
            clock=monotonic_ns,
        )
        self.events = events
        self.cleanup_reasons: set[str] = set()
        self._cleanup_causes: list[Exception] | None = None
        events.boundary = self
        request_type = (
            inspect.signature(sdk.client.startApiProtoBuf)
            .parameters["startApiRequestProto"]
            .annotation
        )
        start = request_type(clientId=config.client_id).SerializeToString(deterministic=True)
        body = (271).to_bytes(4, "big") + start
        self.packets = {
            "api_hello": HELLO,
            "startApi": len(body).to_bytes(4, "big") + body,
            QUERY: bytes.fromhex("00000004 000000d8"),
        }

    def fail(self, code: str) -> None:
        super().fail(code)
        if self.closing and code != "observer_incomplete_close":
            # The aggregate refusal is emitted after the individual failures.
            self.cleanup_reasons.add(_CLEANUP_FAULTS.get(code, "OTHER"))

    def note_cleanup_exception(self, exc: Exception) -> None:
        causes = self._cleanup_causes
        if causes is not None:
            causes.append(exc)

    def reported_cleanup_exception(self, exc: BaseException) -> bool:
        # Only the same propagated exception has already been attributed. A new
        # SDK exception from the same disconnect call is an independent OTHER.
        causes = self._cleanup_causes
        return causes is not None and any(exc is cause for cause in causes)

    def _join_reader(self, timeout: float, *, only_if_alive: bool = False) -> bool:
        try:
            if only_if_alive and not self.reader.is_alive():
                return True
            self.reader.join(timeout=timeout)
            if not self.reader.is_alive():
                return True
        except Exception:
            pass
        self.fail("wire_reader_not_joined")
        return False

    def _fence_and_join(self) -> None:
        try:
            if self.connection is not None and not self.connection.fenced:
                self.connection.disconnect()
        except Exception:
            self.fail("wire_socket_close_failed")
        finally:
            if self.reader is not None:
                self.reader_joined = self._join_reader(0.2)
            if self.queue.pending() or (self.connection and self.connection.has_buffered_bytes):
                self.fail("wire_pending_ingress_at_close")

    def can_release_lease(self) -> bool:
        fenced = self.connection is None or self.connection.fenced
        if not fenced:
            self.cleanup_reasons.add("SOCKET_FENCE")
        try:
            stopped = self.reader is None or not self.reader.is_alive()
        except Exception:
            stopped = False
        if not stopped:
            self.cleanup_reasons.add("READER")
        return fenced and stopped

    def close(self) -> None:
        self.closing = True
        try:
            if self.connection is not None:
                # Let bounded recv return before closing its descriptor. A chunk
                # already acquired must still enter the trace or latch a fault.
                self.connection.stop_reading()
            if self.reader is not None:
                self._join_reader(0.10, only_if_alive=True)
        finally:
            self._closed = True
            self.queue.wake()
            self._active = "disconnect"
            try:
                _bound(self.sdk.client.disconnect)(self._client)
            except Exception as exc:
                if not self.reported_cleanup_exception(exc):
                    self.cleanup_reasons.add("OTHER")
            finally:
                self._active = None
                self._fence_and_join()

    def _connection_factory(self, host, port):
        require(
            self.connection is None and (host, port) == ("127.0.0.1", 7497), "observer_endpoint"
        )
        self.connection = _Connection(self, host, port)
        return self.connection

    def invoke_query_if_idle(self, check_stop: Callable[[], None]) -> bool:
        conn = self.connection
        # The reader can acquire bytes between queue.take() and this handoff.
        # Hold the same fence through dispatch so the send gate sees the same ingress.
        with conn._ordered_io(writing=True):
            check_stop()
            require(self.clock() < self.deadline, "observer_timeout")
            require(
                not self.violated and not self.closing and conn.isConnected(),
                "observer_transport_fault",
            )
            if not conn.ingress_drained():
                return False
            self.invoke(QUERY)
            return True

    def invoke(self, operation, args=()):
        if (
            args != ()
            or operation not in self._message_ids
            or (operation == QUERY and not self.events.ready)
        ):
            self._deny("observer_sdk_denied")
        super().invoke(operation, args)

    def _capture(self, message_id, payload, protobuf):
        if not (
            self.negotiated_version is not None
            and 219 <= self.negotiated_version <= 226
            and protobuf is True
            and self._active in self._message_ids
            and payload == self.packets[self._active][8:]
        ):
            self._deny("observer_sdk_payload")
        super()._capture(message_id, payload, protobuf)


def _observe(
    scope: ObserverScope,
    sdk: SDKBindings,
    activation,
    *,
    timeout_ns=5_000_000_000,
    check_stop: Callable[[], None] = lambda: None,
    private_original: dict | None = None,
):
    """Internal one-shot. Only the foreground launcher supplies a real activation."""
    require(type(scope) is ObserverScope and scope.endpoint == Endpoint(), "observer_scope")
    require(type(timeout_ns) is int and 0 < timeout_ns <= 5_000_000_000, "observer_timeout")
    events = _Callbacks(sdk, scope)
    lease = LocalClientLease(scope.client_id)
    b = None
    runtime_error = None
    try:
        deadline = monotonic_ns() + timeout_ns
        b = _Boundary(sdk, events, lease, config=scope, activation=activation, deadline_ns=deadline)
        runtime_failed = False
        try:
            check_stop()
            b.invoke("startApi")
            # All acquired bytes, including a fragment racing local close, must be accounted for.
            handshake = next(r for r in b.trace.records if r.direction == "inbound")
            # The handshake can be fragmented or coalesced with later ingress.
            prefix = b"".join(r.data for r in b.trace.records if r.direction == "inbound")[:4]
            consumed = 4 + int.from_bytes(prefix, "big")
            require(
                handshake.sequence > b.connection.writes["api_hello"].completed_record,
                "observer_early_handshake",
            )
            while not events.end:
                check_stop()
                require(monotonic_ns() < deadline, "observer_timeout")
                require(not b.violated, "observer_transport_fault")
                packet = b.queue.take()
                if packet is not None:
                    events.decode(packet)
                    consumed += 4 + len(packet.data)
                    require(monotonic_ns() < deadline, "observer_timeout")
                    continue
                if (
                    events.ready
                    and QUERY not in b.connection.writes
                    and b.invoke_query_if_idle(check_stop)
                ):
                    continue
                sleep(0.001)
        except Exception as exc:
            runtime_failed = True
            # Preserve a known primary refusal even if physical cleanup also fails.
            code = public_refusal_code(exc) if isinstance(exc, ObservationError) else None
            if events.first_refusal is None and code is not None:
                events.refusal(code)
            raise
        finally:
            check_failed_run = runtime_failed or events.first_refusal is not None
            b._cleanup_causes = []
            try:
                b.close()
            except Exception as exc:
                if not b.reported_cleanup_exception(exc):
                    b.cleanup_reasons.add("OTHER")
                raise events.cleanup_refusal() from None
            finally:
                b._cleanup_causes = None
            if check_failed_run and (
                b.cleanup_reasons
                or not b.closed
                or (b.reader and not b.reader_joined)
                or (b.connection and not events.closed)
            ):
                raise events.cleanup_refusal() from None
        if events.first_refusal is not None:
            if events.first_refusal.cleanup_failed:
                raise events.cleanup_refusal()
            raise events.first_refusal
        check_stop()
        ingress_accounted = consumed == sum(
            len(r.data) for r in b.trace.records if r.direction == "inbound"
        )
        if not (
            not b.cleanup_reasons
            and not b.violated
            and b.closed
            and b.reader_joined
            and events.closed
            and tuple(b.connection.writes) == ("api_hello", "startApi", QUERY)
            and ingress_accounted
        ):
            raise events.cleanup_refusal(residual=not ingress_accounted)
    except Exception as exc:
        runtime_error = exc
    finally:
        # Keep the process-local lease on an unconfirmed descriptor/worker fence.
        # The one-shot process exits on this fault. There is no reuse or reconnect.
        if b is None or b.can_release_lease():
            try:
                lease.close()
            except Exception:
                refusal = events.refusal("observer_incomplete_close", cleanup=True)
                refusal.cleanup_reasons.add("OTHER")
                raise refusal from None
        else:
            events.cleanup_refusal()
    # Finish the lease decision before selecting a refusal or publishing a count.
    if events.first_refusal is not None:
        raise events.first_refusal from None
    if runtime_error is not None:
        raise runtime_error
    result = {
        "OBSERVED_ACTIVE_ORDERS": len(events.orders),
        "ACCOUNT_WIDE_ORDER_COVERAGE": "UNVERIFIED",
        "coverage_limits": LIMITATIONS,
    }
    if private_original is not None:
        records = b.trace.records
        query_write = b.connection.writes[QUERY]
        end_record = events.last_packet.last_record
        private_original.update(
            schema="alphaforge-t0-wire-v1",
            provider="IBKR Paper TWS",
            account=scope.account,
            client_id=scope.client_id,
            sdk_source_sha256=SOURCE_HASH,
            server_version=b.negotiated_version,
            query=QUERY,
            clock="LOCAL_UTC_AND_MONOTONIC_NS",
            query_started_at=records[query_write.begin_record - 1].acquired_utc,
            query_completed_at=records[end_record - 1].acquired_utc,
            query_write_record=query_write.completed_record,
            query_end_record=end_record,
            OBSERVED_ACTIVE_ORDERS=result["OBSERVED_ACTIVE_ORDERS"],
            ACCOUNT_WIDE_ORDER_COVERAGE=result["ACCOUNT_WIDE_ORDER_COVERAGE"],
            wire=[asdict(record) | {"data": record.data.hex()} for record in records],
        )
    return result
