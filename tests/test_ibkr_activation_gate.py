"""Synthetic gate/file/terminal adversaries; never a real SDK socket or account."""

import json
import os
import subprocess
import sys
import textwrap
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alphaforge.ibkr import activation_gate as gate
from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence, read_preflight
from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.sdk_source import SOURCE_HASH, _source_bytes
from alphaforge.ibkr.wire_transport import _scope


def manifest(**changes):
    value = dict(
        operation=gate.OPERATION,
        host="127.0.0.1",
        port=7497,
        profile="paper_tws",
        account="DU1234567",
        client_id=5,
        timeout_ns=1_000_000_000,
        observed_at_utc=datetime.now(UTC).isoformat(),
        tws_build="Synthetic TWS build",
        paper_session="OPERATOR_ATTESTED",
        readonly_api="OPERATOR_ATTESTED",
        automatic_binding_disabled=True,
        client_id_checked=True,
    )
    return json.dumps({**value, **changes}).encode()


def private_root(tmp_path):
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    return root


@pytest.mark.parametrize(
    "changes",
    [
        {"host": "localhost"},
        {"host": "192.0.2.1"},
        {"port": 7496},
        {"port": True},
        {"client_id": 0},
        {"client_id": True},
        {"account": "U1234567"},
        {"account": "DURusername"},
        {"account": "DUR"},
        {"account": "DUR1234567 "},
        {"account": "DUR１２３４５６７"},
        {"account": "DUR1234567,DU1234567"},
        {"operation": "reqPositions"},
        {"timeout_ns": 10_000_000_001},
        {"readonly_api": "UNKNOWN"},
        {"readonly_api": "BLOCKED"},
        {"readonly_api": True},
        {"paper_session": "UNKNOWN"},
        {"automatic_binding_disabled": False},
        {"client_id_checked": False},
        {"tws_build": ""},
        {"unexpected": "field"},
    ],
)
def test_bad_scope_and_preflight_fail_before_activation(changes):
    with pytest.raises((ObservationError, ValueError, TypeError)):
        gate._parse(manifest(**changes))


@pytest.mark.parametrize("account", ["DU1234567", "DUR1234567", "DUR01234567"])
def test_exact_preflight_pin_keeps_full_scope_and_does_not_activate(account, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Parsing a pin must not activate the runtime or SDK")

    monkeypatch.setattr(gate, "stage_sdk", forbidden)
    monkeypatch.setattr(gate, "_run_gate", forbidden)
    config, preflight = gate._parse(manifest(account=account))
    assert config.account == config.policy(1).account == account
    assert preflight.config_sha256 == _scope(config)
    other = "DU1234567" if account.startswith("DUR") else "DUR1234567"
    changed = replace(config, account=other)
    assert _scope(config) != _scope(changed)
    with pytest.raises(ObservationError, match="preflight_config_scope"):
        preflight._validate(changed, datetime.now(UTC))


def test_stale_duplicate_and_invalid_manifest():
    with pytest.raises(ObservationError):
        gate._parse(
            manifest(observed_at_utc=(datetime.now(UTC) - timedelta(minutes=6)).isoformat())
        )
    with pytest.raises(ObservationError, match="duplicate"):
        gate._parse(b'{"operation":"x","operation":"y"}')
    with pytest.raises(ValueError):
        gate._parse(b"not json")


def test_private_preflight_exact_permissions_and_symlink_hardlink_rejection(tmp_path):
    root = private_root(tmp_path)
    path = root / "preflight.json"
    path.write_bytes(manifest())
    path.chmod(0o600)
    assert read_preflight(path) == path.read_bytes()
    path.chmod(0o644)
    with pytest.raises(ObservationError):
        read_preflight(path)
    path.chmod(0o600)
    link = root / "link.json"
    link.symlink_to(path)
    with pytest.raises(OSError):
        read_preflight(link)
    hard = root / "hard.json"
    os.link(path, hard)
    with pytest.raises(ObservationError):
        read_preflight(hard)
    with pytest.raises(ObservationError):
        read_preflight(root / ".env")


@pytest.mark.parametrize("kind", ["fifo", "directory"])
def test_special_preflight_rejects_promptly_before_read_sdk_or_approval(tmp_path, kind):
    root = private_root(tmp_path)
    path = root / "preflight.json"
    if kind == "fifo":
        os.mkfifo(path, 0o600)
    else:
        path.mkdir(mode=0o700)
    # A child makes the regression bounded even if blocking open is reintroduced.
    script = textwrap.dedent("""
        import errno, json, os, sys
        from pathlib import Path
        sys.path.insert(0, sys.argv[1])
        opened, closed, calls = [], [], []
        def no_socket(event, args):
            if event.startswith("socket."):
                calls.append("socket")
                raise AssertionError("No socket operation is permitted")
        sys.addaudithook(no_socket)
        from alphaforge.ibkr import activation_gate as gate, activation_io as io
        original_open, original_close = os.open, os.close
        def opening(*args, **kwargs):
            fd = original_open(*args, **kwargs)
            opened.append(fd)
            return fd
        def closing(fd):
            closed.append(fd)
            return original_close(fd)
        def forbidden(*args, **kwargs):
            calls.append("read_or_activation")
            raise AssertionError("Invalid input reached a read or activation")
        class Terminal:
            read = forbidden
            def close(self):
                pass
        io.os.open, io.os.close, io.os.read = opening, closing, forbidden
        gate.OperatorTerminal = Terminal
        gate.stage_sdk = gate._run_gate = forbidden
        result = gate.main(["--preflight", sys.argv[2], "--sdk-source", "unused",
                            "--evidence-dir", "unused"])
        assert result == 1
        assert calls == [], calls
        assert len(opened) == 2 and sorted(opened) == sorted(closed), (opened, closed)
        for fd in opened:
            try:
                os.fstat(fd)
            except OSError as exc:
                assert exc.errno == errno.EBADF
            else:
                raise AssertionError("Preflight descriptor leaked")
        print(json.dumps({"rejected": True, "opened": len(opened), "closed": len(closed)}))
    """)
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            script,
            str(Path(__file__).parents[1] / "src"),
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    )
    result = json.loads(completed.stdout.splitlines()[-1])
    assert result == {"rejected": True, "opened": 2, "closed": 2}


