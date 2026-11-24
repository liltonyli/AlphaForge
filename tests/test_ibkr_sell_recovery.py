"""V1.2 recovery across the real journal, with the SDK verifier's fictional peer."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from test_ibkr_paper_buy_presend import failed_slot as failed_slot
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_local_recovery import local_slot as local_slot
from test_ibkr_paper_sell import LINK
from test_ibkr_paper_sell_wire import harness as harness
from test_ibkr_paper_sell_wire import synthetic_buy_materials as synthetic_buy_materials

import alphaforge.ibkr.paper_sell_recovery as recovery
import alphaforge.ibkr.paper_sell_runtime as runtime
from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.paper_buy_diagnostics import BuyStopped
from alphaforge.ibkr.paper_buy_runtime import _CaptureSession
from alphaforge.ibkr.paper_sell_presend import ORIGINAL_SOURCE, verify_failure
from alphaforge.paper.storage import StateStore, StorageError

REAL_TTY_READ = OperatorTerminal.read


@pytest.fixture
def original(sdk, harness, monkeypatch):
    run, _, root = harness("v10_failure", source_pin=ORIGINAL_SOURCE)
    with monkeypatch.context() as old:
        old.setattr(
            runtime._SellCapture,
            "_bootstrap_fields",
            staticmethod(_CaptureSession._bootstrap_fields),
        )
        with pytest.raises(BuyStopped):
            run()
    path = root / "sell.sqlite3"
    raw = path.read_bytes()
    header, entries, state = read_slot(path)
    pin = hashlib.sha256(b"synthetic").hexdigest()
    link = replace(LINK, xml_sha256=pin, slot_sha256=pin)
    monkeypatch.setattr(
        recovery, "load_buy_history", lambda *_: (link, datetime.now(UTC) - timedelta(days=1))
    )
    pins = dict(
        source_sha256="f" * 64,
        deployment_sha256="b" * 64,
        check_source=lambda: None,
        xml_pin=pin,
        slot_pin=pin,
        original_sell_pin=hashlib.sha256(raw).hexdigest(),
        old_deployment="e" * 64,
    )
    return root, raw, header, entries, state, link, pins


def execute(sdk, pins):
    return runtime.run_recovery_owner(sdk, OperatorTerminal.__new__(OperatorTerminal), **pins)


@pytest.mark.parametrize("mode", ["filled", "lost", "partial_write", "kill", "deny"])
def test_single_successor(sdk, harness, original, monkeypatch, mode):
    root, raw, header, entries, _, _, pins = original
    _, peer, _ = harness(mode)
    if mode == "kill":
        declare = recovery.TransferredSlot.declare

        def stop_after_declaration(slot, review):
            declare(slot, review)
            slot.stop()

        monkeypatch.setattr(recovery.TransferredSlot, "declare", stop_after_declaration)
    if mode in ("kill", "deny", "partial_write"):
        with pytest.raises((ValueError, OSError)):
            execute(sdk, pins)
    else:
        result = execute(sdk, pins)
        assert result["status"] == ("FILLED_OBSERVED" if mode == "filled" else "UNKNOWN")
    new_header, events, state = read_slot(root / "sell.sqlite3")
    assert new_header == header and events[:2] == entries
    assert state["phase"] == "CLOSED_NOT_SENT" and state["reserved_shares"] == 0
    assert state["reserved_fees"] == header["proposal"]["fee_budget"]
    assert state["successor"]["reserved_shares"] == 1
    assert state["successor"]["approval_consumed"] is (mode != "deny")
    assert not state["successor"]["retry_authorized"]
    close = events[2][1]
    assert close["event"] == "close_and_transfer" and close["review"]["policy"] == recovery.POLICY
    claim = events[3][1]["payload"]
    assert (
        claim["proposal"]["key"] == close["review"]["order_reference"] != header["proposal"]["key"]
    )
    assert (
        claim["proposal"]["session"] == close["review"]["session"] != header["proposal"]["session"]
    )
    if mode != "deny":
        [prepared] = [e["payload"] for _, e in events if e.get("successor_event") == "PREPARED"]
        assert prepared["review"]["closure_sha256"] == close["owner_approval"]
        assert recovery.POLICY in prepared["review"]["premises"]
        assert prepared["approval"]["content_sha256"] != close["owner_approval"]
    if mode == "partial_write":
        wire = next(e["payload"]["wire"] for _, e in events if "stage" in e.get("payload", {}))
        [receipt] = [
            r for r in wire if r["direction"] == "outbound" and r["operation"] == "placeOrder"
        ]
        assert receipt["written_bytes"] == 1 and not receipt["complete"]
    assert sum(code == 203 for code, _ in peer.frames) == int(mode in ("filled", "lost"))
    with pytest.raises(ValueError, match="occupied"):
        execute(sdk, pins)
    # Restore only the fictional Slot. The separate enrollment is still spent.
    (root / "sell.sqlite3").write_bytes(raw)
    with pytest.raises(ValueError, match="occupied"):
        execute(sdk, pins)


@pytest.mark.parametrize(
    "fault",
    [
        "wire",
        "callback",
        "teardown",
        "suffix",
        "short",
        "prepared",
        "checkpoint",
        "epoch",
        "client_type",
        "future",
        "predates_buy",
        "wrong_source",
        "reframe",
        "oversize_read",
        "connect_stall",
        "acquisition_stall",
        "oversize_handshake",
        "interleaved_write",
        "wrong_link",
    ],
)
def test_invalid_history_never_qualifies(sdk, original, fault):
    _, _, header, entries, state, link, pins = deepcopy(original)
    end = entries[1][1]
    buy_at = state["created_at"] - timedelta(days=1)
    if fault == "wire":
        row = next(r for r in end["wire"] if r["direction"] == "outbound")
        row["data"] = "00" * row["written_bytes"]
    elif fault == "callback":
        end["callbacks"][-2]["source"] += "00"
    elif fault == "teardown":
        end["callbacks"] = end["callbacks"][:-1]
    elif fault == "suffix":
        end["wire"][-1]["data"] += "00000004000000cb"
    elif fault == "short":
        end["wire"][-1]["data"] = end["wire"][-1]["data"][:-2]
    elif fault == "prepared":
        entries += (("PREPARED", {}),)
    elif fault in ("connect_stall", "acquisition_stall"):
        first_delayed = 2 if fault == "connect_stall" else 17
        for record in end["wire"][first_delayed:]:
            record["acquired_ns"] += 86_400_000_000_000
        for callback in end["callbacks"]:
            if (
                fault == "connect_stall"
                or callback["received_ns"] >= end["wire"][16]["acquired_ns"]
            ):
                callback["received_ns"] += 86_400_000_000_000
    elif fault in ("oversize_read", "oversize_handshake"):
        record = end["wire"][2]
        payload = b"226\0" + b"x" * (5000 if fault == "oversize_read" else 129) + b"\0"
        record["data"] = (len(payload).to_bytes(4, "big") + payload).hex()
    elif fault == "interleaved_write":
        # Move the first incoming initialization packet into the startApi write.
        # Keep ordinal and acquisition timestamps for both physical record slots.
        left, right = end["wire"][4:6]
        for key in ("operation", "direction", "written_bytes", "data"):
            left[key], right[key] = right[key], left[key]
    elif fault == "reframe":
        # Same packet bytes and callbacks, different physical read provenance.
        records = end["wire"]
        records[-2]["data"] += records[-1]["data"][:2]
        records[-1]["data"] = records[-1]["data"][2:]
    elif fault == "epoch":
        header["binding"]["lease_epoch"] = " " * 32
    elif fault == "client_type":
        header["binding"]["client_id"] = Decimal(header["binding"]["client_id"])
    elif fault == "future":
        entries[0][1]["at"] += timedelta(days=1000)
        state["created_at"] += timedelta(days=1000)
        for record in end["wire"]:
            at = datetime.fromisoformat(record["acquired_utc"])
            record["acquired_utc"] = (at + timedelta(days=1000)).isoformat()
    elif fault == "predates_buy":
        buy_at = state["created_at"] + timedelta(seconds=1)
    elif fault == "checkpoint":
        state["reserved_shares"] = True
    elif fault == "wrong_source":
        header["binding"]["source_sha256"] = "1" * 64
    else:
        link = replace(link, broker_exec_id="other.01")
    with pytest.raises(ValueError):
        verify_failure(
            sdk,
            header,
            entries,
            state,
            link,
            pins["old_deployment"],
            buy_at=buy_at,
            as_of=datetime.now(UTC),
        )


def test_concurrent_closers_and_denied_closure(sdk, original, monkeypatch):
    root, raw, *_, pins = original

    def deny(_, prompt, **kwargs):
        with ThreadPoolExecutor(1) as pool, pytest.raises(StorageError):
            pool.submit(execute, sdk, pins).result()
        return "DENY"

    monkeypatch.setattr(OperatorTerminal, "read", deny)
    with pytest.raises(ValueError, match="closure_denied"):
        execute(sdk, pins)
    assert (root / "sell.sqlite3").read_bytes() == raw
    assert not (root.parent / "PaperSellV12Enrollment").exists()


@pytest.mark.parametrize("cut", ["enrolled", "mid_transaction", "closed", "claimed", "declared"])
def test_abrupt_process_loss(sdk, harness, original, monkeypatch, cut):
    root, _, _, _, _, _, pins = original
    _, peer, _ = harness("filled")
    pid = os.fork()
    if pid == 0:
        append = StateStore.append

        def power_loss(store, kind, event, state):
            transition = event.get("event") or event.get("successor_event")
            if transition == "close_and_transfer":
                if cut == "enrolled":
                    os._exit(70)
                if cut == "mid_transaction":
                    store._connection.create_function("power_loss", 0, lambda: os._exit(70))
                    store._connection.execute(
                        "CREATE TEMP TRIGGER power_cut AFTER INSERT ON journal "
                        "BEGIN SELECT power_loss(); END"
                    )
            append(store, kind, event, state)
            if (transition, cut) in {("close_and_transfer", "closed"), ("CLAIM", "claimed")} or (
                event.get("payload", {}).get("event") == "send_declaration" and cut == "declared"
            ):
                os._exit(70)

        monkeypatch.setattr(StateStore, "append", power_loss)
        try:
            execute(sdk, pins)
        finally:
            os._exit(71)
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 70
    with pytest.raises(ValueError, match="occupied"):
        execute(sdk, pins)
    _, events, state = read_slot(root / "sell.sqlite3")
    if cut in ("enrolled", "mid_transaction"):
        assert len(events) == 2 and state["reserved_shares"] == 1
    else:
        assert state["reserved_shares"] == 0 and state["successor"]["reserved_shares"] == 1
        if cut == "declared":
            assert (
                state["successor"]["status"] == "UNKNOWN"
                and state["successor"]["approval_consumed"]
            )

    # Model loss of *only* the sibling directory in disposable synthetic state.
    # Before the SQLite commit, no successor could have existed. This is the
    # disclosed pre-enrollment limit, demonstrated by a fresh closure prompt.
    enrollment = root.parent / "PaperSellV12Enrollment"
    enrollment.rename(root.parent / "synthetic-offline-backup")
    prompts = []

    def deny(_, prompt, **kwargs):
        prompts.append(prompt)
        return "DENY"

    monkeypatch.setattr(OperatorTerminal, "read", deny)
    pins["original_sell_pin"] = hashlib.sha256((root / "sell.sqlite3").read_bytes()).hexdigest()
    if cut == "mid_transaction" and (root / "sell.sqlite3-journal").exists():
        with pytest.raises(ValueError, match="occupied_or_incomplete"):
            execute(sdk, pins)
        assert not prompts
    elif cut in ("enrolled", "mid_transaction"):
        with pytest.raises(ValueError, match="closure_denied"):
            execute(sdk, pins)
        assert len(prompts) == 1 and "CLOSE NOT_SENT" in prompts[0]
    else:
        with pytest.raises(ValueError, match="legacy_checkpoint"):
            execute(sdk, pins)
        assert not prompts
    assert not any(code == 203 for code, _ in peer.frames)


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_recovery_launcher_with_controlling_tty(sdk, harness, synthetic_buy_materials, monkeypatch):
    import importlib.util
    import re
    import select
    import signal
    from contextlib import nullcontext
    from pathlib import Path
    from time import monotonic

    from alphaforge.ibkr import sdk_source

    xml, buy_db, original_buy = synthetic_buy_materials
    run, _, root = harness("v10_failure", (xml, buy_db), source_pin=ORIGINAL_SOURCE)
    with monkeypatch.context() as old:
        old.setattr(
            runtime._SellCapture,
            "_bootstrap_fields",
            staticmethod(_CaptureSession._bootstrap_fields),
        )
        with pytest.raises(BuyStopped):
            run()
    sell_db = root / "sell.sqlite3"
    original_inode = sell_db.stat().st_ino
    original_hash = hashlib.sha256(sell_db.read_bytes()).hexdigest()
    _, peer, _ = harness("filled", (xml, buy_db), real_terminal=True)
    monkeypatch.setattr(OperatorTerminal, "read", REAL_TTY_READ)
    # The verifier already staged and validated the official SDK with all sockets denied.
    monkeypatch.setattr(sdk_source, "stage_sdk", lambda _: nullcontext(sdk))
    script = Path(__file__).resolve().parents[1] / "tools/ibkr_paper_sell_recovery.py"
    spec = importlib.util.spec_from_file_location("synthetic_sell_recovery_cli", script)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    argv = [
        "--recover-once",
        "--approved-source-sha256",
        launcher.source_digest(),
        "--original-xml-sha256",
        hashlib.sha256(xml).hexdigest(),
        "--preserved-buy-sha256",
        hashlib.sha256(buy_db).hexdigest(),
        "--original-sell-sha256",
        original_hash,
        "--original-deployment-sha256",
        "e" * 64,
    ]
    pid, terminal = os.forkpty()
    if pid == 0:
        try:
            result = launcher.main(argv)
            os._exit(result if sum(n == 203 for n, _ in peer.frames) == 1 else 91)
        except BaseException as error:
            os.write(2, repr(error).encode())
            os._exit(92)
    transcript = b""
    try:
        for marker, response in (
            (rb"Type exactly: (CLOSE NOT_SENT AND TRANSFER ONE PAPER SHARE [0-9a-f]{64})", None),
            (rb"if unknown, stop\):", b"100 5 0"),
            (rb"Type exactly: (CONNECT PAPER SELL DU[0-9]+ [0-9a-f]{32})", None),
            (rb"Type exactly: (APPROVE PAPER SELL [0-9a-f]{64})", None),
        ):
            until = monotonic() + 15
            while not (match := re.search(marker, transcript)):
                remaining = until - monotonic()
                assert remaining > 0 and select.select([terminal], [], [], remaining)[0]
                chunk = os.read(terminal, 65536)
                assert chunk, transcript.decode(errors="replace")
                transcript += chunk
            os.write(terminal, (response or match[1]) + b"\n")
        until = monotonic() + 15
        while not (finished := os.waitpid(pid, os.WNOHANG))[0]:
            assert monotonic() < until
            if select.select([terminal], [], [], 0.05)[0]:
                transcript += os.read(terminal, 65536)
        pid = None
        assert os.waitstatus_to_exitcode(finished[1]) == 0, transcript.decode(errors="replace")
    finally:
        if pid is not None:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        os.close(terminal)
    assert original_inode == sell_db.stat().st_ino and original_buy.read_bytes() == buy_db
    _, entries, state = read_slot(sell_db)
    assert state["successor"]["status"] == "FILLED_OBSERVED"
    assert (root / "native.sqlite3").is_file()
    assert sum(e.get("payload", {}).get("event") == "send_declaration" for _, e in entries) == 1


@pytest.mark.parametrize(
    "mode",
    [
        "wrong_managed_account",
        "other_order",
        "empty",
        "source_change",
        "evidence_change",
        "late_position",
    ],
)
def test_successor_reacquires_and_rechecks(sdk, original, harness, mode, monkeypatch):
    root, *_, pins = original
    _, peer, _ = harness(mode)
    if mode == "source_change":
        read = OperatorTerminal.read
        changed = []

        def read_then_change(tty, prompt, **kwargs):
            if "APPROVE PAPER SELL" in prompt:
                changed.append(True)
            return read(tty, prompt, **kwargs)

        def check_source():
            if changed:
                raise ValueError("synthetic source changed")

        monkeypatch.setattr(OperatorTerminal, "read", read_then_change)
        pins["check_source"] = check_source
    with pytest.raises(ValueError):
        execute(sdk, pins)
    assert not any(code == 203 for code, _ in peer.frames)
    _, _, state = read_slot(root / "sell.sqlite3")
    assert state["reserved_shares"] == 0 and state["successor"]["reserved_shares"] == 1
    assert not state["successor"]["retry_authorized"]
    with pytest.raises(ValueError, match="occupied"):
        execute(sdk, pins)


def test_old_fee_stays_reserved_in_fresh_risk():
    from decimal import Decimal

    from test_ibkr_paper_sell import SNAP, P, T

    from alphaforge.ibkr.paper_sell import assess
    from alphaforge.paper.models import PaperError

    funds = LINK.cash_held + LINK.fees_held + P.fee_budget
    snapshot = replace(SNAP, available_funds=funds)
    assert (
        assess(P, LINK, snapshot, Decimal(0), T)["observed_funds_less_retained_buy"] == P.fee_budget
    )
    with pytest.raises(PaperError, match="buying_power"):
        assess(P, LINK, snapshot, Decimal(0), T, held_fees=Decimal("0.01"))


def test_provisional_marker_survives_short_write(tmp_path, monkeypatch):
    path = tmp_path / "synthetic-enrollment"
    original_write = os.write
    with monkeypatch.context() as short:
        short.setattr(os, "write", lambda fd, data: original_write(fd, data[:1]))
        with pytest.raises(ValueError, match="short_write"):
            recovery._enroll(path, "f" * 64)
    assert (path / "claim").read_bytes() == b"f"
    with pytest.raises(FileExistsError):
        recovery._enroll(path, "f" * 64)


def test_sync_past_closure_deadline_freezes_provisional_marker(sdk, original, monkeypatch):
    root, raw, *_, pins = original
    enroll = recovery._enroll
    advance = []
    clock = recovery.monotonic_ns

    def stalled(path, receipt):
        enroll(path, receipt)
        advance.append(60_000_000_001)

    monkeypatch.setattr(recovery, "_enroll", stalled)
    monkeypatch.setattr(recovery, "monotonic_ns", lambda: clock() + sum(advance))
    with pytest.raises(ValueError, match="closure_expired"):
        execute(sdk, pins)
    assert (root / "sell.sqlite3").read_bytes() == raw
    assert (root.parent / "PaperSellV12Enrollment" / "claim").is_file()
    with pytest.raises(ValueError, match="occupied"):
        execute(sdk, pins)


def test_competing_sqlite_writer_freezes_before_transfer(sdk, original, monkeypatch):
    import sqlite3

    root, raw, *_, pins = original
    competing = sqlite3.connect(root / "sell.sqlite3", isolation_level=None)

    def approve_while_busy(_, prompt, **kwargs):
        competing.execute("BEGIN IMMEDIATE")
        return prompt.split("Type exactly: ")[-1].strip()

    monkeypatch.setattr(OperatorTerminal, "read", approve_while_busy)
    try:
        with pytest.raises(StorageError):
            execute(sdk, pins)
    finally:
        competing.close()
    assert (root / "sell.sqlite3").read_bytes() == raw
    assert (root.parent / "PaperSellV12Enrollment" / "claim").is_file()
    with pytest.raises(ValueError, match="occupied"):
        execute(sdk, pins)
