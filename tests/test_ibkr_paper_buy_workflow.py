"""Synthetic owner workflow only. Official SDK/FakeSocket and socket audit denial."""

import importlib.util
import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic_ns

import pytest
from test_ibkr_paper_buy_presend import failed_slot as failed_slot
from test_ibkr_paper_buy_presend import read_slot
from test_ibkr_paper_buy_presend import sdk as sdk
from test_ibkr_paper_buy_wire import full_peer

from alphaforge.ibkr.activation_io import OperatorTerminal
from alphaforge.ibkr.paper_buy import recover_slot
from alphaforge.ibkr.paper_buy_workflow import (
    HistoryMaterials,
    assess_materials,
    fresh_successor_proposal,
    load_history,
    resolve_with_terminal,
)


def materials_for(failed_slot):
    _, _, history, _ = failed_slot
    return HistoryMaterials(
        (history.originals[0],), (history.originals[1],), history.coverage_start, datetime.now(UTC)
    )


def terminal_reader(account, *, failure=None):
    def read(self, prompt, **kwargs):
        if prompt.startswith("OFFLINE PRE-SEND"):
            if failure == "decline":
                return "NO"
            if failure == "timeout":
                raise ValueError("operator_approval_expired")
            if failure == "interrupt":
                raise KeyboardInterrupt()
            return "CLOSE PRESEND " + re.search(r"CLOSE PRESEND ([0-9a-f]{64})", prompt)[1]
        if "Fresh terms for ONE" in prompt:
            return "100 5 2000"
        if "CONNECT PAPER" in prompt:
            return "CONNECT PAPER " + account
        if "ACCEPT PAPER PREMISES" in prompt:
            return "ACCEPT PAPER PREMISES"
        if failure == "final_decline":
            return "NO"
        if failure == "final_timeout":
            raise ValueError("operator_approval_expired")
        if failure == "final_interrupt":
            raise KeyboardInterrupt()
        return prompt.split("Type exactly: ")[1].strip()

    return read


def close_with_tty(failed_slot, sdk, monkeypatch):
    path, proposal, _, _ = failed_slot
    terminal = OperatorTerminal.__new__(OperatorTerminal)
    monkeypatch.setattr(OperatorTerminal, "read", terminal_reader(proposal.account))
    result = resolve_with_terminal(
        path.parent, materials_for(failed_slot), sdk, terminal, source_check=lambda: None
    )
    assert result.status == "CLOSED_PRESEND"
    return terminal


def test_material_loader_never_imports_approval(failed_slot, sdk, tmp_path):
    path, _, _, _ = failed_slot
    materials = materials_for(failed_slot)
    paths = []
    for name, raw in (
        ("orders.pdf", materials.orders[0]),
        ("executions.csv", materials.executions[0]),
    ):
        original = tmp_path / name
        original.write_bytes(raw)
        original.chmod(0o600)
        paths.append(original)
    loaded = load_history(
        (paths[0],), (paths[1],), start=materials.coverage_start, end=materials.coverage_end
    )
    assert loaded == replace(materials, paths=tuple(paths))
    assert not hasattr(loaded, "premises") and not hasattr(loaded, "approval")
    before = path.read_bytes()
    report = assess_materials(path.parent, loaded, sdk)
    assert report.status == "READY_FOR_OWNER_REVIEW"
    assert not report.execution_authorized and not report.broker_history_verified
    assert path.read_bytes() == before


@pytest.mark.parametrize("failure", ["decline", "timeout", "interrupt"])
def test_resolution_decline_timeout_interrupt_leave_original(
    failed_slot, sdk, monkeypatch, failure
):
    path, proposal, _, _ = failed_slot
    before = path.read_bytes()
    monkeypatch.setattr(
        OperatorTerminal, "read", terminal_reader(proposal.account, failure=failure)
    )
    with pytest.raises((ValueError, KeyboardInterrupt)):
        resolve_with_terminal(
            path.parent,
            materials_for(failed_slot),
            sdk,
            OperatorTerminal.__new__(OperatorTerminal),
            source_check=lambda: None,
        )
    assert path.read_bytes() == before
    assert not recover_slot(path)["reservation_released"]


