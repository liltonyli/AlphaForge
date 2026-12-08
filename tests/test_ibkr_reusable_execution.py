"""Fictional SDK peer scenarios and portable register crash/locking checks."""

import os
import sqlite3
from datetime import timedelta
from decimal import Decimal as D
from threading import Timer
from types import SimpleNamespace

import pytest
from test_ibkr_native_execution import contract, execution, raw_fields
from test_ibkr_paper_buy_wire import full_peer
from test_ibkr_paper_buy_wire import sdk as sdk
from test_ibkr_paper_sell import P

from alphaforge.backtesting.models import Side
from alphaforge.ibkr import paper_execution as rt
from alphaforge.ibkr import paper_execution_register as reg
from alphaforge.ibkr import paper_sell, runtime_lease
from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.synthetic_peer import FakeSocket
from alphaforge.paper.codec import dumps, loads
from alphaforge.paper.storage import StorageError

TTY_READ = OperatorTerminal.read


@pytest.fixture
def book(tmp_path):
    root = tmp_path / "synthetic-book"
    reg.enroll_synthetic(
        root,
        P.account,
        P.client_id,
        opening_cash_holds=D(12),
        opening_share_holds=0,
        previous_order_id=42,
    )
    return root


def inspect(book):
    return reg.inspect_register(book, P.account, P.client_id)


@pytest.fixture
def tty(monkeypatch):
    prompts = []

    def read(self, prompt, **kwargs):
        prompts.append(prompt)
        return prompt.split("Type exactly: ")[-1].strip()

    monkeypatch.setattr(OperatorTerminal, "read", read)
    return OperatorTerminal.__new__(OperatorTerminal), prompts


def test_exclusive_account_and_replay(book):
    with reg._open(book, P.account, P.client_id) as owner:
        owner.claim(Side.BUY, D(100), D(5))
        with pytest.raises(StorageError):
            inspect(book)
    active = inspect(book)["active"]
    with pytest.raises(ValueError, match="previous_session_frozen"):
        with reg._open(book, P.account, P.client_id) as owner:
            owner.claim(Side.BUY, D(100), D(5))
    for account, client in ((P.account, 19), ("DU777", P.client_id), ("U1111", P.client_id)):
        with pytest.raises(ValueError):
            reg.inspect_register(book, account, client)
    with sqlite3.connect(book / reg.DB) as db:
        old = loads(db.execute("SELECT payload FROM checkpoint").fetchone()[0])
        db.execute("UPDATE checkpoint SET payload=?", (dumps(old | {"active": None}),))
    with pytest.raises(ValueError, match="checkpoint_mismatch"):
        inspect(book)
    assert active["cash_hold"] == 105


def test_interrupted_claim_retired_once(book, tty):
    pid = os.fork()
    if pid == 0:
        with reg._open(book, P.account, P.client_id) as owner:
            owner.claim(Side.BUY, D(100), D(5))
            os._exit(51)
    assert os.waitpid(pid, 0)[1] == 51 << 8
    old = inspect(book)["active"]
    reg.retire_presend(book, P.account, P.client_id, tty[0])
    assert inspect(book)["history"][0]["phase"] == "RETIRED_NOT_SENT"
    assert inspect(book)["retained"] == 12
    with pytest.raises(ValueError):
        reg.retire_presend(book, P.account, P.client_id, tty[0])
    with reg._open(book, P.account, P.client_id) as owner:
        with pytest.raises(ValueError, match="identity_reused"):
            owner.append(
                "START", {k: old[k] for k in ("session", "key", "side", "limit", "fee_budget")}
            )


def test_marker_survives_register_only_rollback(book, tty):
    with reg._open(book, P.account, P.client_id) as owner:
        folder, _ = owner.claim(Side.BUY, D(100), D(5))
    previous = (book / reg.DB).read_bytes()
    with reg._open(book, P.account, P.client_id) as owner:
        owner.declare(folder, {"order_id": 100})
    (book / reg.DB).write_bytes(previous)
    with pytest.raises(ValueError):
        reg.retire_presend(book, P.account, P.client_id, tty[0])
    with pytest.raises(ValueError):
        with reg._open(book, P.account, P.client_id) as owner:
            owner.claim(Side.BUY, D(100), D(5))


