"""Entirely synthetic owner interactions; never generate real deployment authority."""

import json
import os
import subprocess
import sys
import sysconfig
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ibkr_account_positions_bootstrap import (
    bootstrap as bootstrap,
)
from test_ibkr_account_positions_bootstrap import (
    synthetic_install as synthetic_install,
)
from test_ibkr_account_positions_bootstrap import (
    synthetic_receipt,
    synthetic_release,
)

from alphaforge.ibkr import account_positions_gate as g
from alphaforge.ibkr import activation_io


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "deny",
        "timeout",
        "no_tty",
        "changed_image",
        "close_failure",
        "replay",
        "partial_write",
        "backward_clock",
        "background_tty",
        "existing_attempt",
    ],
)
def test_owner_interaction_never_activates(synthetic_install, monkeypatch, fault):
    b, install, binding = synthetic_install
    monkeypatch.setattr(b, "__file__", str(install / "accept-deployment.py"))
    seen = []

    def forbidden(*args, **kwargs):
        pytest.fail("Owner acceptance reached the production Gate or Broker")

    monkeypatch.setattr(g, "main", forbidden)
    monkeypatch.setattr(g, "_socket_type", forbidden)

    monkeypatch.setattr(
        b.os, "tcgetpgrp", lambda fd: os.getpgrp() + (1 if fault == "background_tty" else 0)
    )

    class Terminal:
        _fd = -1  # Synthetic only; never passed to a real terminal syscall.

        def __init__(self):
            if fault == "no_tty":
                raise OSError("SYNTHETIC no controlling terminal")

        def read(self, prompt, *, secret, deadline_ns):
            seen.append(prompt)
            assert "NO BROKER CONNECTION" in prompt
            assert b.OWNER_STATEMENT in prompt
            assert binding["image_sha256"] in prompt
            assert "RECORDED_PROVENANCE_NOT_IDENTITY_PROOF" in prompt
            if fault == "timeout":
                raise TimeoutError("SYNTHETIC timeout")
            if fault == "changed_image":
                (install / "candidate.dmg").write_bytes(b"CHANGED SYNTHETIC IMAGE")
            return "NO" if fault == "deny" else prompt.split("Type exactly:\n", 1)[1].split("\n")[0]

        def close(self):
            if fault == "close_failure":
                raise OSError("SYNTHETIC close failure")

    monkeypatch.setattr(activation_io, "OperatorTerminal", Terminal)
    if fault == "existing_attempt":
        (install / "attempt.json").write_bytes(b"PRESERVE SYNTHETIC ATTEMPT")
    if fault == "replay":
        (install / "owner-acceptance.json").write_bytes(b"PRESERVE SYNTHETIC HISTORY")
    if fault == "partial_write":
        original = b.write_once

        def fail_release(name, data):
            if name == "accepted-release.json":
                raise OSError("SYNTHETIC publication failure")
            original(name, data)

        monkeypatch.setattr(b, "write_once", fail_release)
    if fault == "backward_clock":
        times = iter([100, 99])
        monkeypatch.setattr(b.time, "monotonic_ns", lambda: next(times))
    # Close failure is caught without issuing a release, even during final cleanup.
    assert b.accept_main() == (0 if fault is None else 1)
    assert (install / "accepted-release.json").exists() is (fault is None)
    if fault in {None, "partial_write"}:
        receipt = json.loads((install / "owner-acceptance.json").read_bytes())
        assert receipt["binding"] == binding
        assert receipt["statement"] == b.OWNER_STATEMENT
        assert (install / "owner-acceptance.json").stat().st_mode & 0o777 == 0o400
    if fault == "replay":
        assert not seen
        assert (install / "owner-acceptance.json").read_bytes() == b"PRESERVE SYNTHETIC HISTORY"
    assert (install / "attempt.json").exists() is (fault == "existing_attempt")
    if fault == "existing_attempt":
        assert not seen
        assert (install / "attempt.json").read_bytes() == b"PRESERVE SYNTHETIC ATTEMPT"
    assert not (install / "private/preflight.json").exists()
    assert list((install / "evidence").iterdir()) == []
    assert g._APPROVED_ISSUER is None and g._ACCEPTED_DEPLOYMENT is None
    if fault is None:
        # Owner acceptance alone cannot enter the real gate.
        monkeypatch.setattr(b, "__file__", str(install / "bootstrap.py"))
        assert b.main() == 1