def test_original_changed_during_tty_review_cannot_close(failed_slot, sdk, monkeypatch, tmp_path):
    path, proposal, _, _ = failed_slot
    materials = materials_for(failed_slot)
    documents = (tmp_path / "orders-original.txt", tmp_path / "executions-original.txt")
    for document, raw in zip(documents, materials.orders + materials.executions, strict=True):
        document.write_bytes(raw)
        document.chmod(0o600)
    loaded = load_history(
        documents[:1], documents[1:], start=materials.coverage_start, end=materials.coverage_end
    )
    respond = terminal_reader(proposal.account)

    def changed(self, prompt, **kwargs):
        documents[0].write_bytes(b"SYNTHETIC replaced report")
        return respond(self, prompt, **kwargs)

    monkeypatch.setattr(OperatorTerminal, "read", changed)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="history_original_changed"):
        resolve_with_terminal(
            path.parent,
            loaded,
            sdk,
            OperatorTerminal.__new__(OperatorTerminal),
            source_check=lambda: None,
        )
    assert path.read_bytes() == before


def test_source_change_and_wrong_history_coverage_block_before_tty(failed_slot, sdk, monkeypatch):
    path, _, _, _ = failed_slot
    monkeypatch.setattr(OperatorTerminal, "read", lambda *_a, **_k: pytest.fail("unexpected TTY"))
    materials = replace(materials_for(failed_slot), coverage_start=datetime.now(UTC))
    assert assess_materials(path.parent, materials, sdk).status == "BLOCKED"
    with pytest.raises(ValueError):
        resolve_with_terminal(
            path.parent,
            materials,
            sdk,
            OperatorTerminal.__new__(OperatorTerminal),
            source_check=lambda: None,
        )


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
@pytest.mark.parametrize(
    "mode,expected",
    [
        ("submitted", "OPEN/PENDING"),
        ("filled", "FILLED_OBSERVED"),
        ("lost", "UNKNOWN"),
        ("partial", "PARTIAL"),
        ("fee_conflict", "CONFLICT"),
        ("missing_settled_cash", "DENIED"),
        ("wrong_account", "DENIED"),
        ("final_decline", "DENIED"),
        ("final_timeout", "DENIED"),
        ("final_interrupt", "DENIED"),
    ],
)
def test_successor_reuses_core_and_persists_all_outcomes(
    failed_slot, sdk, request, monkeypatch, mode, expected
):
    import alphaforge.ibkr.paper_buy_runtime as runtime

    path, original, _, _ = failed_slot
    original_header, original_entries, _ = read_slot(path)
    terminal = close_with_tty(failed_slot, sdk, monkeypatch)
    proposal = fresh_successor_proposal(path.parent, terminal)
    assert proposal.key != original.key and proposal.session != original.session
    peer = full_peer(
        sdk,
        request.getfixturevalue("readiness_fake_socket"),
        replace(proposal, account="DUOTHER") if mode == "wrong_account" else proposal,
        mode="submitted" if mode.startswith("final_") else mode,
    )
    previous_init = runtime._BuyActivation.__init__

    def initialize(self, check):
        previous_init(self, check)
        self.test_factory = lambda: peer

    monkeypatch.setattr(runtime._BuyActivation, "__init__", initialize)
    monkeypatch.setattr(OperatorTerminal, "read", terminal_reader(proposal.account, failure=mode))

    def run():
        return runtime.run_successor_once(
            proposal,
            sdk,
            root=path.parent,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
        )

    if expected == "DENIED":
        with pytest.raises((ValueError, KeyboardInterrupt)):
            run()
    else:
        assert run()["status"] == expected
    state = recover_slot(path)
    assert state["original_reservation_released"] and not state["reservation_released"]
    assert (
        state["reserved_cash"] == proposal.limit and state["reserved_fees"] == proposal.fee_budget
    )
    assert state["successor_attempt"]["header"]["proposal"] == proposal.content()
    assert not state["execution_authorized"]
    header, entries, _ = read_slot(path)
    assert header == original_header and entries[: len(original_entries)] == original_entries
    assert sum(item.get("event") == "successor_start" for _, item in entries) == 1
    assert len([1 for code, _ in peer.frames if code == 203]) == (expected != "DENIED")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        fresh_successor_proposal(path.parent, terminal)
    assert path.read_bytes() == before
    assert (path.parent / "native.sqlite3").exists() == (expected not in {"DENIED", "UNKNOWN"})


