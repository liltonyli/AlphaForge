"""Bounded SELL issuer using the existing official encoder, decoder and framed transport."""

import os
import pwd
import select
import uuid
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic_ns, sleep

from alphaforge.backtesting.models import Side, decimal_math
from alphaforge.ibkr import observations as o
from alphaforge.ibkr.activation_io import OperatorTerminal, _private_directory
from alphaforge.ibkr.bootstrap import bootstrap_fields
from alphaforge.ibkr.callback_bridge import _encode
from alphaforge.ibkr.paper_buy import OwnerApproval, RuntimeBinding, digest
from alphaforge.ibkr.paper_buy_runtime import (
    _BuyActivation,
    _BuyBoundary,
    _CaptureSession,
    _Config,
    _persist_order_native,
    _pump,
    _sdk_limit_order,
    _wait,
)
from alphaforge.ibkr.paper_functional_acceptance import require_rth, rth_close
from alphaforge.ibkr.paper_sell import (
    PREMISES,
    PROFILE,
    SellProposal,
    SellSlot,
    Snapshot,
    assess,
    refuse_unanchored_sell,
)
from alphaforge.ibkr.paper_sell_callbacks import (
    SELL_PROTO,
    SellEchoTerms,
    omitted_sell_projection,
    same_sdk_types,
)
from alphaforge.ibkr.paper_sell_history import HISTORY, SPY, load_link, pinned_materials
from alphaforge.ibkr.runtime_lease import LocalClientLease
from alphaforge.paper.codec import dumps
from alphaforge.paper.models import amount

OBSERVE_NS = 10_000_000_000


def sell_root():
    return (
        Path(pwd.getpwuid(os.getuid()).pw_dir)
        / "Library/Application Support/AlphaForge/PaperSellV1"
    )


def _spy(c):
    o.require(
        (c.conId, c.symbol, c.secType, c.currency, c.multiplier)
        == (SPY.con_id, SPY.symbol, SPY.security_type, SPY.currency, SPY.multiplier),
        "sell_native_contract",
    )


