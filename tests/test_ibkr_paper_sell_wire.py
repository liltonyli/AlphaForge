"""Fictional full issuer and physical packets under the SDK verifier's socket-denial hook."""

import hashlib
import os
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from threading import Timer
from types import SimpleNamespace as R

import pytest
from test_ibkr_native_execution import contract, execution, raw_fields
from test_ibkr_paper_buy_presend import failed_slot as failed_slot
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_buy_wire import full_peer
from test_ibkr_paper_local_recovery import close
from test_ibkr_paper_local_recovery import local_slot as local_slot
from test_ibkr_paper_sell import LINK, P, xml

import alphaforge.ibkr.paper_sell as sell
import alphaforge.ibkr.paper_sell_runtime as runtime
import alphaforge.ibkr.runtime_lease as leases
from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.paper_buy import OwnerApproval, RuntimeBinding, digest
from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE
from alphaforge.ibkr.paper_buy_runtime import _sdk_order
from alphaforge.ibkr.paper_buy_successor import start_successor
from alphaforge.ibkr.paper_sell_history import HISTORY, load_link
from alphaforge.paper.storage import StateStore


def synthetic_peer(sdk, fake, mode):
    from ibapi.protobuf.Contract_pb2 import Contract
    from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
    from ibapi.protobuf.PlaceOrderRequest_pb2 import PlaceOrderRequest
    from ibapi.protobuf.Position_pb2 import Position

    peer = full_peer(
        sdk, fake, P, summary_tags=("AvailableFunds",), cash_values={"AvailableFunds": "2000"}
    )
    previous = peer.reply
    peer.short = 65536
    peer.fragment = 4096

    def classic(num, name, args):
        return peer.framed(num.to_bytes(4, "big") + b"\0".join(raw_fields(name, args)) + b"\0")

    def status(label, filled=0, price=0):
        return sdk.comm.make_msg_proto(
            203,
            OrderStatus(
                orderId=300,
                status=label,
                filled=str(filled),
                remaining=str(1 - filled),
                avgFillPrice=price,
                lastFillPrice=price,
                permId=123456,
                clientId=P.client_id,
                parentId=0,
                whyHeld="",
                mktCapPrice=0,
            ).SerializeToString(),
        )

    delayed = []
    if mode == "v10_failure":
        from ibapi.protobuf.ErrorMessage_pb2 import ErrorMessage

        info = sdk.comm.make_msg_proto(
            204,
            ErrorMessage(
                id=-1, errorTime=1, errorCode=2104, errorMsg="Synthetic data farm ready"
            ).SerializeToString(),
        )
        original_recv = peer.recv

        def recv(size):
            with peer.condition:
                if not peer.inbound and not peer.closed:
                    peer.condition.wait(timeout=0.01)
                if not peer.inbound:
                    if peer.closed:
                        return b""
                    raise TimeoutError("synthetic idle")
                frame_size = 4 + int.from_bytes(peer.inbound[:4], "big")
                code = int.from_bytes(peer.inbound[4:8], "big")
                # Two initialization reads, one farm-status burst, separate summary
                # reads and the historical coalesced Position + PositionEnd.
                length = {204: len(info) * 8, 261: frame_size + 8}.get(code, frame_size)
                return original_recv(min(size, length))

        peer.recv = recv

    def reply(peer, code):
        if mode == "v10_failure" and code == 262:
            delayed.append(previous(peer, code))
            return b""
        if mode == "v10_failure" and code == 201:
            return info * 8 + b"".join(delayed)
        if code == 271 and mode == "wrong_managed_account":
            return previous(peer, code).replace(P.account.encode(), b"DU000000")
        if code == 261:
            if mode == "empty":
                return previous(peer, code)
            row = Position(
                account=P.account if mode != "account" else "DU11111",
                position="0.5" if mode == "short_position" else "1",
                avgCost=718.33,
                contract=Contract(
                    conId=999 if mode == "contract" else 756733,
                    symbol="SPY",
                    secType="STK",
                    currency="USD",
                    exchange="SMART",
                    primaryExch="ARCA",
                ),
            )
            if mode in {"omitted_primary", "v10_failure"}:
                if mode == "v10_failure":
                    # Explicit positive quantity preserves the published 77-byte
                    # frame length with this shorter fictional account identifier.
                    row.position = "+1"
                row.contract.ClearField("primaryExch")
                row.contract.exchange = "ARCA"
                row.contract.localSymbol = row.contract.tradingClass = "SPY"
                row.contract.strike = 0
            packet = sdk.comm.make_msg_proto(261, row.SerializeToString())
            if mode == "no_position_end":
                return packet
            if mode == "v10_failure":
                delayed.append(packet + previous(peer, code))
                return b""
            return packet + previous(peer, code)
        if mode == "v10_failure" and code in (216, 209, 201):
            return b""
        if code == 216 and mode == "no_order_end":
            return b""
        if code == 216 and mode in {"other_order", "manual_order"}:
            from ibapi.protobuf.OpenOrder_pb2 import OpenOrder

            opened = OpenOrder(orderId=53)
            opened.contract.CopyFrom(
                Contract(conId=756733, symbol="SPY", secType="STK", currency="USD")
            )
            opened.order.orderId, opened.order.clientId = 53, (0 if mode == "manual_order" else 19)
            opened.order.account, opened.order.permId = P.account, 12348
            opened.order.totalQuantity, opened.order.action = "1", "SELL"
            opened.order.parentId = 0
            opened.orderState.status = "Submitted"
            return sdk.comm.make_msg_proto(205, opened.SerializeToString()) + previous(peer, code)
        if code != 203:
            return previous(peer, code)
        decoded = PlaceOrderRequest.FromString(peer.frames[-1][1])
        o = decoded.order
        assert (
            decoded.orderId,
            decoded.contract.conId,
            o.orderType,
            o.tif,
            o.action,
            o.account,
            o.outsideRth,
            o.transmit,
            o.totalQuantity,
            o.lmtPrice,
        ) == (300, 756733, "LMT", "DAY", "SELL", P.account, False, True, "1", 100)
        assert o.orderRef != LINK.order_ref
        if mode == "lost":
            return b""
        if mode in {"submitted", "regression"}:
            return status("Submitted") + status(
                "Submitted" if mode == "submitted" else "PendingSubmit"
            )
        q = D("0.5") if mode in {"partial", "two_fills", "wrong_partial_status"} else D(1)
        x = execution(
            orderId=300,
            clientId=P.client_id,
            permId=123456,
            acctNumber=P.account,
            price=101.0,
            avgPrice=99.0 if mode == "exec_avg" else 101.0,
            shares=q,
            cumQty=q,
            side="SLD",
            orderRef=o.orderRef if mode != "wrong_ref" else LINK.order_ref,
        )
        fill = classic(11, "execDetails", (-1, contract(), x))

        def fee(value):
            return classic(
                59,
                "commissionAndFeesReport",
                (R(execId=x.execId, commissionAndFees=value, currency="USD"),),
            )

        if mode in {"two_fills", "wrong_partial_status"}:
            first = status("Submitted", q, 103 if mode == "wrong_partial_status" else 101)
            first += fill + fee(0.12)
            x.execId, x.cumQty = "fictional.second.01", D(1)
            second = classic(11, "execDetails", (-1, contract(), x))
            return first + second + fee(0.12) + status("Filled", 1, 101)
        if mode == "correction":
            x.execId = "fictional.fill.02"
            return fill + classic(11, "execDetails", (-1, contract(), x))
        if mode == "fee_conflict":
            return fill + fee(0.12) + fee(0.13)
        if mode == "wrong_price":
            return status("Filled", 1, 103) + fill + fee(0.12)
        if mode == "fee_first":
            return fee(0.12) + fill
        if mode == "late_fee":
            Timer(0.080, peer.push, args=(fee(0.12),)).start()
            return fill
        if mode == "filled":
            return status("Submitted") + fill + status("Filled", 1, 101) + fee(0.12)
        return (
            status("Submitted")
            + fill
            + (b"" if mode == "missing_fee" else fee(0.12))
            + (fill + fee(0.12) if mode == "duplicate" else b"")
        )

    peer.reply = reply
    return peer