def test_default_launcher_is_inert_and_has_no_authorization_flags(monkeypatch, capsys):
    import sys

    tool = Path(__file__).resolve().parents[1] / "tools/ibkr_paper_buy_workflow.py"
    spec = importlib.util.spec_from_file_location("workflow_launcher_under_test", tool)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    import alphaforge.ibkr.paper_buy_workflow as workflow

    monkeypatch.setattr(
        workflow, "canonical_root", lambda: pytest.fail("default accessed real root")
    )
    monkeypatch.setattr(OperatorTerminal, "__init__", lambda _: pytest.fail("default opened TTY"))
    assert launcher.main([]) == 0
    assert json.loads(capsys.readouterr().out)["default"] == "DISABLED"
    for selection in (
        ["--paper-functional-acceptance"],
        ["--describe", "--paper-functional-acceptance"],
        ["--assess-presend", "--paper-functional-acceptance"],
        ["--resolve-presend", "--paper-functional-acceptance"],
    ):
        with pytest.raises(SystemExit):
            launcher.main(selection)
    for flag in ("--approve", "--fake", "--root", "--proposal", "--approval-file"):
        with pytest.raises(SystemExit):
            launcher.main([flag, "forbidden"])
    # Ordinary CI pytest is non-isolated: action modes must stop at the earlier
    # runtime gate. The pinned -I verifier reaches the subsequent source gate.
    isolated_runtime = sys.flags.isolated == 1 and sys.version_info[:3] == (3, 12, 16)
    expected_error = "buy_source_not_approved" if isolated_runtime else "buy_isolated_python"
    for args in (
        ["--resolve-presend"],
        ["--execute-successor", "--approved-source-sha256", "f" * 64],
    ):
        with pytest.raises(ValueError, match=f"^{expected_error}$"):
            launcher.main(args)


def _run_terminal_process(
    root, source, phase, *, interrupt_final=False, functional=False, local_recovery=False
):
    import fcntl
    import os
    import select
    import subprocess
    import sys
    import termios
    import time

    master, slave = os.openpty()

    def controlling_terminal():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    worker = Path(__file__).resolve().parents[1] / "tools/verify_ibkr_paper_workflow_process.py"
    process = subprocess.Popen(
        [
            sys.executable,
            "-I",
            str(worker),
            "--synthetic-root",
            str(root),
            "--sdk-source",
            str(source),
            "--phase",
            phase,
            *(["--functional"] if functional else []),
            *(["--local-recovery"] if local_recovery else []),
        ],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        preexec_fn=controlling_terminal,
        close_fds=True,
    )
    os.close(slave)
    output, sent = b"", set()
    deadline = time.monotonic() + 45
    try:
        while time.monotonic() < deadline:
            if select.select([master], [], [], 0.05)[0]:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
                text = output.decode(errors="replace")
                prompts = {
                    "terms": ("then Enter within 120 seconds:", "100 5 2000"),
                    "premises": ("Type ACCEPT PAPER PREMISES", "ACCEPT PAPER PREMISES"),
                }
                account = re.search(r"Type CONNECT PAPER ([A-Za-z0-9]+)", text)
                if account:
                    prompts["connect"] = (account[0], "CONNECT PAPER " + account[1])
                closure = re.search(r"type exactly CLOSE PRESEND ([0-9a-f]{64})", text)
                if closure:
                    prompts["close"] = (closure[0], "CLOSE PRESEND " + closure[1])
                local = re.search(r"type exactly CLOSE LOCAL PRESEND ([0-9a-f]{64})", text)
                if local:
                    prompts["local_close"] = (local[0], "CLOSE LOCAL PRESEND " + local[1])
                final = re.search(r"Type exactly: (APPROVE PAPER BUY [0-9a-f]{64})", text)
                if final:
                    prompts["final"] = (final[0], final[1])
                for key, (marker, answer) in prompts.items():
                    if marker in text and key not in sent:
                        os.write(
                            master,
                            b"\x03"
                            if key == "final" and interrupt_final
                            else answer.encode() + b"\n",
                        )
                        sent.add(key)
            if process.poll() is not None:
                break
        assert process.wait(timeout=2) == (1 if interrupt_final else 0), output.decode(
            errors="replace"
        )
        if not interrupt_final:
            assert "SYNTHETIC_PHASE_OK " + phase in output.decode(errors="replace")
        return output
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        os.close(master)