class _SellCapture(_CaptureSession):
    def __init__(self, sdk, proposal):
        super().__init__(sdk, proposal)
        self.tags = ("AvailableFunds",)
        self.last_status = None
        self.status_fills = {}
        self.last_position = Decimal(1)
        self.last_conventional_position = Decimal(1)
        self.expected_position_source = None
        self.postsend_payload = None
        self.expected_echo = None
        self.open_echo_source = None
        self.flat_packets = set()

    def _bootstrap_fields(self, name, source, cls):
        if name == "positionProtoBuf" and not self.sent:
            return bootstrap_fields(
                name, source, cls, verify_missing_position_primary=self._verify_missing_primary
            )
        if self.sent and self.postsend_payload is not None and self.next_id is not None:
            callback = SELL_PROTO[self.message_id]
            o.require(name == callback + "ProtoBuf", "sell_echo_packet")
            wire = cls.FromString(self.postsend_payload)
            o.require(
                source.data == wire.SerializeToString(deterministic=True),
                "sell_echo_wire_correspondence",
            )
            p = self.proposal
            terms = SellEchoTerms(p.account, p.client_id, self.next_id, p.key, p.limit)
            projection = omitted_sell_projection(
                name, source, cls, terms, self.perm_id, previous_open=self.open_echo_source
            )
            if projection is not None:
                # Singular duplicate fields are collapsed by the SDK. A canonical
                # re-encoding can reorder fields but must account for all bytes.
                o.require(len(self.postsend_payload) == len(source.data), "sell_echo_wire_size")
                self.expected_echo = projection, source.data
                return {}  # The entire classic argument tuple is compared in _project.
        return super()._bootstrap_fields(name, source, cls)

    def _verify_missing_primary(self, message):
        from ibapi.decoder_utils import decodeContract

        c = message.contract
        # Scope the exception to the one observed stock representation. The common
        # validator has already verified presence of account, cost and core fields.
        o.require(
            self.message_id == 261
            and self.pending is None
            and not self.positions
            and "positions" not in self.ends
            and message.account == self.proposal.account
            and Decimal(message.position) == 1
            and (c.conId, c.symbol, c.secType, c.currency, c.exchange)
            == (SPY.con_id, SPY.symbol, SPY.security_type, SPY.currency, "ARCA")
            and {field.name for field, _ in c.ListFields()}
            <= {
                "conId",
                "symbol",
                "secType",
                "currency",
                "exchange",
                "strike",
                "localSymbol",
                "tradingClass",
            }
            and (not c.HasField("strike") or c.strike == 0)
            and all(
                not c.HasField(k) or getattr(c, k) == SPY.symbol
                for k in ("localSymbol", "tradingClass")
            ),
            "sell_position_omission_scope",
        )
        contract = decodeContract(c)
        o.require(contract.primaryExchange == "", "sell_position_sdk_default")
        args = (message.account, contract, Decimal(message.position), message.avgCost)
        self.expected_position_source = _encode((args, {}), 262144, native=True)

    def _status(self, status):
        o.require(status in o.STATUSES, "sell_unknown_status")
        if self.statuses:
            o._progress(self.statuses[-1], status)
        self.statuses.append(status)

    @decimal_math
    def _project(self, name, args):
        p = self.proposal
        compatible = self.expected_echo is not None
        if compatible:
            expected, proto_source = self.expected_echo
            o.require(
                name == SELL_PROTO[self.message_id]
                and self.captures[-1].source == _encode((expected, {}), 262144, native=True)
                and same_sdk_types(args, expected),
                "sell_echo_sdk_correspondence",
            )
            self.expected_echo = None
        if name == "position":
            if self.expected_position_source is not None:
                from ibapi.contract import Contract

                o.require(
                    type(args[1]) is Contract
                    and self.captures[-1].source == self.expected_position_source,
                    "sell_position_sdk_correspondence",
                )
                self.expected_position_source = None
            account, c, quantity, cost = args
            _spy(c)
            o.require(
                account == p.account
                and type(quantity) is Decimal
                and c.primaryExchange in ("", "ARCA")
                and c.exchange in ("", "SMART", "ARCA")
                and Decimal(str(cost)).is_finite(),
                "sell_native_position",
            )
            if not self.sent:
                o.require(
                    "positions" not in self.ends and not self.positions and quantity == 1,
                    "sell_native_inventory",
                )
                self.positions.append(quantity)
            else:
                o.require(0 <= quantity <= self.last_position, "sell_position_update")
                self.last_position = quantity
                if compatible:
                    self.flat_packets.add(self.packet_id)
                else:
                    self.last_conventional_position = quantity
        elif name == "openOrder":
            oid, c, order, state = args
            if not self.sent:
                self.open_orders.append(oid)
                raise ValueError("sell_outstanding_order")
            _spy(c)
            self._native_identity(oid, order.clientId, order.permId)
            o.require(
                order.account == p.account
                and order.orderRef == p.key
                and order.action == "SELL"
                and order.orderType == "LMT"
                and order.tif == "DAY"
                and order.outsideRth is False
                and order.totalQuantity == 1
                and Decimal(str(order.lmtPrice)) == p.limit
                and order.parentId == 0,
                "sell_order_echo",
            )
            self._status(state.status)
            if compatible:
                self.open_echo_source = proto_source
        elif name == "orderStatus":
            self._order_status(args, sell=True)
        elif name == "execDetails":
            req, c, x = args
            _spy(c)
            o.require(
                self.sent
                and req == -1
                and x.acctNumber == p.account
                and x.side == "SLD"
                and x.orderRef == p.key
                and not getattr(x, "pendingPriceRevision", False),
                "sell_execution_identity",
            )
            self._native_identity(x.orderId, x.clientId, x.permId)
        else:
            super()._project(name, args)

    @decimal_math
    def _order_status(self, args, *, sell):
        oid, status, filled, remaining, avg, perm, parent, last, client, held, cap = args
        prices = Decimal(str(avg)), Decimal(str(last))
        o.require(self.sent, "sell_unexpected_status")
        self._native_identity(oid, client, perm)
        o.require(
            type(filled) is type(remaining) is Decimal
            and 0 <= filled <= 1
            and remaining == 1 - filled
            and (status == "Filled") == (filled == 1)
            and parent == cap == 0
            and not held
            and (
                (filled == 0 and avg == last == 0)
                or (
                    filled > 0
                    and (
                        min(prices) >= self.proposal.limit
                        if sell
                        else 0 < min(prices) and max(prices) <= self.proposal.limit
                    )
                )
            ),
            "sell_status_terms",
        )
        if self.last_status:
            previous = self.last_status
            o.require(
                filled >= previous[2]
                and (previous[1] not in o.TERMINAL or args == previous)
                and (filled != previous[2] or (avg, last) == (previous[4], previous[7])),
                "sell_status_regression",
            )
        self._status(status)
        self.last_status = args
        if filled > 0:
            self.status_fills[filled] = (filled * Decimal(str(avg)), Decimal(str(last)))

    def unresolved_flat(self, report):
        # An explicitly flat position and pending order echoes do not identify a
        # fill, its price, or its fee. A partial execution remains a discrepancy.
        return (
            bool(self.flat_packets)
            and self.last_conventional_position == 1
            and report.observed_quantity is None
            and self.statuses[-1] == "PreSubmitted"
            and not self.status_fills
        )

    @decimal_math
    def status_conflict(self, report):
        # Status and execution are independent streams. A status ahead of executions
        # prevents a financial completion claim. Preserve all original observations.
        quantity = report.observed_quantity or Decimal(0)
        if self.last_position < Decimal(1) - quantity and not self.unresolved_flat(report):
            return True
        return self.execution_conflict(report)

    @decimal_math
    def execution_conflict(self, report):
        quantity = report.observed_quantity or Decimal(0)
        if self.statuses and (
            (self.statuses[-1] == "Filled" and quantity != 1)
            or (self.statuses[-1] in {"Cancelled", "ApiCancelled", "Inactive"} and quantity == 1)
        ):
            return True
        snapshot = None if report.native is None else report.native.observation.snapshot
        executions = () if snapshot is None else snapshot.executions
        shares = notional = Decimal(0)
        prefixes = {}
        for execution in sorted(executions, key=lambda x: x.cumQty):
            shares += execution.shares
            price = Decimal(str(execution.price))
            notional += execution.shares * price
            if shares != execution.cumQty or shares * Decimal(str(execution.avgPrice)) != notional:
                return True
            prefixes[shares] = (notional, price)
        return any(
            filled > quantity or prefixes.get(filled) != prices
            for filled, prices in self.status_fills.items()
        )