def make_peer(sdk, side, oid, mode, stop):
    from ibapi.protobuf.Contract_pb2 import Contract
    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
    from ibapi.protobuf.NextValidId_pb2 import NextValidId
    from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
    from ibapi.protobuf.PlaceOrderRequest_pb2 import PlaceOrderRequest
    from ibapi.protobuf.Position_pb2 import Position

    tags = ("AvailableFunds", "TotalCashValue") if side is Side.BUY else ("AvailableFunds",)
    funds = {
        "funds": "110",
        "funds_underscore": "1_900",
        "funds_whitespace": " 1900 ",
    }.get(mode, "1900")
    peer = full_peer(sdk, FakeSocket, P, summary_tags=tags, cash_values=dict.fromkeys(tags, funds))
    peer.short, peer.fragment = 65536, 4096
    previous = peer.reply

    def proto(code, message):
        return sdk.comm.make_msg_proto(code, message.SerializeToString())

    def classic(code, name, args):
        return peer.framed(code.to_bytes(4, "big") + b"\x00".join(raw_fields(name, args)) + b"\x00")

    def reply(peer, code):
        if code == 271:
            account = "U1928" if mode == "live" else "DU444" if mode == "account" else P.account
            if mode == "account_collapsed":
                different = ManagedAccounts(accountsList="DU444").SerializeToString()
                actual = ManagedAccounts(accountsList=account).SerializeToString()
                return proto(209, NextValidId(orderId=oid)) + sdk.comm.make_msg_proto(
                    215, different + actual
                )
            return proto(209, NextValidId(orderId=oid)) + proto(
                215, ManagedAccounts(accountsList=account)
            )
        if (code, mode) in ((262, "funds_collapsed"), (201, "quote_collapsed")):
            from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
            from ibapi.protobuf.TickPrice_pb2 import TickPrice

            target, contradictory = (
                (263, AccountSummary(value="0")) if code == 262 else (201, TickPrice(price=0))
            )
            prefix, tail = b"", previous(peer, code)
            while tail:
                _, frame, tail = sdk.comm.read_msg(tail)
                if int.from_bytes(frame[:4], "big") == target:
                    payload = contradictory.SerializeToString() + frame[4:]
                    return prefix + sdk.comm.make_msg_proto(target, payload) + tail
                prefix += peer.framed(frame)
            pytest.fail("synthetic target frame missing")
        if code == 209 and mode in ("tick_whitespace", "tick_rounded"):
            from ibapi.protobuf.ContractData_pb2 import ContractData

            _, frame, tail = sdk.comm.read_msg(previous(peer, code))
            details = ContractData.FromString(frame[4:])
            details.contractDetails.minTick = (
                " 0.01 " if mode == "tick_whitespace" else "1.000000000000000001"
            )
            return proto(210, details) + tail
        if code == 261 and (
            side is Side.SELL or mode in ("unexpected_position", "position_lexeme")
        ):
            row = Position(
                account=P.account,
                position="1",
                avgCost=99,
                contract=Contract(
                    conId=756733,
                    symbol="SPY",
                    secType="STK",
                    currency="USD",
                    exchange="SMART",
                    primaryExch="ARCA",
                ),
            )
            if mode == "position_lexeme":
                row.position, row.avgCost = ("1_", 99) if side is Side.SELL else ("0_", 0)
            return proto(261, row) + previous(peer, code)
        if code != 203:
            return previous(peer, code)
        order = PlaceOrderRequest.FromString(peer.frames[-1][1])
        assert order.orderId == oid and (
            order.order.account,
            order.order.clientId,
            order.order.action,
            order.order.totalQuantity,
            order.order.orderType,
            order.order.tif,
            order.order.outsideRth,
            order.order.transmit,
        ) == (P.account, P.client_id, side.name, "1", "LMT", "DAY", False, True)
        perm = 123456 if mode == "reused_perm" else 123156 + oid
        x = execution(
            orderId=oid,
            clientId=P.client_id,
            permId=perm,
            acctNumber=P.account,
            shares=D(1),
            cumQty=D(1),
            side="BOT" if side is Side.BUY else "SLD",
            price=100.0,
            avgPrice=100.0,
            orderRef=order.order.orderRef,
            execId="trade.300.01" if mode == "reused_exec" else f"trade.{oid}.01",
        )
        fill = classic(11, "execDetails", (-1, contract(), x))

        def commission(exec_id, amount):
            return classic(
                59,
                "commissionAndFeesReport",
                (SimpleNamespace(execId=exec_id, commissionAndFees=amount, currency="USD"),),
            )

        fee = commission(x.execId, 0.12)
        status = proto(
            203,
            OrderStatus(
                orderId=oid,
                status="Filled",
                filled="1",
                remaining="0",
                avgFillPrice=101 if mode == "price_conflict" else 100,
                lastFillPrice=100,
                permId=perm,
                parentId=0,
                clientId=P.client_id + int(mode == "wrong_client"),
                whyHeld="",
                mktCapPrice=0,
            ),
        )
        if mode == "late":
            Timer(0.04, peer.push, args=(fee,)).start()
            return fill + status
        if mode == "status_lexeme":
            message = OrderStatus.FromString(status[8:])
            message.filled = "1_"
            return fill + proto(203, message) + fee
        if mode in ("status_collapsed", "status_reordered"):
            complete = OrderStatus.FromString(status[8:])
            complete.ClearField("status")
            earlier = (
                OrderStatus(status="Cancelled") if mode == "status_collapsed" else OrderStatus()
            )
            details = earlier.SerializeToString() + complete.SerializeToString()
            details += OrderStatus(status="Filled").SerializeToString()
            return fill + sdk.comm.make_msg_proto(203, details) + fee
        if mode == "fee_collapsed":
            from ibapi.protobuf.CommissionAndFeesReport_pb2 import CommissionAndFeesReport

            first = CommissionAndFeesReport(commissionAndFees=500.0)
            last = CommissionAndFeesReport(execId=x.execId, commissionAndFees=0.12, currency="USD")
            return (
                fill
                + status
                + sdk.comm.make_msg_proto(259, first.SerializeToString() + last.SerializeToString())
            )
        if mode.startswith(("echo_", "split_")):
            from ibapi.protobuf.OpenOrder_pb2 import OpenOrder

            opened = OpenOrder(orderId=oid, contract=order.contract, order=order.order)
            opened.order.permId, opened.order.parentId = perm, 0
            opened.orderState.status = "Submitted"
            opened.contract.localSymbol = opened.contract.tradingClass = "SPY"
            opened.contract.strike = 0
            opened.order.filledQuantity = "0"
            if mode == "echo_oca":
                opened.order.ocaGroup = "fictional-external-group"
            elif mode == "echo_what_if":
                opened.order.whatIf = True
            elif mode == "echo_route":
                opened.contract.exchange = "NYSE"
            elif mode == "echo_contract_extra":
                opened.contract.right = "C"
            elif mode == "echo_cancelled":
                opened.orderState.completedStatus = "Cancelled"
            elif mode == "echo_reject":
                opened.orderState.rejectReason = "fictional rejection"
            elif mode == "echo_unknown":
                raw = opened.SerializeToString() + bytes.fromhex("a00601")
                return sdk.comm.make_msg_proto(205, raw) + fill + status + fee
            elif mode == "echo_collapsed":
                # A second occurrence of the singular outer order ID is erased by decoding.
                return (
                    sdk.comm.make_msg_proto(
                        205,
                        OpenOrder(orderId=oid + 1).SerializeToString() + opened.SerializeToString(),
                    )
                    + fill
                    + status
                    + fee
                )
            elif mode == "echo_regression":
                opened.order.filledQuantity = "0.5"
                first = proto(205, opened)
                opened.order.filledQuantity = "0"
                return first + proto(205, opened) + fill + status + fee
            elif mode == "echo_unmatched_partial":
                opened.order.filledQuantity = "0.5"
            elif mode == "echo_invalid_quantity":
                opened.order.filledQuantity = "-0"
            elif mode.startswith("split_"):
                x.shares = x.cumQty = D("0.5")
                first_fill = classic(11, "execDetails", (-1, contract(), x))
                opened.order.filledQuantity = "0.5"
                first = proto(205, opened) + first_fill + fee
                if mode == "split_partial":
                    return first
                if mode == "split_omitted_regression":
                    opened.orderState.status = "PreSubmitted"
                    first = proto(205, opened) + first_fill + fee
                    opened.contract.ClearField("primaryExch")
                    opened.order.orderId = oid
                    opened.order.filledQuantity = "0"
                    first += proto(205, opened)
                x.execId = f"second.{oid}.01"
                x.cumQty = D(1)
                second_fill = classic(11, "execDetails", (-1, contract(), x))
                second_fee = b"" if mode == "split_missing_fee" else commission(x.execId, 0.12)
                return first + second_fill + status + second_fee
            return proto(205, opened) + fill + status + fee
        return {
            "lost": b"",
            "status_only": status,
            "no_status": fill + fee,
            "no_fee": fill + status,
            "excess_fee": fill + status + commission(x.execId, 5.01),
            "orphan_fee": fill + status + fee + commission("unrelated.500.01", 0.12),
            "fee_revision": fill + status + fee + commission(x.execId, 0.15),
            "duplicate": fill + status + fee + fill + status + fee,
        }.get(mode, fill + status + fee)

    peer.reply = reply
    base_send = peer.send
    short = []

    def send(data):
        if short:
            if mode == "partial":
                raise OSError("fictional interrupted frame")
            pytest.fail("second write after pending input")
        if (
            len(data) >= 8
            and int.from_bytes(data[4:8], "big") == 203
            and mode in {"partial", "pending_short", "zero"}
        ):
            if mode == "zero":
                return 0
            short.append(True)
            n = base_send(data[:1])
            if mode == "pending_short":
                peer.push(b"\x00")
            return n
        return base_send(data)

    peer.send = send
    return peer