@pytest.fixture
def harness(sdk, request, tmp_path, monkeypatch):
    # Exercise the historical issuer only inside the socket-denied fake peer.
    monkeypatch.setattr(runtime, "refuse_unanchored_sell", lambda: None)
    root = tmp_path / "synthetic-sell"
    root.mkdir(mode=0o700)
    for name in ("AlphaForge_First_Paper_BUY.xml", "preserved-buy.sqlite3"):
        (root / name).touch(mode=0o600)
        (root / name).write_bytes(b"synthetic")
    monkeypatch.setattr(runtime, "sell_root", lambda: root)
    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")
    pin = hashlib.sha256(b"synthetic").hexdigest()
    real_loader = load_link
    monkeypatch.setattr(
        runtime, "load_link", lambda *_: replace(LINK, xml_sha256=pin, slot_sha256=pin)
    )
    monkeypatch.setattr(runtime, "OBSERVE_NS", 250_000_000)
    monkeypatch.setattr(sell, "require_rth", lambda _: None)
    monkeypatch.setattr(runtime, "require_rth", lambda _: None)
    monkeypatch.setattr(runtime, "rth_close", lambda t: t + timedelta(hours=1))
    monkeypatch.setattr(runtime, "_socket_pending", lambda sock: bool(sock.inbound or sock.closed))

    def prepare(mode, materials=None, *, real_terminal=False, source_pin="d" * 64):
        if mode in {"no_position_end", "no_order_end"}:
            original_wait = runtime._wait

            def bounded_wait(boundary, capture, predicate, deadline):
                return original_wait(
                    boundary,
                    capture,
                    predicate,
                    min(deadline, runtime.monotonic_ns() + 500_000_000),
                )

            monkeypatch.setattr(runtime, "_wait", bounded_wait)
        xml_pin = slot_pin = pin
        if materials:
            statement, database = materials
            (root / "AlphaForge_First_Paper_BUY.xml").write_bytes(statement)
            (root / "preserved-buy.sqlite3").write_bytes(database)
            xml_pin, slot_pin = (hashlib.sha256(b).hexdigest() for b in materials)
            monkeypatch.setattr(runtime, "load_link", real_loader)
        peer = synthetic_peer(sdk, request.getfixturevalue("readiness_fake_socket"), mode)

        def init(self, check, guard):
            self.check, self.guard, self.test_factory, self.opened = (
                check,
                guard,
                lambda: peer,
                False,
            )

        monkeypatch.setattr(runtime._SellActivation, "__init__", init)
        original_send = peer.send
        sending = []

        def send(data):
            if sending and mode in {"partial_write", "pending_short"}:
                if mode == "pending_short":
                    pytest.fail("second physical chunk after late ingress")
                raise OSError("synthetic short write")
            if len(data) >= 8 and int.from_bytes(data[4:8], "big") == 203:
                if mode == "zero":
                    return 0
                if mode in {"partial_write", "pending_short"}:
                    sending.append(True)
                    n = original_send(data[:1])
                    if mode == "pending_short":
                        peer.push(b"\x00")
                    return n
            return original_send(data)

        peer.send = send
        source_changed = []

        def read(_, prompt, **kwargs):
            if "MINIMUM_LIMIT" in prompt:
                return "100 5 0"
            if "APPROVE PAPER SELL" in prompt:
                if mode in ("deny", "omitted_primary"):
                    return "MATCHED"
                if mode == "source_change":
                    source_changed.append(True)
                if mode == "evidence_change":
                    (root / "preserved-buy.sqlite3").write_bytes(b"changed")
                if mode == "evidence_sidecar":
                    (root / "preserved-buy.sqlite3-wal").touch(mode=0o600)
                if mode == "late_position":
                    from ibapi.protobuf.Position_pb2 import Position

                    changed = Position(account=P.account, position="0", avgCost=0)
                    peer.push(sdk.comm.make_msg_proto(261, changed.SerializeToString()))
            answer = prompt.split("Type exactly: ")[-1].strip()
            clock = kwargs.get("accepted_clock")
            return (answer, clock()) if clock is not None else answer

        if not real_terminal:
            monkeypatch.setattr(OperatorTerminal, "read", read)

        def source():
            if source_changed:
                raise ValueError("synthetic source change")

        def run():
            terminal = (
                OperatorTerminal() if real_terminal else OperatorTerminal.__new__(OperatorTerminal)
            )
            try:
                return runtime.run_owner(
                    sdk,
                    terminal,
                    source_sha256=source_pin,
                    deployment_sha256="e" * 64,
                    check_source=source,
                    xml_pin=xml_pin,
                    slot_pin=slot_pin,
                )
            finally:
                if real_terminal:
                    terminal.close()

        return run, peer, root

    return prepare


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("filled", "FILLED_OBSERVED"),
        ("submitted", "OPEN/PENDING"),
        ("lost", "UNKNOWN"),
        ("partial", "PARTIAL"),
        ("missing_fee", "FILLED_FEES_PENDING"),
        ("duplicate", "FILLED_OBSERVED"),
        ("late_fee", "FILLED_OBSERVED"),
        ("fee_first", "FILLED_OBSERVED"),
        ("fee_conflict", "CONFLICT"),
        ("wrong_price", "CONFLICT"),
        ("exec_avg", "CONFLICT"),
        ("two_fills", "FILLED_OBSERVED"),
        ("wrong_partial_status", "CONFLICT"),
        ("correction", "CONFLICT"),
    ],
)
def test_owned_sell_native_wire(harness, mode, expected):
    run, peer, root = harness(mode)
    state = run()
    assert state["status"] == expected and state["transmission"] == "POTENTIALLY_SENT"
    assert (
        state["approval_consumed"]
        and state["reserved_shares"] == 1
        and not state["retry_authorized"]
    )
    assert len([1 for id, _ in peer.frames if id == 203]) == 1
    assert (root / "native.sqlite3").exists() == (mode != "lost")
    header, entries, checkpoint = read_slot(root / "sell.sqlite3")
    assert checkpoint == state and header["sell_authorized"] is False
    inspected = sell.inspect_sell(root)
    assert inspected["complete_write"] and inspected["status"] == expected
    assert any(v.get("event") == "send_declaration" for _, v in entries)
    if mode != "lost":
        assert any(v.get("event") == "native_packet" for _, v in entries)
    with pytest.raises(ValueError, match="existing_attempt"):
        run()


