"""Synthetic Account Positions bootstrap custody; no installation or Broker access."""

import importlib.util
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ibkr_account_positions import claims as claims

from alphaforge.ibkr import account_positions_gate as g
from alphaforge.ibkr.observations import ObservationError


@pytest.fixture
def bootstrap():
    path = Path(__file__).parents[1] / "tools/ibkr_account_positions_once.py"
    spec = importlib.util.spec_from_file_location("synthetic_bootstrap", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_linux_production_paths_remain_blocked(bootstrap, claims, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("Linux rejection reached OS probes, installation or networking")

    monkeypatch.setattr(g, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(bootstrap, "sys", SimpleNamespace(platform="linux", argv=["bootstrap.py"]))
    monkeypatch.setattr(g, "_command", forbidden)
    monkeypatch.setattr(g, "_socket_type", forbidden)
    monkeypatch.setattr(bootstrap, "protected", forbidden)
    with pytest.raises(ObservationError, match="real_account_positions_mac_required"):
        g._observe_local(claims, time.monotonic_ns() + 1_000_000_000)
    assert bootstrap.main() == 1
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"
    assert g._APPROVED_ISSUER is None and g._ACCEPTED_DEPLOYMENT is None


def test_bootstrap_cannot_install_from_workspace_cli_or_environment(bootstrap, monkeypatch, capsys):
    def forbidden(*args):
        pytest.fail("Uninstalled bootstrap reached accepted installation or application activation")

    monkeypatch.setattr(bootstrap, "read_protected", forbidden)
    monkeypatch.setenv("ALPHAFORGE_ENABLE_REAL_CONFIG", "1")
    monkeypatch.setattr(bootstrap.sys, "argv", [str(bootstrap.__file__)])
    assert bootstrap.main() == 1
    assert g._APPROVED_ISSUER is None and g._ACCEPTED_DEPLOYMENT is None
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"


@pytest.mark.parametrize("fault", ["changed", "extra", "missing", "pth", "symlink"])
def test_bootstrap_manifest_rejects_alternate_imports_and_changed_bytes(bootstrap, tmp_path, fault):
    image = tmp_path / "image"
    image.mkdir()
    (image / "module.py").write_bytes(b"# SYNTHETIC\n")
    manifest = {"module.py": {"sha256": bootstrap.sha(b"# SYNTHETIC\n")}}
    bootstrap.verify_image(manifest, image)
    if fault == "changed":
        (image / "module.py").write_bytes(b"# CHANGED SYNTHETIC\n")
    elif fault == "extra":
        (image / "other.py").write_bytes(b"# SYNTHETIC\n")
    elif fault == "missing":
        (image / "module.py").unlink()
    elif fault == "pth":
        (image / "startup.pth").write_bytes(b"import synthetic\n")
        manifest["startup.pth"] = {"sha256": bootstrap.sha(b"import synthetic\n")}
    else:
        target = tmp_path / "outside.py"
        target.write_bytes(b"# SYNTHETIC\n")
        (image / "alternate.py").symlink_to(target)
        manifest["alternate.py"] = {"symlink": str(target)}
    with pytest.raises(ValueError, match="bootstrap"):
        bootstrap.verify_image(manifest, image)


def test_bootstrap_rejects_unsafe_parent_and_duplicate_keys(bootstrap, tmp_path):
    unsafe = tmp_path / "synthetic-unsafe-parent"
    unsafe.mkdir()
    unsafe.chmod(0o777)
    record = unsafe / "fake-acceptance.json"
    record.write_text('{"approved":true}')
    record.chmod(0o444)
    with pytest.raises(ValueError, match="owner_or_mode"):
        bootstrap.read_protected(record, 1024)
    with pytest.raises(ValueError, match="duplicate"):
        json.loads('{"reviewer":"one","reviewer":"two"}', object_pairs_hook=bootstrap.pairs)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "expired",
        "future",
        "revoked",
        "review",
        "uid",
        "artifact",
        "signal",
        "old_policy",
        "single_user_v1_release",
        "single_user_v1_attempt",
        "missing_review",
        "unaccepted",
        "writable_image",
        "claims",
        "record_extra",
    ],
)
def test_bootstrap_synthetic_installation_denial_and_revocation(
    bootstrap, tmp_path, monkeypatch, fault
):
    """Fictional accepted release, mocked custody/image/gate; no real installation."""
    install, image = tmp_path / "install", tmp_path / "image"
    evidence, private = install / "evidence", install / "private"
    for directory in (install, image, evidence, private):
        directory.mkdir(mode=0o700)
    preflight = private / "preflight.json"
    preflight.write_text("SYNTHETIC ONLY")
    preflight.chmod(0o600)
    now = datetime.now(UTC)
    release = {
        "schema_version": 1,
        "policy": g.POLICY,
        "uid": os.getuid(),
        "reviewer": "SYNTHETIC REVIEWER",
        "decision": "ACCEPTED",
        "review_sha256": bootstrap.sha(b"SYNTHETIC REVIEW"),
        "artifact_sha256": g._artifact_digest(),
    }
    attempt = {
        "schema_version": 1,
        "policy": g.POLICY,
        "deployment_id": "synthetic-deployment",
        "attempt_id": "a" * 32,
        "not_before": (now - timedelta(seconds=30)).isoformat(),
        "expires_at": (now + timedelta(minutes=1)).isoformat(),
        "claims_sha256": "b" * 64,
        "revoked": False,
    }
    manifest = {
        "artifact/tools/ibkr_account_positions_once.py": {
            "sha256": bootstrap.sha(b"SYNTHETIC CODE")
        }
    }
    manifest_bytes = json.dumps(manifest).encode()
    release["image_manifest_sha256"] = bootstrap.sha(manifest_bytes)
    if fault == "expired":
        attempt["expires_at"] = (now - timedelta(seconds=1)).isoformat()
    elif fault == "future":
        attempt["not_before"] = (now + timedelta(seconds=10)).isoformat()
    elif fault == "revoked":
        attempt["revoked"] = True
    elif fault == "review":
        release["review_sha256"] = "0" * 64
    elif fault == "uid":
        release["uid"] += 1
    elif fault == "artifact":
        release["artifact_sha256"] = "0" * 64
    elif fault == "old_policy":
        release["policy"] = "operator_attested_h1_readback_v1"
    elif fault == "single_user_v1_release":
        release["policy"] = "single_user_paper_readonly_v2"
    elif fault == "single_user_v1_attempt":
        attempt["policy"] = "single_user_paper_readonly_v2"
    elif fault == "unaccepted":
        release["decision"] = "PENDING"
    elif fault == "record_extra":
        attempt["enable_real"] = True
    files = {
        "accepted-release.json": json.dumps(release).encode(),
        "attempt.json": json.dumps(attempt).encode(),
        "review.txt": b"SYNTHETIC REVIEW",
        "image-manifest.json": manifest_bytes,
        "bootstrap.py": b"SYNTHETIC CODE",
    }
    if fault == "missing_review":
        files.pop("review.txt")
    # Simulate the accepted macOS path without changing Python's global platform.
    # Custody, image and gate entry are intercepted below; no real permit is issued.
    monkeypatch.setattr(
        bootstrap, "sys", SimpleNamespace(**(vars(bootstrap.sys) | {"platform": "darwin"}))
    )
    monkeypatch.setattr(bootstrap, "INSTALL", install)
    monkeypatch.setattr(bootstrap, "IMAGE", image)
    monkeypatch.setattr(bootstrap, "__file__", str(install / "bootstrap.py"))
    monkeypatch.setattr(bootstrap.sys, "argv", [str(install / "bootstrap.py")])
    monkeypatch.setattr(bootstrap.sys, "executable", str(image / "python/bin/python3.12"))
    monkeypatch.setattr(bootstrap.sys, "flags", SimpleNamespace(isolated=1, no_site=1))
    monkeypatch.setattr(bootstrap.sys, "dont_write_bytecode", True)
    monkeypatch.setattr(bootstrap, "protected", lambda *args, **kwargs: None)
    monkeypatch.setattr(bootstrap, "read_protected", lambda path, limit: files[path.name])
    monkeypatch.setattr(bootstrap, "verify_image", lambda *args: None)
    monkeypatch.setattr(
        bootstrap.os,
        "statvfs",
        lambda path: SimpleNamespace(f_flag=0 if fault == "writable_image" else os.ST_RDONLY),
    )
    monkeypatch.setattr(bootstrap.os, "environ", {})
    monkeypatch.setattr(bootstrap.sys, "path", bootstrap.sys.path.copy())
    entered = []

    def gate_entry(argv):
        entered.append(argv)
        assert g._APPROVED_ISSUER is not None
        assert g._ACCEPTED_DEPLOYMENT.reviewer == "SYNTHETIC REVIEWER"
        assert g._ACCEPTED_DEPLOYMENT.policy == g.POLICY
        assert argv == [
            "--preflight",
            str(preflight),
            "--sdk-source",
            str(image / "sdk"),
            "--evidence-dir",
            str(evidence),
        ]
        if fault == "signal":
            try:
                bootstrap.signal.getsignal(bootstrap.signal.SIGTERM)(bootstrap.signal.SIGTERM, None)
            except KeyboardInterrupt:
                assert g._ACCEPTED_DEPLOYMENT.revoked is True
                raise
        return 0

    monkeypatch.setattr(g, "main", gate_entry)
    monkeypatch.setattr(g, "read_preflight", lambda path: b"SYNTHETIC")
    monkeypatch.setattr(g, "_parse_claims", lambda data: object())
    monkeypatch.setattr(
        g,
        "_claims_identity",
        lambda claims: "c" * 64 if fault == "claims" else attempt["claims_sha256"],
    )
    assert bootstrap.main() == (0 if fault is None else 1)
    assert bool(entered) is (fault in {None, "signal"})
    assert g._APPROVED_ISSUER is None and g._ACCEPTED_DEPLOYMENT is None
