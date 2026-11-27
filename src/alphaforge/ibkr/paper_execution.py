"""Owner-reviewed reusable SPY Paper sessions against the in-memory SDK peer."""

from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock
from time import monotonic_ns, sleep

from alphaforge.backtesting.models import OrderRequest, Side
from alphaforge.ibkr import observations
from alphaforge.ibkr.activation_io import OperatorTerminal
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
from alphaforge.ibkr.paper_execution_register import (
    ATTEMPT,
    CAP,
    PROFILE,
    _confirm,
    _files,
    _open,
    _sync,
)
from alphaforge.ibkr.paper_functional_acceptance import require_rth, rth_close
from alphaforge.ibkr.paper_sell import SellSlot, Snapshot, _order_write, assess_sell_inventory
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
from alphaforge.paper.storage import StateStore

SOURCE_ROOT = Path(__file__).resolve().parents[3]
OBSERVE_NS = 10_000_000_000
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
        self.control = DispatchControl()
        self.lock = Lock()

    def stop(self):
        self.control.fence()
        with self.lock:
            pass


class _Attempt(SellSlot):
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
                dict(profile=PROFILE, claim=claim, binding=asdict(binding)), self.state
            )
            _sync(folder)
        except BaseException:
            self.store.close()
            raise
        self.capture = None

    def record_evidence(self, evidence, *, status="UNKNOWN", broker_acknowledged=False):
        if status in {"FILLED_FEES_PENDING", "FILLED_OBSERVED"}:
            status_row = self.capture.last_status
            if not status_row or status_row[1:4] != ("Filled", Decimal(1), Decimal(0)):
                status = "EXECUTIONS_OBSERVED_STATUS_PENDING"
        super().record_evidence(evidence, status=status, broker_acknowledged=broker_acknowledged)


class _HistoryFence:
    """Broker identifiers are unique across the lifetime of this enrolled register."""

    def _native_identity(self, order_id, client_id, perm_id):
        require(perm_id not in self.used_perms, "native_perm_id_reused")
        super()._native_identity(order_id, client_id, perm_id)

    def _project(self, name, args):
        if name == "execDetails":
            require(args[2].execId not in self.used_execs, "native_exec_id_reused")
        super()._project(name, args)


class _RegisteredSellCapture(_HistoryFence, _SellCapture):
    pass


class _BuyCapture(_HistoryFence, _CaptureSession):
    _status = _SellCapture._status
    execution_conflict = _SellCapture.execution_conflict

    def __init__(self, sdk, p):
        super().__init__(sdk, p, financial_profile=FUNCTIONAL_PROFILE)
        self.last_status = None
        self.status_fills = {}

    def _project(self, name, args):
        if name == "orderStatus":
            return _SellCapture._order_status(self, args, sell=False)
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


class _OfflineBoundary(_SellBoundary):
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


def _risk(book, p, capture, side, accepted_at):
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
        capture.financial(),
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