@pytest.mark.parametrize(
    "mode,declared",
    [
        (k, False)
        for k in (
            "empty",
            "account",
            "contract",
            "short_position",
            "other_order",
            "manual_order",
            "deny",
            "source_change",
            "evidence_change",
            "evidence_sidecar",
            "wrong_managed_account",
            "no_position_end",
            "no_order_end",
            "late_position",
        )
    ]
    + [(k, True) for k in ("wrong_ref", "regression", "zero", "partial_write", "pending_short")],
)
def test_denial_and_uncertain_write(harness, mode, declared):
    run, peer, root = harness(mode)
    with pytest.raises((ValueError, OSError)):
        run()
    _, entries, state = read_slot(root / "sell.sqlite3")
    assert state["approval_consumed"] is declared
    assert (state["transmission"] == "POTENTIALLY_SENT") is declared
    assert not state["retry_authorized"] and state["reserved_shares"] == 1
    assert sum(id == 203 for id, _ in peer.frames) == int(mode in {"wrong_ref", "regression"})
    if mode in {"zero", "partial_write", "pending_short"}:
        records = [
            r
            for _, v in entries
            for r in v.get("wire", ())
            if r["operation"] == "placeOrder" and r["direction"] == "outbound"
        ]
        assert len(records) == 1 and not records[0]["complete"]
        assert records[0]["written_bytes"] == int(mode != "zero")
    with pytest.raises(ValueError, match="existing_attempt"):
        run()