@pytest.mark.parametrize("interrupt_final", [False, True])
@pytest.mark.parametrize("functional", [False, True])
def test_fresh_processes_use_real_controlling_tty_and_fake_transport(
    tmp_path, request, interrupt_final, functional
):
    import subprocess
    import sys

    try:
        source = request.getfixturevalue("pinned_sdk_source")
    except pytest.FixtureLookupError:
        pytest.skip("requires explicit pinned SDK source from socket-denying verifier")
    root = tmp_path / "synthetic-workflow-process"
    root.mkdir(mode=0o700)
    (root / "SYNTHETIC_ONLY").write_bytes(b"no real account or evidence\n")
    _run_terminal_process(root, source, "create", functional=functional)
    before_header, before_entries, _ = read_slot(root / "slot.sqlite3")
    before_bytes = (root / "slot.sqlite3").read_bytes()
    worker = Path(__file__).resolve().parents[1] / "tools/verify_ibkr_paper_workflow_process.py"
    without_tty = subprocess.run(
        [
            sys.executable,
            "-I",
            str(worker),
            "--synthetic-root",
            str(root),
            "--sdk-source",
            str(source),
            "--phase",
            "resolve",
        ],
        input=b"CLOSE PRESEND forged_file_or_stdin_approval\n",
        capture_output=True,
        start_new_session=True,
        timeout=15,
    )
    assert without_tty.returncode == 1
    assert b"Paper workflow stopped" in without_tty.stderr
    assert (root / "slot.sqlite3").read_bytes() == before_bytes
    _run_terminal_process(root, source, "resolve", functional=functional)
    assert recover_slot(root / "slot.sqlite3")["reservation_released"]
    output = _run_terminal_process(
        root, source, "execute", interrupt_final=interrupt_final, functional=functional
    )
    if functional and not interrupt_final:
        result_line = next(
            line for line in output.decode().splitlines() if line.startswith('{"status":')
        )
        result = json.loads(result_line)
        assert result["financial_profile"] == "paper-functional-acceptance-v1"
        assert result["settlement_status"] == result["financing_status"] == "NOT_VERIFIED"
        assert result["strict_contract_pass"] is False
    state = recover_slot(root / "slot.sqlite3")
    assert state["transmission"] == ("NOT_SENT" if interrupt_final else "POTENTIALLY_SENT")
    assert not state["reservation_released"] and state["reserved_cash"] > 0
    header, entries, _ = read_slot(root / "slot.sqlite3")
    assert header == before_header and entries[: len(before_entries)] == before_entries


def _start_without_transport(path, proposal):
    from alphaforge.ibkr.paper_buy import RuntimeBinding
    from alphaforge.ibkr.paper_buy_successor import start_successor
    from alphaforge.ibkr.runtime_lease import LocalClientLease

    with LocalClientLease(proposal.client_id) as lease:
        binding = RuntimeBinding(
            proposal.account,
            proposal.client_id,
            proposal.session,
            lease.epoch,
            "a" * 64,
            "b" * 64,
            "PAPER",
        )
        slot = start_successor(
            path,
            proposal,
            binding,
            lease,
            consent_at=datetime.now(UTC),
            clock=lambda: datetime.now(UTC),
            monotonic=monotonic_ns,
        )
        slot.close()


@pytest.mark.parametrize("phase", ["before_commit", "after_commit"])
def test_successor_claim_and_reservation_commit_atomically(failed_slot, sdk, monkeypatch, phase):
    import os

    from alphaforge.paper.storage import StateStore

    path, _, _, _ = failed_slot
    terminal = close_with_tty(failed_slot, sdk, monkeypatch)
    proposal = fresh_successor_proposal(path.parent, terminal)
    original = StateStore.append
    pid = os.fork()
    if pid == 0:

        def crash(store, kind, payload, state):
            assert payload["event"] == "successor_start"
            if phase == "after_commit":
                original(store, kind, payload, state)
            os._exit(73)

        StateStore.append = crash
        try:
            _start_without_transport(path, proposal)
        finally:
            os._exit(74)
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 73
    state = recover_slot(path)
    assert ("successor_attempt" in state) == (phase == "after_commit")
    assert ("successor" in state) == (phase == "after_commit")
    if phase == "after_commit":
        assert not state["reservation_released"] and state["reserved_cash"] == proposal.limit
        with pytest.raises(ValueError):
            _start_without_transport(path, proposal)
    else:
        assert state["reservation_released"] and state["reserved_cash"] == 0


