"""Offline operational entry point, using consumed synthetic journals and the pinned SDK."""

import errno
import hashlib
import importlib.util
import io
import json
import os
import re
import runpy
import select
import shutil
import signal
import stat
from contextlib import closing, nullcontext, redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal as D
from time import monotonic
from types import SimpleNamespace

import pytest
import test_ibkr_cash_readonly_wire as cash_wire
from test_ibkr_active_order_observer import rig as rig
from test_ibkr_paper_buy_presend import failed_slot as failed_slot
from test_ibkr_paper_buy_wire import full_peer
from test_ibkr_paper_buy_wire import sdk as sdk
from test_ibkr_paper_local_recovery import close
from test_ibkr_paper_local_recovery import local_slot as local_slot
from test_ibkr_paper_pilot_evidence import pilot_packet as pilot_packet
from test_ibkr_paper_sell import LINK, xml
from test_ibkr_paper_sell_wire import harness as harness
from test_ibkr_reusable_execution import TTY_READ, make_peer
from test_ibkr_sell_postfill import record_incident, statement

from alphaforge.backtesting.models import Side
from alphaforge.ibkr import paper_buy_runtime as buy_runtime
from alphaforge.ibkr import paper_execution as rt
from alphaforge.ibkr import paper_execution_register as reg
from alphaforge.ibkr import paper_operational as op
from alphaforge.ibkr import paper_sell, paper_sell_postfill, paper_sell_runtime, sdk_source
from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.paper_buy_diagnostics import BuyStopped
from alphaforge.ibkr.paper_buy_runtime import _CaptureSession
from alphaforge.ibkr.paper_sell_presend import ORIGINAL_SOURCE
from alphaforge.paper.storage import StorageError

scoped_cash_run = cash_wire.run
TTY_FOREGROUND = OperatorTerminal.require_foreground
ENROLL = "OWNER_REVIEWED ENROLL PAPER HISTORY"
REFRESH = "OWNER_REVIEWED REPLACE CUTOFF"
CONNECT = "CONNECT REAL IBKR PAPER"
APPROVE = "OWNER_APPROVED PAPER BUY"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def buy_materials(sdk, local_slot, monkeypatch, tmp_path):
    from zoneinfo import ZoneInfo

    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
    from ibapi.protobuf.NextValidId_pb2 import NextValidId
    from ibapi.protobuf.TickPrice_pb2 import TickPrice

    from alphaforge.ibkr import paper_functional_acceptance as functional
    from alphaforge.ibkr import paper_sell_history
    from alphaforge.ibkr.paper_buy_financial import FUNCTIONAL_PROFILE, FUNCTIONAL_TAGS
    from alphaforge.ibkr.synthetic_peer import FakeSocket

    path, previous, _ = local_slot
    _, terminal = close(local_slot, sdk, monkeypatch)
    p = replace(
        previous, session=LINK.session, key=LINK.order_ref, limit=D(720), maximum_risk=D(2000)
    )
    peer = full_peer(sdk, FakeSocket, p, mode="lost", summary_tags=FUNCTIONAL_TAGS)
    peer.short, peer.fragment = 65536, 4096
    previous_reply = peer.reply

    def reply(peer, code):
        if code == 271:
            return sdk.comm.make_msg_proto(
                209, NextValidId(orderId=42).SerializeToString()
            ) + sdk.comm.make_msg_proto(
                215, ManagedAccounts(accountsList=p.account).SerializeToString()
            )
        raw = previous_reply(peer, code)
        if code == 201:
            result = b""
            while raw:
                _, frame, raw = sdk.comm.read_msg(raw)
                message = int.from_bytes(frame[:4], "big")
                if message == 201:
                    tick = TickPrice.FromString(frame[4:])
                    tick.price += 620
                    frame = frame[:4] + tick.SerializeToString()
                result += len(frame).to_bytes(4, "big") + frame
            return result
        return raw

    peer.reply = reply

    def activate(self, check, **_kwargs):
        self.check, self.test_factory, self.opened = check, lambda: peer, False

    with monkeypatch.context() as old:
        old.setattr(buy_runtime._BuyActivation, "__init__", activate)
        old.setattr(functional, "require_rth", lambda _: None)
        old.setattr(buy_runtime, "OBSERVATION_NS", 50_000_000)
        state = buy_runtime.run_successor_once(
            p,
            sdk,
            root=path.parent,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            source_check=lambda: None,
            terminal=terminal,
            financial_profile=FUNCTIONAL_PROFILE,
        )
        assert state["status"] == "UNKNOWN"
    raw = path.read_bytes()
    _, entries, _, _ = paper_sell_postfill.read_snapshot(raw)
    wire = entries[-2][1]["payload"]["wire"]
    stamp = datetime.fromisoformat(wire[-1]["acquired_utc"]).astimezone(
        ZoneInfo("America/New_York")
    )
    day = stamp.strftime("%Y%m%d")
    monkeypatch.setattr(paper_sell_history, "FIRST_TRADE_DATE", day)
    return (
        xml(p.account, p.key)
        .replace(b"20261124", day.encode())
        .replace(b"131225", stamp.strftime("%H%M%S").encode()),
        raw,
        path,
    )


@pytest.fixture
def legacy(sdk, buy_materials, harness, tmp_path, monkeypatch):
    xml, buy, buy_path = buy_materials
    run, _, root = harness("v10_failure", (xml, buy), source_pin=ORIGINAL_SOURCE)
    with monkeypatch.context() as old:
        old.setattr(
            paper_sell_runtime._SellCapture,
            "_bootstrap_fields",
            staticmethod(_CaptureSession._bootstrap_fields),
        )
        with pytest.raises(BuyStopped):
            run()
    _, peer, _ = harness("lost", (xml, buy))
    pins = dict(
        source_sha256=paper_sell_postfill.ISSUER_SOURCE,
        deployment_sha256="b" * 64,
        check_source=lambda: None,
        xml_pin=sha(xml),
        slot_pin=sha(buy),
        original_sell_pin=sha((root / "sell.sqlite3").read_bytes()),
        old_deployment="e" * 64,
    )
    record_incident(sdk, pins, peer, monkeypatch)
    path = root / "sell.sqlite3"
    sell_pin = sha(path.read_bytes())
    report = paper_sell_postfill.inspect_postfill(root, sdk, sell_pin)

    sell_xml = statement(
        report["order_reference"], datetime.fromisoformat(report["write_begin_utc"])
    )
    sell_xml = sell_xml.replace(
        b"DU123456",
        paper_sell_postfill.read_snapshot(path.read_bytes())[0]["proposal"]["account"].encode(),
    )
    dest = tmp_path / "PaperSellPostFill" / "AlphaForge_First_Paper_SELL.xml"
    dest.parent.mkdir(mode=0o700)
    dest.touch(mode=0o600)
    dest.write_bytes(sell_xml)
    base = tmp_path / "AlphaForge"
    base.mkdir(mode=0o700)
    for directory in ("PaperSellV12Enrollment", "PaperSellPostFill"):
        (tmp_path / directory).rename(base / directory)
    root.rename(base / "PaperSellV1")
    buy_path.parent.rename(base / "PaperBuyV1")
    monkeypatch.setattr(op, "canonical_root", lambda: base / "PaperBuyV1")
    # Each test owns fresh fictional custody and connects only through synthetic_transport.
    monkeypatch.setattr(rt, "socket", SimpleNamespace(socket=lambda *_: pytest.fail("real socket")))
    monkeypatch.setattr(paper_sell_postfill, "rth_close", lambda t: t + timedelta(hours=1))
    source_pin = rt.source_digest(rt.SOURCE_ROOT)
    monkeypatch.setattr(OperatorTerminal, "require_foreground", lambda *_: None)
    tty = OperatorTerminal.__new__(OperatorTerminal)
    return base, op.HistoryPins(sha(buy), sha(xml), sell_pin, sha(sell_xml)), source_pin, tty


@pytest.fixture
def cutoff(legacy, sdk, pilot_packet):
    base, pins, source, _ = legacy
    deployment = op._deployment(source)
    with op._history(base, sdk, pins) as (history, _):
        fields = dict(
            account=history["account"],
            client_id=history["client_id"],
            source_sha256=source,
            deployment_sha256=deployment,
            **op._pilot_binding(base, history, deployment),
            limit="100.00",
            fee_budget="5.00",
            ceiling="105.00",
            available_funds="1900.00",
            total_cash_value="1900.00",
        )
    fields["pilot_id"] = "f" * 32
    return lambda **changes: pilot_packet(**(fields | changes))


@pytest.fixture
def packet(cutoff, request):
    parameters = getattr(request, "param", "UNVERIFIED")
    return cutoff(**(parameters if isinstance(parameters, dict) else {"grade": parameters}))


@pytest.fixture
def enrolled(legacy, sdk, packet):
    base, pins, source, tty = legacy
    holds = op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    assert holds["buy_cash"] == 720 and holds["successor_sell_shares"] == 1
    with op._open_operational(sdk, source) as book:
        assert book.state["retained"] == sum(
            holds[k] for k in ("buy_cash", "buy_fees", "old_sell_fees", "successor_sell_fees")
        )
        assert not book.state["history"] and book.state["inventory"] == 0
        assert book.header["matched"]["trade_authorized"] is False
    return legacy