@pytest.mark.parametrize("after", [True, False])
def test_crash_at_commit(harness, monkeypatch, after):
    run, peer, root = harness("lost")
    original = StateStore.append

    def crash(store, kind, event, state):
        if event.get("event") == "send_declaration":
            if after:
                original(store, kind, event, state)
            raise KeyboardInterrupt()
        return original(store, kind, event, state)

    monkeypatch.setattr(StateStore, "append", crash)
    with pytest.raises((ValueError, KeyboardInterrupt)):
        run()
    _, entries, state = read_slot(root / "sell.sqlite3")
    assert state["approval_consumed"] is after and state["reserved_shares"] == 1
    assert sell.inspect_sell(root)["approval_consumed"] is after
    assert any(e.get("event") == "admission_sources" for _, e in entries)
    assert not any(code == 203 for code, _ in peer.frames)
    with pytest.raises(ValueError, match="existing_attempt"):
        run()


@pytest.mark.parametrize("after", [False, True])
def test_process_death_at_send_declaration(harness, monkeypatch, after):
    run, peer, root = harness("lost")
    original = StateStore.append
    original_send = peer.send

    def crash(store, kind, event, state):
        if event.get("event") == "send_declaration":
            if after:
                original(store, kind, event, state)
            os._exit(73)  # No cleanup, disconnect or final journal append.
        return original(store, kind, event, state)

    def send(data):
        if len(data) >= 8 and int.from_bytes(data[4:8], "big") == 203:
            os._exit(75)
        return original_send(data)

    pid = os.fork()
    if pid == 0:
        try:
            monkeypatch.setattr(StateStore, "append", crash)
            peer.send = send
            run()
        finally:
            os._exit(74)
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 73
    inspected = sell.inspect_sell(root)
    assert inspected["phase"] == ("DECLARED" if after else "APPROVED")
    assert inspected["transmission"] == ("POTENTIALLY_SENT" if after else "NOT_SENT")
    assert inspected["status"] == ("UNKNOWN" if after else "NOT_SENT")
    assert inspected["approval_consumed"] is after and not inspected["write_recorded"]
    assert inspected["reserved_shares"] == 1 and not inspected["retry_authorized"]
    with pytest.raises(ValueError, match="existing_attempt"):
        run()