@pytest.fixture
def run(sdk, book, tty, monkeypatch):
    monkeypatch.setattr(runtime_lease, "LEASE_ROOT", book.parent / "leases")
    monkeypatch.setattr(rt, "OBSERVE_NS", 180_000_000)
    monkeypatch.setattr(rt, "require_rth", lambda _: None)
    monkeypatch.setattr(paper_sell, "require_rth", lambda _: None)
    monkeypatch.setattr(rt, "rth_close", lambda now: now + timedelta(minutes=10))
    pin = rt.source_digest(rt.SOURCE_ROOT)
    peers = []

    def order(side=Side.BUY, oid=300, mode="filled", stop=None, terminal=None):
        stop = stop or rt.SessionStop()
        peer = make_peer(sdk, side, oid, mode, stop)
        peers.append(peer)
        return rt.run_order(
            book,
            sdk,
            terminal or tty[0],
            peer,
            account=P.account,
            client_id=P.client_id,
            side=side,
            limit=D(100),
            fee_budget=D(5),
            source_sha256=pin,
            stop=stop,
        )

    return order, peers


def test_buy_sell_buy_with_restart(book, run, tty):
    order, peers = run
    ids = set()
    for i, (side, mode) in enumerate(
        ((Side.BUY, "duplicate"), (Side.SELL, "late"), (Side.BUY, "filled"))
    ):
        result = order(side, 300 + i, mode)
        assert result["phase"] == "ARCHIVED" and result["status"] == "FILLED_OBSERVED"
        ids.update((result["order_reference"], result["session"]))
        state = inspect(book)
        assert state["active"] is None and len(state["history"]) == i + 1
        assert state["inventory"] == int(side is Side.BUY)
    assert len(ids) == 6 and state["retained"] == 227
    assert len(tty[1]) == 6 and all(
        len([c for c, _ in peer.frames if c == 203]) == 1 for peer in peers
    )
    folder = book / result["session"]
    (folder / "native.sqlite3").write_bytes(b"synthetic change")
    assert inspect(book) == state