@pytest.fixture
def synthetic_transport(legacy, sdk, monkeypatch, packet):
    base, pins, source, tty = legacy
    monkeypatch.setattr(sdk_source, "stage_sdk", lambda _: nullcontext(sdk))
    monkeypatch.setattr(rt, "OBSERVE_NS", 150_000_000)
    monkeypatch.setattr(rt, "require_rth", lambda _: None)
    monkeypatch.setattr(paper_sell, "require_rth", lambda _: None)
    monkeypatch.setattr(rt, "rth_close", lambda t: t + timedelta(hours=1))
    peers = []

    def order(
        side=Side.BUY,
        oid=350,
        mode="filled",
        cli=None,
        limit=D(100),
        stop=None,
        fee_budget=D(5),
        receipt=packet,
    ):
        stop = stop or rt.SessionStop()
        peer = make_peer(sdk, side, oid, mode, stop)
        peers.append(peer)
        if mode == "connection_failure":

            def refuse_connection(endpoint):
                assert endpoint == ("127.0.0.1", 7497)
                raise ConnectionRefusedError("synthetic refusal")

            peer.connect = refuse_connection
        physical_send = peer.send
        peer.order_writes = []

        def record_write(data):
            if len(data) >= 8 and int.from_bytes(data[4:8], "big") == 203:
                peer.order_writes.append(bytes(data))
                if mode == "short":
                    return physical_send(data[:1])
            return physical_send(data)

        peer.send = record_write
        if side is Side.BUY and mode != "unexpected_position":
            from ibapi.protobuf.Contract_pb2 import Contract
            from ibapi.protobuf.Position_pb2 import Position

            previous = peer.reply

            def reply(sock, code):
                data = previous(sock, code)
                if code not in (261, 203):
                    return data
                position = Position(
                    account=peer.account,
                    position="0" if code == 261 else "1",
                    avgCost=0 if code == 261 else 100,
                    contract=Contract(
                        conId=756733,
                        symbol="SPY",
                        secType="STK",
                        currency="USD",
                        exchange="ARCA",
                        strike=0,
                        localSymbol="SPY",
                        tradingClass="SPY",
                    ),
                )
                frame = sdk.comm.make_msg_proto(261, position.SerializeToString())
                return frame + data

            peer.reply = reply

        def socket_only(family, kind):
            assert family == rt.socket.AF_INET and kind == rt.socket.SOCK_STREAM
            return peer

        import socket

        monkeypatch.setattr(
            rt,
            "socket",
            SimpleNamespace(
                socket=socket_only, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM
            ),
        )
        if cli is not None:
            return cli.main(
                [
                    "--execute-paper-once",
                    "--approved-source-sha256",
                    source,
                    "--side",
                    side.value,
                    "--limit",
                    str(limit),
                    "--fee-budget",
                    str(fee_budget),
                    "--cutoff-packet",
                    str(receipt),
                ]
            )
        return rt.run_operational_order(
            tty,
            side=side,
            limit=limit,
            fee_budget=fee_budget,
            packet=receipt,
            source_sha256=source,
            stop=stop,
        )

    return order, peers


@pytest.fixture
def issue(enrolled, synthetic_transport):
    return synthetic_transport


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_enrollment_duplicate_and_rollback(enrolled, sdk, packet, issue):
    base, pins, source, tty = enrolled
    with pytest.raises(ValueError, match="already_enrolled"):
        op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    root = base / op.REGISTER
    with op._open_operational(sdk, source) as book:
        with pytest.raises(StorageError):
            with op._open_operational(sdk, source):
                pytest.fail("competing owner")
        account, client = book.header["account"], book.header["client_id"]
        with pytest.raises(ValueError):
            reg._transition(
                book.header,
                book.state,
                "START",
                dict(
                    session=book.header["legacy_identities"][0],
                    key="e" * 32,
                    cutoff_sha256=book.header["enrollment_cutoff"]["receipt_sha256"],
                    side="buy",
                    limit=D(100),
                    fee_budget=D(5),
                ),
            )
    for cid in (client, client + 1):
        with pytest.raises(ValueError, match="register_profile"):
            reg.inspect_register(root, account, cid)
    backup = (root / reg.DB).read_bytes()
    with pytest.raises((ConnectionRefusedError, ValueError)):
        issue[0](mode="connection_failure")
    assert issue[1][0].order_writes == []
    (root / reg.DB).write_bytes(backup)
    with pytest.raises(ValueError):
        with op._open_operational(sdk, source):
            pytest.fail("database rollback")
    root.rename(base / "relocated")
    with pytest.raises(ValueError, match="already_enrolled"):
        op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_historical_evidence_required(legacy, sdk, packet):
    base, pins, source, tty = legacy

    for field in vars(pins):
        with pytest.raises(ValueError):
            op.enroll_operational(
                sdk, tty, replace(pins, **{field: "0" * 64}), source_sha256=source, packet=packet
            )
    (base / "PaperBuyV1/slot.sqlite3").write_bytes(b"rolled back")
    with pytest.raises(ValueError):
        op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    assert not (base / op.ENROLLMENT).exists()


def pty_session(run, steps):
    """Run the launcher in a fresh process with its own controlling terminal."""
    pid, fd = os.forkpty()
    if pid == 0:
        OperatorTerminal.require_foreground = TTY_FOREGROUND
        OperatorTerminal.read = TTY_READ
        try:
            run()
            os._exit(0)
        except BaseException as exc:
            os.write(2, repr(exc).encode())
            os._exit(3)

    output = b""
    reviews = []
    try:
        for verb, respond in steps:
            pattern = rb"Type exactly: (" + re.escape(verb.encode()) + rb" ([0-9a-f]{64}))"
            end = monotonic() + 15
            while not (match := re.search(pattern, output)):
                assert monotonic() < end and select.select([fd], [], [], end - monotonic())[0], (
                    output[-500:]
                )
                data = os.read(fd, 65536)
                assert data, output[-500:]
                output += data
            reviews.append(output[: match.start()].decode().replace("\r\n", "\n"))
            phrase = match[1].decode("ascii")
            answer = respond(phrase) if respond is not None else phrase
            os.write(fd, answer.encode("ascii") + b"\n")
            output = output[match.end() :]
        end = monotonic() + 15
        while not (finished := os.waitpid(pid, os.WNOHANG))[0]:
            assert monotonic() < end, output[-500:]
            if select.select([fd], [], [], 0.05)[0]:
                output += os.read(fd, 65536)
        pid = None
        assert os.waitstatus_to_exitcode(finished[1]) == 0, output[-500:]
    finally:
        if pid is not None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)
    return reviews


def enroll_cli(cli, source, pins, packet):
    args = ["--enroll-history", "--approved-source-sha256", source, "--cutoff-packet", str(packet)]
    for key, value in vars(pins).items():
        args.extend(["--" + key.replace("_", "-") + "-sha256", value])
    return cli.main(args)


