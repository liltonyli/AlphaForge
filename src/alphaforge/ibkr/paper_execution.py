"""Owner-reviewed reusable SPY sessions with separate Paper and synthetic transports."""

import secrets
import socket
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock
from time import monotonic_ns, sleep

from alphaforge.backtesting.models import OrderRequest, Side, decimal_math
from alphaforge.ibkr import observations
from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.bootstrap import bootstrap_fields
from alphaforge.ibkr.live_quote_probe import source_digest
from alphaforge.ibkr.observations import require
from alphaforge.ibkr.paper_buy import OwnerApproval, QuoteObservation, RuntimeBinding, digest
from alphaforge.ibkr.paper_buy_financial import (
    FUNCTIONAL_PREMISES,
    FUNCTIONAL_PROFILE,
    PaperPremises,
    assess_paper_cash,
)
from alphaforge.ibkr.paper_buy_runtime import (
    _CaptureSession,
    _Config,
    _persist_order_native,
    _pump,
    _sdk_limit_order,
    _wait,
)
from alphaforge.ibkr.paper_execution_classic import check_classic_packet
from alphaforge.ibkr.paper_execution_register import (
    ATTEMPT,
    CAP,
    OPERATIONAL,
    PROFILE,
    _confirm,
    _open,
    _sync,
)
from alphaforge.ibkr.paper_functional_acceptance import require_rth, rth_close
from alphaforge.ibkr.paper_sell import SellSlot, Snapshot, _order_write, assess_sell_inventory
from alphaforge.ibkr.paper_sell_callbacks import _stock
from alphaforge.ibkr.paper_sell_runtime import (
    _SellActivation,
    _SellBoundary,
    _SellCapture,
    _sources,
    _spy,
)
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.ibkr.synthetic_peer import FakeSocket
from alphaforge.paper.dispatch_control import DispatchControl
from alphaforge.paper.models import OrderIntent, PaperLimits, Quote
from alphaforge.paper.risk import check_projection
from alphaforge.paper.storage import StateStore, preserving_failure, release_after

SOURCE_ROOT = Path(__file__).resolve().parents[3]
OBSERVE_NS = 10_000_000_000
_NATIVE_DECIMALS = {
    "orderStatusProtoBuf": ("filled", "remaining"),
    "positionProtoBuf": ("position",),
    "openOrderProtoBuf": ("order.totalQuantity", "order.filledQuantity"),
    "executionDetailsProtoBuf": ("execution.shares", "execution.cumQty"),
    "contractDataProtoBuf": ("contractDetails.minTick",),
}
PREMISES = (
    "Synthetic Paper Functional Acceptance; settlement and financing NOT_VERIFIED.",
    "I reviewed all retained cash, fees and share claims. All other obligations are accounted for.",
    "I checked the account, current holdings, orders and exclusive single-client custody.",
    "A rollback of local history or activity on another client can hide an order.",
    "Approval applies only to this one SPY LMT DAY order in the displayed direction.",
)


class SessionStop:
    """One-use Stop handle shared with each physical write of this session."""

    def __init__(self):
        self.interrupted = False
        self.requested = False
        self.control = DispatchControl()
        self.lock = Lock()

    def stop(self):
        self.requested = True
        self.control.fence()
        with self.lock:
            pass


class _Attempt(SellSlot):
    @decimal_math
    def __init__(self, folder, book, binding, stop):
        self._initialize_fences()
        self.control, self.write_lock = stop.control, stop.lock
        claim = book.state["active"]
        self.state = self._claimed_state(claim["fee_budget"]) | {
            "reserved_shares": claim["share_hold"],
            "reserved_cash": claim["cash_hold"] - claim["fee_budget"],
        }
        self.store = StateStore(folder / ATTEMPT, create=True, execution=True, timeout=0.1)
        try:
            self.store.initialize(
                dict(profile=book.profile, claim=claim, binding=asdict(binding)), self.state
            )
            _sync(folder)
        except BaseException:
            with suppress(BaseException):
                self.store.close()
            raise
        self.archive_resources = ExitStack()
        self.capture = None
        self.diagnostics_open = True
        self.failure_observed = False
        self.failure_stage = "connection_consent"

    def commit(self, kind, event, **changes):
        with self.store.attempt_access():
            if event.get("event") not in {"primary_failure", "cleanup_failure"}:
                return super().commit(kind, event, **changes)
            # Notes have no state transition. A conclusively unchanged revision can
            # still accept mandatory close evidence. Any ambiguity fences the store.
            require(
                self.diagnostics_open
                and not self.storage_fenced
                and not changes
                and kind == "BROKER",
                "attempt_diagnostics_closed",
            )
            try:
                recorded = self.store.append_note(event, self.state)
            except BaseException:
                self.diagnostics_open = False
                self.storage_fenced = True
                raise
            if not recorded:
                self.diagnostics_open = False
                raise OSError("attempt_note_not_recorded")

    def seal(self):
        with self.store.attempt_access():
            self.diagnostics_open = False
            require(not self.storage_fenced, "sell_uncertain_commit")
            try:
                self.store.seal(self.state)
            except BaseException:
                self.storage_fenced = True
                raise

    def handoff_archive(self, book, event):
        from alphaforge.ibkr.paper_archive import IMAGE_LIMIT

        with self.store.attempt_access():
            try:
                require(
                    not self.storage_fenced and not self.diagnostics_open, "sell_uncertain_commit"
                )
                _sync(self.store.path.parent)
                attempt = self.store.sealed_image(self.state, maximum=IMAGE_LIMIT)
                native = self.native_writer.sealed_image(IMAGE_LIMIT)
                self.archive_resources.close()
                declaration = book.declaration_bytes(event["session"], completed=True)
                book.publish_snapshot(event, attempt, native, declaration)
            except BaseException:
                self.storage_fenced = True
                raise

    def close(self):
        def close_store():
            with self.store.attempt_access():
                self.diagnostics_open = False
                self.store.close()

        try:
            with release_after(close_store), release_after(self.archive_resources.close):
                self.stop()
        except BaseException:
            self.storage_fenced = True
            raise

    def record_evidence(self, evidence, *, status="UNKNOWN", broker_acknowledged=False):
        if status in {"FILLED_FEES_PENDING", "FILLED_OBSERVED"}:
            status_row = self.capture.last_status
            if not status_row or status_row[1:4] != ("Filled", Decimal(1), Decimal(0)):
                status = "EXECUTIONS_OBSERVED_STATUS_PENDING"
        super().record_evidence(evidence, status=status, broker_acknowledged=broker_acknowledged)