@pytest.mark.parametrize(
    "fault",
    [
        "uid",
        "statement",
        "kind",
        "binding",
        "scope",
        "nonce",
        "response",
        "future",
        "expired_interaction",
        "extra",
        "schema_bool",
        "receipt_hash",
    ],
)
def test_forged_or_mismatched_owner_record_fails(synthetic_install, fault):
    b, install, binding = synthetic_install
    receipt = synthetic_receipt(b, binding)
    # Separate expected binding; do not accidentally mutate both sides of a comparison.
    receipt = json.loads(json.dumps(receipt))
    if fault == "uid":
        receipt["uid"] = os.getuid() + 1
    elif fault == "statement":
        receipt["statement"] = "I am the independent reviewer"
    elif fault == "kind":
        receipt["kind"] = "ACCEPTED"
    elif fault == "binding":
        receipt["binding"]["install_root"] = "/different/installation"
    elif fault == "scope":
        receipt["binding"]["scope"]["trading_authorized"] = True
    elif fault == "nonce":
        receipt["nonce"] = "invalid"
    elif fault == "response":
        receipt["tty_response"] = "ACCEPTED"
    elif fault == "future":
        receipt["accepted_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    elif fault == "expired_interaction":
        receipt["started_at"] = (datetime.now(UTC) - timedelta(minutes=3)).isoformat()
    elif fault == "extra":
        receipt["reviewer"] = "Fictional independent reviewer"
    elif fault == "schema_bool":
        receipt["schema_version"] = True
    release = synthetic_release(b, receipt)
    if fault == "receipt_hash":
        release["owner_acceptance_sha256"] = "0" * 64
    (install / "owner-acceptance.json").write_bytes(b.encoded(receipt))
    with pytest.raises(ValueError, match="bootstrap_owner"):
        b.validate_owner_acceptance(release, binding)


@pytest.mark.parametrize(
    "fault",
    [
        "report",
        "index_role",
        "index_extra",
        "index_provenance",
        "bootstrap",
        "accept_entry",
        "image_extra",
        "source",
        "mount",
        "argv",
        "platform",
        "flags",
        "interpreter",
    ],
)
def test_current_installation_and_evidence_must_match(synthetic_install, monkeypatch, fault):
    b, install, binding = synthetic_install
    if fault == "report":
        (install / "deployment-review-evidence/image.txt").write_bytes(b"CHANGED SYNTHETIC")
    elif fault.startswith("index_"):
        path = install / "deployment-review-evidence.json"
        index = json.loads(path.read_bytes())
        if fault == "index_role":
            index.pop("boundary")
        elif fault == "index_extra":
            index["boundary"]["authenticated_human"] = True
        else:
            index["boundary"]["provenance"] = ""
        path.write_bytes(b.encoded(index))
    elif fault in {"bootstrap", "accept_entry"}:
        (
            install / ("bootstrap.py" if fault == "bootstrap" else "accept-deployment.py")
        ).write_bytes(b"CHANGED")
    elif fault == "image_extra":
        (install / "image/extra.py").write_bytes(b"SYNTHETIC EXTRA")
    elif fault == "source":
        (install / "image/artifact/tools/ibkr_account_positions_once.py").write_bytes(b"CHANGED")
    elif fault == "mount":
        monkeypatch.setattr(b.os, "statvfs", lambda path: SimpleNamespace(f_flag=0))
    elif fault == "argv":
        b.sys.argv.append("--accept")
    elif fault == "platform":
        b.sys.platform = "linux"
    elif fault == "flags":
        b.sys.flags.isolated = 0
    elif fault == "interpreter":
        b.sys.executable = "/untrusted/python"
    with pytest.raises(ValueError, match="bootstrap"):
        b.installation_binding("bootstrap.py")


def test_write_once_rejects_replacement_and_symlink(synthetic_install, tmp_path):
    b, install, binding = synthetic_install
    original = b"SYNTHETIC HISTORICAL EVIDENCE"
    b.write_once("original.json", original)
    with pytest.raises(FileExistsError):
        b.write_once("original.json", b"REPLACEMENT")
    target = tmp_path / "outside.json"
    target.write_bytes(original)
    (install / "link.json").symlink_to(target)
    with pytest.raises(FileExistsError):
        b.write_once("link.json", b"REPLACEMENT")
    assert target.read_bytes() == (install / "original.json").read_bytes() == original


def test_fresh_isolated_acceptance_imports_only_packaged_dependencies(tmp_path):
    """No preloaded pytest/application modules may hide missing -I -S imports.

    Only custody verification is synthetic. Execute the real acceptance import
    sequence in a fresh interpreter and stop BEFORE opening /dev/tty. Never supply
    a TTY response, publish a receipt or execute the runtime Gate.
    """
    root = Path(__file__).resolve().parents[1]
    install = tmp_path / "SYNTHETIC-NOT-A-REAL-INSTALL"
    image = install / "image"
    (image / "artifact").mkdir(parents=True)
    (image / "artifact/src").symlink_to(root / "src", target_is_directory=True)
    (image / "dependencies").symlink_to(sysconfig.get_path("purelib"), target_is_directory=True)
    child = textwrap.dedent("""
        import importlib.util, json, os, sys
        from pathlib import Path
        install, source = map(Path, sys.argv[1:])
        assert sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
        assert not any(n in sys.modules for n in ('pandas', 'numpy', 'alphaforge', 'pytest'))
        events = {'tty_open_intercepted': 0, 'socket_attempts': 0}
        def deny(event, args):
            if event.startswith('socket.'):
                events['socket_attempts'] += 1
                raise PermissionError('SYNTHETIC test forbids sockets')
            if event == 'open' and args[0] == '/dev/tty':
                events['tty_open_intercepted'] += 1
                raise PermissionError('SYNTHETIC test stops before real TTY open')
        sys.addaudithook(deny)
        spec = importlib.util.spec_from_file_location('synthetic_acceptance', source)
        b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(b)
        b.INSTALL, b.IMAGE = install, install / 'image'
        def synthetic_custody(entry):
            assert entry == 'accept-deployment.py'
            return {'synthetic': True}
        b.installation_binding = synthetic_custody
        status = b.accept_main()
        assert status == 1  # We deliberately deny TTY; never accept a deployment.
        assert events == {'tty_open_intercepted': 1, 'socket_attempts': 0}, events
        assert 'alphaforge.ibkr.account_positions_gate' not in sys.modules
        for name in ('pandas', 'numpy'):
            assert Path(sys.modules[name].__file__).resolve().is_relative_to(
                (install / 'image/dependencies').resolve())
        for name in ('owner-acceptance.json', 'accepted-release.json', 'attempt.json'):
            assert not (install / name).exists()
        print(json.dumps({'isolated_imports': 'PASS', **events}))
    """)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            child,
            str(install),
            str(root / "tools/ibkr_account_positions_once.py"),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"PATH": os.defpath, "PYTHONPATH": "/SYNTHETIC-UNTRUSTED-PATH-MUST-BE-IGNORED"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout.splitlines()[-1])["isolated_imports"] == "PASS"