@pytest.fixture
def scoped_pty_packet(packet, tmp_path, tmp_path_factory, sdk, scoped_cash_run, rig, monkeypatch):
    from test_ibkr_active_order_observer import account, frame
    from test_ibkr_paper_cutoff_positions import FLAT
    from test_ibkr_paper_scoped_flow import (
        TOOL,
        export_activity_after_first,
        export_activity_baseline,
        private,
    )

    from alphaforge.ibkr import active_order_observer as observer
    from alphaforge.ibkr.paper_pilot_evidence import _cash_deployment, clock_checkpoint
    from alphaforge.ibkr.paper_scoped_packet import build_scoped_packet

    draft_path = packet / "receipt.json"
    draft = json.loads(draft_path.read_bytes())
    binding = {
        k: draft[k]
        for k in (
            "account",
            "client_id",
            "source_sha256",
            "deployment_sha256",
            "history_sha256",
            "register_sha256",
        )
    }
    acct, source = binding["account"], binding["source_sha256"]
    session = tmp_path_factory.mktemp("scoped").resolve()
    selected_day, lines = export_activity_baseline(session)
    runpy.run_path(str(TOOL))["record_activity_baseline"](session, selected_day)
    first = clock_checkpoint()
    private(session / "first.json", first)

    # Set the two synthetic producers' accounts and funding to match the execution peer.
    make_frame, run_once = cash_wire.frame, cash_wire.cash.run_once

    def cash_frame(sdk, name, code, **fields):
        if name == "AccountSummary":
            fields["value"] = "1900"
        return make_frame(sdk, name, code, **fields)

    def source_bound_run(*args, **kwargs):
        return run_once(*args, **(kwargs | {"source_sha256": source}))

    monkeypatch.setattr(cash_wire, "ACCOUNT", acct)
    monkeypatch.setattr(cash_wire, "frame", cash_frame)
    monkeypatch.setattr(cash_wire.cash, "run_once", source_bound_run)
    cash_result, *_ = scoped_cash_run(deployment_sha256=_cash_deployment(source))
    assert cash_result["status"] == "DIAGNOSTIC_READY"
    rig.boot = frame(209, "NextValidId", orderId=41) + account(acct)
    order_orig = {}
    observer._observe(
        observer.ObserverScope(acct, 19), sdk, rig.activation, private_original=order_orig
    )
    private(session / "orders.json", order_orig | {"source_sha256": source})

    export_activity_after_first(session, first, lines)
    private(session / "positions.csv", FLAT)
    private(session / "config.txt", b"Synthetic local configuration review")
    private(session / "last.json", clock_checkpoint())
    return build_scoped_packet(
        sdk,
        workspace=session,
        draft_path=draft_path,
        binding=binding,
        cash_root=tmp_path / "0",
        cash_capture="a" * 32,
        t0_path=session / "orders.json",
        activity_pdf=session / "activity.pdf",
        portfolio_csv=session / "positions.csv",
        owner_original=packet / "owner.txt",
        config_original=session / "config.txt",
        destination=session / "packet",
    )


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("scoped", [False, True], ids=["v2", "v4"])
def test_operational_single_buy_pty(synthetic_transport, legacy, sdk, cli, packet, scoped, request):
    if scoped:
        packet = request.getfixturevalue("scoped_pty_packet")
    base, pins, source, _ = legacy
    order, peers = synthetic_transport
    (display,) = pty_session(lambda: enroll_cli(cli, source, pins, packet), [(ENROLL, None)])
    manifest = json.loads((packet / "receipt.json").read_bytes())
    shown = json.loads(
        display.split("Cutoff evidence and originals\n")[1].split("\nOwner decision")[0]
    )
    assert (shown["receipt"] if scoped else shown) == manifest
    assert "UNVERIFIED" in display and source in display
    with op._open_operational(sdk, source) as book:
        opening = book.state["retained"]
        assert not book.state["pilot_consumed"]
        assert book.header["pilot"].get("review_policy") == (
            op.POLICY_PAIRED_OWNER if scoped else None
        )

    def first_order():
        with redirect_stdout(io.StringIO()) as out:
            assert order(Side.BUY, 350, cli=cli, receipt=packet) == 0
        public = json.loads(out.getvalue())
        assert public["owner_review"]["status"] == "OWNER_REVIEWED"
        assert public["order_decision"] == "OWNER_APPROVED"
        assert re.fullmatch("[0-9a-f]{64}", public["order_review_sha256"])
        assert D(public["cash_holds_usd"]["total"]) == opening + D(105)
        for private in (str(packet), manifest["account"], manifest["login"]):
            assert private not in out.getvalue()
        assert len(peers) == len(peers[0].order_writes) == 1

    connection, approval = pty_session(first_order, [(CONNECT, None), (APPROVE, None)])
    expected_custody = op.SCOPED_CUSTODY if scoped else op.CUSTODY
    for prompt in (display, connection, approval):
        assert all(statement in prompt for statement in expected_custody)
        assert (op.SCOPED_RESIDUAL in prompt) == scoped
    receipt_hash = sha((packet / "receipt.json").read_bytes())
    assert receipt_hash in connection and receipt_hash in approval
    assert "order_payload_hex" in approval and "native_summary" in approval
    with op._open_operational(sdk, source) as book:
        (archive,) = book.state["history"]
        from alphaforge.ibkr.paper_archive import _unpack

        (done,) = [ev for kind, ev in book.store.read()[1] if kind == "DONE"]
        attempt, native, _ = _unpack(done, None)
        assert (
            done["snapshot_version"] == 1 and done["snapshot_sha256"] == archive["snapshot_sha256"]
        )
        assert native[2]["receipts"] == len(native[1]) == 1
        assert attempt[2]["status"] == "FILLED_OBSERVED" and not attempt[2]["retry_authorized"]
        assert book.state["pilot_consumed"] and not archive["functional_signoff"]
        assert (archive["side"], archive["phase"]) == ("buy", "ARCHIVED")
        assert book.state["retained"] == opening + D(105)
        assert book.header["historical_holds"]["successor_sell_shares"] == 1

    def restart():
        with pytest.raises(ValueError):
            order(Side.BUY, 351, cli=cli, receipt=packet)
        assert len(peers) == 1 and peers[0].endpoint is None and not peers[0].order_writes

    pty_session(restart, [])


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("packet", ["VERIFIED", "UNVERIFIED"], indirect=True)
def test_both_cutoff_grades_buy_once_and_preserve_holds(
    issue, enrolled, sdk, packet, cutoff, monkeypatch
):
    _, _, source, _ = enrolled
    order, peers = issue
    opening = op.inspect_operational(sdk, source)
    assert opening["owner_review"]["bound_at"] == "ENROLLMENT"
    assert opening["order_decision"] == "NO_REGISTERED_ORDER_APPROVAL"
    assert opening["order_review_sha256"] is None
    holds = opening["historical_holds"]
    assert (holds["old_sell_shares"], holds["successor_sell_shares"]) == (0, 1)
    assert tuple(
        holds[field] for field in ("buy_cash", "buy_fees", "old_sell_fees", "successor_sell_fees")
    ) == (D(720), D(5), D(5), D(5))
    assert holds["reserved_lot_buy_ref"] == LINK.order_ref
    assert holds["reserved_lot_buy_ref"] != holds["reserved_lot_sell_ref"]
    assert opening["retained"] == sum(
        holds[field] for field in ("buy_cash", "buy_fees", "old_sell_fees", "successor_sell_fees")
    )
    enrollment_id = sha((packet / "receipt.json").read_bytes())
    manifest = json.loads((packet / "receipt.json").read_bytes())
    renewed = cutoff(grade=manifest["account_wide"]["grade"])
    renewed_id = sha((renewed / "receipt.json").read_bytes())
    assert renewed_id != enrollment_id
    prompts = []
    read = OperatorTerminal.read
    confirm = reg._confirm

    def inspect_prompt(self, text, **kwargs):
        verb, fingerprint = text.rsplit("\nType exactly: ", 1)[1].strip().rsplit(" ", 1)
        expected_verb, review = prompts[-1]
        assert verb == expected_verb and fingerprint == rt.digest(review)
        displayed = text.split("\nType exactly: ", 1)[0].split("\nOwner decision\n")[-1]
        assert json.loads(displayed) == json.loads(json.dumps(review, default=str))
        return read(self, text, **kwargs)

    def capture_review(terminal, review, verb, deadline, **kwargs):
        prompts.append((verb, review))
        return confirm(terminal, review, verb, deadline, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", inspect_prompt)
    monkeypatch.setattr(op, "_confirm", capture_review)
    monkeypatch.setattr(rt, "_confirm", capture_review)
    first = order(receipt=renewed)
    assert [verb for verb, _ in prompts] == [REFRESH, CONNECT, APPROVE]
    _, consent, terms = (entry for _, entry in prompts)
    assert consent["cutoff"] == terms["cutoff"]
    assert terms["cutoff"]["current_account_wide_scope"] == manifest["account_wide"]["grade"]
    assert terms["cutoff"]["receipt_sha256"] == renewed_id
    assert (
        terms["cutoff"]["limit"],
        terms["cutoff"]["fee_budget"],
        terms["cutoff"]["ceiling"],
    ) == (D(100), D(5), D(105))
    assert terms["native_summary"] == {"AvailableFunds": D(1900), "TotalCashValue": D(1900)}
    assert bytes.fromhex(terms["order_payload_hex"]) == peers[0].order_writes[0][8:]
    assert terms["historical_holds"] == holds
    assert (first["phase"], first["status"]) == ("ARCHIVED", "FILLED_OBSERVED")
    assert first["retry_authorized"] is first["trading_authorized"] is False
    assert len(peers[0].order_writes) == 1
    assert consent["current_claim"]["owner_review"]["status"] == "OWNER_REVIEWED"
    assert consent["current_claim"]["owner_review"]["receipt_sha256"] == renewed_id

    result = op.inspect_operational(sdk, source)
    assert result["owner_review"]["bound_at"] == "START"
    assert result["owner_review"]["status"] == "OWNER_REVIEWED"
    assert result["owner_review"]["receipt_sha256"] == renewed_id
    assert result["owner_review"]["review_sha256"] == rt.digest(prompts[0][1])
    assert result["owner_review"]["current_account_wide_scope"] == manifest["account_wide"]["grade"]
    assert result["order_decision"] == first["order_decision"] == "OWNER_APPROVED"
    assert result["order_review_sha256"] == first["order_review_sha256"] == rt.digest(terms)
    assert result["pilot_consumed"] and not result["functional_signoff"]
    assert result["independent_reconciliation"] == "PENDING"
    assert result["historical_holds"] == holds and result["active"] is None
    assert result["retained"] == opening["retained"] + D(105)
    assert D(result["cash_holds_usd"]["active"]) == 0
    assert D(result["cash_holds_usd"]["total"]) == result["retained"]
    (archive,) = result["history"]
    assert archive["session"] == first["session"] and archive["cutoff_sha256"] == renewed_id
    assert (
        archive["functional_signoff"] is False
        and archive["independent_reconciliation"] == "PENDING"
    )
    with op._open_operational(sdk, source) as book:
        assert book.header["enrollment_cutoff"]["receipt_sha256"] == enrollment_id
        assert book.header["enrollment_cutoff"]["owner_review"]["status"] == "OWNER_REVIEWED"

    for side, receipt in ((Side.BUY, packet), (Side.SELL, packet), (Side.BUY, cutoff())):
        with pytest.raises(ValueError):
            order(side, 351, receipt=receipt)
        assert peers[-1].endpoint is None and not peers[-1].order_writes
    assert op.inspect_operational(sdk, source) == result


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize(
    "mode",
    [
        "connection_failure",
        "short",
        "partial",
        "lost",
        "no_status",
        "no_fee",
        "status_only",
        "price_conflict",
        "live",
        "account",
    ],
)
def test_operational_freeze(issue, enrolled, sdk, mode):
    order, peers = issue
    try:
        assert order(mode=mode)["phase"] == "POTENTIALLY_SENT"
    except (ValueError, ConnectionRefusedError):
        pass
    if mode in ("connection_failure", "live", "account"):
        assert peers[0].order_writes == []
    if mode in ("partial", "short", "connection_failure", "live", "account"):
        assert not any(n == 203 for n, _ in peers[0].frames)
    with op._open_operational(sdk, enrolled[2]) as book:
        claim = book.state["active"]
        assert claim["phase"] == (
            "CLAIMED" if mode in ("connection_failure", "live", "account") else "POTENTIALLY_SENT"
        )
        assert claim["cash_hold"] == 105
    with pytest.raises(ValueError):
        order(oid=351)
    assert not peers[-1].frames and peers[-1].endpoint is None


@pytest.fixture
def cli():
    spec = importlib.util.spec_from_file_location(
        "paper_v11_cli", rt.SOURCE_ROOT / "tools/ibkr_paper_operational.py"
    )
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    return cli


def test_default_cli_never_opens_custody_or_sdk(monkeypatch, capsys, cli):
    monkeypatch.setattr(op, "_base", lambda: pytest.fail("default read private files"))
    monkeypatch.setattr(sdk_source, "stage_sdk", lambda _: pytest.fail("default staged SDK"))
    assert cli.main([]) == 0
    assert '"transport": "DISABLED"' in capsys.readouterr().out
    stop = rt.SessionStop()
    with pytest.raises(KeyboardInterrupt), cli.foreground_stop(stop):
        os.kill(os.getpid(), signal.SIGTERM)
    assert stop.interrupted and stop.control.status[3]
    with pytest.raises(ValueError, match="legacy_order_transport_retired"):
        buy_runtime._BuyActivation(lambda: None).open_socket()
    with pytest.raises(ValueError, match="legacy_order_transport_retired"):
        paper_sell_runtime._SuccessorActivation(lambda: None, lambda: None).open_socket()


def test_operational_release_blocks_before_any_side_effect(monkeypatch, cli, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("blocked admission reached a side effect")

    from alphaforge.ibkr import activation_io

    monkeypatch.setattr(op, "_base", forbidden)
    monkeypatch.setattr(rt, "LocalClientLease", forbidden)
    monkeypatch.setattr(sdk_source, "stage_sdk", forbidden)
    monkeypatch.setattr(activation_io, "OperatorTerminal", forbidden)
    monkeypatch.setattr(rt, "socket", SimpleNamespace(socket=forbidden))
    source = rt.source_digest(rt.SOURCE_ROOT)
    pins = op.HistoryPins("a" * 64, "b" * 64, "c" * 64, "d" * 64)
    pins.validate()
    enroll = ["--enroll-history"]
    for key, value in vars(pins).items():
        enroll.extend(["--" + key.replace("_", "-") + "-sha256", value])
    for args in (
        enroll,
        ["--execute-paper-once", "--side", "buy", "--limit", "100", "--fee-budget", "5"],
    ):
        assert cli.main([*args, "--approved-source-sha256", source]) == 2
        assert "cutoff" in capsys.readouterr().err

    with pytest.raises(ValueError, match="operational_release_blocked"):
        op.enroll_operational(None, None, pins, source_sha256=source)
    with pytest.raises(ValueError, match="operational_release_blocked"):
        rt.run_operational_order(
            None, side=Side.BUY, limit=D(100), fee_budget=D(5), source_sha256=source, stop=None
        )
    with pytest.raises(ValueError, match="operational_release_blocked"):
        rt._run_session(
            op._OperationalRegister.__new__(op._OperationalRegister),
            None,
            None,
            None,
            Side.BUY,
            D(100),
            D(5),
            source,
            None,
        )
    with pytest.raises(ValueError, match="pilot_connection_consent_required"):
        rt._PaperActivation(forbidden, forbidden, None).open_socket()


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize(
    "fault",
    [
        "missing_marker",
        "replaced_lock",
        "kill",
        "extra_directory",
        "foreign_native",
        "foreign_native_lock",
    ],
)
def test_declaration_rechecked_at_physical_write(issue, enrolled, sdk, monkeypatch, fault):
    base, pins, source, _ = enrolled
    stop = rt.SessionStop()
    declare = rt._Attempt.declare

    def disturb(slot, review):
        declare(slot, review)
        if fault in ("foreign_native", "foreign_native_lock"):
            name = "native.sqlite3" if fault == "foreign_native" else "native.sqlite3.lock"
            (slot.store.path.parent / name).touch(mode=0o600)
        if fault == "missing_marker":
            (slot.store.path.parent / reg.MARKER).unlink()
        if fault == "extra_directory":
            (base / op.REGISTER / "untracked").mkdir()
        if fault == "replaced_lock":
            lock = base / "PaperBuyV1/slot.sqlite3.lock"
            lock.rename(lock.with_suffix(".changed"))
            lock.touch(mode=0o600)
        if fault == "kill":
            stop.stop()

    monkeypatch.setattr(rt._Attempt, "declare", disturb)
    with pytest.raises((ValueError, OSError)):
        issue[0](stop=stop)
    assert issue[1][0].order_writes == []
    assert (base / op.ENROLLMENT / "3").exists()


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("reply", ["MATCHED", "connection_consent"])
def test_statement_or_connection_consent_never_approves_order(issue, enrolled, sdk, cli, reply):
    order, peers = issue
    accepted = []

    def connect(phrase):
        accepted.append(phrase)
        return phrase

    def refuse():
        with pytest.raises(ValueError, match="owner_denied"):
            order(cli=cli)
        assert peers[0].endpoint is not None and peers[0].order_writes == []

    pty_session(
        refuse,
        [
            (CONNECT, connect),
            (APPROVE, lambda _: accepted[0] if reply == "connection_consent" else reply),
        ],
    )
    state = op.inspect_operational(sdk, enrolled[2])
    assert state["pilot_consumed"] and state["order_decision"] == "NO_REGISTERED_ORDER_APPROVAL"
    with pytest.raises(ValueError):
        order()
    assert peers[0].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_anchor_and_legacy_wire_mutations(enrolled, issue, sdk, packet):
    from copy import deepcopy

    from alphaforge.ibkr.paper_operational_history import verify_buy

    base, _, source, _ = enrolled
    header, entries, state, _ = paper_sell_postfill.read_snapshot(
        (base / "PaperBuyV1/slot.sqlite3").read_bytes()
    )
    ambiguous = deepcopy(entries)
    wire = ambiguous[-2][1]["payload"]["wire"]
    wire[1]["operation"] = "unattributed_order"
    with pytest.raises(ValueError):
        verify_buy(sdk, header, ambiguous, state)
    for field in ("quote", "native_funds", "capacity"):
        damaged = deepcopy(entries)
        review = damaged[4][1]["payload"]["review"]
        if field == "quote":
            review["quote"]["source_sha256"] = "e" * 64
        elif field == "capacity":
            review["financial"]["observed_capacity"] += D("0.01")
        else:
            tag, currency, value = review["native_funds"][0]
            review["native_funds"] = ((tag, currency, value + D(1)), *review["native_funds"][1:])
        with pytest.raises(ValueError, match="legacy_buy_approved_snapshot"):
            verify_buy(sdk, header, damaged, state)
    extra = base / "another-slot"
    extra.mkdir(mode=0o700)
    (extra / "slot.sqlite3").touch(mode=0o600)
    with pytest.raises(ValueError, match="ambiguous_register_sibling"):
        op.inspect_operational(sdk, source)
    (extra / "slot.sqlite3").unlink()
    with pytest.raises(ValueError, match="legacy_operational_enrollment_present"):
        op.refuse_legacy_issuer()
    assert issue[0]()["phase"] == "ARCHIVED"
    (base / op.ENROLLMENT / "1").write_bytes(b"rollback")
    with pytest.raises(ValueError, match="anchor_mismatch"):
        op.inspect_operational(sdk, source)
    (base / op.REGISTER).rename(base / "relocated_register")
    (base / op.ENROLLMENT).rename(base / "relocated_enrollment")
    with pytest.raises(ValueError, match="already_enrolled"):
        op.enroll_operational(sdk, enrolled[3], enrolled[1], source_sha256=source, packet=packet)


def test_historical_totals_ignore_ambient_precision():
    from decimal import localcontext

    with localcontext() as ctx:
        ctx.prec = 3
        assert op._cash_holds(
            dict(
                buy_cash=D("718.99"),
                buy_fees=D("4.99"),
                old_sell_fees=D("5.01"),
                successor_sell_fees=D("5.01"),
            )
        ) == D("734.00")


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_order_must_match_enrolled_cutoff_before_connection(enrolled, issue, cutoff, sdk):
    order, peers = issue
    opening = op.inspect_operational(sdk, enrolled[2])
    for kwargs in (
        {"side": Side.SELL},
        {"limit": D("99.99")},
        {"fee_budget": D("4.99")},
        {"receipt": cutoff(account="DU90909")},
        {"receipt": cutoff(client_id=42)},
        {"receipt": cutoff(source_sha256="a" * 64)},
        {"receipt": cutoff(deployment_sha256="b" * 64)},
        {"receipt": cutoff(history_sha256="c" * 64)},
        {"receipt": cutoff(register_sha256="d" * 64)},
        {"receipt": cutoff(limit="99.00")},
    ):
        with pytest.raises(ValueError):
            order(**kwargs)
        assert peers[-1].endpoint is None and peers[-1].order_writes == []
        assert op.inspect_operational(sdk, enrolled[2]) == opening


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("at", ["connect", "approval", "physical"])
def test_cutoff_expires_during_admission(issue, monkeypatch, at):
    from alphaforge.ibkr import paper_pilot_evidence

    clock = paper_pilot_evidence._clock
    expired = False

    def adjusted_clock():
        now, ticks = clock()
        if expired:
            return now + timedelta(minutes=16), ticks + 960_000_000_000
        return now, ticks

    read = OperatorTerminal.read
    clear = rt._PaperBoundary.ingress_clear

    def prompt(self, text, **kwargs):
        nonlocal expired
        answer = read(self, text, **kwargs)
        if (at == "connect" and "CONNECT REAL IBKR PAPER" in text) or (
            at == "approval" and "OWNER_APPROVED" in text
        ):
            expired = True
        return answer

    def complete_ingress_check(self, **kwargs):
        nonlocal expired
        result = clear(self, **kwargs)
        if at == "physical" and self._active == "placeOrder":
            expired = True
        return result

    monkeypatch.setattr(paper_pilot_evidence, "_clock", adjusted_clock)
    monkeypatch.setattr(OperatorTerminal, "read", prompt)
    monkeypatch.setattr(rt._PaperBoundary, "ingress_clear", complete_ingress_check)
    order, peers = issue
    with pytest.raises(ValueError):
        order()
    assert expired and peers[0].order_writes == []
    if at == "connect":
        assert peers[0].endpoint is None
    with pytest.raises(ValueError):
        order()
    assert peers[-1].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_external_activity_during_approval_freezes_before_physical_send(issue, sdk, monkeypatch):
    from ibapi.protobuf.Position_pb2 import Position

    read = OperatorTerminal.read
    order, peers = issue
    injected = []

    def read_with_activity(self, prompt, **kwargs):
        if "OWNER_APPROVED" in prompt:
            position = Position(account=peers[-1].account, position="1", avgCost=100)
            peers[-1].push(sdk.comm.make_msg_proto(261, position.SerializeToString()))
            injected.append(True)
        return read(self, prompt, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", read_with_activity)
    with pytest.raises(ValueError):
        order()
    assert injected == [True] and peers[0].order_writes == []
    with pytest.raises(ValueError):
        order()
    assert peers[-1].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("phase", ["before_claim", "first_watermark", "connection_consent"])
def test_restart_at_first_claim_boundary(issue, enrolled, monkeypatch, phase):
    order, peers = issue
    base = enrolled[0]
    pid = os.fork()
    if pid == 0:
        try:
            if phase == "before_claim":
                monkeypatch.setattr(op._OperationalRegister, "claim", lambda *_: os._exit(23))
            elif phase == "first_watermark":
                mark = op._mark

                def interrupt_mark(path, sequence, head):
                    mark(path, sequence, head)
                    if path == op._witness(base) and sequence == 1:
                        os._exit(23)

                monkeypatch.setattr(op, "_mark", interrupt_mark)
            else:

                def interrupt_prompt(self, text, **_kwargs):
                    assert "CONNECT REAL IBKR PAPER" in text and peers[0].endpoint is None
                    os._exit(23)

                monkeypatch.setattr(OperatorTerminal, "read", interrupt_prompt)
            order()
        finally:
            os._exit(2)
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 23
    if phase == "before_claim":
        assert order()["phase"] == "ARCHIVED" and len(peers[0].order_writes) == 1
    else:
        with pytest.raises((ValueError, OSError)):
            order(oid=351)
        assert peers[0].endpoint is None and peers[0].order_writes == []


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_concurrent_run_refused_while_first_owner_holds_claim(issue, monkeypatch):
    order, peers = issue
    read = OperatorTerminal.read
    outcomes = []

    def attempt_competitor(self, prompt, **kwargs):
        if "CONNECT REAL IBKR PAPER" in prompt:
            pid = os.fork()
            if pid == 0:
                try:
                    monkeypatch.setattr(OperatorTerminal, "read", read)
                    order(oid=351)
                except (StorageError, ValueError):
                    os._exit(0 if peers[-1].endpoint is None and not peers[-1].order_writes else 3)
                finally:
                    os._exit(2)
            outcomes.append(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
        return read(self, prompt, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", attempt_competitor)
    assert order()["phase"] == "ARCHIVED"
    assert outcomes == [0] and len(peers[0].order_writes) == 1


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_torn_enrollment_never_replaces_prior_witness(legacy, sdk, packet, monkeypatch):
    base, pins, source, tty = legacy
    mark = op._mark

    def power_loss(path, sequence, head):
        mark(path, sequence, head)
        if sequence == 0 and path == op._witness(base):
            raise OSError("synthetic power loss")

    with monkeypatch.context() as fault:
        fault.setattr(op, "_mark", power_loss)
        with pytest.raises(OSError, match="synthetic power loss"):
            op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    with pytest.raises(ValueError):
        op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    with pytest.raises((ValueError, OSError)):
        op.inspect_operational(sdk, source)


@pytest.fixture
def preparation():
    spec = importlib.util.spec_from_file_location(
        "pilot_review_cli", rt.SOURCE_ROOT / "tools/ibkr_paper_pilot_review.py"
    )
    preparation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preparation)
    return preparation


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_offline_preparation_matches_history_without_enrollment(
    legacy, sdk, packet, tmp_path, preparation, monkeypatch
):
    base, pins, source, _ = legacy
    review = tmp_path / "private-review"
    review.mkdir(mode=0o700)
    pins_file = review / "pins.json"
    pins_file.touch(mode=0o600)
    pins_file.write_text(json.dumps(vars(pins)))
    deployment = op._deployment(source)
    with op._history(base, sdk, pins) as (before, _):
        expected = dict(
            account=before["account"],
            client_id=before["client_id"],
            source_sha256=source,
            deployment_sha256=deployment,
            historical_holds={k: str(v) for k, v in before["historical_holds"].items()},
            **op._pilot_binding(base, before, deployment),
        )
    output = review / preparation.prepare_bindings(sdk, pins_file, source)
    report = output / "result.json"
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert stat.S_IMODE(report.stat().st_mode) == 0o600
    assert json.loads(report.read_text()) == expected
    originals = {
        item.relative_to(review): item.read_bytes() for item in review.rglob("*") if item.is_file()
    }
    assert preparation.prepare_bindings(sdk, pins_file, source, check_packet=packet) == "UNVERIFIED"

    def check_cli():
        monkeypatch.setattr(sdk_source, "stage_sdk", lambda _: nullcontext(sdk))
        monkeypatch.setattr(OperatorTerminal, "__init__", lambda *_: pytest.fail("unexpected TTY"))
        with redirect_stdout(io.StringIO()) as out:
            assert (
                preparation.main(
                    [
                        "--review-bindings",
                        str(pins_file),
                        "--approved-source-sha256",
                        source,
                        "--check-packet",
                        str(packet),
                    ]
                )
                == 0
            )
        assert out.getvalue().strip() == (
            "Draft checked. Proposed account-wide coverage=UNVERIFIED. "
            "Owner review=PENDING. Transport DISABLED."
        )

    # The command installs a permanent offline audit hook. Isolate it in its own process.
    pty_session(check_cli, [])
    assert {
        item.relative_to(review): item.read_bytes() for item in review.rglob("*") if item.is_file()
    } == originals
    with op._history(base, sdk, pins) as (after, _):
        assert after == before
    assert not any(
        path.exists() for path in (base / op.REGISTER, base / op.ENROLLMENT, op._witness(base))
    )


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize(
    "packet",
    [{"available_funds": "1899.99"}, {"total_cash_value": "1899.99"}],
    indirect=True,
)
def test_changed_funds_even_above_budget_consume_without_send(issue, enrolled, sdk):
    order, peers = issue
    with pytest.raises(ValueError):
        order()
    assert peers[0].endpoint is not None and peers[0].order_writes == []
    state = op.inspect_operational(sdk, enrolled[2])
    assert state["pilot_consumed"] and state["active"]["phase"] == "CLAIMED"
    with pytest.raises(ValueError):
        order()
    assert peers[-1].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_changed_broker_original_after_declaration_blocks_physical_write(
    issue, packet, monkeypatch
):
    file = packet / "broker-orders.txt"
    declare = rt._Attempt.declare
    writes = []

    def alter_evidence(self, review):
        declare(self, review)
        file.chmod(0o600)
        file.write_bytes(b"synthetic changed broker view")
        file.chmod(0o400)
        writes.append(True)

    monkeypatch.setattr(rt._Attempt, "declare", alter_evidence)
    order, peers = issue
    with pytest.raises(ValueError):
        order()
    assert writes == [True] and peers[0].order_writes == []
    with pytest.raises(ValueError):
        order()
    assert peers[-1].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("field", ["available_funds", "total_cash_value"])
def test_balance_after_holds_refuses_enrollment_and_replacement(
    legacy, sdk, cutoff, tmp_path, preparation, request, field
):
    base, pins, source, tty = legacy
    with op._history(base, sdk, pins) as (history, _):
        minimum = history["opening_cash_holds"] + D(105)
    insufficient = cutoff(**{field: str(minimum - D("0.01"))})
    exact = cutoff(**{field: str(minimum)})
    review = tmp_path / "review"
    review.mkdir(mode=0o700)
    pins_file = review / "pins.json"
    pins_file.touch(mode=0o600)
    pins_file.write_text(json.dumps(vars(pins)))
    assert preparation.prepare_bindings(sdk, pins_file, source, check_packet=exact) == "UNVERIFIED"
    with pytest.raises(ValueError, match="pilot_reviewed_cash_insufficient"):
        preparation.prepare_bindings(sdk, pins_file, source, check_packet=insufficient)
    assert set(review.iterdir()) == {pins_file}
    with pytest.raises(ValueError, match="pilot_reviewed_cash_insufficient"):
        op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=insufficient)
    assert not any(
        path.exists() for path in (base / op.REGISTER, base / op.ENROLLMENT, op._witness(base))
    )

    # Enroll an affordable cutoff for the same pilot, then replace it.
    order, peers = request.getfixturevalue("issue")
    before = op.inspect_operational(sdk, source)
    assert not before["pilot_consumed"] and before["active"] is None
    with pytest.raises(ValueError, match="pilot_reviewed_cash_insufficient"):
        order(receipt=insufficient)
    assert peers[0].endpoint is None and peers[0].order_writes == []
    assert op.inspect_operational(sdk, source) == before


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_packet_alone_cannot_enroll_or_connect(legacy, sdk, packet, monkeypatch):
    base, pins, source, tty = legacy
    with monkeypatch.context() as denied:
        denied.setattr(OperatorTerminal, "read", lambda *_args, **_kwargs: "MATCHED")
        with pytest.raises(ValueError, match="owner_denied_or_expired"):
            op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    assert not any(
        path.exists() for path in (base / op.REGISTER, base / op.ENROLLMENT, op._witness(base))
    )
    op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
    with op._open_operational(sdk, source, packet=packet) as book:
        assert not book.state["pilot_consumed"]
        with pytest.raises(ValueError, match="pilot_connection_consent_required"):
            rt._PaperActivation(lambda: pytest.fail("no consent"), None, book).open_socket()


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_denied_supervised_connection_consumes_pilot(issue, enrolled, sdk, monkeypatch):
    order, peers = issue
    prompts = []

    def deny_connection(self, text, **kwargs):
        prompts.append(text.rsplit("Type exactly: ", 1)[-1])
        return "DECLINE"

    monkeypatch.setattr(OperatorTerminal, "read", deny_connection)
    with pytest.raises(ValueError, match="owner_denied_or_expired"):
        order()
    assert len(prompts) == 1 and prompts[0].startswith("CONNECT REAL IBKR PAPER")
    assert peers[0].endpoint is None and peers[0].order_writes == []
    state = op.inspect_operational(sdk, enrolled[2])
    assert state["pilot_consumed"] and state["owner_review"]["status"] == "OWNER_REVIEWED"
    assert state["order_decision"] == "NO_REGISTERED_ORDER_APPROVAL"
    assert state["order_review_sha256"] is None
    assert D(state["cash_holds_usd"]["active"]) == 105
    assert D(state["cash_holds_usd"]["total"]) == state["retained"] + D(105)
    with pytest.raises(ValueError):
        order()
    assert len(prompts) == 1 and peers[-1].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_owner_review_rejects_blank_and_previous_terminal_reply(
    legacy, sdk, packet, cli, synthetic_transport
):
    base, pins, source, _ = legacy
    phrases = []

    def decline(phrase):
        phrases.append(phrase)
        return ""

    def replay(phrase):
        assert phrase != phrases[0]
        return phrases[0]

    def attempt():
        with pytest.raises(ValueError, match="owner_denied_or_expired"):
            enroll_cli(cli, source, pins, packet)

    def overridden_reader():
        with closing(OperatorTerminal()) as tty:
            tty.read = lambda prompt, **_: prompt.split("Type exactly: ")[-1].strip()
            with pytest.raises(ValueError, match="owner_denied_or_expired"):
                op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)

    for run, response in (
        (attempt, decline),
        (attempt, replay),
        (overridden_reader, lambda _: "NO"),
    ):
        pty_session(run, [(ENROLL, response)])
        assert not any(
            path.exists() for path in (base / op.REGISTER, base / op.ENROLLMENT, op._witness(base))
        )


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_file_stdin_environment_and_overridden_read_cannot_supply_owner_decision(
    legacy, sdk, packet, cli, synthetic_transport, monkeypatch, tmp_path
):
    base, pins, source, tty = legacy
    fake = tmp_path / "forged-owner-response"
    fake.write_text("OWNER_REVIEWED " + sha((packet / "receipt.json").read_bytes()) + "\n")
    monkeypatch.setenv("OWNER_REVIEWED", fake.read_text().strip())
    monkeypatch.setenv("OWNER_APPROVED", str(fake))
    monkeypatch.setattr(OperatorTerminal, "require_foreground", TTY_FOREGROUND)
    monkeypatch.setattr(OperatorTerminal, "read", TTY_READ)
    tty.read = lambda prompt, **_: prompt.split("Type exactly: ")[-1].strip()
    with fake.open() as response:
        tty._fd = response.fileno()
        with pytest.raises(ValueError, match="tty_required"):
            op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
        pid = os.fork()
        if pid == 0:
            try:
                os.setsid()
                os.dup2(response.fileno(), 0)
                try:
                    enroll_cli(cli, source, pins, packet)
                except OSError as exc:
                    if exc.errno == errno.ENXIO:
                        os._exit(0)
            finally:
                os._exit(2)
        assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0
    assert not any(
        path.exists() for path in (base / op.REGISTER, base / op.ENROLLMENT, op._witness(base))
    )


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("stage", ["enrollment", "refresh"])
def test_valid_cutoff_substituted_after_owner_input_never_enters_custody(
    legacy, sdk, cutoff, packet, synthetic_transport, monkeypatch, stage
):
    base, pins, source, tty = legacy
    order, peers = synthetic_transport
    new_packet = cutoff()
    if stage == "refresh":
        op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=packet)
        opening = op.inspect_operational(sdk, source)
    swapped = cutoff()
    read = OperatorTerminal.read
    prompts = []

    def substitute(self, text, **kwargs):
        answer = read(self, text, **kwargs)
        prompts.append(answer.rsplit(" ", 1)[0])
        new_packet.rename(new_packet.with_name("reviewed-" + new_packet.name))
        swapped.rename(new_packet)
        return answer

    monkeypatch.setattr(OperatorTerminal, "read", substitute)
    with pytest.raises(ValueError):
        if stage == "enrollment":
            op.enroll_operational(sdk, tty, pins, source_sha256=source, packet=new_packet)
        else:
            order(receipt=new_packet)
    if stage == "enrollment":
        assert prompts == [ENROLL]
        assert not any(
            path.exists() for path in (base / op.REGISTER, base / op.ENROLLMENT, op._witness(base))
        )
    else:
        assert prompts == [REFRESH]
        assert op.inspect_operational(sdk, source) == opening
        assert peers[0].endpoint is None and peers[0].order_writes == []


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_relocated_identical_packet_needs_new_owner_review(issue, enrolled, sdk, cli, packet):
    dup = packet.with_name(packet.name + "-copy")
    shutil.copytree(packet, dup)
    order, peers = issue
    before = op.inspect_operational(sdk, enrolled[2])

    def refuse():
        with pytest.raises(ValueError, match="owner_denied_or_expired"):
            order(receipt=dup, cli=cli)
        assert peers[0].endpoint is None and peers[0].order_writes == []

    (display,) = pty_session(refuse, [(REFRESH, lambda _: "DECLINE")])
    assert (
        json.dumps(json.loads((dup / "receipt.json").read_bytes()), sort_keys=True, indent=2)
        in display
    )
    assert op.inspect_operational(sdk, enrolled[2]) == before


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("drift", ["holdings", "funds", "account", "order_identity"])
def test_physical_write_rechecks_native_state_after_owner_approval(
    issue, enrolled, sdk, monkeypatch, drift
):
    declare = rt._Attempt.declare
    disturbed = []

    def change(slot, review):
        declare(slot, review)
        disturbed.append(review["order_id"])
        capture = slot.capture
        if drift == "holdings":
            capture.positions.append(("unexpected position",))
        elif drift == "funds":
            capture.summaries["TotalCashValue"] -= D("0.01")
        elif drift == "account":
            capture.accounts = "DU90909"
        else:
            capture.next_id += 1

    monkeypatch.setattr(rt._Attempt, "declare", change)
    order, peers = issue
    with pytest.raises(ValueError):
        order()
    assert disturbed == [350] and peers[0].order_writes == []
    assert op.inspect_operational(sdk, enrolled[2])["pilot_consumed"]
    with pytest.raises(ValueError):
        order(oid=351)
    assert peers[1].endpoint is None


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize(
    "case",
    [
        "buffer",
        "handoff",
        "queued",
        "projected",
        "unknown",
        "decode",
        "rejection",
        "disconnect",
        "funds",
        "identity",
        "holding",
        "open_order",
        "continuous",
        "quote_expired",
        "cutoff_expired",
        "diagnostic_failure",
        "storage_failure",
        "cleanup_race",
        "early_wake",
    ],
)
def test_pre_admission_interleaving(issue, enrolled, sdk, monkeypatch, case):
    """One physical read, pinned EReader and decoder. Only scheduling and clock are controlled."""
    from threading import Event

    from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
    from ibapi.protobuf.Contract_pb2 import Contract
    from ibapi.protobuf.NextValidId_pb2 import NextValidId
    from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
    from ibapi.protobuf.Position_pb2 import Position
    from ibapi.protobuf.TickGeneric_pb2 import TickGeneric
    from ibapi.protobuf.TickSize_pb2 import TickSize

    from alphaforge.ibkr import paper_pilot_evidence as evidence

    def frame(code, msg):
        return sdk.comm.make_msg_proto(code, msg.SerializeToString())

    first = frame(202, TickSize(reqId=9003, tickType=8, size="17"))
    second = frame(245, TickGeneric(reqId=9003, tickType=49, value=0.0))
    order, peers = issue
    ready, release, delivered = Event(), Event(), Event()
    observed, reviewed, boundaries = [], [], []
    clock = rt.monotonic_ns
    evidence_clock = evidence._clock
    expired = False
    extra_ns = 0
    monkeypatch.setattr(rt, "monotonic_ns", lambda: clock() + extra_ns)

    def cutoff_clock():
        at, ns = evidence_clock()
        return (at + timedelta(minutes=20), ns + 1_200_000_000_000) if expired else (at, ns)

    monkeypatch.setattr(evidence, "_clock", cutoff_clock)
    confirm = rt._confirm

    def inspect_review(terminal, review, *args, **kw):
        reviewed.append(review)
        return confirm(terminal, review, *args, **kw)

    monkeypatch.setattr(rt, "_confirm", inspect_review)
    original_invoke = rt._PaperBoundary.invoke

    def invoke(boundary, name, args=()):
        nonlocal second, expired, extra_ns
        if name != "cancelMktData":
            return original_invoke(boundary, name, args)
        boundaries.append(boundary)
        peer = peers[-1]
        capture = boundary.capture
        contract = Contract(
            conId=756733,
            symbol="SPY",
            secType="STK",
            currency="USD",
            exchange="ARCA",
            primaryExch="ARCA",
            localSymbol="SPY",
            tradingClass="SPY",
            strike=0,
        )
        opened = OpenOrder(orderId=53, contract=contract)
        opened.order.orderId, opened.order.clientId = 53, 19
        opened.order.account, opened.order.permId = capture.accounts, 12348
        opened.order.totalQuantity, opened.order.action = "1", "SELL"
        opened.order.parentId = 0
        opened.orderState.status = "Submitted"
        alternatives = {
            "open_order": frame(205, opened),
            "unknown": sdk.comm.make_msg_proto(999, b""),
            "diagnostic_failure": sdk.comm.make_msg_proto(999, b""),
            "storage_failure": sdk.comm.make_msg_proto(999, b""),
            "decode": sdk.comm.make_msg_proto(245, b"\xff"),
            "identity": frame(209, NextValidId(orderId=351)),
            "funds": frame(
                263,
                AccountSummary(
                    reqId=9001,
                    account=capture.accounts,
                    tag="AvailableFunds",
                    value="1",
                    currency="USD",
                ),
            ),
            "holding": frame(
                261, Position(account=capture.accounts, contract=contract, position="1", avgCost=99)
            ),
        }
        second = alternatives.get(case, second)
        queue = boundary.queue
        put, wait_packet = queue.put, queue.wait_for_packet

        def gated_put(data):
            if data == second[4:] and case not in {"queued", "projected", "buffer", "continuous"}:
                ready.set()
                assert release.wait(4)
                if case == "disconnect":
                    peer.close()
                if case == "rejection":
                    put(data)
                    # Reuse the same native packet identity. The real queue must reject it.
            put(data)
            if data == first[4:] and case == "buffer":
                ready.set()
                assert release.wait(4)
            if data == second[4:]:
                delivered.set()
                if case in {"queued", "projected", "continuous"}:
                    ready.set()

        def wait_packet_observed(timeout):
            nonlocal expired, extra_ns
            observed.append(
                (
                    boundary.connection.has_buffered_bytes,
                    boundary.last_decoded is boundary.connection.last_packet,
                    queue.residual()["queued_packets"],
                )
            )
            if case == "cleanup_race":
                extra_ns = 16_000_000_000
            elif case == "early_wake" and len(observed) == 1:
                # Wake the real waiter with no published packet; the predicate must hold.
                queue.wake()
                wait_packet(0.002)
                assert not queue.residual()["queued_packets"]
                return
            else:
                release.set()
            if case == "cutoff_expired":
                expired = True
            if case == "quote_expired":
                # Advance elapsed wall time for the existing snapshot through slot.now.
                before = boundary.slot.now
                monkeypatch.setattr(boundary.slot, "now", lambda: before() + timedelta(seconds=31))
            if case in {"handoff", "buffer"}:
                # Publish before the wait begins: exercises the lost-notification window.
                assert delivered.wait(4)
            wait_packet(timeout)

        if case == "cleanup_race":
            original_wake = queue.wake

            def wake():
                original_wake()
                if boundary.closing:
                    release.set()

            monkeypatch.setattr(queue, "wake", wake)
        monkeypatch.setattr(queue, "put", gated_put)
        monkeypatch.setattr(queue, "wait_for_packet", wait_packet_observed)
        if case == "continuous":
            pump = rt._pump

            def timed_pump(b, c):
                nonlocal extra_ns
                result = pump(b, c)
                if result and c.captures[-1].name == "tickGeneric":
                    extra_ns += 5_000_000_000
                return result

            monkeypatch.setattr(rt, "_pump", timed_pump)

        peer.push(first + second * (24 if case == "continuous" else 1))
        assert ready.wait(4)
        if case == "projected":
            assert rt._pump(boundary, capture) and rt._pump(boundary, capture)
        return original_invoke(boundary, name, args)

    monkeypatch.setattr(rt._PaperBoundary, "invoke", invoke)
    if case == "diagnostic_failure":
        original_commit = rt._Attempt.commit

        def fail_diagnostic(slot, kind, event, **changes):
            if event.get("event") == "primary_failure":
                raise OSError("synthetic persistence failure")
            return original_commit(slot, kind, event, **changes)

        monkeypatch.setattr(rt._Attempt, "commit", fail_diagnostic)

    if case == "storage_failure":
        append = rt.StateStore.append

        def fail_primary_append(store, kind, event, state):
            if event.get("event") == "primary_failure":
                raise OSError("fictional-private-detail")
            return append(store, kind, event, state)

        monkeypatch.setattr(rt.StateStore, "append", fail_primary_append)

    good = case in {"buffer", "handoff", "queued", "projected", "early_wake"}
    try:
        if good:
            assert order()["phase"] == "ARCHIVED"
        else:
            with pytest.raises(Exception) as caught:
                order()
    finally:
        release.set()
    peer = peers[-1]
    assert peer.closed and boundaries[0].reader_joined
    (path,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
    _, entries, _, _ = paper_sell_postfill.read_snapshot(path.read_bytes())
    events = [event for kind, event in entries if kind == "BROKER"]
    if case == "storage_failure":
        assert str(caught.value) == "sell_unrecognized_packet"
        assert [event["event"] for event in events] == ["closed"]
        assert events[0]["wire"] and not (reviewed or peer.order_writes)
        return
    (closed,) = [event for event in events if event.get("event") == "closed"]
    primary = [event for event in events if event.get("event") == "primary_failure"]
    sources = [event for event in events if event.get("event") == "admission_sources"]
    if good:
        assert not primary and len(peer.order_writes) == len(sources) == len(reviewed) == 1
        source = dict(sources[0])
        source.pop("event")
        assert rt.digest(source) == reviewed[0]["admission_sources_sha256"]
        assert [c["name"] for c in source["callbacks"]][-4:] == [
            "tickSizeProtoBuf",
            "tickSize",
            "tickGenericProtoBuf",
            "tickGeneric",
        ]
        assert any(r["data"] == (first + second).hex() for r in source["wire"])
        assert reviewed[0]["order_payload_hex"] == peer.order_writes[0][8:].hex()
        if case == "buffer":
            assert observed[0] == (True, True, 0)
        elif case == "handoff":
            assert observed[0] == (False, False, 0)
        elif case == "early_wake":
            assert len(observed) >= 2
        else:
            assert not observed
    else:
        assert not (peer.order_writes or sources or reviewed)
        assert not closed["finished"]
        if case == "diagnostic_failure":
            assert not primary and str(caught.value) == "sell_unrecognized_packet"
        else:
            (finding,) = primary
            assert events.index(finding) < events.index(closed)
            assert finding["stage"] == "pre_admission"
            assert finding["exception_type"] in ("ObservationError", "OTHER", "ValueError")
            if case == "open_order":
                assert finding["reason"] == "incomplete_or_open_orders"
            if case == "holding":
                assert finding["reason"] == "buy_existing_position"
            if case == "unknown":
                assert finding["reason"] == "sell_unrecognized_packet"
            if case == "cleanup_race":
                assert set(closed["problems"]) == {
                    "wire_queue_closed",
                    "wire_queue_rejected",
                    "wire_pending_ingress_at_close",
                }
            if case in ("continuous", "quote_expired", "cleanup_race"):
                assert finding["reason"] == "paper_admission_expired"
            if case == "cutoff_expired":
                assert finding["reason"] == "pilot_expired_or_clock_disagreement"


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("changed", ["args", "payload"])
def test_admission_rechecks_preencoded_order(issue, monkeypatch, changed):
    acquire = rt._acquire

    def drift(*call):
        args, payload, end = acquire(*call)
        if changed == "args":
            args[2].lmtPrice += 1
        else:
            payload = payload + b"invalid"
        return args, payload, end

    monkeypatch.setattr(rt, "_acquire", drift)
    with pytest.raises(rt.observations.ObservationError, match="^paper_order_binding_changed$"):
        issue[0]()
    assert not issue[1][0].order_writes


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("after_commit", [False, True])
def test_archive_boundary_disables_attempt_notes(issue, enrolled, sdk, monkeypatch, after_commit):
    """Interruption on either side of the actual register transaction preserves sealed bytes."""
    saved = {}
    append = rt.StateStore.append_done

    def interrupt(store, encoded, state):
        from alphaforge.paper.codec import loads

        saved.update(loads(encoded))
        if after_commit:
            append(store, encoded, state)
        raise KeyboardInterrupt

    monkeypatch.setattr(rt.StateStore, "append_done", interrupt)
    with pytest.raises(KeyboardInterrupt):
        issue[0]()
    (folder,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
    from alphaforge.ibkr.paper_archive import _unpack

    attempt, _, _ = _unpack(saved, None)
    assert attempt == paper_sell_postfill.read_snapshot(folder.read_bytes())
    if after_commit:
        with op._open_operational(sdk, enrolled[2]) as book:
            assert book.state["active"] is None and book.state["pilot_consumed"]
    else:
        with pytest.raises(ValueError):
            with op._open_operational(sdk, enrolled[2]):
                pytest.fail("uncommitted DONE with higher custody witnesses reopened")


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_uncertain_optional_commit_fences_mandatory_writes(issue, enrolled, monkeypatch):
    append = rt.StateStore.append

    def uncertain(store, kind, event, state):
        result = append(store, kind, event, state)
        if event.get("event") == "primary_failure":
            raise OSError("uncertain acknowledgement")
        return result

    first = KeyboardInterrupt()

    def fail(*args):
        raise first

    monkeypatch.setattr(rt.StateStore, "append", uncertain)
    monkeypatch.setattr(rt, "_admit_sources", fail)
    with pytest.raises(KeyboardInterrupt) as caught:
        issue[0]()
    (path,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
    _, entries, state, _ = paper_sell_postfill.read_snapshot(path.read_bytes())
    assert [e["event"] for k, e in entries if k == "BROKER"] == ["primary_failure"]
    assert caught.value is first and state["transmission"] == "NOT_SENT"
    assert issue[1][0].closed and not issue[1][0].order_writes


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("method", ["send", "recv"])
def test_handshake_failure_precedes_sdk_disconnect(issue, enrolled, monkeypatch, method):
    first = OSError("synthetic-private-detail")
    observed = []
    append = rt._Attempt.commit
    close_socket = rt.FakeSocket.close

    def fail(*args):
        raise first

    def record(slot, kind, event, **changes):
        result = append(slot, kind, event, **changes)
        if event.get("event") == "primary_failure":
            observed.append("primary")
        return result

    def close(peer):
        observed.append("close")
        return close_socket(peer)

    monkeypatch.setattr(rt.FakeSocket, method, fail)
    monkeypatch.setattr(rt.FakeSocket, "close", close)
    monkeypatch.setattr(rt._Attempt, "commit", record)
    with pytest.raises(OSError) as caught:
        issue[0]()
    assert caught.value is first and observed[:2] == ["primary", "close"]
    (path,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
    _, entries, state, _ = paper_sell_postfill.read_snapshot(path.read_bytes())
    primary = [e for k, e in entries if k == "BROKER" and e.get("event") == "primary_failure"]
    assert len(primary) == 1 and primary[0]["exception_type"] == "OSError"
    assert "synthetic-private-detail" not in repr(primary)
    assert state["transmission"] == "NOT_SENT" and not issue[1][0].order_writes


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_admission_commit_expiry_retains_sources_without_approval(issue, enrolled, monkeypatch):
    append, confirm, clock = rt.StateStore.append, rt._confirm, rt.monotonic_ns
    committed = False

    def late_commit(store, kind, event, state):
        nonlocal committed
        append(store, kind, event, state)
        if event.get("event") == "admission_sources":
            committed = True

    def observe_prompt(terminal, review, verb, *args, **kwargs):
        assert verb != APPROVE
        return confirm(terminal, review, verb, *args, **kwargs)

    monkeypatch.setattr(rt.StateStore, "append", late_commit)
    monkeypatch.setattr(rt, "monotonic_ns", lambda: clock() + (16_000_000_000 if committed else 0))
    monkeypatch.setattr(rt, "_confirm", observe_prompt)
    with pytest.raises(ValueError, match="paper_admission_expired"):
        issue[0]()
    (path,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
    _, entries, state, _ = paper_sell_postfill.read_snapshot(path.read_bytes())
    assert any(k == "BROKER" and e.get("event") == "admission_sources" for k, e in entries)
    assert state["transmission"] == "NOT_SENT" and not issue[1][0].order_writes


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("margin_ns", [1, 0])
def test_last_acquisition_tick(issue, monkeypatch, margin_ns):
    acquire, pending, append, confirm, clock = (
        rt._acquire,
        rt._PaperBoundary.socket_pending,
        rt._Attempt.commit,
        rt._confirm,
        rt.monotonic_ns,
    )
    end = None
    sampled = committed = prompted = False
    resumed = None

    def admission_clock():
        if not sampled:
            return clock()
        return end - margin_ns + (clock() - resumed if resumed is not None else 0)

    def capture_deadline(*args):
        nonlocal end
        result = acquire(*args)
        end = result[2]
        # The independently running transport keeps its own original clock.
        monkeypatch.setattr(rt, "monotonic_ns", admission_clock)
        return result

    def observe_commit(slot, kind, event, **changes):
        nonlocal committed
        result = append(slot, kind, event, **changes)
        if event.get("event") == "admission_sources":
            committed = True
        return result

    def sample(boundary):
        nonlocal sampled
        result = pending(boundary)
        if committed and not prompted:
            sampled = True
        return result

    def prompt(*args, **kwargs):
        nonlocal prompted, resumed
        if kwargs.get("accepted_clock") is not None:
            resumed = clock()
            prompted = True
        return confirm(*args, **kwargs)

    monkeypatch.setattr(rt, "_acquire", capture_deadline)
    monkeypatch.setattr(rt._Attempt, "commit", observe_commit)
    monkeypatch.setattr(rt._PaperBoundary, "socket_pending", sample)
    monkeypatch.setattr(rt, "_confirm", prompt)
    if margin_ns:
        issue[0]()
    else:
        with pytest.raises(ValueError, match="paper_admission_expired"):
            issue[0]()
    assert sampled and prompted == bool(margin_ns)
    assert len(issue[1][0].order_writes) == margin_ns


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_register_entry_interrupt_survives_close(issue, enrolled, monkeypatch):
    first = KeyboardInterrupt()
    read, close = rt.StateStore.read, rt.StateStore.close
    path = enrolled[0] / op.REGISTER / op.DB
    released = []

    def interrupted(store):
        if store.path == path:
            raise first
        return read(store)

    def failing_close(store):
        close(store)
        if store.path == path:
            released.append(True)
            raise OSError()

    monkeypatch.setattr(rt.StateStore, "read", interrupted)
    monkeypatch.setattr(rt.StateStore, "close", failing_close)
    with pytest.raises(KeyboardInterrupt) as caught:
        issue[0]()
    assert caught.value is first and released == [True] and not issue[1][0].order_writes


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("block", ["newline", "foreground"])
def test_terminal_post_answer_work_counts(issue, enrolled, monkeypatch, block):
    from time import sleep

    def child():
        tty = enrolled[3]
        tty._fd = os.open("/dev/tty", os.O_RDWR)
        accepted = []
        original_confirm, write = rt._confirm, os.write

        def observe(*args, **kwargs):
            clock = kwargs.get("accepted_clock")
            if clock is not None:

                def mark():
                    result = clock()
                    accepted.append(monotonic())
                    return result

                kwargs["accepted_clock"] = mark
            return original_confirm(*args, **kwargs)

        delayed = []

        def output(fd, data):
            if fd == tty._fd and data == b"\n" and accepted and not delayed:
                if block == "newline":
                    sleep(10.15)
                    delayed.append(monotonic() - accepted[0])
                else:
                    # Invalidate the descriptor before the actual foreground recheck.
                    os.dup2(null_fd, tty._fd)
            return write(fd, data)

        with open(os.devnull, "r+b") as null:
            null_fd = null.fileno()
            monkeypatch.setattr(rt, "_confirm", observe)
            monkeypatch.setattr(os, "write", output)
            try:
                with pytest.raises(ValueError):
                    issue[0]()
                assert accepted and not issue[1][0].order_writes
                if block == "newline":
                    assert delayed[0] >= 10
            finally:
                tty.close()

    pty_session(child, [(CONNECT, None), (APPROVE, None)])


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize(
    "point", ["wake", "sdk", "socket", "join", "inspect", "socket_stuck", "join_stuck"]
)
def test_cleanup_stages_and_exclusive_lease(issue, enrolled, monkeypatch, point):
    first = ValueError("synthetic pre-admission stop")
    cleanup = KeyboardInterrupt()
    held, failures = [], []

    def interrupt(boundary, *_):
        held.append(boundary)
        owner, method = {
            "wake": (boundary.queue, "wake"),
            "sdk": (boundary.sdk.client, "disconnect"),
            "socket": (issue[1][0], "close"),
            "socket_stuck": (issue[1][0], "close"),
            "join": (boundary.reader, "join"),
            "join_stuck": (boundary.reader, "join"),
            "inspect": (boundary.queue, "pending"),
        }[point]
        original = getattr(owner, method)

        def fault(*args, **kwargs):
            if not failures or point.endswith("_stuck"):
                failures.append(True)
                raise cleanup
            return original(*args, **kwargs)

        m.setattr(owner, method, fault)
        raise first

    with monkeypatch.context() as m:
        m.setattr(rt, "_admit_sources", interrupt)
        with pytest.raises(ValueError) as caught:
            issue[0]()
    (boundary,) = held
    try:
        assert caught.value is first and failures
        assert not issue[1][0].order_writes
        (path,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
        _, entries, state, _ = paper_sell_postfill.read_snapshot(path.read_bytes())
        (closed,) = [e for k, e in entries if k == "BROKER" and e.get("event") == "closed"]
        assert closed["problems"] and not closed["finished"] and state["status"] == "NOT_SENT"
        assert closed["socket_fenced"] == issue[1][0].closed == (point != "socket_stuck")
        assert closed["reader_joined"] == boundary.reader_joined == (point != "join_stuck")
        if point.endswith("_stuck"):
            with pytest.raises(ValueError, match="client_id_already_owned"):
                rt.LocalClientLease(boundary.lease.client_id)
        else:
            with rt.LocalClientLease(boundary.lease.client_id) as next_lease:
                next_lease.check()
    finally:
        # Only this synthetic fixture can remove the fault and verify teardown.
        boundary.close()
        assert boundary.resources_released
        boundary.lease.close()


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_cleanup_interrupt_alone_never_archives(issue, enrolled, sdk, monkeypatch):
    first = KeyboardInterrupt()
    close = rt._PaperBoundary.close

    def interrupted_close(boundary):
        def wake():
            raise first

        monkeypatch.setattr(boundary.queue, "wake", wake)
        close(boundary)

    monkeypatch.setattr(rt._PaperBoundary, "close", interrupted_close)
    with pytest.raises(KeyboardInterrupt) as caught:
        issue[0]()
    assert caught.value is first and issue[1][0].closed
    with op._open_operational(sdk, enrolled[2]) as book:
        assert book.state["active"] is not None and not book.state["history"]
        assert book.state["pilot_consumed"]
    (path,) = (enrolled[0] / op.REGISTER).glob("*/attempt.sqlite3")
    _, entries, _, _ = paper_sell_postfill.read_snapshot(path.read_bytes())
    (closed,) = [e for k, e in entries if k == "BROKER" and e.get("event") == "closed"]
    assert closed["reader_joined"] and closed["socket_fenced"] and not closed["finished"]


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_final_digest_cannot_admit_divergent_attempt(issue, enrolled, sdk, monkeypatch):
    import sqlite3

    seal, sync = rt._Attempt.seal, rt._sync
    sealed = []

    def observe_seal(slot):
        seal(slot)
        sealed.append(slot)

    def change_after_sync(folder):
        sync(folder)
        if sealed:
            with closing(sqlite3.connect(folder / rt.ATTEMPT, timeout=0.1)) as writer:
                writer.execute("UPDATE checkpoint SET payload='{}' WHERE id=1")
                writer.commit()

    monkeypatch.setattr(rt._Attempt, "seal", observe_seal)
    monkeypatch.setattr(rt, "_sync", change_after_sync)
    with pytest.raises(ValueError):
        issue[0]()
    (slot,) = sealed
    assert slot.storage_fenced and not slot.diagnostics_open
    with op._open_operational(sdk, enrolled[2]) as book:
        assert book.state["active"]["phase"] == "POTENTIALLY_SENT"
        assert book.state["active"]["cash_hold"] > 0
        assert book.state["pilot_consumed"] and not book.state["history"]


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_active_reader_retains_execution_lease(issue, monkeypatch):
    from threading import Event

    entered, release = Event(), Event()
    first = ValueError("synthetic stop")
    held = []

    def stop_at_admission(boundary, *_):
        held.append(boundary)
        peer = issue[1][0]
        receive = peer.recv

        def gated_read(size):
            entered.set()
            assert release.wait(3)
            return receive(size)

        monkeypatch.setattr(peer, "recv", gated_read)
        assert entered.wait(2)
        raise first

    monkeypatch.setattr(rt, "_admit_sources", stop_at_admission)
    try:
        with pytest.raises(ValueError) as caught:
            issue[0]()
        (boundary,) = held
        assert caught.value is first and boundary.reader.is_alive()
        assert not boundary.resources_released and not boundary.reader_joined
        assert issue[1][0].closed and not issue[1][0].order_writes
        with pytest.raises(ValueError, match="client_id_already_owned"):
            rt.LocalClientLease(boundary.lease.client_id)
    finally:
        release.set()
        if held:
            boundary = held[0]
            boundary.close()
            assert boundary.resources_released
            boundary.lease.close()
