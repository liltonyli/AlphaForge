"""Synthetic deployment/negotiation cases only; native fixtures require OS network denial."""

import importlib.util
import json
import os
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ibkr_config_real_gate import claims as claims
from test_ibkr_config_real_gate import real_run as real_run
from test_ibkr_config_real_gate import sdk as sdk

from alphaforge.ibkr import config_readback_gate as g
from alphaforge.ibkr.observations import ObservationError


@pytest.mark.parametrize(
    "family,address", [("IPv4", "127.0.0.1:7497"), ("IPv4", "*:7497"), ("IPv6", "*:7497")]
)
def test_single_user_listener_preserves_identity_without_isolation_claim(
    claims, monkeypatch, family, address
):
    started = claims.tws_started_at.strftime("%a %b %d %H:%M:%S %Y")

    def command(argv, deadline):
        assert time.monotonic_ns() < deadline
        if argv[0] == "/bin/ps":
            return f"{claims.tws_pid} {claims.tws_uid} {started} {claims.tws_executable}\n"
        assert argv[0] == "/usr/sbin/lsof"  # No PF/sudo command path.
        return f"p{claims.tws_pid}\nf17\nt{family}\nn{address}\nTST=LISTEN\n"

    monkeypatch.setattr(g, "_command", command)
    # Only this module sees Darwin; all process/listener observations are synthetic.
    monkeypatch.setattr(g, "sys", SimpleNamespace(platform="darwin"))
    observation = g._observe_local(claims, time.monotonic_ns() + 1_000_000_000)
    assert observation.listener_address == address and observation.listener_family == family
    assert observation.endpoint == "127.0.0.1:7497"
    assert observation.network_isolation == "NOT_ESTABLISHED_SINGLE_USER_POLICY"
    for change in ({"localhost_only": "UNKNOWN"}, {"policy": "operator_attested_h1_readback_v1"}):
        with pytest.raises(ObservationError, match="listener_policy"):
            g._observe_local(replace(claims, **change), time.monotonic_ns() + 1_000_000_000)
    for change in (
        {"tws_uid": claims.tws_uid + 1},
        {"tws_executable": "/fictional/replaced"},
        {"tws_started_at": claims.tws_started_at - timedelta(seconds=1)},
    ):
        with pytest.raises(ObservationError, match="os_claim_conflict"):
            g._observe_local(replace(claims, **change), time.monotonic_ns() + 1_000_000_000)


@pytest.mark.parametrize(
    "old_policy", ["operator_attested_h1_readback_v1", "single_user_paper_readonly_v1"]
)
def test_old_review_policy_and_false_os_isolation_are_rejected(tmp_path, old_policy):
    with pytest.raises(ObservationError):
        g._ReviewedIssuer("a" * 64, str(tmp_path), old_policy).digest()
    now = datetime.now(UTC)
    deployment = g._AcceptedDeployment(
        "synthetic",
        "synthetic",
        "a" * 64,
        str(tmp_path),
        "b" * 64,
        "c" * 64,
        "d" * 32,
        now,
        now + timedelta(minutes=1),
        policy=old_policy,
    )
    with pytest.raises(ObservationError):
        deployment.digest()
    with pytest.raises(ObservationError):
        g._LocalObservation(
            1, 1, "/fictional", now, "127.0.0.1:7497", now, network_isolation="VERIFIED"
        ).content()


@pytest.mark.parametrize(
    "field,value",
    [
        ("policy", "operator_attested_h1_readback_v1"),
        ("localhost_only", "UNKNOWN"),
        ("download_open_orders", "OPERATOR_ATTESTED_ON"),
        ("order_binding_policy", "OPERATOR_ATTESTED_OFF"),
        ("global_binding_state", "OPERATOR_ATTESTED_OFF"),
    ],
)
def test_single_user_claim_change_after_handshake_stops_request(real_run, field, value):
    def mutate(adapter):
        adapter._activation.claims = replace(adapter._activation.claims, **{field: value})

    real_run.state.after_start = mutate
    result = real_run.run()
    assert result.error is None and not result.public["acquisition_complete"]
    assert 308 not in [code for code, _ in result.peer.frames]
    assert len(real_run.construction) == 1


