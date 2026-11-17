"""Synthetic deployment/negotiation cases only; native fixtures require OS network denial."""

import hashlib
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
from alphaforge.ibkr.deployment import PF_COMMANDS, PF_PREFIX, verify_ingress
from alphaforge.ibkr.observations import ObservationError

RULE_HASH = hashlib.sha256(PF_PREFIX.encode()).hexdigest()


def pf_output(argv: tuple[str, ...]) -> str:
    return {
        PF_COMMANDS[0]: "Status: Enabled for 0 days 00:01:00\n",
        PF_COMMANDS[1]: PF_PREFIX,
        PF_COMMANDS[2]: "lo0\nen0\nutun0\n",
        PF_COMMANDS[3]: "",
    }[argv]


@pytest.mark.parametrize("family", ["IPv4", "IPv6"])
def test_wildcard_requires_independently_accepted_and_live_restrictions(
    claims, monkeypatch, family
):
    current = replace(claims, localhost_only="OPERATOR_ATTESTED_ON")
    deployment = g._AcceptedDeployment(
        "synthetic-deployment",
        "synthetic-independent-reviewer",
        "a" * 64,
        "/fictional/artifact",
        "b" * 64,
        g._claims_identity(current),
        "c" * 32,
        datetime.now(UTC),
        datetime.now(UTC) + timedelta(minutes=1),
        ingress_rules_sha256=RULE_HASH,
        localhost_evidence_sha256="d" * 64,
    )
    monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", deployment)
    monkeypatch.setattr(g, "_reviewed", lambda issuer: issuer)
    started = current.tws_started_at.strftime("%a %b %d %H:%M:%S %Y")

    def command(argv, deadline):
        assert time.monotonic_ns() < deadline
        if argv[0] == "/bin/ps":
            return f"{current.tws_pid} {current.tws_uid} {started} {current.tws_executable}\n"
        if argv[0] == "/usr/sbin/lsof":
            return f"p{current.tws_pid}\nf17\nt{family}\nn*:7497\nTST=LISTEN\n"
        return pf_output(argv)

    monkeypatch.setattr(g, "_command", command)
    observation = g._observe_local(current, time.monotonic_ns() + 1_000_000_000)
    assert observation.listener_address == "*:7497"
    assert observation.listener_family == family
    assert observation.endpoint == "127.0.0.1:7497"
    assert observation.ingress_rules_sha256 == RULE_HASH
    assert observation.ingress_interfaces == ("en0", "lo0", "utun0")
    for changed in (
        replace(deployment, ingress_rules_sha256=None),
        replace(deployment, localhost_evidence_sha256=None),
        None,
    ):
        monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", changed)
        with pytest.raises(ObservationError, match="restriction_not_accepted"):
            g._observe_local(current, time.monotonic_ns() + 1_000_000_000)
    monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", deployment)
    with pytest.raises(ObservationError, match="restriction_not_accepted"):
        g._observe_local(claims, time.monotonic_ns() + 1_000_000_000)


@pytest.mark.parametrize(
    "index,output",
    [
        (0, "Status: Disabled\n"),
        (1, PF_PREFIX.splitlines()[0] + "\n"),
        (1, "pass in quick all\n" + PF_PREFIX),
        (1, PF_PREFIX.replace("7497", "7496")),
        (2, "lo0\nen0 (skip)\n"),
        (2, "lo0\nen0\nen0\n"),
        (2, "unexpected format\n"),
        (3, "all tcp 192.0.2.1:7497 <- 192.0.2.2:10000 ESTABLISHED:ESTABLISHED\n"),
    ],
)
def test_effective_ingress_missing_unsafe_or_unknown_denies(index, output):
    def command(argv, deadline):
        return output if argv == PF_COMMANDS[index] else pf_output(argv)

    with pytest.raises(ObservationError, match="ingress"):
        verify_ingress(command, 123, RULE_HASH)