def test_review_and_approval_expire_at_session_close(harness, monkeypatch):
    run, _, root = harness("lost")
    close = datetime.now(UTC) + timedelta(seconds=5)
    monkeypatch.setattr(runtime, "rth_close", lambda _: close)
    run()
    _, events, _ = read_slot(root / "sell.sqlite3")
    [prepared] = [payload for kind, payload in events if kind == "PREPARED"]
    assert prepared["review"]["expires_at"] == prepared["approval"]["expires_at"] == close


@pytest.mark.parametrize("approve", [True, False])
def test_controlling_terminal_approves_only_exact_fresh_sell(harness, approve):
    import re
    import select
    import signal
    from time import monotonic

    run, peer, root = harness("filled", real_terminal=True)
    pid, terminal = os.forkpty()
    if pid == 0:
        result = 91
        try:
            state = run()
            if approve and state["status"] == "FILLED_OBSERVED":
                result = 0
        except Exception as exc:
            if not approve and isinstance(exc, ValueError) and str(exc) == "sell_owner_denied":
                result = 0
            else:
                os.write(2, repr(exc).encode())
        finally:
            observed_writes = sum(code == 203 for code, _ in peer.frames)
            os._exit(result if observed_writes == int(approve) else 92)
    transcript = b""
    try:
        for marker, reply in (
            (rb"if unknown, stop\):", lambda m: b"100 5 0"),
            (rb"Type exactly: (CONNECT PAPER SELL DU[0-9]+ [0-9a-f]{32})", lambda m: m[1]),
            (
                rb"Type exactly: (APPROVE PAPER SELL [0-9a-f]{64})",
                lambda m: m[1] if approve else b"MATCHED",
            ),
        ):
            deadline = monotonic() + 15
            while not (match := re.search(marker, transcript)):
                remaining = deadline - monotonic()
                assert remaining > 0 and select.select([terminal], [], [], remaining)[0]
                chunk = os.read(terminal, 65536)
                assert chunk, transcript.decode(errors="replace")
                transcript += chunk
            os.write(terminal, reply(match) + b"\n")
        deadline = monotonic() + 15
        while not (finished := os.waitpid(pid, os.WNOHANG))[0]:
            assert monotonic() < deadline, transcript.decode(errors="replace")
            if select.select([terminal], [], [], 0.05)[0]:
                transcript += os.read(terminal, 65536)
        _, status = finished
        pid = None
        assert os.waitstatus_to_exitcode(status) == 0, transcript.decode(errors="replace")
    finally:
        if pid is not None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(terminal)
    inspected = sell.inspect_sell(root)
    assert inspected["approval_consumed"] is approve
    assert inspected["write_recorded"] is approve