@pytest.mark.parametrize("version", [219, 220, 225, 226])
def test_first_attempt_observes_and_binds_version_without_changing_approval(real_run, version):
    result = real_run.run(version=version, change={"server_version": None})
    assert result.error is None and result.public["acquisition_complete"]
    assert [code for code, _ in result.peer.frames] == ["hello", 271, 308]
    approval = json.loads((result.directory / "approval.json").read_bytes())
    raw = json.loads((result.directory / "raw.json").read_bytes())
    scope = approval["acquisition_intent"]["scope"]
    assert scope["server_version"] is None
    assert scope["accepted_server_versions"] == [219, 226]
    observation = raw["version_observation"]
    assert observation["negotiated_server_version"] == version
    assert observation["binding"] == {
        "scope_sha256": approval["scope_sha256"],
        "lease_epoch": raw["lease_epoch"],
        "generation": scope["generation"],
        "version": version,
    }
    assert result.adapter.test_scope.expires_ns == scope["expires_ns"]
    assert result.adapter._port.negotiated_version == version
    assert result.public["authenticated"] is False


@pytest.mark.parametrize("version", [100, 218, 227])
def test_unknown_version_policy_still_rejects_unsupported_before_start_api(real_run, version):
    result = real_run.run(version=version, change={"server_version": None})
    assert result.error is None and not result.public["acquisition_complete"]
    assert [code for code, _ in result.peer.frames] == ["hello"]
    assert result.public["transport_closed"] and result.public["lease_released"]


def test_actual_version_cannot_change_after_initial_binding(real_run):
    def mutate(adapter):
        adapter._port.negotiated_version = 225

    real_run.state.after_start = mutate
    result = real_run.run(change={"server_version": None})
    assert result.error is None and not result.public["acquisition_complete"]
    assert 308 not in [code for code, _ in result.peer.frames]
    assert result.adapter._activation._failed


@pytest.mark.parametrize(
    "case", ["malformed", "incomplete", "timeout", "collision", "wrong_account"]
)
def test_first_native_handshake_failure_consumes_without_config_or_retry(real_run, case):
    from ibapi.protobuf.ErrorMessage_pb2 import ErrorMessage
    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
    from ibapi.protobuf.NextValidId_pb2 import NextValidId

    def peer_hook(peer):
        if case in {"malformed", "incomplete"}:
            peer.handshake = b"bad\x00Synthetic\x00" if case == "malformed" else b"226\x00"
        elif case == "timeout":
            peer.reply = lambda *_: b""
        elif case == "collision":
            peer.reply = lambda *_: real_run.sdk.comm.make_msg_proto(
                204,
                ErrorMessage(
                    id=-1, errorTime=1, errorCode=326, errorMsg="Synthetic client ID collision"
                ).SerializeToString(),
            )
        else:
            peer.reply = lambda *_: (
                real_run.sdk.comm.make_msg_proto(209, NextValidId(orderId=300).SerializeToString())
                + real_run.sdk.comm.make_msg_proto(
                    215, ManagedAccounts(accountsList="DU7654321").SerializeToString()
                )
            )

    result = real_run.run(
        change={"server_version": None, "timeout_ns": 2_000_000_000}, peer_hook=peer_hook
    )
    assert result.error is None and not result.public["acquisition_complete"]
    assert 308 not in [code for code, _ in result.peer.frames]
    assert len(real_run.construction) == 1
    assert result.public["transport_closed"] and result.public["lease_released"]


def test_unknown_version_failed_disconnect_retains_fence(real_run):
    result = real_run.run(change={"server_version": None}, close_failure=True)
    assert result.error is None and not result.public["acquisition_complete"]
    assert not result.public["transport_closed"] and not result.public["lease_released"]
    assert g._RETAINED


@pytest.fixture
def bootstrap():
    path = Path(__file__).parents[1] / "tools/ibkr_bootstrap_once.py"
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
    with pytest.raises(ObservationError, match="real_config_mac_required"):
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
    # Explicit synthetic unsafe parent; macOS pytest temp ancestors can be safe.
    unsafe = tmp_path / "unsafe-parent"
    unsafe.mkdir()
    unsafe.chmod(0o770)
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
        "artifact/tools/ibkr_bootstrap_once.py": {"sha256": bootstrap.sha(b"SYNTHETIC CODE")}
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
        release["policy"] = "single_user_paper_readonly_v1"
    elif fault == "single_user_v1_attempt":
        attempt["policy"] = "single_user_paper_readonly_v1"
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