def _sources(capture, boundary):
    return {
        "callbacks": tuple(asdict(c) | {"source": c.source.hex()} for c in capture.captures),
        "wire": tuple(asdict(r) | {"data": r.data.hex()} for r in boundary.trace.records),
    }


def _socket_pending(sock):
    readable, _, exceptional = select.select([sock], [], [sock], 0)
    o.require(not exceptional, "sell_socket_exceptional")
    return bool(readable)


class _SellBoundary(_BuyBoundary):
    def socket_pending(self):
        return _socket_pending(self.connection._socket)

    last_decoded = None

    def decode(self, packet):
        before = len(self.capture.captures)
        code, payload = self._message(packet)
        supported = {
            1,
            2,
            3,
            4,
            5,
            9,
            10,
            11,
            15,
            45,
            46,
            52,
            53,
            55,
            57,
            58,
            59,
            61,
            62,
            63,
            64,
            81,
        }
        if self.slot.state["approval_consumed"]:
            self.slot.commit(
                "BROKER",
                {
                    "event": "native_packet",
                    "bytes": packet.data.hex(),
                    "first_record": packet.first_record,
                    "last_record": packet.last_record,
                },
            )
        o.require((code - 200 if code > 200 else code) in supported, "sell_unrecognized_packet")
        # The reader may split or coalesce frames. Use the individual packet's
        # earliest physical record to bind these advisories to the completed write.
        receipt = self.connection.writes.get("placeOrder")
        post_send = (
            self.capture.sent
            and code in SELL_PROTO
            and receipt is not None
            and receipt.completed_record is not None
            and packet.first_record > receipt.completed_record
        )
        if post_send:
            self.capture.postsend_payload = payload
        try:
            super().decode(packet)
        finally:
            self.capture.postsend_payload = None
        if post_send:
            name = SELL_PROTO[code]
            o.require(
                [c.name for c in self.capture.captures[before:]] == [name + "ProtoBuf", name],
                "sell_echo_callback_pair",
            )
        elif code in (261, 262):
            name = "position" if code == 261 else "positionEnd"
            o.require(
                [c.name for c in self.capture.captures[before:]] == [name + "ProtoBuf", name],
                "sell_position_callback_pair",
            )
        o.require(
            any(
                c.name != "nativeClassicFields" and not c.name.endswith("ProtoBuf")
                for c in self.capture.captures[before:]
            ),
            "sell_packet_without_projection",
        )
        self.last_decoded = packet

    def ingress_clear(self, *, defer_pending=False):
        # Called only with ordered I/O held. Queue.put runs outside that fence;
        # last_packet identity covers the handoff before Queue.put publishes.
        residual = self.queue.residual()
        o.require(
            not residual["rejection_reason"]
            and not self.problems
            and not self.violated
            and not self.closing
            and self.connection.isConnected()
            and self.reader.is_alive(),
            "sell_ingress_changed",
        )
        clear = (
            not self.socket_pending()
            and self.last_decoded is self.connection.last_packet
            and not self.connection.has_buffered_bytes
            and not residual["queued_packets"]
            and not residual["waiting_packets"]
        )
        if defer_pending:
            return clear
        o.require(clear, "sell_ingress_changed")