def test_competing_successor_and_changed_client_cannot_bypass_original_slot(
    failed_slot, sdk, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor

    from alphaforge.ibkr.paper_buy import PaperBuySlot, RuntimeBinding

    path, _, _, _ = failed_slot
    terminal = close_with_tty(failed_slot, sdk, monkeypatch)
    proposal = fresh_successor_proposal(path.parent, terminal)
    with pytest.raises(ValueError):
        _start_without_transport(path, replace(proposal, client_id=proposal.client_id + 1))

    def start(_):
        try:
            _start_without_transport(path, proposal)
            return "STARTED"
        except ValueError:
            return "BLOCKED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(start, range(2))) == ["BLOCKED", "STARTED"]
    state = recover_slot(path)
    assert state["reserved_cash"] == proposal.limit and not state["reservation_released"]
    binding = RuntimeBinding(
        proposal.account,
        proposal.client_id,
        proposal.session,
        "e" * 32,
        "a" * 64,
        "b" * 64,
        "PAPER",
    )
    with pytest.raises(ValueError):
        PaperBuySlot.create(
            path, proposal, binding, clock=lambda: datetime.now(UTC), monotonic=monotonic_ns
        )


@pytest.mark.parametrize("failed_slot", ["classic"], indirect=True)
def test_successor_partial_physical_write_retains_reservation_and_no_retry(
    failed_slot, sdk, request, monkeypatch
):
    import alphaforge.ibkr.paper_buy_runtime as runtime

    path, _, _, _ = failed_slot
    terminal = close_with_tty(failed_slot, sdk, monkeypatch)
    proposal = fresh_successor_proposal(path.parent, terminal)
    peer = full_peer(
        sdk, request.getfixturevalue("readiness_fake_socket"), proposal, mode="submitted"
    )
    original_send, partial = peer.send, []

    def send(data):
        if partial:
            raise OSError("synthetic partial order write")
        if len(data) >= 8 and int.from_bytes(data[4:8], "big") == 203:
            partial.append(True)
            return original_send(data[:3])
        return original_send(data)

    peer.send = send
    previous_init = runtime._BuyActivation.__init__

    def initialize(self, check):
        previous_init(self, check)
        self.test_factory = lambda: peer

    monkeypatch.setattr(runtime._BuyActivation, "__init__", initialize)
    with pytest.raises(ValueError):
        runtime.run_successor_once(
            proposal,
            sdk,
            root=path.parent,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
        )
    state = recover_slot(path)
    assert partial and state["transmission"] == "POTENTIALLY_SENT"
    assert state["reserved_cash"] == proposal.limit and not state["reservation_released"]
    assert not [frame for frame in peer.frames if frame[0] == 203]
    with pytest.raises(ValueError):
        fresh_successor_proposal(path.parent, terminal)


@pytest.mark.parametrize("failure", ["decline", "timeout", "interrupt"])
def test_successor_connection_denied_never_claims(failed_slot, sdk, monkeypatch, failure):
    import alphaforge.ibkr.paper_buy_runtime as runtime

    path, _, _, _ = failed_slot
    terminal = close_with_tty(failed_slot, sdk, monkeypatch)
    proposal = fresh_successor_proposal(path.parent, terminal)
    before = path.read_bytes()

    def deny(*_args, **_kwargs):
        if failure == "decline":
            return "NO"
        if failure == "timeout":
            raise ValueError("operator_approval_expired")
        raise KeyboardInterrupt()

    monkeypatch.setattr(OperatorTerminal, "read", deny)
    with pytest.raises((ValueError, KeyboardInterrupt)):
        runtime.run_successor_once(
            proposal,
            sdk,
            root=path.parent,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
        )
    assert path.read_bytes() == before
    assert "successor" not in recover_slot(path)