@pytest.fixture
def synthetic_buy_materials(sdk, local_slot, monkeypatch, tmp_path):
    from time import monotonic_ns

    from alphaforge.ibkr.runtime_lease import LocalClientLease

    path, previous, _ = local_slot
    close(local_slot, sdk, monkeypatch)
    p = replace(
        previous, key=LINK.order_ref, session=LINK.session, limit=D(720), maximum_risk=D(2000)
    )
    with LocalClientLease(p.client_id) as lease:
        binding = RuntimeBinding(
            p.account, p.client_id, p.session, lease.epoch, "a" * 64, "b" * 64, "PAPER"
        )
        slot = start_successor(
            path,
            p,
            binding,
            lease,
            consent_at=datetime.now(UTC),
            financial_profile=FUNCTIONAL_PROFILE,
            clock=lambda: datetime.now(UTC),
            monotonic=monotonic_ns,
        )
        try:
            now = slot.state["created_at"]
            r = {
                "proposal": p.content(),
                "binding": asdict(binding),
                "order_id": 42,
                "order_terms": {
                    "action": "BUY",
                    "orderType": "LMT",
                    "tif": "DAY",
                    "outsideRth": False,
                    "transmit": True,
                },
                "financial": {"expires_at": now + timedelta(seconds=30)},
                "quote": {"observed_at": now},
                "financial_profile": FUNCTIONAL_PROFILE,
                "settlement_status": "NOT_VERIFIED",
                "financing_status": "NOT_VERIFIED",
                "strict_contract_pass": False,
            }
            slot.approve(r, OwnerApproval(digest(r), now, now + timedelta(seconds=10)))
            import alphaforge.ibkr.paper_functional_acceptance as functional

            monkeypatch.setattr(functional, "require_rth", lambda _: None)
            slot.dispatch(lambda: r, lambda _: None)
            c, o = _sdk_order(p, 42)
            encode = sdk.client.placeOrder.__globals__["createPlaceOrderRequestProto"]
            wire = sdk.comm.make_msg_proto(203, encode(42, c, o).SerializeToString())
            at = datetime.now(UTC).isoformat()
            slot.record_evidence(
                {
                    "callbacks": (),
                    "capture_failed": False,
                    "problems": (),
                    "wire": (
                        {"operation": "placeOrder", "direction": "write_begin", "acquired_utc": at},
                        {
                            "operation": "placeOrder",
                            "direction": "outbound",
                            "acquired_utc": at,
                            "written_bytes": len(wire),
                            "data": wire.hex(),
                            "complete": True,
                        },
                    ),
                }
            )
            slot.record_evidence({"native": "NO_CONFIRMED_PERMID"})
        finally:
            slot.close()
    root = tmp_path / "synthetic-history"
    root.mkdir(mode=0o700)
    raw = path.read_bytes()
    from zoneinfo import ZoneInfo

    import alphaforge.ibkr.paper_sell_history as history

    stamp = datetime.fromisoformat(at).astimezone(ZoneInfo("America/New_York"))
    day = stamp.strftime("%Y%m%d")
    monkeypatch.setattr(history, "FIRST_TRADE_DATE", day)
    original = (
        xml(p.account, p.key)
        .replace(b"20261124", day.encode())
        .replace(b"131225", stamp.strftime("%H%M%S").encode())
    )

    def write(name, data):
        target = root / name
        target.write_bytes(data)
        target.chmod(0o600)
        return hashlib.sha256(data).hexdigest()

    slot_pin = write("preserved-buy.sqlite3", raw)
    xml_pin = write("AlphaForge_First_Paper_BUY.xml", original)
    link = load_link(root, sdk, xml_pin, slot_pin)
    assert (link.order_ref, link.api_order_id, link.cash_held) == (p.key, 42, p.limit)
    assert path.read_bytes() == raw and HISTORY["sell_authorized"] is False
    with pytest.raises(ValueError, match="evidence_pin"):
        load_link(root, sdk, xml_pin, "0" * 64)
    for changed in (
        original.replace(p.key.encode(), b"e" * 32),
        original.replace(
            stamp.strftime("%H%M%S").encode(),
            (stamp - timedelta(seconds=2)).strftime("%H%M%S").encode(),
        ),
    ):
        new_pin = write("AlphaForge_First_Paper_BUY.xml", changed)
        with pytest.raises(ValueError):
            load_link(root, sdk, new_pin, slot_pin)
    return original, raw, path


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_pinned_successor_copy_and_xml(synthetic_buy_materials, harness):
    original, raw, path = synthetic_buy_materials
    run, peer, _ = harness("filled", (original, raw))
    assert run()["status"] == "FILLED_OBSERVED"
    assert sum(code == 203 for code, _ in peer.frames) == 1
    assert path.read_bytes() == raw