@pytest.mark.parametrize("side", (Side.BUY, Side.SELL))
@pytest.mark.parametrize(
    "mode",
    (
        "echo_exact",
        "echo_oca",
        "echo_what_if",
        "echo_route",
        "echo_contract_extra",
        "echo_cancelled",
        "echo_reject",
        "echo_unknown",
        "echo_collapsed",
        "echo_regression",
        "echo_unmatched_partial",
        "echo_invalid_quantity",
        "split_complete",
        "split_partial",
        "split_missing_fee",
        "status_reordered",
        "status_collapsed",
        "fee_collapsed",
        "status_lexeme",
    ),
)
def test_open_order_echo_bound_to_approved_terms(book, run, side, mode):
    order, peers = run
    if side is Side.SELL:
        assert order()["phase"] == "ARCHIVED"
    if mode in ("echo_exact", "split_complete", "status_reordered"):
        assert order(side, 301, mode)["phase"] == "ARCHIVED"
    else:
        expected_status = {
            "echo_unmatched_partial": "CONFLICT",
            "split_partial": "PARTIAL",
            "split_missing_fee": "FILLED_FEES_PENDING",
        }.get(mode)
        if expected_status:
            result = order(side, 301, mode)
            assert result["phase"] == "POTENTIALLY_SENT" and result["status"] == expected_status
        else:
            with pytest.raises(ValueError):
                order(side, 301, mode)
        claim = inspect(book)["active"]
        assert claim["phase"] == "POTENTIALLY_SENT"
        assert claim["cash_hold"] == (105 if side is Side.BUY else 5)
        assert claim["share_hold"] == int(side is Side.SELL)
        with pytest.raises(ValueError, match="previous_session_frozen"):
            order(side, 302)
        assert not peers[-1].frames