def _acquire(boundary, capture, sdk, side, deadline):
    boundary.invoke("startApi")
    require(boundary.negotiated_version == 226, "paper_server_version")
    _wait(boundary, capture, lambda: capture.accounts and capture.next_id, deadline)
    p = capture.proposal
    args = (capture.next_id, *_sdk_limit_order(p, capture.next_id, side.name))
    encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
    payload = encode(*args).SerializeToString()
    boundary.invoke("reqAccountSummary", (9001, "All", ",".join(capture.tags)))
    boundary.invoke("reqPositions")
    boundary.invoke("reqAllOpenOrders")
    boundary.invoke("reqContractDetails", (9002, args[1]))
    boundary.invoke("reqMktData", (9003, args[1], "", False, False, []))
    _wait(boundary, capture, capture.ready, min(deadline, monotonic_ns() + 15_000_000_000))
    boundary.invoke("cancelMktData", (9003,))
    boundary.invoke("cancelAccountSummary", (9001,))
    return args, payload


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
    require(type(stop) is SessionStop and stop.control.status == (0, True, 0, False), "fresh_stop")
    require(type(terminal) is OperatorTerminal, "owner_tty_required")
    require_rth(datetime.now(UTC))

    def check_source():
        require(source_digest(SOURCE_ROOT) == source_sha256, "paper_source_changed")

    check_source()
    with _open(root, account, client_id) as book, LocalClientLease(client_id) as lease:
        folder, p = book.claim(side, limit, fee_budget)
        binding = RuntimeBinding(
            account,
            client_id,
            p.session,
            lease.epoch,
            source_sha256,
            digest((str(SOURCE_ROOT), source_sha256)),
            "PAPER",
        )
        binding.validate(p)
        with closing(_Attempt(folder, book, binding, stop)) as slot:
            consent = dict(
                profile=PROFILE,
                binding=asdict(binding),
                side=side.name,
                proposal=p.content(),
                retained_cash=book.state["retained"],
                retained_shares=book.header["opening_share_holds"],
                premises=PREMISES,
                financial_premises=FUNCTIONAL_PREMISES if side is Side.BUY else (),
            )
            _confirm(terminal, consent, "CONNECT SYNTHETIC PAPER", monotonic_ns() + 60_000_000_000)
            check_source()
            accepted_at = slot.now()
            slot.commit("START", {"consent": consent, "at": accepted_at})
            capture = _BuyCapture(sdk, p) if side is Side.BUY else _RegisteredSellCapture(sdk, p)
            history = book.state["history"]
            capture.used_perms = {record["perm_id"] for record in history if "perm_id" in record}
            capture.used_execs = {eid for record in history for eid in record.get("exec_ids", ())}
            slot.capture = capture
            deadline = monotonic_ns() + 55_000_000_000
            boundary = None
            review = None

            def check():
                lease.check()
                require(
                    not slot.control.status[3] and not capture.failed and monotonic_ns() < deadline,
                    "paper_session_fenced",
                )

            def final_check():
                check_source()
                book.check_archives()
                book.store.assert_revision()
                check()
                slot.check(review)
                boundary.ingress_clear()

            @contextmanager
            def guard():
                if boundary is not None and boundary._active == "placeOrder":
                    with slot.physical_write(final_check):
                        yield
                else:
                    check()
                    yield

            activation = _SellActivation(check, guard)
            activation.test_factory = lambda: peer
            boundary = _OfflineBoundary(
                sdk,
                capture.wrapper(),
                lease,
                config=_Config(account, client_id),
                activation=activation,
                deadline_ns=deadline,
                clock=monotonic_ns,
            )
            boundary.slot, boundary.capture = slot, capture
            finished = False
            try:
                args, payload = _acquire(boundary, capture, sdk, side, deadline)
                with boundary.connection._ordered_io(writing=True):
                    while _pump(boundary, capture):
                        pass
                    boundary.ingress_clear()
                    sources = _sources(capture, boundary)
                    assessment = _risk(book, p, capture, side, accepted_at)
                    require(capture.next_id > book.state["last_order_id"], "paper_order_id_reused")
                    slot.commit("BROKER", {"event": "admission_sources", **sources})
                expires = min(capture.started_at + timedelta(seconds=30), rth_close(slot.now()))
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
                    "open_order_count": 0,
                    "terms": (side.name, "SPY", 1, "LMT", "DAY", "RTH"),
                }
                _confirm(terminal, review, "APPROVE PAPER " + side.name, deadline)
                now = slot.now()
                slot.approve(
                    review,
                    OwnerApproval(digest(review), now, min(expires, now + timedelta(seconds=10))),
                )
                boundary.order_args, boundary.order_payload = args, payload
                with boundary.connection._ordered_io(writing=True):
                    final_check()
                    book.declare(folder, review)
                    slot.declare(review)
                    capture.sent = True
                    boundary.invoke("placeOrder", args)
                until = min(deadline - 1_000_000_000, monotonic_ns() + OBSERVE_NS)
                while monotonic_ns() < until:
                    if not _pump(boundary, capture):
                        sleep(0.003)
                with boundary.connection._ordered_io(writing=True):
                    while _pump(boundary, capture):
                        pass
                    boundary.ingress_clear()
                    finished = True
            finally:
                slot.stop()
                try:
                    boundary.close()
                finally:
                    sources = _sources(capture, boundary)
                    slot.commit(
                        "BROKER",
                        {
                            "event": "closed",
                            "finished": finished,
                            **sources,
                            "problems": tuple(sorted(boundary.problems)),
                        },
                    )
                    if capture.sent and not finished:
                        _persist_order_native(
                            folder,
                            slot,
                            capture,
                            binding,
                            sdk,
                            side,
                            synthetic=True,
                            problems=(*sorted(boundary.problems), "interrupted"),
                        )
            if capture.sent:
                report = _persist_order_native(
                    folder,
                    slot,
                    capture,
                    binding,
                    sdk,
                    side,
                    synthetic=True,
                    problems=tuple(sorted(boundary.problems)),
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
                    receipt = _order_write(sources["wire"], packet)
                    if complete and receipt and receipt["complete"]:
                        executions = report.native.observation.snapshot.executions
                        _sync(folder)
                        book.append(
                            "DONE",
                            dict(
                                session=p.session,
                                perm_id=capture.perm_id,
                                exec_ids=tuple(x.execId for x in executions),
                                artifacts=_files(folder),
                            ),
                        )
                    else:
                        slot.record_evidence({"event": "completion_unverified"}, status="CONFLICT")
            return dict(
                profile=PROFILE,
                funding_admitted=False,
                settlement_verified=False,
                session=p.session,
                order_reference=p.key,
                status=slot.state["status"],
                phase="ARCHIVED" if book.state["active"] is None else book.state["active"]["phase"],
                retry_authorized=False,
                trading_authorized=False,
            )