class _SellActivation(_BuyActivation):
    def __init__(self, check, guard):
        super().__init__(check)
        self.guard = guard

    def open_socket(self):
        o.require(self.test_factory is not None, "sell_real_transport_disabled")
        return super().open_socket()

    @contextmanager
    def authorized_io(self):
        with self.guard():
            yield


def run_owner(
    sdk,
    terminal: OperatorTerminal,
    *,
    source_sha256,
    deployment_sha256,
    check_source,
    xml_pin,
    slot_pin,
):
    refuse_unanchored_sell()
    o.require(type(terminal) is OperatorTerminal, "sell_tty_required")
    root = sell_root()
    os.close(_private_directory(root))
    # Reject a reused directory containing any prior state/attempt, including an orphan journal.
    expected_files = {"AlphaForge_First_Paper_BUY.xml", "preserved-buy.sqlite3"}
    o.require(
        {p.name for p in root.iterdir()} == expected_files, "sell_existing_attempt_or_unknown_file"
    )
    check_source()
    link = load_link(root, sdk, xml_pin, slot_pin)
    session, key = uuid.uuid4().hex, uuid.uuid4().hex
    return _run_session(
        sdk,
        terminal,
        root,
        link,
        (session, key),
        None,
        source_sha256,
        deployment_sha256,
        check_source,
        xml_pin,
        slot_pin,
    )


def run_recovery_owner(sdk, terminal: OperatorTerminal, **pins):
    from alphaforge.ibkr.paper_operational import refuse_legacy_issuer
    from alphaforge.ibkr.paper_sell_recovery import approved_transfer

    refuse_legacy_issuer()

    root = sell_root()
    require_rth(datetime.now(UTC))
    with approved_transfer(root, sdk, terminal, **pins) as recovery:
        return _run_session(
            sdk,
            terminal,
            root,
            recovery.link,
            recovery.identities,
            recovery,
            pins["source_sha256"],
            pins["deployment_sha256"],
            pins["check_source"],
            pins["xml_pin"],
            pins["slot_pin"],
        )


class _SuccessorActivation(_SellActivation):
    def open_socket(self):
        return _BuyActivation.open_socket(self)