def test_omitted_sell_echo_cannot_reset_a_partial_fill(book, run):
    order, peers = run
    assert order()["phase"] == "ARCHIVED"
    with pytest.raises(ValueError) as failure:
        order(Side.SELL, 301, "split_omitted_regression")
    # Native replay can independently reject the incomplete callback pair.
    errors = []
    error = failure.value
    while error is not None:
        errors.append(str(error))
        error = error.__context__
    assert "order_echo_filled_quantity" in errors
    assert sum(code == 203 for code, _ in peers[-1].frames) == 1
    claim = inspect(book)["active"]
    assert claim["phase"] == "POTENTIALLY_SENT" and claim["share_hold"] == 1


@pytest.mark.parametrize(
    "mode",
    (
        "status_only",
        "no_status",
        "no_fee",
        "lost",
        "wrong_client",
        "partial",
        "zero",
        "pending_short",
        "price_conflict",
        "excess_fee",
        "orphan_fee",
        "fee_revision",
    ),
)
def test_ambiguous_dispatch_fences_register(book, run, tty, mode):
    order, _ = run
    try:
        assert order(mode=mode)["phase"] == "POTENTIALLY_SENT"
    except ValueError:
        pass
    state = inspect(book)
    assert state["active"]["phase"] == "POTENTIALLY_SENT" and state["active"]["cash_hold"] == 105
    assert not state["history"] and not state["retry_authorized"]
    with pytest.raises(ValueError):
        order(oid=301)
    with pytest.raises(ValueError):
        reg.retire_presend(book, P.account, P.client_id, tty[0])


@pytest.mark.parametrize(
    "mode",
    (
        "live",
        "account",
        "unexpected_position",
        "funds",
        "account_collapsed",
        "funds_collapsed",
        "quote_collapsed",
    ),
)
def test_presend_risk_denials_require_controlled_retirement(book, run, tty, mode):
    order, peers = run
    with pytest.raises(ValueError):
        order(mode=mode)
    assert not any(c == 203 for c, _ in peers[-1].frames)
    assert inspect(book)["active"]["phase"] == "CLAIMED"
    reg.retire_presend(book, P.account, P.client_id, tty[0])
    assert order(oid=302)["phase"] == "ARCHIVED"


@pytest.mark.parametrize("side", (Side.BUY, Side.SELL))
@pytest.mark.parametrize(
    "mode",
    ("funds_underscore", "funds_whitespace", "position_lexeme", "tick_whitespace", "tick_rounded"),
)
def test_invalid_native_financial_inputs_block_before_a_write(book, run, side, mode):
    order, peers = run
    if side is Side.SELL:
        assert order()["phase"] == "ARCHIVED"
    with pytest.raises(ValueError):
        order(side, 301, mode)
    assert not any(code == 203 for code, _ in peers[-1].frames)
    assert inspect(book)["active"]["phase"] == "CLAIMED"


def test_stop_during_owner_review(book, run, monkeypatch, tty):
    order, peers = run
    stop = rt.SessionStop()
    reader = OperatorTerminal.read

    def stop_read(self, prompt, **kw):
        if "APPROVE PAPER BUY" in prompt:
            stop.stop()
        return reader(self, prompt, **kw)

    monkeypatch.setattr(OperatorTerminal, "read", stop_read)
    with pytest.raises(ValueError):
        order(stop=stop)
    assert not any(c == 203 for c, _ in peers[0].frames)
    assert inspect(book)["active"]["phase"] == "CLAIMED"


def test_detached_match_never_serves_as_approval(book, run, monkeypatch, tty):
    order, peers = run
    reader = OperatorTerminal.read
    monkeypatch.setattr(
        OperatorTerminal,
        "read",
        lambda self, prompt, **kw: (
            "MATCHED" if "APPROVE PAPER" in prompt else reader(self, prompt, **kw)
        ),
    )
    with pytest.raises(ValueError, match="owner_denied"):
        order()
    assert not any(c == 203 for c, _ in peers[0].frames)
    assert not inspect(book)["trading_authorized"]


