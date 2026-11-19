"""Fictional claims, pinned SDK and FakeSocket; no TWS/process probing occurs."""

import json
import os
import socket
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from alphaforge.ibkr import account_positions_gate as g
from alphaforge.ibkr import runtime_lease
from alphaforge.ibkr.account_positions import _FLAGS
from alphaforge.ibkr.activation_gate import _RETAINED
from alphaforge.ibkr.activation_io import PrivateEvidence
from alphaforge.ibkr.observations import ObservationError


@pytest.fixture
def claims():
    now = datetime.now(UTC)
    return g._Claims(
        2,
        g.PURPOSE,
        g.POLICY,
        "127.0.0.1",
        7497,
        "paper_tws",
        "DU1234567",
        5,
        41,
        226,
        "1052.1",
        10_000_000_000,
        424242,
        os.getuid(),
        "/fictional/TWS.app/Contents/MacOS/launcher",
        (now - timedelta(minutes=1)).replace(microsecond=0),
        "fictional-tws-instance",
        "fictional-build",
        "fictional-session",
        1,
        "OPERATOR_ATTESTED_PAPER",
        "OPERATOR_ATTESTED_ON",
        g.ORDER_BINDING_POLICY,
        True,
        "OPERATOR_ATTESTED_NO_UNRESOLVED_ATTEMPT",
        now - timedelta(seconds=1),
        "OPERATOR_ATTESTED_OFF",
        "OPERATOR_ATTESTED_ON",
        "OPERATOR_ATTESTED_OFF",
    )