def test_effective_ingress_permission_failure_and_mid_probe_change_deny():
    def unavailable(*args):
        raise PermissionError("Synthetic denied PF inspection")

    with pytest.raises(PermissionError):
        verify_ingress(unavailable, 123, RULE_HASH)
    calls = []

    def changed(argv, deadline):
        calls.append(argv)
        return "" if argv == PF_COMMANDS[1] and calls.count(argv) > 1 else pf_output(argv)

    with pytest.raises(ObservationError, match="ingress_changed"):
        verify_ingress(changed, 123, RULE_HASH)


def test_loopback_skip_does_not_weaken_nonloopback_ingress_guard():
    def command(argv, deadline):
        return "lo0 (skip)\nen0\n" if argv == PF_COMMANDS[2] else pf_output(argv)

    assert verify_ingress(command, 123, RULE_HASH) == ("en0", "lo0")


@pytest.mark.parametrize("endpoint", ["192.0.2.2:7497", "[::1]:7497"])
def test_preexisting_target_state_denies_even_with_new_block_rules(endpoint):
    def command(argv, deadline):
        if argv == PF_COMMANDS[3]:
            return f"all tcp 192.0.2.1:12345 -> {endpoint} ESTABLISHED:ESTABLISHED\n"
        return pf_output(argv)

    with pytest.raises(ObservationError, match="existing_states"):
        verify_ingress(command, 123, RULE_HASH)


@pytest.mark.parametrize(
    "state",
    [
        "all tcp 192.0.2.1:12345 -> 192.0.2.2:443 ESTABLISHED:ESTABLISHED\n",
        "all tcp 127.0.0.1:12345 -> 127.0.0.1:7497 ESTABLISHED:ESTABLISHED\n",
        "all tcp [::1]:12345 -> [::1]:7497 ESTABLISHED:ESTABLISHED\n",
    ],
)
def test_unrelated_states_do_not_require_flushing_tws_or_other_connections(state):
    def command(argv, deadline):
        if argv == PF_COMMANDS[3]:
            return state
        return pf_output(argv)

    assert verify_ingress(command, 123, RULE_HASH) == ("en0", "lo0", "utun0")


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


def test_bootstrap_cannot_install_from_workspace_cli_or_environment(bootstrap, monkeypatch, capsys):
    def forbidden(*args):
        pytest.fail("Uninstalled bootstrap reached confinement or application activation")

    monkeypatch.setattr(bootstrap, "confine", forbidden)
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


def test_bootstrap_rejects_user_owned_acceptance_and_duplicate_keys(bootstrap, tmp_path):
    record = tmp_path / "fake-acceptance.json"
    record.write_text('{"approved":true}')
    record.chmod(0o444)
    with pytest.raises(ValueError, match="owner_or_mode"):
        bootstrap.read_protected(record, 1024)
    with pytest.raises(ValueError, match="duplicate"):
        json.loads('{"reviewer":"one","reviewer":"two"}', object_pairs_hook=bootstrap.pairs)


