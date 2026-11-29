"""Offline operational entry point, using consumed synthetic journals and the pinned SDK."""

import hashlib
import importlib.util
import json
import os
import re
import select
import signal
import stat
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal as D
from time import monotonic
from types import SimpleNamespace

import pytest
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
from alphaforge.paper.codec import loads
from alphaforge.paper.storage import StorageError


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
    # Each test owns freshly generated fictional custody. Only issue() supplies a fake peer.
    monkeypatch.setattr(rt, "socket", SimpleNamespace(socket=lambda *_: pytest.fail("real socket")))
    monkeypatch.setattr(paper_sell_postfill, "rth_close", lambda t: t + timedelta(hours=1))
    source_pin = rt.source_digest(rt.SOURCE_ROOT)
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
def issue(enrolled, sdk, monkeypatch, packet):
    base, pins, source, tty = enrolled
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


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_operational_single_buy_pty(issue, enrolled, sdk, cli):
    base, _, source, _ = enrolled
    with op._open_operational(sdk, source) as book:
        opening = book.state["retained"]
    order, peers = issue
    pid, fd = os.forkpty()
    if pid == 0:
        OperatorTerminal.read = TTY_READ
        try:
            assert order(Side.BUY, 350, cli=cli) == 0
            assert len(peers) == len(peers[0].order_writes) == 1
            os._exit(0)
        except BaseException as exc:
            os.write(2, repr(exc).encode())
            os._exit(3)
    transcript = b""
    try:
        for verb in (b"CONNECT REAL IBKR PAPER", b"APPROVE PAPER BUY"):
            end = monotonic() + 15
            while not (
                match := re.search(rb"Type exactly: (" + verb + rb" [0-9a-f]{64})", transcript)
            ):
                assert (
                    monotonic() < end and select.select([fd], [], [], max(end - monotonic(), 0))[0]
                ), transcript[-500:]
                data = os.read(fd, 65536)
                assert data, transcript[-500:]
                transcript += data
            os.write(fd, match[1] + b"\n")
            transcript = transcript[match.end() :]
        end = monotonic() + 12
        while not (finished := os.waitpid(pid, os.WNOHANG))[0]:
            assert monotonic() < end
            if select.select([fd], [], [], 0.05)[0]:
                transcript += os.read(fd, 65536)
        pid = None
        assert os.waitstatus_to_exitcode(finished[1]) == 0, transcript[-500:]
    finally:
        if pid is not None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(fd)
    with op._open_operational(sdk, source) as book:
        (archive,) = book.state["history"]
        assert (archive["side"], archive["phase"]) == ("buy", "ARCHIVED")
        assert book.state["retained"] == opening + D(105)
        assert book.header["historical_holds"]["successor_sell_shares"] == 1


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize("packet", ["VERIFIED", "UNVERIFIED"], indirect=True)
def test_both_cutoff_grades_buy_once_and_preserve_holds(
    issue, enrolled, sdk, packet, cutoff, monkeypatch
):
    _, _, source, _ = enrolled
    order, peers = issue
    opening = op.inspect_operational(sdk, source)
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

    def inspect_prompt(self, text, **kwargs):
        review_text, phrase = text.rsplit("\nType exactly: ", 1)
        review = loads(review_text)
        verb, fingerprint = phrase.strip().rsplit(" ", 1)
        assert fingerprint == rt.digest(review)
        prompts.append((verb, review))
        return read(self, text, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", inspect_prompt)
    first = order(receipt=renewed)
    assert [verb for verb, _ in prompts] == ["CONNECT REAL IBKR PAPER", "APPROVE PAPER BUY"]
    consent, terms = (entry for _, entry in prompts)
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

    result = op.inspect_operational(sdk, source)
    assert result["pilot_consumed"] and not result["functional_signoff"]
    assert result["independent_reconciliation"] == "PENDING"
    assert result["historical_holds"] == holds and result["active"] is None
    assert result["retained"] == opening["retained"] + D(105)
    (archive,) = result["history"]
    assert archive["session"] == first["session"] and archive["cutoff_sha256"] == renewed_id
    assert (
        archive["functional_signoff"] is False
        and archive["independent_reconciliation"] == "PENDING"
    )
    with op._open_operational(sdk, source) as book:
        assert book.header["enrollment_cutoff"]["receipt_sha256"] == enrollment_id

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
        assert "requires independent evidence" in capsys.readouterr().err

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
def test_statement_never_approves_order(issue, enrolled, monkeypatch):
    prior = OperatorTerminal.read

    def read(self, prompt, **kwargs):
        if "APPROVE PAPER BUY" in prompt:
            return "MATCHED"
        return prior(self, prompt, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", read)
    with pytest.raises(ValueError, match="owner_denied"):
        issue[0]()
    assert not any(n == 203 for n, _ in issue[1][0].frames)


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
            at == "approval" and "APPROVE PAPER BUY" in text
        ):
            expired = True
        return answer

    def complete_ingress_check(self):
        nonlocal expired
        clear(self)
        if at == "physical" and self._active == "placeOrder":
            expired = True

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
        if "APPROVE PAPER BUY" in prompt:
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
    legacy, sdk, packet, tmp_path, preparation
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
def test_signed_balance_after_holds_refuses_enrollment_and_replacement(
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

    # Enroll a separately signed, affordable cutoff for the same pilot, then replace it.
    order, peers = request.getfixturevalue("issue")
    before = op.inspect_operational(sdk, source)
    assert not before["pilot_consumed"] and before["active"] is None
    with pytest.raises(ValueError, match="pilot_reviewed_cash_insufficient"):
        order(receipt=insufficient)
    assert peers[0].endpoint is None and peers[0].order_writes == []
    assert op.inspect_operational(sdk, source) == before


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_signed_review_alone_cannot_enroll_or_connect(legacy, sdk, packet, monkeypatch):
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
def test_denied_supervised_connection_consumes_signed_pilot(issue, enrolled, sdk, monkeypatch):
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
    assert op.inspect_operational(sdk, enrolled[2])["pilot_consumed"]
    with pytest.raises(ValueError):
        order()
    assert len(prompts) == 1 and peers[-1].endpoint is None