def test_launcher_default_denies_before_any_private_or_socket_access(monkeypatch, capsys):
    assert g._APPROVED_ISSUER is None

    def denied(*args, **kwargs):
        pytest.fail("Default launcher reached external input or socket construction")

    for name in (
        "OperatorTerminal",
        "read_preflight",
        "PrivateEvidence",
        "stage_sdk",
        "_observe_local",
        "_socket_type",
    ):
        monkeypatch.setattr(g, name, denied)
    monkeypatch.setenv("ALPHAFORGE_ENABLE_REAL_CONFIG", "1")
    assert g.main(["--enable-real", "--approved", "anything"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "BLOCKED"
    assert all(result[name] is False for name in _FLAGS)


@pytest.mark.parametrize(
    "field,value",
    [
        ("purpose", "snapshot"),
        ("schema_version", 1),
        ("policy", "single_user_paper_readonly_v1"),
        ("policy", "operator_attested_h1_readback_v1"),
        ("localhost_only", "UNKNOWN"),
        ("download_open_orders", "OPERATOR_ATTESTED_ON"),
        ("account", ""),
        ("client_id", 0),
        ("client_id", True),
        ("request_id", True),
        ("host", "0.0.0.0"),
        ("port", 7496),
        ("sdk_version", "1051"),
        ("server_version", 218),
        ("server_version", 227),
        ("paper_login", "UNKNOWN"),
        ("readonly_api", "UNKNOWN"),
        ("order_binding_policy", "OPERATOR_ATTESTED_OFF"),
        ("order_binding_policy", "UNKNOWN"),
        ("global_binding_state", "OPERATOR_ATTESTED_OFF"),
        ("resubmission", "OPERATOR_ATTESTED_ON"),
        ("resubmission", "UNKNOWN"),
        ("client_id_checked", False),
        ("historical_state", "UNKNOWN"),
        ("tws_pid", 0),
        ("tws_uid", -1),
        ("tws_executable", "relative"),
        ("session_generation", 0),
        ("timeout_ns", 10_000_000_001),
    ],
)
def test_closed_claims_reject_wrong_unknown_or_unsupported(claims, field, value):
    changed = replace(claims, **{field: value})
    with pytest.raises((ValueError, TypeError)):
        g._parse_claims(json.dumps(changed.content()).encode())


def test_strict_claims_fields_duplicates_and_staleness(claims):
    valid = json.dumps(claims.content()).encode()
    assert g._parse_claims(valid) == claims
    for data in (valid[:-1] + b', "purpose":"snapshot"}', b"{}", valid[:-1] + b', "extra":true}'):
        with pytest.raises(ObservationError):
            g._parse_claims(data)
    with pytest.raises(ObservationError):
        replace(claims, observed_at=datetime.now(UTC) - timedelta(seconds=31)).validate(
            datetime.now(UTC)
        )


def test_fictional_os_probe_parsing_and_listener_binding(claims, monkeypatch):
    started = claims.tws_started_at.strftime("%a %b %d %H:%M:%S %Y")
    commands = []

    def command(argv, deadline_ns):
        commands.append(argv)
        if argv[0] == "/bin/ps":
            return (
                f"{claims.tws_pid} {claims.tws_uid} {started} {claims.tws_executable}\\n".replace(
                    "\\n", "\n"
                )
            )
        return f"p{claims.tws_pid}\nf17\ntIPv4\nn127.0.0.1:7497\nTST=LISTEN\n"

    monkeypatch.setattr(g, "_command", command)
    monkeypatch.setattr(g.sys, "platform", "darwin")
    result = g._observe_local(claims, time.monotonic_ns() + 1_000_000_000)
    assert result.pid == claims.tws_pid and result.executable == claims.tws_executable
    assert commands[1][-1] == "-FpnTft"
    original = command
    monkeypatch.setattr(
        g,
        "_command",
        lambda argv, deadline: original(argv, deadline).replace(
            "n127.0.0.1:7497", "n192.0.2.1:7497"
        ),
    )
    with pytest.raises(ObservationError, match="listener"):
        g._observe_local(claims, time.monotonic_ns() + 1_000_000_000)


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readback_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("Requires verify_ibkr_account_positions.py under OS denial")


@pytest.fixture
def real_run(sdk, request, claims, tmp_path, monkeypatch):
    FakeSocket = request.getfixturevalue("readback_fake_socket")
    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
    from ibapi.protobuf.NextValidId_pb2 import NextValidId

    monkeypatch.setattr(runtime_lease, "LEASE_ROOT", tmp_path / "leases")
    roots, peers, adapters, construction = [], [], [], []
    state = SimpleNamespace(
        local_hook=None, start_hook=None, after_start=None, terminal_hook=None, deployment_hook=None
    )
    monkeypatch.setattr(g, "_CONSUMED_DEPLOYMENTS", set())
    original_adapter = g._RealAdapter

    class Adapter(original_adapter):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            adapters.append(self)

        def _start_with_approval(self, approval, *, scope, reserved_lease):
            self.test_receipt, self.test_scope = approval, scope
            if state.start_hook:
                approval, scope = state.start_hook(self, approval, scope, reserved_lease)
            result = super()._start_with_approval(
                approval, scope=scope, reserved_lease=reserved_lease
            )
            if state.after_start:
                state.after_start(self)
            return result

    monkeypatch.setattr(g, "_RealAdapter", Adapter)

    def observe(current, deadline):
        require = g.require
        require(time.monotonic_ns() < deadline, "fictional_probe_timeout")
        observed = g._LocalObservation(
            current.tws_pid,
            current.tws_uid,
            current.tws_executable,
            current.tws_started_at,
            "127.0.0.1:7497",
            datetime.now(UTC),
        )
        if state.local_hook:
            observed = state.local_hook(current, observed)
        observed.validate(current)
        return observed

    monkeypatch.setattr(g, "_observe_local", observe)

    def run(
        *,
        case="normal",
        version=226,
        change=None,
        approve=True,
        account=None,
        write_hook=None,
        close_failure=False,
        max_events=None,
        limits=None,
        history=False,
        use_issuer=True,
        approval_phrase=None,
        peer_hook=None,
    ):
        current = replace(claims, **(change or {}))
        root = tmp_path / f"approved-root-{len(roots)}"
        root.mkdir(mode=0o700)
        roots.append(root)
        issuer = g._ReviewedIssuer("f" * 64, str(root.resolve()))
        monkeypatch.setattr(g, "_APPROVED_ISSUER", issuer if use_issuer else None)
        if history:
            (root / "unknown-old-attempt").mkdir(mode=0o700)
        attempt = "a" * 32
        deployment = g._AcceptedDeployment(
            f"fictional-deployment-{len(roots)}",
            "fictional-owner-custodian",
            issuer.digest(),
            str(Path(g.__file__).resolve().parents[3]),
            g._artifact_digest(),
            g._claims_identity(current),
            attempt,
            datetime.now(UTC) - timedelta(seconds=1),
            datetime.now(UTC) + timedelta(minutes=5),
        )
        monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", deployment)
        if state.deployment_hook:
            state.deployment_hook(issuer, deployment)
        evidence = PrivateEvidence(root, attempt)

        def reply(peer, code):
            data = peer.default_reply(code)
            if code == 271:
                return (
                    sdk.comm.make_msg_proto(209, NextValidId(orderId=300).SerializeToString())
                    + (
                        sdk.comm.make_msg_proto(209, NextValidId(orderId=300).SerializeToString())
                        if case == "duplicate_next_id"
                        else b""
                    )
                    + sdk.comm.make_msg_proto(
                        215,
                        ManagedAccounts(
                            accountsList=(
                                "DU7654321" if case == "managed_foreign" else current.account
                            )
                        ).SerializeToString(),
                    )
                )
            if code == 262:
                from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
                from ibapi.protobuf.AccountSummaryEnd_pb2 import AccountSummaryEnd

                msg = AccountSummary(
                    reqId=42 if case == "wrong_request" else 41,
                    account="DU7654321" if case == "summary_foreign" else current.account,
                    tag="NetLiquidation",
                    value="2000",
                    currency="USD",
                )
                row = sdk.comm.make_msg_proto(263, msg.SerializeToString())
                end = sdk.comm.make_msg_proto(
                    264,
                    AccountSummaryEnd(
                        reqId=42 if case == "wrong_end_request" else 41
                    ).SerializeToString(),
                )
                if case == "no_summary_end":
                    return row
                if case == "duplicate_summary":
                    return row + row + end
                if case == "duplicate_summary_end":
                    return row + end + end
                if case == "summary_reversed":
                    return end + row
                if case == "positions_early":
                    return peer.default_reply(261) + row + end
                return row + end
            if code == 261:
                from ibapi.protobuf.Contract_pb2 import Contract
                from ibapi.protobuf.Position_pb2 import Position
                from ibapi.protobuf.PositionEnd_pb2 import PositionEnd

                msg = Position(
                    account="DU7654321" if case == "position_foreign" else current.account,
                    position="2",
                    avgCost=100.0,
                    contract=Contract(
                        conId=1001,
                        symbol="SPY",
                        secType="STK",
                        currency="USD",
                        exchange="",
                        primaryExch="ARCA",
                    ),
                )
                row = sdk.comm.make_msg_proto(261, msg.SerializeToString())
                end = sdk.comm.make_msg_proto(262, PositionEnd().SerializeToString())
                if case == "empty":
                    return end
                if case == "no_position_end":
                    return row
                if case == "duplicate_position":
                    return row + row + end
                if case == "duplicate_position_end":
                    return row + end + end
                if case == "position_reversed":
                    return end + row
                if case == "order_callback":
                    return peer.default_reply(216)
                if case == "disconnect":
                    peer.peer_closed = True
                    return b""
                return row + end
            assert code in {263, 264}
            return data

        peer = FakeSocket(version, reply=reply)
        if peer_hook is not None:
            peer_hook(peer)
        peer.fail_close = close_failure
        peers.append(peer)

        def construct(family, kind):
            assert family == socket.AF_INET and kind == socket.SOCK_STREAM
            construction.append(peer)
            return peer

        monkeypatch.setattr(g, "_socket_type", construct)
        write = evidence.write

        def hooked(name, val):
            if write_hook:
                return write_hook(name, val, write, evidence, root / attempt)
            return write(name, val)

        evidence.write = hooked
        if max_events is not None or limits is not None:
            original_validate = g._Claims.validate

            def validate(self, now):
                config = original_validate(self, now)
                return replace(
                    config,
                    max_events=max_events if max_events is not None else config.max_events,
                    limits=limits or config.limits,
                )

            monkeypatch.setattr(g._Claims, "validate", validate)

        class Terminal:
            def read(self, prompt, *, secret, deadline_ns):
                if state.terminal_hook:
                    state.terminal_hook(secret, deadline_ns, adapters)
                if secret:
                    return current.account if account is None else account
                if approval_phrase is not None:
                    return approval_phrase
                return (
                    prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0] if approve else "DENY"
                )

        public = error = None
        old_count = len(adapters)
        try:
            public = g._run_real_gate(
                json.dumps(current.content()).encode(),
                sdk,
                Terminal(),
                evidence,
                attempt,
                directory=root / attempt,
                issuer=issuer,
            )
        except Exception as exc:
            error = exc
        finally:
            evidence.close()
        return SimpleNamespace(
            public=public,
            error=error,
            adapter=adapters[-1] if len(adapters) > old_count else None,
            peer=peer,
            directory=root / attempt,
            issuer=issuer,
            construction_count=len(construction),
            deployment=deployment,
        )

    yield SimpleNamespace(run=run, state=state, claims=claims, construction=construction, sdk=sdk)
    for peer in peers:
        peer.fail_close = False
        peer.close()
    for adapter in adapters:
        port = adapter._port
        if port is not None:
            # Fictional fault cleanup only, never a production recovery mechanism.
            if hasattr(port, "test_original_reader"):
                port.reader = port.test_original_reader
            try:
                port.close()
            except Exception:
                pass
        if adapter._lease is not None:
            if hasattr(adapter, "test_original_release"):
                adapter._lease.close = adapter.test_original_release
            adapter._lease.close()
    _RETAINED.clear()


@pytest.mark.parametrize("case", ["normal", "empty"])
def test_summary_positions_complete_without_orders(real_run, case):
    r = real_run.run(case=case)
    assert r.error is None
    assert r.public["acquisition_complete"], r.public
    assert r.public["summary"] == ({"tag": "NetLiquidation", "currency": "USD", "value": "2000"},)
    assert len(r.public["positions"]) == (0 if case == "empty" else 1)
    assert [c for c, _ in r.peer.frames] == ["hello", 271, 262, 263, 261, 264]
    assert all(r.public[n] is False for n in _FLAGS)
    assert r.public["full_snapshot_complete"] is False
    assert "DU1234567" not in json.dumps(r.public)
    with pytest.raises(TypeError):
        bool(r.adapter.poll())
    raw = json.loads((r.directory / "raw.json").read_bytes())
    assert not any("openOrder" in c["name"] for c in raw["callbacks"])
    assert {c["generation"] for c in raw["callbacks"]} == {r.adapter.generation}
    import hashlib

    assert (
        r.public["evidence"]["raw_sha256"]
        == hashlib.sha256((r.directory / "raw.json").read_bytes()).hexdigest()
    )


@pytest.mark.parametrize(
    "case",
    [
        "duplicate_next_id",
        "managed_foreign",
        "summary_foreign",
        "position_foreign",
        "wrong_request",
        "wrong_end_request",
        "duplicate_summary",
        "duplicate_summary_end",
        "summary_reversed",
        "positions_early",
        "duplicate_position",
        "duplicate_position_end",
        "position_reversed",
        "order_callback",
        "no_summary_end",
        "no_position_end",
    ],
)
def test_bad_native_stream_fails_closed(real_run, case):
    r = real_run.run(case=case, change={"timeout_ns": 500_000_000})
    assert r.error is None
    assert not r.public["acquisition_complete"]
    assert r.public["positions"] == r.public["summary"] == ()
    assert all(c in {"hello", 271, 262, 263, 261, 264} for c, _ in r.peer.frames)
    assert all(r.public[n] is False for n in _FLAGS)


@pytest.mark.parametrize(
    "method",
    [
        "reqAllOpenOrders",
        "reqOpenOrders",
        "reqAutoOpenOrders",
        "placeOrder",
        "cancelOrder",
        "reqConfigProtoBuf",
        "connect",
        "reqPositions",
    ],
)
def test_forbidden_direct_sdk_calls(real_run, method):
    def attack(adapter):
        try:
            getattr(adapter._port._client, method)()
        except Exception:
            pass

    real_run.state.after_start = attack
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert [c for c, _ in r.peer.frames] == ["hello", 271]


@pytest.mark.parametrize("operation", ["startApi", "reqAllOpenOrders", "placeOrder"])
def test_boundary_duplicate_connect_or_forbidden_call(real_run, operation):
    def attack(adapter):
        try:
            adapter._port.invoke(operation)
        except Exception:
            pass

    real_run.state.after_start = attack
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert r.construction_count == 1
    assert [c for c, _ in r.peer.frames] == ["hello", 271]


@pytest.mark.parametrize("attack", ["expired", "purpose", "generation", "scope", "old_approval"])
def test_bad_approval_consumed_before_connect(real_run, attack):
    def hook(adapter, approval, scope, lease):
        if attack == "expired":
            approval._expires = time.monotonic_ns() - 1
        elif attack == "purpose":
            approval._purpose = "config_readback_once"
        elif attack == "generation":
            approval._generation += 1
        elif attack == "scope":
            scope = replace(scope, request_id=42)
        else:
            from alphaforge.ibkr.config_readback_gate import _RealApproval

            approval.__class__ = _RealApproval
        return approval, scope

    real_run.state.start_hook = hook
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert not r.peer.frames and r.construction_count == 0


def test_cleanup_failure_never_completes(real_run):
    r = real_run.run(close_failure=True)
    assert not r.public["acquisition_complete"]
    assert not r.public["transport_closed"]
    assert not r.public["lease_released"]


def test_raw_evidence_write_failure_never_acknowledges(real_run):
    def fail(name, value, original, evidence, directory):
        if name == "raw.json":
            raise OSError("fictional write failure")
        original(name, value)

    r = real_run.run(write_hook=fail)
    assert r.error is not None and r.public is None
    assert not (r.directory / "result.json").exists()
    assert r.peer.closed


def test_evidence_capture_loss_never_completes(real_run):
    r = real_run.run(max_events=8)
    assert not r.public["acquisition_complete"]


def test_default_bootstrap_has_distinct_installation_and_no_env_switch():
    source = (
        Path(__file__).resolve().parents[1] / "tools/ibkr_account_positions_once.py"
    ).read_text()
    assert "R1-AccountPositions-V1" in source
    assert "R1-SingleUser-V2" not in source
    assert "account_positions_gate as gate" in source
    assert "getenv" not in source


@pytest.mark.parametrize(
    "case",
    [
        "absent",
        "wrong_type",
        "revoked",
        "stale",
        "future",
        "artifact",
        "root",
        "issuer",
        "claims",
        "attempt",
        "purpose",
        "overlong",
    ],
)
def test_deployment_rejection_precedes_operator_or_socket(real_run, monkeypatch, case):
    def install(issuer, deployment):
        changes = {
            "revoked": {"revoked": True},
            "stale": {
                "accepted_at": datetime.now(UTC) - timedelta(minutes=2),
                "expires_at": datetime.now(UTC) - timedelta(seconds=1),
            },
            "future": {"accepted_at": datetime.now(UTC) + timedelta(seconds=2)},
            "artifact": {"artifact_sha256": "0" * 64},
            "root": {"artifact_root": "/fictional/other-deployment"},
            "issuer": {"issuer_sha256": "0" * 64},
            "claims": {"claims_sha256": "0" * 64},
            "attempt": {"attempt_id": "b" * 32},
            "purpose": {"purpose": "handshake_only"},
            "overlong": {"expires_at": deployment.accepted_at + timedelta(minutes=11)},
        }
        value = (
            None
            if case == "absent"
            else object()
            if case == "wrong_type"
            else replace(deployment, **changes[case])
        )
        monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", value)

    real_run.state.deployment_hook = install
    real_run.state.terminal_hook = lambda *args: pytest.fail("Rejected deployment reached TTY")
    r = real_run.run()
    assert isinstance(r.error, (ValueError, TypeError)) and r.adapter is None
    assert not real_run.construction


@pytest.mark.parametrize("case", ["revoked", "replaced", "artifact"])
def test_deployment_rechecked_after_approval(real_run, monkeypatch, case):
    def change(adapter, approval, scope, lease):
        if case == "artifact":
            monkeypatch.setattr(g, "_artifact_digest", lambda: "0" * 64)
        else:
            deployment = g._ACCEPTED_DEPLOYMENT
            changed = replace(
                deployment,
                **(
                    {"revoked": True}
                    if case == "revoked"
                    else {"deployment_custodian": "another-custodian"}
                ),
            )
            monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", changed)
        return approval, scope

    real_run.state.start_hook = change
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.adapter.test_receipt._used and not real_run.construction


def test_arbitrary_review_hash_without_accepted_deployment_cannot_enable_main(
    claims, tmp_path, monkeypatch, capsys
):
    issuer = g._ReviewedIssuer("f" * 64, str(tmp_path))
    monkeypatch.setattr(g, "_APPROVED_ISSUER", issuer)
    monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", None)
    for name in (
        "OperatorTerminal",
        "read_preflight",
        "PrivateEvidence",
        "stage_sdk",
        "_socket_type",
    ):
        monkeypatch.setattr(g, name, lambda *args: pytest.fail("Unaccepted issuer accessed inputs"))
    monkeypatch.setenv("ALPHAFORGE_ACCEPTED_DEPLOYMENT", json.dumps({"review_sha256": "f" * 64}))
    assert g.main(["--accepted-deployment", "f" * 64]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"
    data = claims.content() | {"deployment": "approved", "issuer": "f" * 64}
    with pytest.raises(ObservationError):
        g._parse_claims(json.dumps(data).encode())


def test_consumed_deployment_cannot_restart_even_without_receipt(real_run, monkeypatch):
    first = real_run.run(approve=False)
    assert first.adapter is None and first.error is not None

    # A second root/issuer is not a waiver of an already consumed deployment ID.
    def reused(issuer, deployment):
        monkeypatch.setattr(
            g,
            "_ACCEPTED_DEPLOYMENT",
            replace(deployment, deployment_id=first.deployment.deployment_id),
        )

    real_run.state.deployment_hook = reused
    second = real_run.run()
    assert isinstance(second.error, ObservationError)
    assert "consumed" in str(second.error) and second.adapter is None
    assert not real_run.construction


def test_duplicate_request_fences_without_second_write(real_run):
    def hook(adapter):
        port = adapter._port
        original = port.invoke

        def repeated(operation, args=()):
            original(operation, args)
            if operation == "reqAccountSummary":
                original(operation, args)

        port.invoke = repeated

    real_run.state.after_start = hook
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert sum(c == 262 for c, _ in r.peer.frames) == 1


def test_disconnect_during_collection_fails_closed(real_run):
    def hook(adapter):
        adapter._port.connection._socket.recv = lambda size: b""

    real_run.state.after_start = hook
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert r.public["transport_closed"] and r.public["lease_released"]


@pytest.mark.parametrize("change", ["expiry", "generation", "session"])
def test_expiry_or_identity_change_after_handshake_blocks_requests(real_run, change):
    def hook(adapter):
        if change == "expiry":
            adapter._approval._expires = time.monotonic_ns() - 1
        elif change == "generation":
            adapter._activation._generation += 1
        else:
            real_run.state.local_hook = lambda claims, observed: replace(observed, pid=999999)

    real_run.state.after_start = hook
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert [c for c, _ in r.peer.frames] == ["hello", 271]


def test_raw_tamper_during_result_persistence_is_quarantined(real_run):
    def tamper(name, value, original, evidence, directory):
        original(name, value)
        if name == "result.json":
            (directory / "raw.json").write_text("{}\n")

    r = real_run.run(write_hook=tamper)
    assert r.error is not None and r.public is None
    assert not (r.directory / "result.json").exists()
    assert (r.directory / "result.unacknowledged.json").exists()


def test_missing_native_close_never_completes(real_run):
    def hook(adapter):
        adapter._port._client.wrapper.connectionClosed = lambda: None

    real_run.state.after_start = hook
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert not r.public["native_close_seen"]


def test_sdk_encoded_payload_must_match_exact_allowlist(real_run):
    def hook(adapter):
        port = adapter._port
        original = port._capture

        def altered(message_id, payload, protobuf):
            if message_id == 262:
                payload += b"\x20\x01"  # Synthetic unapproved protobuf field.
            return original(message_id, payload, protobuf)

        port._capture = altered

    real_run.state.after_start = hook
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert [c for c, _ in r.peer.frames] == ["hello", 271]


def test_sdk_and_os_network_denial(sdk):
    with pytest.raises(PermissionError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with pytest.raises(PermissionError):
        Path(os.environ["ALPHAFORGE_DENIED_CANARY"]).read_bytes()


def test_legacy_controlled_factory_cannot_grant_real_socket(claims):
    from alphaforge.ibkr.wire_transport import _SEAL, _Activation

    config = claims.validate(datetime.now(UTC))
    with pytest.raises(ObservationError):
        _Activation(_SEAL, config, "a" * 64, test_factory=None, purpose=g.PURPOSE, generation=1)
    activation = _Activation(
        _SEAL, config, None, test_factory=lambda: None, purpose=g.PURPOSE, generation=1
    )
    activation.claim(config, purpose=g.PURPOSE, generation=1)
    activation._factory = None
    with pytest.raises(ObservationError):
        activation.open_socket()


@pytest.mark.parametrize("version", [219, 226])
def test_unknown_server_binds_native_handshake_once(real_run, version):
    r = real_run.run(version=version, change={"server_version": None})
    assert r.error is None and r.public["acquisition_complete"], r.public
    scope = r.adapter.test_scope
    assert scope.server_version is None
    assert r.adapter._activation._negotiated_binding == (
        scope.digest(),
        scope.binding.lease_epoch,
        scope.generation,
        version,
    )
    assert r.construction_count == 1