@pytest.mark.parametrize("phase", ("allocated", "directory_created", "declared"))
def test_process_exit_between_durable_boundaries(book, tty, phase):
    pid = os.fork()
    if pid == 0:
        with reg._open(book, P.account, P.client_id) as owner:
            if phase == "declared":
                folder, _ = owner.claim(Side.BUY, D(100), D(5))
                owner.declare(folder, {"order_id": 301})
            else:
                event = dict(
                    session="c" * 32, key="d" * 32, side="buy", limit=D(100), fee_budget=D(5)
                )
                owner.append("START", event)
                if phase == "directory_created":
                    (book / event["session"]).mkdir(mode=0o700)
            os._exit(23)
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 23
    if phase == "declared":
        assert inspect(book)["active"]["status"] == "UNKNOWN"
        with pytest.raises(ValueError):
            reg.retire_presend(book, P.account, P.client_id, tty[0])
    else:
        reg.retire_presend(book, P.account, P.client_id, tty[0])
        assert inspect(book)["history"][0]["phase"] == "RETIRED_NOT_SENT"


def test_no_share_double_claim_after_unknown_sale(book, run):
    order, peers = run
    assert order()["phase"] == "ARCHIVED"
    assert order(Side.SELL, 301, "lost")["phase"] == "POTENTIALLY_SENT"
    assert inspect(book)["active"]["share_hold"] == 1
    for side in (Side.SELL, Side.BUY):
        with pytest.raises(ValueError, match="previous_session_frozen"):
            order(side, 302)
        assert not peers[-1].frames


def test_opening_share_claim_fences_sale(tmp_path):
    root = tmp_path / "share-holds"
    reg.enroll_synthetic(
        root,
        P.account,
        P.client_id,
        opening_cash_holds=D(8),
        opening_share_holds=1,
        previous_order_id=300,
    )
    with reg._open(root, P.account, P.client_id) as owner:
        # Assess an already observed single share against the pre-existing claim.
        with pytest.raises(ValueError, match="share_already_reserved"):
            reg._transition(
                owner.header,
                owner.state | {"inventory": 1},
                "START",
                dict(session="a" * 32, key="b" * 32, side="sell", limit=D(100), fee_budget=D(1)),
            )


@pytest.mark.parametrize(
    "mode,oid,expected",
    (
        ("filled", 300, "CLAIMED"),
        ("reused_perm", 301, "POTENTIALLY_SENT"),
        ("reused_exec", 301, "POTENTIALLY_SENT"),
    ),
)
def test_stale_broker_ids(book, run, mode, oid, expected):
    order, peers = run
    assert order()["phase"] == "ARCHIVED"
    with pytest.raises(ValueError):
        order(Side.SELL, oid, mode)
    assert inspect(book)["active"]["phase"] == expected
    assert sum(c == 203 for c, _ in peers[-1].frames) == int(expected == "POTENTIALLY_SENT")


def test_stop_after_first_physical_byte(book, run, monkeypatch):
    import threading

    stop = rt.SessionStop()
    send = FakeSocket.send
    killed = threading.Event()

    def limited(self, data):
        if len(data) >= 8 and int.from_bytes(data[4:8], "big") == 203:
            size = send(self, data[:1])

            def kill():
                stop.control.fence()
                killed.set()
                stop.stop()

            threading.Thread(target=kill).start()
            assert killed.wait(1)
            return size
        return send(self, data)

    monkeypatch.setattr(FakeSocket, "send", limited)
    with pytest.raises(ValueError):
        run[0](stop=stop)
    assert inspect(book)["active"]["status"] == "UNKNOWN"
    assert not any(c == 203 for c, _ in run[1][0].frames)


def test_source_change_during_connection_consent(book, run, monkeypatch, tty):
    reader = OperatorTerminal.read

    def change_source(self, prompt, **kw):
        if "CONNECT SYNTHETIC" in prompt:
            monkeypatch.setattr(rt, "source_digest", lambda _: "f" * 64)
        return reader(self, prompt, **kw)

    monkeypatch.setattr(OperatorTerminal, "read", change_source)
    with pytest.raises(ValueError, match="source_changed"):
        run[0]()
    assert run[1][0].frames == []