def test_private_input_and_evidence_bounds_and_no_overwrite(tmp_path):
    root = private_root(tmp_path)
    path = root / "large.json"
    path.write_bytes(b"x" * 16_385)
    path.chmod(0o600)
    with pytest.raises(ObservationError, match="size"):
        read_preflight(path)
    evidence = PrivateEvidence(root, "a" * 32)
    try:
        evidence.write("intent.json", {"account": "DU1234567"})
        record = root / ("a" * 32) / "intent.json"
        assert record.stat().st_mode & 0o777 == 0o600
        assert record.parent.stat().st_mode & 0o777 == 0o700
        with pytest.raises(FileExistsError):
            evidence.write("intent.json", {})
        with pytest.raises(ObservationError):
            evidence.write("../escape.json", {})
        evidence._bytes = 16_777_216
        with pytest.raises(ObservationError):
            evidence.write("raw.json", {})
    finally:
        evidence.close()


def test_reject_public_or_repo_evidence_directory(tmp_path):
    root = private_root(tmp_path)
    root.chmod(0o755)
    with pytest.raises(ObservationError):
        PrivateEvidence(root, "a" * 32)
    root.chmod(0o700)
    (root / ".git").mkdir()
    with pytest.raises(ObservationError, match="outside_git"):
        PrivateEvidence(root, "a" * 32)


def test_bad_sdk_tree_cannot_execute_any_python(tmp_path):
    root = tmp_path / "sdk"
    (root / "ibapi").mkdir(parents=True)
    (root / "ibapi" / "__init__.py").write_text("raise AssertionError('must never execute')")
    with pytest.raises(ObservationError, match="count"):
        _source_bytes(root)
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location(
        "sdk_manifest_pins", Path(__file__).parents[1] / "tools" / "verify_ibkr_callback_bridge.py"
    )
    pins = module_from_spec(spec)
    spec.loader.exec_module(pins)
    assert SOURCE_HASH == pins.SOURCE_HASH


def test_public_entry_missing_gate_or_boolean_option_has_no_activation(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(gate, "_run_gate", lambda *a, **k: calls.append(True))
    assert gate.main(["--yes", "DU1234567"]) == 1
    assert "DU1234567" not in capsys.readouterr().out

    def no_terminal():
        raise OSError("synthetic no controlling terminal DU1234567")

    monkeypatch.setattr(gate, "OperatorTerminal", no_terminal)
    assert (
        gate.main(["--preflight", "fake.json", "--sdk-source", "fake", "--evidence-dir", "fake"])
        == 1
    )
    assert calls == []
    assert "DU1234567" not in capsys.readouterr().out


def test_main_reaches_only_owned_gate_after_sdk_stage(monkeypatch, tmp_path, capsys):
    sequence = []

    class Terminal:
        def __init__(self):
            sequence.append("terminal")

        def close(self):
            sequence.append("closed")

    @contextmanager
    def stage(path):
        sequence.append("verified_sdk")
        yield object()

    monkeypatch.setattr(gate, "OperatorTerminal", Terminal)
    monkeypatch.setattr(gate, "stage_sdk", stage)
    monkeypatch.setattr(gate, "read_preflight", lambda path: manifest())
    monkeypatch.setattr(
        gate, "_run_gate", lambda *a, **k: sequence.append("owned_gate") or {"status": "OBSERVED"}
    )
    assert (
        gate.main(
            [
                "--preflight",
                "fake.json",
                "--sdk-source",
                "fake",
                "--evidence-dir",
                str(private_root(tmp_path)),
            ]
        )
        == 0
    )
    assert sequence == ["terminal", "verified_sdk", "owned_gate", "closed"]
    assert "DU1234567" not in capsys.readouterr().out


def test_terminal_never_echoes_secret_and_restores_flags(monkeypatch):
    terminal = object.__new__(OperatorTerminal)
    terminal._fd = 123
    import alphaforge.ibkr.activation_io as io

    calls, output = [], []
    monkeypatch.setattr(io.termios, "tcgetattr", lambda fd: [0, 0, 0, io.termios.ECHO, 0, 0, []])
    monkeypatch.setattr(io.termios, "tcsetattr", lambda fd, when, value: calls.append(value[3]))
    monkeypatch.setattr(io.os, "write", lambda fd, data: output.append(data) or len(data))
    monkeypatch.setattr(io.select, "select", lambda *args: ([123], [], []))
    chars = iter(b"DU1234567\n")
    monkeypatch.setattr(io.os, "read", lambda fd, size: bytes([next(chars)]))
    assert (
        terminal.read("hidden: ", secret=True, deadline_ns=gate.monotonic_ns() + 1_000_000_000)
        == "DU1234567"
    )
    assert calls == [0, io.termios.ECHO]
    assert b"DU1234567" not in b"".join(output)
