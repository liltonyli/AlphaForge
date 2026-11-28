"""Single-request Paper TWS observation using the existing bounded SDK transport."""

import inspect
import re
from dataclasses import dataclass, field
from time import monotonic_ns, sleep

from alphaforge.backtesting.models import decimal_math
from alphaforge.ibkr.bootstrap import PAIRS, ProtobufEvidence, bootstrap_fields, bootstrap_types
from alphaforge.ibkr.live_quote_probe import Endpoint
from alphaforge.ibkr.observations import integer, number, require
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.wire import SDKBindings, _WireBoundary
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
                    and (
                        stage != 2
                        or (
                            b.events.ready
                            and b.events.last_packet is self.last_packet
                            and not self.has_buffered_bytes
                            and not b.queue.pending()
                        )
                    ),
                    "observer_wire_frame",
                )
                return super().sendMsg(packet)
        except BaseException:
            b.fail("observer_wire_rejected")
            raise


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

    @property
    def ready(self):
        return self.ack and self.accounts and self.next_id is not None

    def connectAck(self):
        require(self.boundary.connecting and not self.ack, "observer_connect_ack")
        self.ack = True

    def connectionClosed(self):
        require(self.boundary.closing and not self.closed, "observer_unexpected_close")
        self.closed = True

    def __getattr__(self, name):
        def receive(*args):
            if not self.expected or self.expected[0] != name or not self.boundary._decoding:
                self.boundary._deny("observer_unexpected_callback")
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
        self._record(code, args, payload)
        self.last_packet = packet

    def _record(self, code, args, payload):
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
            self._order(code, args, payload)

    @decimal_math
    def _order(self, code, args, payload):
        if code == 205:
            oid, contract, order, state = args
            require(
                order.account == self.scope.account
                and not order.faGroup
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
            integer(contract.conId, 1)
            require(contract.symbol and order.orderId == oid, "observer_order_identity")
            cid, perm, parent = order.clientId, order.permId, order.parentId
            status, total = state.status, number(order.totalQuantity)
            table, other = self.orders, self.statuses
        else:
            oid, status, filled, remaining, avg, perm, parent, last, cid, _, cap = args
            for price in (avg, last, cap):
                number(price, price=True, signed=True)
            total = number(filled) + number(remaining)
            require(remaining > 0, "observer_remaining")
            table, other = self.statuses, self.orders
        integer(cid)
        integer(oid)
        integer(parent)
        require(type(perm) is int and 0 < perm < 2**63 - 1, "observer_perm_id")
        require(status in _ACTIVE and total > 0, "observer_inactive_or_invalid")
        key = (cid, oid)
        require(self.identities.setdefault(perm, key) == key, "observer_perm_conflict")
        facts = (perm, parent, status, total)
        require(key not in other or other[key][0] == facts, "observer_order_status_conflict")
        require(
            table.setdefault(key, (facts, payload)) == (facts, payload),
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

    def _connection_factory(self, host, port):
        require(
            self.connection is None and (host, port) == ("127.0.0.1", 7497), "observer_endpoint"
        )
        self.connection = _Connection(self, host, port)
        return self.connection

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


def _observe(scope: ObserverScope, sdk: SDKBindings, activation, *, timeout_ns=5_000_000_000):
    """Internal one-shot. Only the foreground launcher supplies a real activation."""
    require(type(scope) is ObserverScope and scope.endpoint == Endpoint(), "observer_scope")
    require(type(timeout_ns) is int and 0 < timeout_ns <= 5_000_000_000, "observer_timeout")
    events = _Callbacks(sdk, scope)
    lease = LocalClientLease(scope.client_id)
    b = None
    try:
        deadline = monotonic_ns() + timeout_ns
        b = _Boundary(sdk, events, lease, config=scope, activation=activation, deadline_ns=deadline)
        try:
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
                require(monotonic_ns() < deadline, "observer_timeout")
                require(not b.violated, "observer_transport_fault")
                packet = b.queue.take()
                if packet is not None:
                    events.decode(packet)
                    consumed += 4 + len(packet.data)
                    require(monotonic_ns() < deadline, "observer_timeout")
                elif events.ready and QUERY not in b.connection.writes:
                    b.invoke(QUERY)
                else:
                    sleep(0.001)
        finally:
            b.close()
        require(
            not b.violated
            and b.closed
            and b.reader_joined
            and events.closed
            and tuple(b.connection.writes) == ("api_hello", "startApi", QUERY)
            and consumed == sum(len(r.data) for r in b.trace.records if r.direction == "inbound"),
            "observer_incomplete_close",
        )
        return {
            "OBSERVED_ACTIVE_ORDERS": len(events.orders),
            "ACCOUNT_WIDE_ORDER_COVERAGE": "UNVERIFIED",
            "coverage_limits": LIMITATIONS,
        }
    finally:
        # Keep the process-local lease on an unconfirmed descriptor/worker fence.
        # The one-shot process exits on this fault. There is no reuse or reconnect.
        if b is None or (
            (b.connection is None or b.connection.fenced)
            and (b.reader is None or not b.reader.is_alive())
        ):
            lease.close()