@pytest.mark.parametrize(
    "fault",
    [None, "expired", "revoked", "review", "uid", "artifact", "sandbox", "signal", "host_probe"],
)
def test_bootstrap_synthetic_installation_denial_and_revocation(
    bootstrap, tmp_path, monkeypatch, fault
):
    """Simulated root custody only; actual confinement/gate entry are intercepted.

    The real owner/mode denial is tested separately. Never creates a real permit.
    """
    install, image = tmp_path / "install", tmp_path / "image"
    evidence, private = tmp_path / "evidence", tmp_path / "private"
    for directory in (install, image, evidence, private):
        directory.mkdir(mode=0o700)
    preflight = private / "claims.json"
    preflight.write_text("SYNTHETIC ONLY")
    preflight.chmod(0o600)
    now = datetime.now(UTC)
    record = {
        "schema_version": 1,
        "uid": os.getuid(),
        "reviewer": "SYNTHETIC REVIEWER",
        "deployment_id": "synthetic-deployment",
        "attempt_id": "a" * 32,
        "accepted_at": (now - timedelta(seconds=30)).isoformat(),
        "expires_at": (now + timedelta(minutes=1)).isoformat(),
        "review_sha256": bootstrap.sha(b"SYNTHETIC REVIEW"),
        "artifact_sha256": g._artifact_digest(),
        "claims_sha256": "b" * 64,
        "ingress_rules_sha256": RULE_HASH,
        "localhost_evidence_sha256": bootstrap.sha(b"SYNTHETIC UI"),
        "entrypoint_acceptance_sha256": bootstrap.sha(b"SYNTHETIC ENTRYPOINT"),
        "preflight": str(preflight),
        "evidence_root": str(evidence),
        "revoked": False,
    }
    manifest = {
        "artifact/tools/ibkr_bootstrap_once.py": {"sha256": bootstrap.sha(b"SYNTHETIC CODE")}
    }
    manifest_bytes = json.dumps(manifest).encode()
    record["image_manifest_sha256"] = bootstrap.sha(manifest_bytes)
    if fault == "expired":
        record["expires_at"] = (now - timedelta(seconds=1)).isoformat()
    elif fault == "revoked":
        record["revoked"] = True
    elif fault == "review":
        record["review_sha256"] = "0" * 64
    elif fault == "uid":
        record["uid"] += 1
    elif fault == "artifact":
        record["artifact_sha256"] = "0" * 64
    files = {
        "installation.json": json.dumps(record).encode(),
        "review.txt": b"SYNTHETIC REVIEW",
        "entrypoint-acceptance.txt": b"SYNTHETIC ENTRYPOINT",
        "localhost-evidence.bin": b"SYNTHETIC UI",
        "image-manifest.json": manifest_bytes,
        "bootstrap.py": b"SYNTHETIC CODE",
    }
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
    monkeypatch.setattr(bootstrap.os, "statvfs", lambda path: SimpleNamespace(f_flag=os.ST_RDONLY))
    monkeypatch.setattr(bootstrap.os, "environ", {})
    old_path = bootstrap.sys.path.copy()
    monkeypatch.setattr(bootstrap.sys, "path", old_path.copy())
    entered = []

    def confine(policy):
        assert "network-outbound" in policy and "localhost:7497" in policy
        if fault == "sandbox":
            raise ValueError("Synthetic confinement failure")

    def gate_entry(argv):
        entered.append(argv)
        assert g._APPROVED_ISSUER is not None
        assert g._ACCEPTED_DEPLOYMENT.reviewer == "SYNTHETIC REVIEWER"
        if fault == "signal":
            handler = bootstrap.signal.getsignal(bootstrap.signal.SIGTERM)
            try:
                handler(bootstrap.signal.SIGTERM, None)
            except KeyboardInterrupt:
                assert g._ACCEPTED_DEPLOYMENT.revoked is True
                raise
        return 0

    monkeypatch.setattr(bootstrap, "confine", confine)
    monkeypatch.setattr(g, "main", gate_entry)
    monkeypatch.setattr(g, "read_preflight", lambda path: b"SYNTHETIC")
    monkeypatch.setattr(g, "_parse_claims", lambda data: object())
    monkeypatch.setattr(g, "_claims_identity", lambda claims: record["claims_sha256"])
    monkeypatch.setattr(g, "verify_ingress", lambda *args: ())

    def command(*args):
        if fault == "host_probe":
            raise PermissionError("Synthetic host probe denied")
        return "synthetic"

    monkeypatch.setattr(g, "_command", command)
    assert bootstrap.main() == (0 if fault is None else 1)
    assert bool(entered) is (fault in {None, "signal"})
    assert g._APPROVED_ISSUER is None and g._ACCEPTED_DEPLOYMENT is None
