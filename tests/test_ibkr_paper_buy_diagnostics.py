"""Synthetic consent, preflight and redaction failures; no Broker or real TTY."""

import argparse
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ibkr_paper_buy_financial import sample

from alphaforge.ibkr import activation_io, paper_operational
from alphaforge.ibkr import paper_buy_runtime as runtime
from alphaforge.ibkr.paper_buy_diagnostics import BuyStage, BuyStopped, failure_stage


@pytest.fixture
def entry():
    path = Path(__file__).resolve().parents[1] / "tools/ibkr_paper_buy_once.py"
    spec = importlib.util.spec_from_file_location("synthetic_buy_entry", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("stage", [BuyStage.CONNECTION_CONSENT, BuyStage.PREMISES_CONSENT])
@pytest.mark.parametrize("failure", ["timeout", "mismatch", "missing", "interrupt"])
def test_preconnection_consent_stops_before_lease_and_slot(monkeypatch, tmp_path, stage, failure):
    monkeypatch.setattr(paper_operational, "canonical_root", lambda: tmp_path / "PaperBuyV1")
    proposal = sample()[0]
    terminal = activation_io.OperatorTerminal.__new__(activation_io.OperatorTerminal)
    calls = []
    monkeypatch.setattr(runtime, "monotonic_ns", lambda: 123)

    def forbidden(*args, **kwargs):
        pytest.fail("Consent failure must not acquire a lease, create a slot or connect")

    monkeypatch.setattr(runtime, "LocalClientLease", forbidden)
    monkeypatch.setattr(runtime, "_BuyBoundary", forbidden)

    def read(self, prompt, *, secret, deadline_ns):
        current = BuyStage.CONNECTION_CONSENT if secret else BuyStage.PREMISES_CONSENT
        calls.append(current)
        assert deadline_ns == 60_000_000_123
        if current == stage:
            if failure == "timeout":
                raise ValueError("operator_approval_expired")
            if failure == "missing":
                raise ValueError("operator_approval_missing")
            if failure == "interrupt":
                raise KeyboardInterrupt
            return "synthetic denial"
        return "CONNECT PAPER " + proposal.account

    monkeypatch.setattr(activation_io.OperatorTerminal, "read", read)
    with pytest.raises(BuyStopped) as caught:
        runtime.run_once(
            proposal,
            None,
            root=tmp_path,
            source_sha256="a" * 64,
            deployment_sha256="b" * 64,
            terminal=terminal,
            source_check=lambda: None,
        )
    assert caught.value.stage == stage
    expected = {
        "timeout": "operator_approval_expired",
        "missing": "operator_approval_missing",
        "interrupt": "operator_interrupted",
        "mismatch": "buy_connection_denied"
        if stage == BuyStage.CONNECTION_CONSENT
        else "buy_premises_denied",
    }[failure]
    assert caught.value.code == expected
    assert calls[-1] == stage
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("elapsed,accepted", [(59, True), (61, False)])
def test_real_terminal_reader_uses_sixty_second_deadline(monkeypatch, elapsed, accepted):
    """Deterministic fake terminal syscalls exercise the real bounded reader."""
    terminal = activation_io.OperatorTerminal.__new__(activation_io.OperatorTerminal)
    terminal._fd = -1
    now = [0]
    data = iter(b"ACCEPT PAPER PREMISES\n")
    flags = [0, 0, 0, activation_io.termios.ECHO, 0, 0, []]
    restored = []
    displayed = bytearray()

    def write(fd, chunk):
        count = min(4, len(chunk))
        displayed.extend(chunk[:count])
        return count

    monkeypatch.setattr(activation_io.termios, "tcgetattr", lambda fd: flags)
    monkeypatch.setattr(activation_io.termios, "tcsetattr", lambda *a: restored.append(a[2]))
    monkeypatch.setattr(activation_io.os, "write", write)
    monkeypatch.setattr(activation_io.os, "read", lambda *a: bytes([next(data)]))
    monkeypatch.setattr(activation_io, "monotonic_ns", lambda: now[0])

    def select(readers, writers, errors, timeout):
        if now[0] == 0:
            assert timeout == 60
            now[0] = elapsed * 1_000_000_000
        return (readers if accepted else [], [], [])

    monkeypatch.setattr(activation_io.select, "select", select)
    if accepted:
        assert terminal.read("synthetic prompt", secret=False, deadline_ns=60_000_000_000) == (
            "ACCEPT PAPER PREMISES"
        )
    else:
        with pytest.raises(ValueError, match="operator_approval_expired"):
            terminal.read("synthetic prompt", secret=False, deadline_ns=60_000_000_000)
    assert restored[-1] == flags
    assert displayed == b"synthetic prompt\n"


@pytest.mark.parametrize(
    "cause,code",
    [
        (ValueError("operator_approval_expired"), "operator_approval_expired"),
        (ValueError("buy_owner_denied"), "buy_owner_denied"),
        (ValueError("buy_summary_end"), "buy_summary_end"),
        (ValueError("buy_summary_end PRIVATE_SENTINEL"), "unexpected_failure"),
        (ValueError({"account": "PRIVATE_SENTINEL"}), "unexpected_failure"),
        (RuntimeError("PRIVATE_SENTINEL"), "unexpected_failure"),
        (PermissionError("PRIVATE_SENTINEL"), "permission_denied"),
        (FileNotFoundError("PRIVATE_SENTINEL"), "required_file_missing"),
        (KeyboardInterrupt("PRIVATE_SENTINEL"), "operator_interrupted"),
    ],
)
def test_cli_reports_only_fixed_stage_and_code(entry, monkeypatch, capsys, cause, code):
    @failure_stage(BuyStage.PREFLIGHT)
    @failure_stage(BuyStage.ACQUISITION)
    def fail(argv):
        raise cause

    monkeypatch.setattr(entry, "main", fail)
    assert entry.cli([]) == 1
    out = capsys.readouterr()
    assert not out.out
    assert out.err == (
        f"Paper BUY stopped; stage=ACQUISITION code={code}; "
        "preserve slot and native evidence; never retry.\n"
    )


@pytest.mark.parametrize("failure", ["source", "proposal", "permissions", "slot"])
def test_launcher_preflight_is_offline_and_preserves_existing_state(
    entry, monkeypatch, tmp_path, failure
):
    """Inject parsed synthetic options; never launch the execution CLI."""
    root = tmp_path / "Library/Application Support/AlphaForge/PaperBuyV1"
    root.mkdir(parents=True, mode=0o700)
    config = tmp_path / "config"
    config.mkdir(mode=0o700)
    p = sample()[0]
    proposal = config / "synthetic.json"
    proposal.write_text(
        json.dumps(
            {
                "account": p.account,
                "client_id": p.client_id,
                "contract": {
                    "con_id": p.contract.con_id,
                    "symbol": "SPY",
                    "security_type": "STK",
                    "currency": "USD",
                    "exchange": "SMART",
                    "primary_exchange": "ARCA",
                    "multiplier": "",
                },
                "quantity": 1,
                "limit": "100",
                "fee_budget": "5",
                "maximum_risk": "105",
            }
        )
    )
    proposal.chmod(0o600)
    paths = [root / ("slot.sqlite3" + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
    for path in paths:
        path.write_bytes(b"SYNTHETIC historical state; do not open or modify")
    if failure == "proposal":
        proposal.write_text('{"PRIVATE_SENTINEL":')
    if failure == "permissions":
        proposal.chmod(0o644)
    options = SimpleNamespace(
        describe=False,
        execute=True,
        inspect_state=False,
        approved_source_sha256="b" * 64 if failure == "source" else "a" * 64,
        proposal=proposal,
        sdk_source=tmp_path / "unused-sdk",
    )
    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", lambda *a: options)
    monkeypatch.setattr(
        entry, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=1), version_info=(3, 12, 16))
    )
    monkeypatch.setattr(entry.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_dir=str(tmp_path)))
    monkeypatch.setattr(entry, "source_digest", lambda: "a" * 64)

    def forbidden(*args, **kwargs):
        pytest.fail("Preflight failure reached terminal or Broker runtime")

    monkeypatch.setattr(activation_io, "OperatorTerminal", forbidden)
    monkeypatch.setattr(runtime, "run_once", forbidden)
    before = {path: path.read_bytes() for path in paths}
    with pytest.raises(BuyStopped) as caught:
        entry.main([])
    assert (
        caught.value.code
        == {
            "source": "buy_source_not_approved",
            "proposal": "unexpected_failure",
            "permissions": "private_preflight_file",
            "slot": "buy_existing_slot_recovery_required",
        }[failure]
    )
    assert caught.value.stage == (BuyStage.SOURCE if failure == "source" else BuyStage.PREFLIGHT)
    assert before == {path: path.read_bytes() for path in paths}


def test_default_entry_remains_inert(entry, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("Default entry reached Broker runtime")

    monkeypatch.setattr(runtime, "run_once", forbidden)
    assert entry.cli([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["default"] == "DISABLED" and result["broker_connected"] is False