class _HistoryFence:
    """Bind reusable-session broker callbacks to this order and its register history."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.echo_fills = set()
        self.last_reported_fill = Decimal(0)
        self.pending_proto_size = None

    def receive(self, name, args, kwargs):
        if name.endswith("ProtoBuf"):
            # The SDK projection collapses repeated singular fields. Compare
            # sizes while allowing valid alternative orderings of wire fields.
            require(
                len(args) == 1 and not kwargs and args[0].ByteSize() == self.pending_proto_size,
                "ambiguous_native_packet",
            )
            self.pending_proto_size = None
            self._check_native_decimals(name, args[0])
        super().receive(name, args, kwargs)

    @decimal_math
    def _check_native_decimals(self, name, message):
        # The pinned decoder can normalize malformed decimal strings (and
        # converts minTick to a float). Validate the original financial fields.
        for path in _NATIVE_DECIMALS.get(name, ()):
            parent, _, key = path.rpartition(".")
            container = getattr(message, parent) if parent else message
            if container.HasField(key):
                raw = getattr(container, key)
                require(raw.isascii(), "invalid_native_decimal")
                value = observations.number(raw, signed=True)
                if key == "minTick":
                    require(value > 0 and self.proposal.limit % value == 0, "buy_limit_tick")

    def _order_status(self, args, *, sell):
        _SellCapture._order_status(self, args, sell=sell)
        require(args[2] >= self.last_reported_fill, "order_echo_fill_regression")
        self.last_reported_fill = args[2]

    def execution_conflict(self, report):
        if self.echo_fills:
            snapshot = None if report.native is None else report.native.observation.snapshot
            if snapshot is None or self.echo_fills - {x.cumQty for x in snapshot.executions}:
                return True
        return _SellCapture.execution_conflict(self, report)

    def _native_identity(self, order_id, client_id, perm_id):
        require(perm_id not in self.used_perms, "native_perm_id_reused")
        super()._native_identity(order_id, client_id, perm_id)

    def _project(self, name, args):
        if name == "accountSummary":
            # The SDK preserves summary strings for both classic and protobuf replies.
            require(args[3].isascii(), "invalid_native_decimal")
            observations.number(args[3])
        if name == "openOrder" and self.sent:
            self._check_order_echo()
        if name == "execDetails":
            require(args[2].execId not in self.used_execs, "native_exec_id_reused")
        super()._project(name, args)

    def _check_order_echo(self):
        from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
        from ibapi.protobuf.PlaceOrderRequest_pb2 import PlaceOrderRequest

        # A conventional echo must account for every order field. The pinned SDK
        # drops some fields while projecting to Order (including transmit).
        # The separately supported omitted-field SELL echo has a whole-message check.
        require(self.postsend_payload is not None, "unverified_order_echo")
        echo = OpenOrder.FromString(self.postsend_payload)
        require(
            {field.name for field, _ in echo.ListFields()}
            == {"orderId", "contract", "order", "orderState"}
            and {field.name for field, _ in echo.orderState.ListFields()} == {"status"},
            "unverified_order_echo_state",
        )
        if echo.order.HasField("filledQuantity"):
            filled = observations.number(echo.order.filledQuantity)
            require(
                self.last_reported_fill <= filled <= 1
                and (filled == 1) == (echo.orderState.status == "Filled"),
                "order_echo_filled_quantity",
            )
            self.last_reported_fill = filled
            if filled:
                self.echo_fills.add(filled)
        if getattr(self, "expected_echo", None) is not None:
            return  # _SellCapture compares the entire supported omitted-field projection.
        expected = PlaceOrderRequest.FromString(self.approved_payload)
        # A returned SPY contract can add the stock's class, local symbol and
        # zero strike. All routing and other fields must agree with the proposal.
        for field, value in (("tradingClass", "SPY"), ("localSymbol", "SPY"), ("strike", 0.0)):
            if echo.contract.HasField(field):
                setattr(expected.contract, field, value)
        require(echo.contract == expected.contract, "order_echo_contract_changed")
        expected.order.permId = echo.order.permId
        if echo.order.HasField("filledQuantity"):
            expected.order.filledQuantity = echo.order.filledQuantity
        require(echo.order == expected.order, "order_echo_terms_changed")


class _RegisteredSellCapture(_HistoryFence, _SellCapture):
    pass


class _BuyCapture(_HistoryFence, _CaptureSession):
    _status = _SellCapture._status

    def execution_conflict(self, report):
        if self.position_after_buy and report.observed_quantity != 1:
            return True
        return super().execution_conflict(report)

    def __init__(self, sdk, p):
        super().__init__(sdk, p, financial_profile=FUNCTIONAL_PROFILE)
        self.last_status = None
        self.status_fills = {}

        self.flat_snapshot = False
        self.position_after_buy = False
        self.postsend_payload = None

    def _bootstrap_fields(self, name, source, cls):
        if name == "positionProtoBuf":
            return bootstrap_fields(
                name,
                source,
                cls,
                verify_missing_position_primary=lambda msg: _stock(msg.contract, "ARCA"),
            )
        return super()._bootstrap_fields(name, source, cls)

    def _project(self, name, args):
        if name == "position":
            account, contract, quantity, cost = args
            _spy(contract)
            cost = Decimal(str(cost))
            require(
                self.message_id == 261
                and account == self.proposal.account
                and contract.primaryExchange in ("", "ARCA")
                and contract.exchange in ("SMART", "ARCA")
                and cost.is_finite()
                and type(quantity) is Decimal,
                "buy_position_scope",
            )
            if self.sent:
                require(
                    self.postsend_payload is not None and quantity == 1 and cost > 0,
                    "buy_position_after_send",
                )
                # A position advisory is never a fill. Archive still requires independent
                # executions, consistent Filled status, fees and a complete outgoing frame.
                self.position_after_buy = True
            else:
                require(
                    "positions" not in self.ends
                    and not self.flat_snapshot
                    and quantity == cost == 0,
                    "buy_existing_position",
                )
                self.flat_snapshot = True
            return
        if name == "orderStatus":
            return self._order_status(args, sell=False)
        if name == "openOrder" and self.sent:
            require(
                args[2].orderRef == self.proposal.key and args[2].parentId == 0, "buy_reference"
            )
            _spy(args[1])
            require(args[3].status in observations.STATUSES, "buy_unknown_status")
            if self.statuses:
                observations._progress(self.statuses[-1], args[3].status)
        if name == "execDetails":
            _spy(args[1])
            require(
                args[0] == -1
                and args[2].orderRef == self.proposal.key
                and not args[2].pendingPriceRevision,
                "buy_execution_reference",
            )
        super()._project(name, args)


class _RegisteredBoundary(_SellBoundary):
    def decode(self, packet):
        code, payload = self._message(packet)
        self.capture.pending_proto_size = len(payload) if code > 200 else None
        try:
            super().decode(packet)
            require(self.capture.pending_proto_size is None, "missing_native_projection")
            if code <= 200:
                check_classic_packet(
                    code,
                    self.sdk.comm.read_fields(payload),
                    self._client.decoder.msgId2handleInfo[code],
                    self.negotiated_version,
                    self.capture.proposal.limit,
                )
        finally:
            self.capture.pending_proto_size = None


class _OfflineBoundary(_RegisteredBoundary):
    def close(self):
        super().close()
        peer = self.connection._socket
        if peer is not None:
            with peer.condition:
                if peer.inbound:
                    self.fail("synthetic_unread_input_at_close")

    def socket_pending(self):
        peer = self.connection._socket
        with peer.condition:
            return bool(peer.inbound or peer.closed)


@decimal_math
def _risk(book, p, capture, side, accepted_at, *, cash_observation=None):
    retained = book.state["retained"]
    now = datetime.now(UTC)
    require(capture.ready() and not capture.open_orders, "incomplete_or_open_orders")
    quote = QuoteObservation(
        p.contract.con_id,
        capture.prices[1],
        capture.prices[2],
        capture.started_at,
        capture.source_hash(),
    )
    if side is Side.SELL:
        require(capture.positions == [Decimal(1)], "one_share_required")
        snap = Snapshot(
            capture.accounts,
            p.client_id,
            p.session,
            capture.positions[0],
            (),
            capture.summaries["AvailableFunds"],
            quote.bid,
            quote.ask,
            capture.started_at,
            quote.observed_at,
            quote.source_sha256,
        )
        return assess_sell_inventory(
            p, snap, Decimal(book.header["opening_share_holds"]), now, retained
        )
    quote.validate(p, now)
    assessment = assess_paper_cash(
        p,
        capture.financial() if cash_observation is None else cash_observation,
        PaperPremises(p.account, p.session, accepted_at, FUNCTIONAL_PREMISES, Decimal(0)),
        retained_reservations=retained,
        now=datetime.now(UTC),
        profile=FUNCTIONAL_PROFILE,
    )
    capacity = assessment.observed_capacity - retained
    check_projection(
        OrderIntent(OrderRequest("SPY", side, 1), p.limit, p.fee_budget),
        PaperLimits(CAP, CAP, CAP, ("SPY",), timedelta(seconds=30)),
        positions=(),
        quotations=(Quote("SPY", quote.ask, quote.observed_at),),
        pending=(),
        buying_power=capacity,
        equity=capacity,
    )
    return asdict(assessment)


def _encoded_order(sdk, args):
    encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
    return encode(*args).SerializeToString()


def _admit_sources(boundary, capture, until_ns, check_time, assess, commit):
    """Build and commit one snapshot after validating all ingress under ordered I/O."""
    while True:
        with boundary.connection._ordered_io(writing=True, until_ns=until_ns):
            while True:
                require(monotonic_ns() < until_ns, "paper_admission_expired")
                check_time()
                if not _pump(boundary, capture):
                    break
            if boundary.ingress_clear(defer_pending=True):
                snapshot = assess()
                check_time()
                if boundary.ingress_clear(defer_pending=True):
                    commit(snapshot[0])
                    check_time()
                    boundary.ingress_clear()
                    require(monotonic_ns() < until_ns, "paper_admission_expired")
                    return snapshot
        # Never wait on the queue with the writer fence held. Faults that do
        # not publish packets (e.g. EOF) are observed at the bounded health check.
        left = until_ns - monotonic_ns()
        require(left > 0, "paper_admission_expired")
        boundary.queue.wait_for_packet(min(0.05, left / 1_000_000_000))


@contextmanager
def _attempt_scope(slot, operational):
    """An initialized attempt can report failures even before it owns a reader."""
    try:
        yield slot
    except BaseException as exc:
        if operational and slot.diagnostics_open and not slot.failure_observed:
            with suppress(BaseException):
                _primary_failure(slot, slot.failure_stage, None, exc)
        # Closing an already failed attempt must not replace its first exception.
        with suppress(BaseException):
            slot.close()
        raise
    else:
        slot.close()


def _failure_event(stage, boundary, exc, transport_reason=None):
    # Only fixed codes and primitive health fields may enter the private attempt.
    codes = {
        "paper_admission_expired",
        "sell_ingress_changed",
        "sell_socket_exceptional",
        "incomplete_or_open_orders",
        "paper_order_binding_changed",
        "paper_session_fenced",
        "buy_next_id",
        "buy_summary",
        "pilot_native_funds_changed",
        "buy_existing_position",
        "buy_quote_stale",
        "pilot_expired_or_clock_disagreement",
        "paper_order_id_reused",
        "sell_unrecognized_packet",
        "buy_session_fault",
        "pilot_approved_inputs_changed",
    }
    kind = type(exc)
    reason = exc.args[0] if kind is observations.ObservationError and len(exc.args) == 1 else None
    event = dict(
        event="primary_failure",
        schema=1,
        stage=stage,
        monotonic_ns=monotonic_ns(),
        exception_type=kind.__name__
        if kind
        in (
            observations.ObservationError,
            ValueError,
            TimeoutError,
            KeyboardInterrupt,
            ConnectionError,
            ConnectionRefusedError,
            ConnectionResetError,
            BrokenPipeError,
            OSError,
        )
        else "OTHER",
        reason=reason
        if type(reason) is str and reason in codes
        else transport_reason or "UNCLASSIFIED",
    )
    if boundary is not None:
        conn = boundary.connection
        residual = boundary.queue.residual()
        event.update(
            buffered=conn.has_buffered_bytes if conn else None,
            identity_match=(boundary.last_decoded is conn.last_packet) if conn else None,
            queued=residual["queued_packets"],
            waiting=residual["waiting_packets"],
            connected=bool(conn and conn.isConnected()),
            reader_alive=bool(boundary.reader and boundary.reader.is_alive()),
        )
    return event


def _primary_failure(slot, stage, boundary, exc):
    slot.commit("BROKER", _failure_event(stage, boundary, exc))


def _acquire(boundary, capture, sdk, side, deadline):
    boundary.invoke("startApi")
    require(boundary.negotiated_version == 226, "paper_server_version")
    _wait(boundary, capture, lambda: capture.accounts and capture.next_id, deadline)
    p = capture.proposal
    args = (capture.next_id, *_sdk_limit_order(p, capture.next_id, side.name))
    payload = _encoded_order(sdk, args)
    boundary.invoke("reqAccountSummary", (9001, "All", ",".join(capture.tags)))
    boundary.invoke("reqPositions")
    boundary.invoke("reqAllOpenOrders")
    boundary.invoke("reqContractDetails", (9002, args[1]))
    boundary.invoke("reqMktData", (9003, args[1], "", False, False, []))
    acquisition_end = min(deadline, monotonic_ns() + 15_000_000_000)
    _wait(boundary, capture, capture.ready, acquisition_end)
    boundary.invoke("cancelMktData", (9003,))
    boundary.invoke("cancelAccountSummary", (9001,))
    return args, payload, acquisition_end


def run_order(
    root: Path,
    sdk,
    terminal: OperatorTerminal,
    peer: FakeSocket,
    *,
    account: str,
    client_id: int,
    side: Side,
    limit: Decimal,
    fee_budget: Decimal,
    source_sha256: str,
    stop: SessionStop,
) -> dict:
    """One foreground lifecycle. No socket factory, real endpoint or reconnect path."""
    require(
        type(peer) is FakeSocket and not peer.frames and not peer.closed, "fresh_synthetic_peer"
    )
    with _open(root, account, client_id, sdk=sdk) as book:
        return _run_session(book, sdk, terminal, peer, side, limit, fee_budget, source_sha256, stop)


def run_operational_order(
    terminal: OperatorTerminal,
    *,
    side: Side,
    limit: Decimal,
    fee_budget: Decimal,
    source_sha256: str,
    stop: SessionStop,
    packet: Path | None = None,
) -> dict:
    """One foreground Paper connection and order, with separately staged official SDK."""
    from alphaforge.ibkr.paper_buy_workflow import default_sdk_source
    from alphaforge.ibkr.paper_operational import _open_operational, require_cutoff_packet
    from alphaforge.ibkr.sdk_source import stage_sdk

    require_cutoff_packet(packet)
    require(side is Side.BUY, "pilot_exact_buy_required")
    OperatorTerminal.require_foreground(terminal)
    with (
        preserving_failure(stage_sdk(default_sdk_source())) as sdk,
        preserving_failure(_open_operational(sdk, source_sha256, packet=packet)) as book,
    ):
        return _run_session(book, sdk, terminal, None, side, limit, fee_budget, source_sha256, stop)


class _PaperActivation:
    """One loopback socket for a confirmed operational claim. No factory injection."""

    def __init__(self, check, guard, book, slot=None):
        self.check, self.authorized_io, self.book, self.slot = check, guard, book, slot
        self.opened = False

    def open_socket(self):
        from alphaforge.ibkr.paper_operational import _OperationalRegister

        require(
            type(self.book) is _OperationalRegister
            and type(self.slot) is _Attempt
            and self.book.connection_consent is self.slot
            and not self.opened,
            "pilot_connection_consent_required",
        )
        self.opened = True
        self.book.connection_consent = None
        self.book.check_custody()
        self.book.check_cutoff()
        self.slot.store.assert_revision()
        require(self.book.state["active"]["phase"] == "CLAIMED", "paper_socket_spent")
        self.check()
        return socket.socket(socket.AF_INET, socket.SOCK_STREAM)


class _PaperBoundary(_RegisteredBoundary):
    freeze_on_short_order = True

    def _connection_factory(self, host, port):
        require((host, port) == ("127.0.0.1", 7497), "paper_endpoint")
        return super()._connection_factory(host, port)


@contextmanager
def _execution_lease(client_id, transport_released):
    lease = LocalClientLease(client_id).__enter__()

    def release():
        # An unconfirmed transport retains its flock until process exit.
        require(transport_released(), "paper_transport_not_released")
        lease.close()

    with release_after(release):
        yield lease


def _run_session(book, sdk, terminal, peer, side, limit, fee_budget, source_sha256, stop):
    from alphaforge.ibkr.paper_operational import (
        _cutoff_review,
        _OperationalRegister,
        require_cutoff_packet,
    )

    operational = type(book) is _OperationalRegister and book.profile == OPERATIONAL
    if operational:
        require_cutoff_packet(getattr(book, "packet", None))
        require(side is Side.BUY, "pilot_exact_buy_required")
    require(
        (operational and peer is None) or (book.profile == PROFILE and type(peer) is FakeSocket),
        "transport_profile_mismatch",
    )
    require(type(stop) is SessionStop and stop.control.status == (0, True, 0, False), "fresh_stop")
    require(type(terminal) is OperatorTerminal, "owner_tty_required")
    require_rth(datetime.now(UTC))

    def check_source():
        require(source_digest(SOURCE_ROOT) == source_sha256, "paper_source_changed")

    check_source()
    account, client_id = book.header["account"], book.header["client_id"]
    boundary = None
    with _execution_lease(
        client_id, lambda: boundary is None or boundary.resources_released
    ) as lease:
        if operational:
            folder, p = book.claim(side, limit, fee_budget, terminal)
        else:
            folder, p = book.claim(side, limit, fee_budget)
        binding = RuntimeBinding(
            account,
            client_id,
            p.session,
            lease.epoch,
            source_sha256,
            book.header["deployment_sha256"]
            if operational
            else digest((str(SOURCE_ROOT), source_sha256)),
            "PAPER",
        )
        binding.validate(p)
        with _attempt_scope(_Attempt(folder, book, binding, stop), operational) as slot:
            consent = dict(
                profile=book.profile,
                binding=asdict(binding),
                side=side.name,
                proposal=p.content(),
                retained_cash=book.state["retained"],
                retained_shares=book.header["opening_share_holds"],
                premises=(
                    (
                        "Paper Functional Acceptance only. I verified the personal Paper TWS "
                        "login, exact account, client, port 7497 and approved API write access.",
                        *book.header["custody"],
                        *PREMISES[1:],
                    )
                    if operational
                    else PREMISES
                ),
                financial_premises=FUNCTIONAL_PREMISES if side is Side.BUY else (),
            )
            if operational:
                consent.update(
                    endpoint=("127.0.0.1", 7497),
                    historical_holds=book.header["historical_holds"],
                    current_claim=book.state["active"],
                    cutoff=_cutoff_review(book.cutoff),
                    register_head=book.claim_head,
                )
                accepted_at = book.confirm_connection(slot, terminal, consent)
                require(slot.last[0] == accepted_at, "sell_clock")
                cash_end_ns = slot.last[1] + 60_000_000_000
            else:
                _confirm(
                    terminal, consent, "CONNECT SYNTHETIC PAPER", monotonic_ns() + 60_000_000_000
                )
                accepted_at = slot.now()
                slot.commit("START", {"consent": consent, "at": accepted_at})
            slot.failure_stage = "session_setup"
            check_source()
            capture = _BuyCapture(sdk, p) if side is Side.BUY else _RegisteredSellCapture(sdk, p)
            history = book.state["history"]
            capture.used_perms = {record["perm_id"] for record in history if "perm_id" in record}
            capture.used_execs = {eid for record in history for eid in record.get("exec_ids", ())}
            capture.used_perms.update(book.header.get("legacy_perm_ids", ()))
            capture.used_execs.update(book.header.get("legacy_exec_ids", ()))
            slot.capture = capture
            deadline = monotonic_ns() + 55_000_000_000
            review = None

            def check():
                lease.check()
                if operational:
                    OperatorTerminal.require_foreground(terminal)
                    require_rth(datetime.now(UTC))
                require(
                    not stop.interrupted
                    and not slot.storage_fenced
                    and not slot.control.status[3]
                    and not capture.failed
                    and monotonic_ns() < deadline,
                    "paper_session_fenced",
                )

            def final_check():
                check_source()
                if operational:
                    book.check_custody()
                    book.check_review_head(review)
                    cutoff = book.check_cutoff()
                    cutoff.check_snapshot(
                        capture.summaries, len(capture.positions), len(capture.open_orders)
                    )
                    require(
                        review["cutoff"] == _cutoff_review(cutoff)
                        and review["proposal"] == p.content()
                        and review["order_payload_hex"] == boundary.order_payload.hex()
                        and review["order_id"] == capture.next_id
                        and (review["bid"], review["ask"]) == (capture.prices[1], capture.prices[2])
                        and review["explicit_flat_spy_row"] is capture.flat_snapshot
                        and cutoff.latest <= cash_observation.started_at
                        and capture.source_hash() == cash_observation.source_sha256
                        and review["risk"]
                        == _risk(
                            book, p, capture, side, accepted_at, cash_observation=cash_observation
                        ),
                        "pilot_approved_inputs_changed",
                    )
                book.check_archives()
                book.store.assert_revision()
                check()
                slot.check(review)
                boundary.ingress_clear()
                if operational:
                    cutoff.check_fresh()

            @contextmanager
            def guard():
                if boundary is not None and boundary._active == "placeOrder":
                    with slot.physical_write(final_check):
                        yield
                elif operational:
                    with slot.write_lock:
                        check()
                        yield
                else:
                    check()
                    yield

            if operational:
                activation = _PaperActivation(check, guard, book, slot)
                boundary_type = _PaperBoundary
            else:
                activation = _SellActivation(check, guard)
                activation.test_factory = lambda: peer
                boundary_type = _OfflineBoundary
            boundary = boundary_type(
                sdk,
                capture.wrapper(),
                lease,
                config=_Config(account, client_id),
                activation=activation,
                deadline_ns=deadline,
                clock=monotonic_ns,
            )
            boundary.slot, boundary.capture = slot, capture
            if operational:
                failure_lock = Lock()
                first_exc = first_event = None

                def latch_failure(exc, reason=None):
                    nonlocal first_exc, first_event
                    with failure_lock:
                        if first_exc is None:
                            first_exc = exc
                            with suppress(BaseException):
                                first_event = _failure_event(stage, boundary, exc, reason)
                        return first_exc

                def persist_failure():
                    # Called by the session owner only, outside ordered I/O.
                    if not slot.failure_observed and first_exc is not None:
                        slot.failure_observed = True
                        if first_event is not None:
                            with suppress(BaseException):
                                slot.commit("BROKER", first_event)

                boundary.latch_transport_failure = latch_failure
                boundary.persist_transport_failure = persist_failure
            finished = False

            closed_sources = None

            def record_close():
                nonlocal closed_sources
                closed_sources = _sources(capture, boundary)
                conn = boundary.connection
                slot.commit(
                    "BROKER",
                    {
                        "event": "closed",
                        "finished": finished,
                        "socket_fenced": conn.fenced if conn and conn._socket is not None else None,
                        "reader_joined": boundary.reader_joined
                        if boundary.reader is not None
                        else None,
                        **closed_sources,
                        "problems": tuple(sorted(boundary.problems)),
                    },
                )

            def close_transport():
                nonlocal finished
                boundary.close()
                require(
                    boundary.closed and boundary.resources_released, "paper_transport_not_released"
                )
                finished = finished and not boundary.problems

            def preserve_interruption():
                if capture.sent and not finished:
                    _persist_order_native(
                        folder,
                        slot,
                        capture,
                        binding,
                        sdk,
                        side,
                        synthetic=not operational,
                        problems=(*sorted(boundary.problems), "interrupted"),
                    )

            primary = None
            stage = "acquisition"
            try:
                args, payload, acquisition_end = _acquire(boundary, capture, sdk, side, deadline)
                stage = "pre_admission"
                if operational:
                    expires = min(
                        capture.started_at + timedelta(seconds=30),
                        rth_close(slot.now()),
                        book.cutoff.expires_at,
                    )
                    cash_expires = accepted_at + timedelta(seconds=60)
                    wait_expires = min(expires, cash_expires)
                    cutoff_lifetime = book.cutoff.expires_at - book.cutoff.earliest
                    until_ns = min(
                        acquisition_end,
                        cash_end_ns,
                        capture.started_ns + 30_000_000_000,
                        book.cutoff.earliest_ns
                        + cutoff_lifetime // timedelta(microseconds=1) * 1000,
                        monotonic_ns()
                        + (wait_expires - slot.now()) // timedelta(microseconds=1) * 1000,
                    )

                    def check_time():
                        check()
                        book.cutoff.check_fresh()
                        require(
                            not capture.positions and not capture.open_orders,
                            "incomplete_or_open_orders",
                        )
                        require(
                            slot.now() < wait_expires and monotonic_ns() < until_ns,
                            "paper_admission_expired",
                        )

                def assess():
                    if operational:
                        expected = (
                            capture.next_id,
                            *_sdk_limit_order(p, capture.next_id, side.name),
                        )
                        require(
                            args[0] == capture.next_id
                            and capture.ready()
                            and payload
                            == _encoded_order(sdk, args)
                            == _encoded_order(sdk, expected),
                            "paper_order_binding_changed",
                        )
                        book.check_custody()
                    sources = _sources(capture, boundary)
                    cash_observation = capture.financial() if operational else None
                    if operational:
                        book.check_cutoff().check_snapshot(
                            capture.summaries, len(capture.positions), len(capture.open_orders)
                        )
                    assessment = _risk(
                        book, p, capture, side, accepted_at, cash_observation=cash_observation
                    )
                    require(capture.next_id > book.state["last_order_id"], "paper_order_id_reused")
                    if operational:
                        require(
                            book.cutoff.latest <= cash_observation.started_at
                            and capture.source_hash() == cash_observation.source_sha256,
                            "paper_order_binding_changed",
                        )
                    return sources, cash_observation, assessment

                def commit(sources):
                    slot.commit("BROKER", {"event": "admission_sources", **sources})

                if operational:
                    sources, cash_observation, assessment = _admit_sources(
                        boundary, capture, until_ns, check_time, assess, commit
                    )
                else:
                    with boundary.connection._ordered_io(writing=True):
                        while _pump(boundary, capture):
                            pass
                        boundary.ingress_clear()
                        sources, cash_observation, assessment = assess()
                        commit(sources)
                if not operational:
                    expires = min(capture.started_at + timedelta(seconds=30), rth_close(slot.now()))
                if operational:
                    expires = min(expires, assessment["expires_at"])
                    bound_at = slot.now()
                    financial_end_ns = min(
                        cash_end_ns,
                        capture.started_ns + 30_000_000_000,
                        book.cutoff.earliest_ns
                        + cutoff_lifetime // timedelta(microseconds=1) * 1000,
                        slot.last[1] + (expires - bound_at) // timedelta(microseconds=1) * 1000,
                    )
                stage = "order_approval"
                review = consent | {
                    "proposal": p.content(),
                    "order_id": args[0],
                    "order_payload_hex": payload.hex(),
                    "risk": assessment,
                    "admission_sources_sha256": digest(sources),
                    "expires_at": expires,
                    "bid": capture.prices[1],
                    "ask": capture.prices[2],
                    "native_summary": capture.summaries.copy(),
                    "position_count": len(capture.positions),
                    "explicit_flat_spy_row": getattr(capture, "flat_snapshot", False),
                    "open_order_count": 0,
                    "terms": (side.name, "SPY", 1, "LMT", "DAY", "RTH"),
                }
                if operational:
                    review["decision_requested"] = "OWNER_APPROVED PAPER BUY"
                    review["owner_challenge"] = secrets.token_hex(16)

                    def acceptance_clock():
                        slot.now()
                        return slot.last

                    require(monotonic_ns() < until_ns, "paper_admission_expired")
                    _, (approved_at, accepted_ns) = _confirm(
                        terminal,
                        review,
                        "OWNER_APPROVED PAPER BUY",
                        min(deadline, financial_end_ns),
                        foreground=True,
                        accepted_clock=acceptance_clock,
                        prompt_start_ns=until_ns,
                    )
                    book.check_custody()
                    book.check_cutoff()
                else:
                    _confirm(terminal, review, "APPROVE PAPER " + side.name, deadline)
                    approved_at = slot.now()
                slot.approve(
                    review,
                    OwnerApproval(
                        digest(review),
                        approved_at,
                        min(expires, approved_at + timedelta(seconds=10)),
                    ),
                    **(
                        dict(
                            accepted_ns=accepted_ns,
                            expires_ns=min(financial_end_ns, accepted_ns + 10_000_000_000),
                        )
                        if operational
                        else {}
                    ),
                )
                stage = "physical_write"
                boundary.order_args, boundary.order_payload = args, payload
                capture.approved_payload = payload
                with boundary.connection._ordered_io(writing=True):
                    final_check()
                    book.declare(folder, review)
                    slot.declare(review)
                    capture.sent = True
                    boundary.invoke("placeOrder", args)
                stage = "post_send"
                until = min(deadline - 1_000_000_000, monotonic_ns() + OBSERVE_NS)
                while monotonic_ns() < until:
                    check()
                    if not _pump(boundary, capture):
                        sleep(0.003)
                with boundary.connection._ordered_io(writing=True):
                    while _pump(boundary, capture):
                        pass
                    boundary.ingress_clear()
                    check()
                    if operational:
                        # Define the observation cutoff while ingress is fenced. No join under I/O.
                        boundary.closing = True
                        boundary.connection.disconnect()
                    finished = True
            except BaseException as exc:
                primary = latch_failure(exc) if operational else exc
                if operational:
                    persist_failure()
                if primary is not exc:
                    raise primary from None
                raise
            finally:
                # All four cleanup steps run even if an earlier step or diagnostic failed.
                cleanup_error = None
                for label, cleanup in (
                    ("stop", slot.stop),
                    ("close", close_transport),
                    ("close_evidence", record_close),
                    ("native_evidence", preserve_interruption),
                ):
                    stage = label
                    try:
                        cleanup()
                    except BaseException as exc:
                        finished = False
                        if primary is None and cleanup_error is None:
                            cleanup_error = latch_failure(exc) if operational else exc
                            if operational:
                                persist_failure()
                        elif operational:
                            with suppress(BaseException):
                                slot.commit("BROKER", {"event": "cleanup_failure", "stage": label})
                if operational and primary is None and first_exc is not None:
                    persist_failure()
                    raise first_exc
                if cleanup_error is not None:
                    raise cleanup_error
            slot.failure_stage = "reconciliation"
            if capture.sent:
                report = _persist_order_native(
                    folder,
                    slot,
                    capture,
                    binding,
                    sdk,
                    side,
                    synthetic=not operational,
                    problems=tuple(sorted(boundary.problems)),
                    archive=True,
                )
                if report is not None and slot.state["status"] == "FILLED_OBSERVED":
                    complete = (
                        not boundary.problems
                        and not capture.failed
                        and report.observed_quantity == 1
                        and report.missing_fees == 0
                        and report.orphan_fees == 0
                        and report.associated_fees > 0
                        and report.observed_fee_total is not None
                        and not capture.execution_conflict(report)
                    )
                    packet = sdk.comm.make_msg_proto(203, payload)
                    receipt = _order_write(closed_sources["wire"], packet)
                    if complete and receipt and receipt["complete"]:
                        with stop.lock:
                            require(
                                not stop.requested and not stop.interrupted, "paper_session_stopped"
                            )
                            executions = report.native.observation.snapshot.executions
                            slot.seal()
                            slot.handoff_archive(
                                book,
                                dict(
                                    session=p.session,
                                    perm_id=capture.perm_id,
                                    exec_ids=tuple(x.execId for x in executions),
                                ),
                            )
                    else:
                        slot.record_evidence({"event": "completion_unverified"}, status="CONFLICT")
            return dict(
                profile=book.profile,
                funding_admitted=False,
                settlement_verified=False,
                session=p.session,
                order_reference=p.key,
                status=slot.state["status"],
                phase="ARCHIVED" if book.state["active"] is None else book.state["active"]["phase"],
                retry_authorized=False,
                trading_authorized=False,
                **(
                    dict(
                        pilot_consumed=True,
                        functional_signoff=False,
                        independent_reconciliation="PENDING",
                        **book.decision_report(),
                    )
                    if operational
                    else {}
                ),
            )