def _run_session(
    sdk,
    terminal,
    root,
    link,
    identities,
    recovery,
    source_sha256,
    deployment_sha256,
    check_source,
    xml_pin,
    slot_pin,
):
    from alphaforge.ibkr.paper_sell_recovery import POLICY, TransferredSlot
    from alphaforge.ibkr.paper_sell_recovery import PROFILE as RECOVERY_PROFILE

    session, key = identities
    premises = (*PREMISES, POLICY) if recovery else PREMISES
    recovery_review = (
        {"closure_sha256": recovery.journal.receipt, "retained_old_sell_fees": recovery.old_fees}
        if recovery
        else {}
    )
    terms = terminal.read(
        f"Paper {link.account} client {link.client_id}. Fresh SELL 1 SPY LMT DAY. Enter USD "
        "MINIMUM_LIMIT FEE_ALLOWANCE OTHER_RESERVED_SPY_SHARES (include uncertain claims; "
        "if unknown, stop):\n",
        secret=True,
        deadline_ns=monotonic_ns() + 120_000_000_000,
    ).split()
    o.require(len(terms) == 3, "sell_fresh_terms")
    floor, fee, reserved = map(Decimal, terms)
    p = SellProposal(link.account, link.client_id, session, key, floor, fee)
    p.validate(link)
    amount(reserved)
    o.require(reserved == 0, "sell_reserved_or_unknown")
    require_rth(datetime.now(UTC))
    phrase = "CONNECT PAPER SELL " + p.account + " " + session
    answer = terminal.read(
        dumps(
            {
                "history": HISTORY,
                "link": asdict(link),
                "proposal": asdict(p),
                "premises": premises,
                "source": source_sha256,
            }
        )
        + "\nInspect every premise in TWS. Type exactly: "
        + phrase
        + "\n",
        secret=True,
        deadline_ns=monotonic_ns() + 60_000_000_000,
    )
    o.require(answer == phrase, "sell_connection_or_premises_denied")
    consent_at = datetime.now(UTC)
    deadline = monotonic_ns() + 55_000_000_000
    lease = LocalClientLease(p.client_id)
    slot = boundary = None
    stage = "claim"
    fault = None
    try:
        binding = RuntimeBinding(
            p.account,
            p.client_id,
            p.session,
            lease.epoch,
            source_sha256,
            deployment_sha256,
            "PAPER",
        )
        slot = (
            TransferredSlot(recovery, p, link, binding)
            if recovery
            else SellSlot(root, p, link, binding)
        )
        slot.commit("START", {"premises": premises, "at": consent_at, "reserved": reserved})
        capture = _SellCapture(sdk, p)

        def check():
            if recovery:
                recovery.journal.assert_revision()
            lease.check()
            o.require(
                not slot.control.status[3] and not capture.failed and monotonic_ns() < deadline,
                "sell_session_fenced",
            )
            require_rth(datetime.now(UTC))

        def final_check():
            check_source()
            pinned_materials(root, xml_pin, slot_pin)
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

        if recovery:
            check_source()
            pinned_materials(root, xml_pin, slot_pin)
        activation = _SuccessorActivation if recovery else _SellActivation
        stage = "acquisition"
        boundary = _SellBoundary(
            sdk,
            capture.wrapper(),
            lease,
            config=_Config(p.account, p.client_id),
            activation=activation(check, guard),
            deadline_ns=deadline,
            clock=monotonic_ns,
        )
        boundary.slot, boundary.capture = slot, capture
        boundary.invoke("startApi")
        o.require(219 <= boundary.negotiated_version <= 226, "sell_server_version")
        _wait(boundary, capture, lambda: capture.accounts and capture.next_id, deadline)
        oid = capture.next_id
        o.require(oid > link.api_order_id, "sell_order_id_reuse")
        c, order = _sdk_limit_order(p, oid, "SELL")
        args = (oid, c, order)
        encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
        payload = encode(*args).SerializeToString()
        boundary.invoke("reqAccountSummary", (9001, "All", "AvailableFunds"))
        boundary.invoke("reqPositions")
        boundary.invoke("reqAllOpenOrders")
        boundary.invoke("reqContractDetails", (9002, c))
        boundary.invoke("reqMktData", (9003, c, "", False, False, []))
        _wait(boundary, capture, capture.ready, min(deadline, monotonic_ns() + 15_000_000_000))
        boundary.invoke("cancelMktData", (9003,))
        boundary.invoke("cancelAccountSummary", (9001,))
        # Keep position updates active through dispatch. Quote age begins at acquisition
        # start, conservatively covering time in the reader and packet queue.
        with boundary.connection._ordered_io(writing=True):
            while _pump(boundary, capture):
                pass
            boundary.ingress_clear()
            o.require(
                capture.ready() and capture.positions == [Decimal(1)],
                "sell_complete_position_required",
            )
            snap = Snapshot(
                capture.accounts,
                lease.client_id,
                session,
                capture.positions[0],
                tuple(capture.open_orders),
                capture.summaries["AvailableFunds"],
                capture.prices[1],
                capture.prices[2],
                capture.started_at,
                capture.started_at,
                capture.source_hash(),
            )
            sources = _sources(capture, boundary)
            source_prefix = digest(sources)
            slot.commit("BROKER", {"event": "admission_sources", **sources})
        stage = "owner_approval"
        review_time = slot.now()
        assessment = assess(
            p,
            link,
            snap,
            reserved,
            review_time,
            held_fees=recovery.old_fees if recovery else Decimal(0),
        )
        expires = min(
            consent_at + timedelta(seconds=60),
            snap.quote_at + timedelta(seconds=30),
            rth_close(review_time),
        )
        review = {
            "profile": RECOVERY_PROFILE if recovery else PROFILE,
            **recovery_review,
            "binding": asdict(binding),
            "proposal": asdict(p),
            "order_id": oid,
            "order_terms": {
                "action": "SELL",
                "orderType": "LMT",
                "tif": "DAY",
                "outsideRth": False,
                "transmit": True,
            },
            "order_payload_hex": payload.hex(),
            "snapshot": asdict(snap),
            "admission_sources_sha256": source_prefix,
            "risk": assessment,
            "history": HISTORY,
            "buy_link": asdict(link),
            "premises": premises,
            "premises_at": consent_at,
            "expires_at": expires,
        }
        phrase = "APPROVE PAPER SELL " + digest(review)
        answer = terminal.read(
            dumps(review) + "\nType exactly: " + phrase + "\n",
            secret=False,
            deadline_ns=min(deadline, monotonic_ns() + 20_000_000_000),
        )
        o.require(answer == phrase, "sell_owner_denied")
        now = slot.now()
        slot.approve(
            review, OwnerApproval(digest(review), now, min(expires, now + timedelta(seconds=10)))
        )
        boundary.order_args, boundary.order_payload = args, payload
        stage = "dispatch"
        with boundary.connection._ordered_io(writing=True):
            final_check()
            slot.declare(review)
            capture.sent = True
            boundary.invoke("placeOrder", args)
        stage = "native_observation"
        until = min(deadline - 1_000_000_000, monotonic_ns() + OBSERVE_NS)
        while monotonic_ns() < until:
            if not _pump(boundary, capture):
                sleep(0.003)
    except BaseException as error:
        fault = type(error).__name__
        raise
    finally:
        try:
            if slot:
                slot.stop()
            if boundary:
                try:
                    boundary.close()
                finally:
                    problems = tuple(sorted(boundary.problems)) + (
                        ("capture_failed",) if capture.failed else ()
                    )
                    if slot.storage_fenced:
                        raise ValueError("sell_uncertain_commit")
                    slot.commit(
                        "BROKER",
                        {
                            "stage": stage,
                            "exception_type": fault,
                            "problems": problems,
                            **_sources(capture, boundary),
                        },
                    )
                    if capture.sent:
                        _persist_order_native(
                            root,
                            slot,
                            capture,
                            binding,
                            sdk,
                            Side.SELL,
                            problems=problems + (("interrupted",) if fault else ()),
                        )
            elif slot:
                slot.commit("INTERRUPTED", {"stage": stage, "exception_type": fault})
        finally:
            if slot:
                slot.close()
            if (
                boundary is None
                or boundary.closed
                and (boundary.reader is None or not boundary.reader.is_alive())
            ):
                lease.close()
    return slot.state