def test_omitted_primary_same_read_reaches_separate_consent(harness, sdk):
    from ibapi.protobuf.Position_pb2 import Position

    from alphaforge.ibkr.callback_bridge import _arguments

    run, peer, root = harness("omitted_primary")
    with pytest.raises(ValueError, match="sell_owner_denied"):
        run()
    _, entries, state = read_slot(root / "sell.sqlite3")
    sources = next(v for _, v in entries if v.get("event") == "admission_sources")
    captures = sources["callbacks"]
    i = next(i for i, c in enumerate(captures) if c["name"] == "positionProtoBuf")
    assert [c["name"] for c in captures[i : i + 4]] == [
        "positionProtoBuf",
        "position",
        "positionEndProtoBuf",
        "positionEnd",
    ]
    (proto,), _ = _arguments(bytes.fromhex(captures[i]["source"]))
    raw = Position.FromString(proto.data)
    assert raw.contract.exchange == "ARCA" and not raw.contract.HasField("primaryExch")
    (_acct, contract, quantity, _cost), _ = _arguments(bytes.fromhex(captures[i + 1]["source"]))
    assert quantity == 1 and contract.primaryExchange == ""
    combined = sdk.comm.make_msg_proto(261, proto.data) + sdk.comm.make_msg_proto(262, b"")
    assert any(
        combined in bytes.fromhex(r["data"]) for r in sources["wire"] if r["direction"] == "inbound"
    )
    assert state["phase"] == "CLAIMED" and not any(code == 203 for code, _ in peer.frames)