def test_funds_ceiling_and_subcent_limits(book):
    with reg._open(book, P.account, P.client_id) as owner:
        for limit in (D("1988"), D("100.0001")):
            with pytest.raises(ValueError):
                owner.claim(Side.BUY, limit, D(1))
    assert inspect(book)["active"] is None


def test_real_controlling_tty_one_order(book, run):
    import re
    import select
    import signal
    from contextlib import closing
    from time import monotonic

    pid, fd = os.forkpty()
    if pid == 0:
        OperatorTerminal.read = TTY_READ
        try:
            with closing(OperatorTerminal()) as terminal:
                result = run[0](terminal=terminal)
            os._exit(0 if result["phase"] == "ARCHIVED" else 2)
        except BaseException as exc:
            os.write(2, repr(exc).encode())
            os._exit(3)
    transcript = b""
    try:
        for verb in (b"CONNECT SYNTHETIC PAPER", b"APPROVE PAPER BUY"):
            deadline = monotonic() + 12
            while not (
                match := re.search(rb"Type exactly: (" + verb + rb" [0-9a-f]{64})", transcript)
            ):
                remaining = deadline - monotonic()
                assert remaining > 0 and select.select([fd], [], [], remaining)[0]
                data = os.read(fd, 65536)
                assert data, transcript
                transcript += data
            os.write(fd, match[1] + b"\n")
        deadline = monotonic() + 12
        while not (finished := os.waitpid(pid, os.WNOHANG))[0]:
            assert monotonic() < deadline, transcript.decode(errors="replace")
            if select.select([fd], [], [], 0.05)[0]:
                transcript += os.read(fd, 65536)
        _, code = finished
        pid = None
        assert os.waitstatus_to_exitcode(code) == 0
    finally:
        if pid is not None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)
    assert inspect(book)["history"][0]["phase"] == "ARCHIVED"


def test_archived_buy_approval_cannot_authorize_new_synthetic_sell(book, run, tty, monkeypatch):
    order, peers = run
    read = OperatorTerminal.read
    approved = {}

    def replay_old_approval(self, prompt, **kwargs):
        phrase = read(self, prompt, **kwargs)
        verb, digest = phrase.rsplit(" ", 1)
        if verb == "APPROVE PAPER BUY":
            approved["buy"] = digest
        if verb == "APPROVE PAPER SELL":
            assert digest != approved["buy"]
            return f"{verb} {approved['buy']}"
        return phrase

    monkeypatch.setattr(OperatorTerminal, "read", replay_old_approval)
    assert order()["phase"] == "ARCHIVED"
    with pytest.raises(ValueError, match="owner_denied_or_expired"):
        order(Side.SELL, 301)
    assert not any(code == 203 for code, _ in peers[-1].frames)
    result = inspect(book)
    assert len(result["history"]) == 1
    assert result["active"]["phase"] == "CLAIMED"
    assert result["active"]["session"] != result["history"][0]["session"]


def test_legacy_archives_keep_original_hash_contract(tmp_path):
    root = tmp_path / "synthetic"
    reg.enroll_synthetic(
        root,
        "DU123",
        17,
        opening_cash_holds=D(12),
        opening_share_holds=0,
        previous_order_id=0,
    )
    with reg._open(root, "DU123", 17) as book:
        folder, _ = book.claim(Side.BUY, D(100), D(5))
        book.declare(folder, {"order_id": 1})
        for name in (reg.ATTEMPT, reg.ATTEMPT + ".lock", "native.sqlite3", "native.sqlite3.lock"):
            path = folder / name
            path.write_bytes(b"legacy bytes")
            path.chmod(0o600)
        legacy = dict(
            session=folder.name, perm_id=12, exec_ids=("legacy.01",), artifacts=reg._files(folder)
        )
        # Encode the predecessor's historical row with its original checkpoint shape.
        state = reg._transition(book.header, book.state, "DONE", legacy)
        book.store.append("DONE", legacy, state)
    before = (root / reg.DB).read_bytes()
    with reg._open(root, "DU123", 17) as reopened:
        assert reopened.state == state and reopened.state["retained"] == 117
    assert (root / reg.DB).read_bytes() == before
    (folder / "native.sqlite3").write_bytes(b"changed")
    with pytest.raises(ValueError, match="archive_changed"):
        reg.inspect_register(root, "DU123", 17)
