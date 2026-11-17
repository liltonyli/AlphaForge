"""Fictional claims, pinned SDK and FakeSocket; no TWS/process probing occurs."""

import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ibkr_config_readback import isolated

from alphaforge.ibkr import config_readback as readback
from alphaforge.ibkr import config_readback_gate as g
from alphaforge.ibkr import runtime_lease
from alphaforge.ibkr.activation_gate import _RETAINED
from alphaforge.ibkr.activation_io import PrivateEvidence
from alphaforge.ibkr.config_readback import _FLAGS
from alphaforge.ibkr.observations import ObservationError
from alphaforge.paper.financial_admission import AdmissionOutcome as O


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
        pytest.skip("Requires verify_ibkr_config_real_gate.py under OS denial")


@pytest.fixture
def real_run(sdk, request, claims, tmp_path, monkeypatch):
    FakeSocket = request.getfixturevalue("readback_fake_socket")
    from ibapi.protobuf.ConfigResponse_pb2 import ConfigResponse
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
        value=False,
        payloads=None,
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
            "fictional-independent-reviewer",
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
        msg = ConfigResponse(reqId=41)
        if value is not None:
            msg.api.settings.maintainAndResubmitOrdersOnReconnect = value
        raw = [msg.SerializeToString(deterministic=True)] if payloads is None else payloads

        def reply(peer, code):
            if code == 271:
                return sdk.comm.make_msg_proto(
                    209, NextValidId(orderId=300).SerializeToString()
                ) + sdk.comm.make_msg_proto(
                    215, ManagedAccounts(accountsList=current.account).SerializeToString()
                )
            assert code == 308 and peer.frames[-1][1] == b"\x08\x29"
            return b"".join(sdk.comm.make_msg_proto(310, p) for p in raw)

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


@pytest.mark.parametrize(
    "value,outcome,observation,complete",
    [
        (False, O.INDETERMINATE, "EXPLICIT_FALSE", True),
        (True, O.BLOCKED, "EXPLICIT_TRUE_NEGATIVE", True),
        (None, O.INDETERMINATE, "UNKNOWN", False),
    ],
)
def test_real_policy_path_uses_fake_socket_and_non_synthetic_source(
    real_run, value, outcome, observation, complete
):
    r = real_run.run(value=value)
    assert r.error is None
    assert r.public["acquisition_complete"] is complete
    assert r.public["observation"] == observation
    assert r.public["provenance"] == "REAL_WIRE_UNAUTHENTICATED"
    assert r.public["validation"]["outcome"] == outcome.value
    assert r.public["authenticated"] is False
    isolated(r.adapter.poll())
    raw = json.loads((r.directory / "raw.json").read_bytes())
    final = json.loads((r.directory / "result.json").read_bytes())
    assert raw["source_kind"] == "BROKER_OBSERVED"
    assert final == json.loads(json.dumps(r.public))
    assert [code for code, _ in r.peer.frames] == ["hello", 271, 308]
    assert (
        r.public["native_close_seen"]
        and r.public["transport_closed"]
        and r.public["lease_released"]
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"approve": False},
        {"account": "DU7654321"},
        {"use_issuer": False},
        {"history": True},
        {"change": {"timeout_ns": 1}},
    ],
)
def test_default_review_approval_expiry_and_history_denials_never_construct_socket(
    real_run, kwargs
):
    r = real_run.run(**kwargs)
    assert not real_run.construction
    assert r.public is None or not r.public["acquisition_complete"]
    if r.adapter is not None:
        isolated(r.adapter.poll())


def test_sdk_and_os_network_denial(sdk):
    with pytest.raises(PermissionError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with pytest.raises(PermissionError):
        Path(os.environ["ALPHAFORGE_DENIED_CANARY"]).read_bytes()


@pytest.mark.parametrize(
    "field,value",
    [
        ("purpose", "snapshot"),
        ("account", "DU7654321"),
        ("client_id", 6),
        ("session", "other"),
        ("session_generation", 2),
        ("tws_instance", "other"),
        ("tws_build", "other"),
        ("server_version", 225),
        ("request_id", 42),
    ],
)
def test_scope_mutation_after_approval_consumes_without_socket(real_run, field, value):
    def mutate(adapter, approval, scope, lease):
        if field in {"account", "session", "client_id"}:
            scope = replace(scope, binding=replace(scope.binding, **{field: value}))
        elif field == "session_generation":
            scope = replace(scope, configuration_version="changed-config")
        else:
            scope = replace(scope, **{field: value})
        return approval, scope

    real_run.state.start_hook = mutate
    r = real_run.run()
    assert r.error is None
    assert not r.public["acquisition_complete"] and not real_run.construction
    assert r.adapter.test_receipt._used
    with pytest.raises(ObservationError, match="reused"):
        r.adapter.test_receipt._claim(
            r.adapter._config,
            r.adapter.generation,
            time.monotonic_ns(),
            purpose=g.PURPOSE,
            purpose_scope_sha256=r.adapter.test_scope.digest(),
        )


@pytest.mark.parametrize("field", ["pid", "uid", "executable", "started_at", "endpoint"])
def test_missing_or_conflicting_current_os_claims_stop_before_socket(real_run, field):
    def changed(claims, observed):
        values = {
            "pid": 123,
            "uid": observed.uid + 1,
            "executable": "/different",
            "started_at": observed.started_at + timedelta(seconds=1),
            "endpoint": "*:7497",
        }
        return replace(observed, **{field: values[field]})

    real_run.state.local_hook = changed
    r = real_run.run()
    assert r.error is not None and not real_run.construction


def test_restart_after_approval_and_before_socket_is_terminal(real_run):
    calls = [0]

    def restarted(claims, observed):
        calls[0] += 1
        return (
            replace(observed, started_at=observed.started_at + timedelta(seconds=1))
            if calls[0] > 1
            else observed
        )

    real_run.state.local_hook = restarted
    r = real_run.run()
    # The fresh post-approval probe now rejects before creating any adapter/receipt.
    assert r.error is not None and r.adapter is None
    assert not real_run.construction


@pytest.mark.parametrize("version", [218, 225, 227])
def test_negotiated_version_mismatch_never_sends_config(real_run, version):
    r = real_run.run(version=version)
    assert r.error is None and not r.public["acquisition_complete"]
    assert 308 not in [code for code, _ in r.peer.frames]


@pytest.mark.parametrize("mode", ["duplicate", "delayed", "missing", "wrong_req", "malformed"])
def test_invalid_or_late_response_fails_closed(real_run, mode):
    from ibapi.protobuf.ConfigResponse_pb2 import ConfigResponse

    msg = ConfigResponse(reqId=42 if mode == "wrong_req" else 41)
    msg.api.settings.maintainAndResubmitOrdersOnReconnect = False
    raw = msg.SerializeToString()
    if mode == "duplicate":
        raw = [raw, raw]
    elif mode == "malformed":
        raw = [b"\xff"]
    elif mode in {"delayed", "missing"}:
        raw = []
    else:
        raw = [raw]
    r = real_run.run(
        payloads=raw, change={"timeout_ns": 150_000_000} if mode in {"delayed", "missing"} else None
    )
    assert r.error is None and not r.public["acquisition_complete"]
    assert [code for code, _ in r.peer.frames].count(308) <= 1
    if mode == "delayed":
        before = list(r.peer.frames)
        r.peer.push(real_run.sdk.comm.make_msg_proto(310, msg.SerializeToString()))
        assert not r.adapter.pump().acquisition_complete
        assert r.peer.frames == before


@pytest.mark.parametrize(
    "operation",
    [
        "reqAccountSummary",
        "reqPositions",
        "reqAllOpenOrders",
        "reqOpenOrders",
        "reqAutoOpenOrders",
        "reqOpenOrdersProtoBuf",
        "reqAutoOpenOrdersProtoBuf",
        "reqMktData",
        "updateConfigProtoBuf",
        "placeOrder",
        "cancelOrder",
    ],
)
def test_only_approved_sdk_operations_allowed(real_run, operation):
    def forbidden(adapter):
        before = list(adapter._port.frames)
        with pytest.raises(ObservationError):
            adapter._port.invoke(operation)
        assert list(adapter._port.frames) == before

    real_run.state.after_start = forbidden
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert 308 not in [code for code, _ in r.peer.frames]


@pytest.mark.parametrize(
    "operation,args",
    [
        ("reqOpenOrders", ()),
        ("reqAutoOpenOrders", (True,)),
        ("reqOpenOrdersProtoBuf", (None,)),
        ("reqAutoOpenOrdersProtoBuf", (None,)),
    ],
)
def test_native_binding_methods_cannot_emit_or_continue(real_run, operation, args):
    """Synthetic native SDK access must hit the existing deny guard before serialization."""

    def forbidden(adapter):
        before = list(adapter._port.frames)
        with pytest.raises(ObservationError, match="sdk_method_forbidden"):
            getattr(adapter._port._client, operation)(*args)
        assert list(adapter._port.frames) == before

    real_run.state.after_start = forbidden
    result = real_run.run(change={"client_id": 101})
    assert result.error is None and not result.public["acquisition_complete"]
    assert [code for code, _ in result.peer.frames] == ["hello", 271]
    assert result.public["transport_closed"] and result.public["lease_released"]
    assert result.construction_count == 1


def test_v2_records_connection_guarantee_without_global_off_claim(real_run):
    result = real_run.run(change={"client_id": 101, "server_version": None})
    assert result.error is None and result.public["acquisition_complete"]
    assert [code for code, _ in result.peer.frames] == ["hello", 271, 308]
    approval = json.loads((result.directory / "approval.json").read_bytes())
    intent = approval["acquisition_intent"]
    claims = intent["operator_claims_A"]
    scope = intent["scope"]
    assert claims["schema_version"] == 2 and "automatic_binding" not in claims
    assert claims["global_binding_state"] == scope["global_binding_state"] == "UNKNOWN"
    assert claims["order_binding_policy"] == scope["order_binding_policy"] == g.ORDER_BINDING_POLICY
    assert scope["trust_policy"] == "single_user_paper_readonly_v2"
    assert scope["real_scope_version"] == 5
    assert result.deployment.content()["order_binding_policy"] == g.ORDER_BINDING_POLICY
    isolated(result.adapter.poll())


def test_v1_claim_shape_cannot_be_relabelled_as_v2(claims):
    old = claims.content()
    del old["global_binding_state"]
    del old["order_binding_policy"]
    old["automatic_binding"] = "OPERATOR_ATTESTED_OFF"
    with pytest.raises(ObservationError, match="real_config_preflight_invalid"):
        g._parse_claims(json.dumps(old).encode())


def test_v2_deployment_cannot_substitute_binding_contract(real_run):
    def mutate(issuer, deployment):
        g._ACCEPTED_DEPLOYMENT = replace(deployment, order_binding_policy="GLOBAL_OFF")

    real_run.state.deployment_hook = mutate
    result = real_run.run()
    assert isinstance(result.error, ObservationError)
    assert not real_run.construction


def test_final_raw_byte_gate_rejects_unapproved_config_id(real_run):
    def bytes_denied(adapter):
        port = adapter._port
        port._active = "reqConfigProtoBuf"
        with pytest.raises(ObservationError):
            port._capture(308, b"\x08\x2a", True)
        port._active = None

    real_run.state.after_start = bytes_denied
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert 308 not in [code for code, _ in r.peer.frames]


@pytest.mark.parametrize("case", ["events", "bytes"])
def test_h1_rb01_remains_fail_closed_for_real_handoff_simulation(real_run, case):
    from alphaforge.ibkr.callback_bridge import Limits

    r = real_run.run(
        max_events=6 if case == "events" else None,
        limits=Limits(record_bytes=256, total_bytes=400) if case == "bytes" else None,
    )
    assert r.error is None
    code = (
        "event_bound_evidence_loss"
        if case == "events"
        else "source_bound_or_unsupported_evidence_loss"
    )
    assert code in r.public["problems"]
    assert not r.public["acquisition_complete"] and not r.public["native_close_seen"]
    assert r.public["transport_closed"] and r.public["lease_released"]
    assert json.loads((r.directory / "result.json").read_bytes())["acquisition_complete"] is False


def test_partial_write_never_retries(real_run):
    def partial(adapter):
        peer = real_run.construction[-1]
        original = peer.send
        calls = [0]

        def send(data):
            if len(peer.frames) >= 2:
                calls[0] += 1
                return original(data[:2]) if calls[0] == 1 else 0
            return original(data)

        peer.send = send

    real_run.state.after_start = partial
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    write = r.adapter._port.connection.writes.get("reqConfigProtoBuf")
    assert write is not None and write.completed_record is None
    assert 308 not in [code for code, _ in r.peer.frames]


def test_failed_physical_closure_retains_and_blocks_new_issuer_attempt(real_run):
    r = real_run.run(close_failure=True)
    assert r.error is None and not r.public["acquisition_complete"]
    assert not r.public["transport_closed"] and not r.public["lease_released"]
    assert r.adapter in _RETAINED and r.adapter._lease._fd is not None
    next_run = real_run.run()
    assert next_run.error is not None and len(real_run.construction) == 1


def test_reader_not_terminated_retains_fence(real_run):
    def uncertain(adapter):
        original = adapter._port.reader
        adapter._port.test_original_reader = original

        class Worker:
            def join(self, timeout):
                assert timeout <= 0.2
                original.join(timeout)

            def is_alive(self):
                return True

        adapter._port.reader = Worker()

    real_run.state.after_start = uncertain
    r = real_run.run()
    assert not r.public["acquisition_complete"]
    assert not r.public["reader_stopped"] and not r.public["lease_released"]
    assert r.adapter in _RETAINED


@pytest.mark.parametrize("filename", ["intent.json", "approval.json", "raw.json", "result.json"])
def test_evidence_write_or_ack_failure_never_returns_success(real_run, filename):
    def failed(name, value, write, evidence, directory):
        if name == filename:
            if name == "result.json":
                write(name, value)  # Successful bytes, failed publication acknowledgement.
            raise OSError("Fictional fsync/write failure")
        return write(name, value)

    r = real_run.run(write_hook=failed)
    if filename == "approval.json":
        assert r.error is None and not r.public["acquisition_complete"]
        assert (
            json.loads((r.directory / "result.json").read_bytes())["acquisition_complete"] is False
        )
    else:
        assert r.error is not None and r.public is None
        assert not (r.directory / "result.json").exists()
    if filename in {"intent.json", "approval.json"}:
        assert not real_run.construction
    else:
        assert not r.adapter.poll().acquisition_complete
        assert "config_evidence_persistence_failed" in r.adapter.poll().problems


def test_test_and_real_approval_paths_cannot_cross(real_run):
    from alphaforge.ibkr.config_readback import PaperConfigReadbackAdapter
    from alphaforge.ibkr.handshake import PaperHandshakeOnlyAdapter
    from alphaforge.ibkr.scoped_acquisition import PaperScopedReadOnlyAdapter

    def cross(adapter, approval, scope, lease):
        for cls in (
            PaperConfigReadbackAdapter,
            PaperHandshakeOnlyAdapter,
            PaperScopedReadOnlyAdapter,
        ):
            other = cls(adapter._config, sdk=real_run.sdk)
            with pytest.raises(ObservationError):
                other._start_with_approval(
                    approval, scope=scope, reserved_lease=lease
                ) if cls is PaperConfigReadbackAdapter else other._start_with_approval(
                    approval, reserved_lease=lease
                )
        return approval, scope

    real_run.state.start_hook = cross
    r = real_run.run()
    assert r.error is None and r.public["acquisition_complete"]


def test_controlled_activation_real_socket_guard_unchanged(claims, monkeypatch):
    from alphaforge.ibkr import wire_transport as w

    class FictionalRealSocket:
        pass

    monkeypatch.setattr(w, "socket", SimpleNamespace(socket=FictionalRealSocket))
    cfg = claims.validate(datetime.now(UTC))
    activation = w._controlled_activation(cfg, FictionalRealSocket, purpose=g.PURPOSE, generation=1)
    activation.claim(cfg, purpose=g.PURPOSE, generation=1)
    with pytest.raises(ObservationError, match="cannot_be_real"):
        activation.open_socket()


@pytest.mark.parametrize("release_before_error", [False, True])
def test_uncertain_lease_release_retains_fence_without_retry(real_run, release_before_error):
    calls = [0]

    def uncertain(adapter):
        original = adapter._lease.close
        adapter.test_original_release = original

        def close():
            calls[0] += 1
            if release_before_error:
                original()
            raise OSError("Fictional lease release uncertainty")

        adapter._lease.close = close

    real_run.state.after_start = uncertain
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.public["transport_closed"] and not r.public["lease_released"]
    assert "real_config_cleanup_unproven" in r.public["problems"]
    assert r.adapter in _RETAINED and calls[0] == 1
    second = real_run.run()
    assert second.error is not None and len(real_run.construction) == 1


def test_os_command_uses_bounded_local_metadata_only(monkeypatch):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0, stdout=b"fictional\n", stderr=b"")

    monkeypatch.setattr(g.subprocess, "run", run)
    assert (
        g._command(("/bin/ps", "-p", "424242"), time.monotonic_ns() + 2_000_000_000)
        == "fictional\n"
    )
    assert calls[0][1]["timeout"] <= 1
    assert calls[0][1]["env"]["TZ"] == "UTC"
    assert "shell" not in calls[0][1]
    with pytest.raises(ObservationError, match="expired"):
        g._command(("/bin/ps",), 0)

    def timeout(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(g.subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        g._command(("/bin/ps",), time.monotonic_ns() + 1_000_000)


def test_review_revocation_between_approval_and_start_stops_socket(real_run, monkeypatch):
    def revoked(adapter, approval, scope, lease):
        monkeypatch.setattr(g, "_APPROVED_ISSUER", None)
        return approval, scope

    real_run.state.start_hook = revoked
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction
    assert r.adapter.test_receipt._used


def test_controlled_test_approval_cannot_start_real_adapter(real_run):
    from alphaforge.ibkr.handshake import _APPROVAL_SEAL, _HandshakeApproval
    from alphaforge.ibkr.wire_transport import _controlled_activation

    def wrong_kind(adapter, approval, scope, lease):
        controlled = _controlled_activation(
            adapter._config, lambda: None, purpose=g.PURPOSE, generation=adapter.generation
        )
        old = _HandshakeApproval(
            _APPROVAL_SEAL,
            config=adapter._config,
            generation=adapter.generation,
            preflight=approval._preflight,
            operator_approved=True,
            activation=controlled,
            issued_ns=scope.issued_ns,
            expires_ns=scope.expires_ns,
            lease_epoch=lease.epoch,
            purpose=g.PURPOSE,
            purpose_scope_sha256=scope.digest(),
        )
        # The original receipt cannot accept a real activation either.
        with pytest.raises(ObservationError, match="activation_required"):
            _HandshakeApproval(
                _APPROVAL_SEAL,
                config=adapter._config,
                generation=adapter.generation,
                preflight=approval._preflight,
                operator_approved=True,
                activation=approval._activation,
                issued_ns=scope.issued_ns,
                expires_ns=scope.expires_ns,
                lease_epoch=lease.epoch,
                purpose=g.PURPOSE,
                purpose_scope_sha256=scope.digest(),
            )
        return old, scope

    real_run.state.start_hook = wrong_kind
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"] and not real_run.construction


def test_missing_native_close_does_not_become_success(real_run):
    real_run.state.after_start = lambda adapter: setattr(
        adapter._wrapper, "connectionClosed", lambda: None
    )
    r = real_run.run()
    assert r.error is None
    assert not r.public["acquisition_complete"] and not r.public["native_close_seen"]
    assert r.public["transport_closed"] and r.public["lease_released"]


@pytest.mark.parametrize("filename", ["approval.json", "raw.json", "result.json"])
def test_actual_fsync_failure_under_fake_run_never_returns_success(real_run, monkeypatch, filename):
    fsync = os.fsync

    def failed(name, value, write, evidence, directory):
        if name != filename:
            return write(name, value)

        def deny(fd):
            raise OSError("Fictional fsync failure")

        monkeypatch.setattr(os, "fsync", deny)
        try:
            return write(name, value)
        finally:
            monkeypatch.setattr(os, "fsync", fsync)

    r = real_run.run(write_hook=failed)
    assert r.public is None or not r.public["acquisition_complete"]
    if filename == "approval.json":
        assert not real_run.construction
    else:
        assert r.error is not None and not (r.directory / "result.json").exists()
        assert not r.adapter.poll().acquisition_complete


def test_complete_readback_retains_indeterminate_real_provenance_and_no_authority(real_run):
    r = real_run.run()
    assert r.public["acquisition_complete"] and r.public["validation"]["outcome"] == "INDETERMINATE"
    assert any(
        f["subject"] == "source"
        and f["outcome"] == "INDETERMINATE"
        and f["code"] == g.C.PROVENANCE.value
        for f in r.public["validation"]["findings"]
    )
    assert r.public["provenance"] != "SYNTHETIC_UNAUTHENTICATED"
    assert all(r.public[name] is False for name in _FLAGS)


@pytest.mark.parametrize("change_at", [3, 4, 5])
def test_restart_before_request_after_response_or_after_close_invalidates(real_run, change_at):
    calls = [0]

    def restarted(claims, observed):
        calls[0] += 1
        return (
            replace(observed, started_at=observed.started_at + timedelta(seconds=1))
            if calls[0] >= change_at
            else observed
        )

    real_run.state.local_hook = restarted
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert all(r.public[name] is False for name in _FLAGS)
    assert [code for code, _ in r.peer.frames].count(308) <= 1
    if change_at == 3:
        assert 308 not in [code for code, _ in r.peer.frames]


def test_owned_evidence_root_cannot_be_changed_by_runtime_args(claims, tmp_path):
    allowed = tmp_path / "pinned"
    supplied = tmp_path / "other"
    allowed.mkdir(mode=0o700)
    supplied.mkdir(mode=0o700)
    evidence = PrivateEvidence(supplied, "a" * 32)
    try:
        with pytest.raises(ObservationError, match="root"):
            g._clean_root(
                g._ReviewedIssuer("f" * 64, str(allowed.resolve())),
                supplied / ("a" * 32),
                evidence,
                "a" * 32,
            )
    finally:
        evidence.close()


def test_shared_fence_hold_accepts_accurate_cleanup_prompt(monkeypatch):
    prompts = []

    class Terminal:
        def read(self, prompt, *, secret, deadline_ns):
            prompts.append(prompt)
            raise KeyboardInterrupt

    monkeypatch.setattr(g, "_RETAINED", [object()])
    # The shared helper owns its own module's list; patch it explicitly.
    from alphaforge.ibkr import activation_gate

    monkeypatch.setattr(activation_gate, "_RETAINED", [object()])
    with pytest.raises(KeyboardInterrupt):
        g._hold_unfenced(Terminal(), prompt="Cleanup/lease proof unknown; no retry.")
    assert prompts == ["Cleanup/lease proof unknown; no retry."]


@pytest.mark.parametrize("revoke", [True, False])
def test_authorization_is_rechecked_after_os_probe_before_socket(real_run, monkeypatch, revoke):
    calls = [0]

    def change(claims, observed):
        calls[0] += 1
        if calls[0] == 3:  # Initial review, final approval, then pre-socket probe.
            if revoke:
                monkeypatch.setattr(g, "_APPROVED_ISSUER", None)
            else:
                monkeypatch.setattr(g, "monotonic_ns", lambda: time.monotonic_ns() + 20_000_000_000)
        return observed

    real_run.state.local_hook = change
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction


def test_unknown_attempt_created_during_review_stops_socket(real_run):
    def unknown(name, value, write, evidence, directory):
        result = write(name, value)
        if name == "approval.json":
            (directory.parent / "unknown-attempt").mkdir(mode=0o700)
        return result

    r = real_run.run(write_hook=unknown)
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction


@pytest.mark.parametrize("name", ["intent.json", "approval.json"])
def test_tampered_durable_grant_cannot_construct_socket(real_run, name):
    def tamper(filename, value, write, evidence, directory):
        result = write(filename, value)
        if filename == "approval.json":
            (directory / name).write_bytes(b"{}\n")
        return result

    r = real_run.run(write_hook=tamper)
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction


def test_replaced_intent_fifo_is_rejected_without_blocking_socket(real_run):
    def fifo(name, value, write, evidence, directory):
        result = write(name, value)
        if name == "approval.json":
            (directory / "intent.json").unlink()
            os.mkfifo(directory / "intent.json", 0o600)
        return result

    r = real_run.run(write_hook=fifo)
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction


@pytest.fixture
def dual_clock(real_run, monkeypatch):
    """Deterministic samples; mutate only after the real initial checks succeed."""
    clock = SimpleNamespace(after_probe=None, probes=0)

    def start(adapter, approval, scope, lease):
        clock.utc, clock.ns = scope.issued_at, scope.issued_ns
        clock.adapter, clock.scope, clock.lease = adapter, scope, lease
        replacement = SimpleNamespace(now=lambda tz: clock.utc)
        for module in (g, readback, sys.modules[__name__]):
            monkeypatch.setattr(module, "datetime", replacement)
        monkeypatch.setattr(g, "monotonic_ns", lambda: clock.ns)
        adapter._clock = lambda: clock.ns
        return approval, scope

    def move(utc_us, monotonic_ns=0):
        clock.utc = clock.scope.issued_at + timedelta(microseconds=utc_us)
        clock.ns = clock.scope.issued_ns + monotonic_ns

    original = g._RealActivation.verify_local

    def after_probe(activation):
        original(activation)
        clock.probes += 1
        if clock.probes == 1 and clock.after_probe:
            clock.after_probe(activation)

    clock.move = move
    real_run.state.start_hook = start
    monkeypatch.setattr(g._RealActivation, "verify_local", after_probe)
    return clock


@pytest.mark.parametrize(
    "utc_us,monotonic_ns,problem",
    [
        pytest.param(10_000_000, 0, "config_utc_expired_or_clock", id="utc-expiry-equality"),
        pytest.param(11_000_000, 0, "config_utc_expired_or_clock", id="utc-past-expiry"),
        pytest.param(-300_000, 0, "config_utc_expired_or_clock", id="utc-backwards"),
        pytest.param(250_001, 0, "config_clock_divergence", id="elapsed-divergence"),
        pytest.param(-1, 0, "config_utc_expired_or_clock", id="issuance-no-tolerance"),
        pytest.param(
            10_000_000, 9_750_000_000, "config_utc_expired_or_clock", id="expiry-no-tolerance"
        ),
        pytest.param(
            9_750_000, 10_000_000_000, "handshake_approval_expired_or_clock", id="monotonic-expiry"
        ),
        pytest.param(1_000_000, 1_250_001_000, "config_clock_divergence", id="monotonic-ahead"),
    ],
)
def test_h1_rg01_final_guard_rejects_fresh_invalid_clocks(
    real_run, dual_clock, utc_us, monotonic_ns, problem
):
    dual_clock.after_probe = lambda activation: dual_clock.move(utc_us, monotonic_ns)

    def recovered(adapter):
        assert adapter._activation._failed
        dual_clock.move(0)
        with pytest.raises(ObservationError, match="authorization_terminal"):
            adapter._activation.check_authorization()
        with pytest.raises(ObservationError, match="socket_reuse"):
            adapter._activation.open_socket()

    real_run.state.after_start = recovered
    r = real_run.run()
    assert dual_clock.probes >= 1  # Cleanup may independently re-observe the local process.
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction
    assert r.peer.endpoint is None and not r.peer.frames and not r.peer.received
    assert r.adapter.test_receipt._used
    with pytest.raises(ObservationError, match="reused"):
        r.adapter.test_receipt._claim(
            r.adapter._config,
            r.adapter.generation,
            dual_clock.ns,
            purpose=g.PURPOSE,
            purpose_scope_sha256=r.adapter.test_scope.digest(),
        )
    for public in (r.public, json.loads((r.directory / "result.json").read_bytes())):
        assert problem in public["problems"]
        assert "real_config_authorization_rejected" in public["problems"]
        assert all(public[name] is False for name in _FLAGS)
        assert public["transport_closed"] and public["lease_released"]


@pytest.mark.parametrize("monotonic_ns", [750_000_000, 1_000_000_000, 1_250_000_000])
def test_h1_rg01_valid_and_exact_dual_clock_tolerance(real_run, dual_clock, monotonic_ns):
    dual_clock.after_probe = lambda activation: dual_clock.move(1_000_000, monotonic_ns)
    r = real_run.run()
    assert r.error is None and r.public["acquisition_complete"]
    assert r.construction_count == 1
    assert [code for code, _ in r.peer.frames] == ["hello", 271, 308]
    assert r.adapter.test_receipt._used and not r.adapter._activation._failed
    assert all(r.public[name] is False for name in _FLAGS)


@pytest.mark.parametrize("change", ["generation", "lease", "unused", "identity", "terminal"])
def test_h1_rg01_post_probe_binding_or_terminal_failure(real_run, dual_clock, change):
    def invalidate(activation):
        if change == "generation":
            activation._generation += 1
        elif change == "lease":
            activation._approval._expected_epoch = "fictional-stale-epoch"
        elif change == "unused":
            activation._approval._used = False
        elif change == "identity":
            from copy import copy

            activation._boundary.approval = copy(activation._approval)
        else:
            activation._boundary.fail("fictional_terminal_failure")

    dual_clock.after_probe = invalidate
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction
    assert r.peer.endpoint is None and not r.peer.frames and not r.peer.received
    assert "real_config_authorization_rejected" in r.public["problems"]
    assert r.adapter._activation._failed


@pytest.mark.parametrize("boundary", ["connect", "hello", "bootstrap", "config", "partial_config"])
def test_h1_rg01_late_clock_change_stops_next_network_action(
    real_run, dual_clock, monkeypatch, request, boundary
):
    fake = request.getfixturevalue("readback_fake_socket")
    original_timeout, original_send, original_connect = fake.settimeout, fake.send, fake.connect
    calls = {"connect": 0, "send": 0}
    stopped_at = {}

    def connect(peer, endpoint):
        calls["connect"] += 1
        return original_connect(peer, endpoint)

    def send(peer, data):
        calls["send"] += 1
        return original_send(peer, data)

    def settimeout(peer, timeout):
        original_timeout(peer, timeout)
        records = dual_clock.adapter._port.trace.records
        writing = records and records[-1].direction == "write_begin"
        hit = (
            (boundary == "connect" and peer.endpoint is None)
            or (boundary == "hello" and writing and records[-1].operation == "api_hello")
            or (boundary == "bootstrap" and writing and records[-1].operation == "startApi")
            or (boundary == "config" and writing and records[-1].operation == "reqConfigProtoBuf")
            or (boundary == "partial_config" and len(peer.frames) == 2 and peer.received)
        )
        if hit and not stopped_at:
            stopped_at.update(calls)
            dual_clock.move(10_000_000)

    monkeypatch.setattr(fake, "connect", connect)
    monkeypatch.setattr(fake, "send", send)
    monkeypatch.setattr(fake, "settimeout", settimeout)
    r = real_run.run()
    assert stopped_at and calls == stopped_at
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.construction_count == 1  # Constructed while the approval was valid.
    assert r.adapter.test_receipt._used
    assert "config_utc_expired_or_clock" in r.public["problems"]
    assert (
        "config_utc_expired_or_clock"
        in json.loads((r.directory / "result.json").read_bytes())["problems"]
    )
    expected = {
        "connect": [],
        "hello": [],
        "bootstrap": ["hello"],
        "config": ["hello", 271],
        "partial_config": ["hello", 271],
    }
    assert [code for code, _ in r.peer.frames] == expected[boundary]
    assert len(r.peer.received) == (7 if boundary == "partial_config" else 0)
    assert r.public["transport_closed"] and r.public["lease_released"]
    assert all(r.public[name] is False for name in _FLAGS)


def test_h1_rg01_failed_clock_and_uncertain_cleanup_retains_fence(real_run, dual_clock):
    calls = []

    def invalidate(activation):
        lease = dual_clock.lease
        dual_clock.adapter.test_original_release = lease.close

        def uncertain():
            calls.append("release")
            raise OSError("Fictional uncertain lease release")

        lease.close = uncertain
        dual_clock.move(10_000_000)

    dual_clock.after_probe = invalidate
    r = real_run.run()
    assert r.error is None and not r.public["acquisition_complete"]
    assert not real_run.construction and not r.peer.frames
    assert r.public["transport_closed"] and not r.public["lease_released"]
    assert calls == ["release"]
    assert r.adapter in _RETAINED and dual_clock.lease._fd is not None
    assert r.adapter.test_receipt._used
    assert "config_utc_expired_or_clock" in r.public["problems"]
    assert "real_config_cleanup_unproven" in r.public["problems"]


@pytest.mark.parametrize(
    "boundary,excess_ns,close_failure",
    [
        ("construction", 0, False),
        ("construction", 1, False),
        ("construction", 100_000_000, False),
        ("connect", 0, False),
        ("hello", 0, False),
        ("bootstrap", 0, False),
        ("config", 0, False),
        ("partial_config", 0, False),
        ("partial_hello", 0, False),
        ("partial_bootstrap", 0, False),
        ("connect", 0, True),
    ],
)
def test_h1_rg01_final_relation_sample_has_its_own_expiry(
    real_run, dual_clock, monkeypatch, request, boundary, excess_ns, close_failure
):
    """Earlier 9.999 s samples cannot authorize the final 10 s relation sample.

    Reproduce the auditor's three construction and five syscall cases, plus
    partial hello/bootstrap and an uncertain physical close. The original audit
    file is also run unchanged outside the repository before and after the fix.
    """
    fake = request.getfixturevalue("readback_fake_socket")
    original_timeout, original_send, original_connect = fake.settimeout, fake.send, fake.connect
    original_check = g._RealActivation.check_authorization
    calls = {"connect": 0, "send": 0}
    stopped_at = {}
    state = SimpleNamespace(armed=False, inside=False, samples=[])

    def sample():
        if state.inside:
            if len(state.samples) >= 2:
                dual_clock.ns = dual_clock.scope.expires_ns + excess_ns
            state.samples.append(dual_clock.ns - dual_clock.scope.issued_ns)
        return dual_clock.ns

    def check(activation):
        state.inside = state.armed
        try:
            return original_check(activation)
        finally:
            state.inside = False

    def arm():
        if state.armed:
            return
        state.armed = True
        stopped_at.update(calls)
        dual_clock.move(9_999_000, 9_999_000_000)
        monkeypatch.setattr(g, "monotonic_ns", sample)
        dual_clock.adapter._clock = sample
        dual_clock.adapter._port.clock = sample

    def timeout(peer, value):
        original_timeout(peer, value)
        records = dual_clock.adapter._port.trace.records
        operation = (
            records[-1].operation if records and records[-1].direction == "write_begin" else None
        )
        hit = (
            (boundary == "connect" and peer.endpoint is None)
            or (boundary == "hello" and operation == "api_hello")
            or (boundary == "bootstrap" and operation == "startApi")
            or (boundary == "config" and operation == "reqConfigProtoBuf")
            or (boundary == "partial_hello" and not peer.frames and bool(peer.received))
            or (boundary == "partial_bootstrap" and len(peer.frames) == 1 and bool(peer.received))
            or (boundary == "partial_config" and len(peer.frames) == 2 and bool(peer.received))
        )
        if hit:
            arm()

    def connect(peer, endpoint):
        calls["connect"] += 1
        return original_connect(peer, endpoint)

    def send(peer, data):
        calls["send"] += 1
        return original_send(peer, data)

    if boundary == "construction":
        dual_clock.after_probe = lambda activation: arm()
    monkeypatch.setattr(g._RealActivation, "check_authorization", check)
    monkeypatch.setattr(fake, "settimeout", timeout)
    monkeypatch.setattr(fake, "connect", connect)
    monkeypatch.setattr(fake, "send", send)
    r = real_run.run(close_failure=close_failure)
    assert state.armed and state.samples == [
        9_999_000_000,
        9_999_000_000,
        10_000_000_000 + excess_ns,
    ]
    assert calls == stopped_at
    assert r.construction_count == (0 if boundary == "construction" else 1)
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.adapter.test_receipt._used and r.adapter._activation._failed
    expected = {
        "construction": [],
        "connect": [],
        "hello": [],
        "bootstrap": ["hello"],
        "config": ["hello", 271],
        "partial_hello": [],
        "partial_bootstrap": ["hello"],
        "partial_config": ["hello", 271],
    }
    assert [code for code, _ in r.peer.frames] == expected[boundary]
    assert len(r.peer.received) == (7 if boundary.startswith("partial_") else 0)
    for output in (r.public, json.loads((r.directory / "result.json").read_bytes())):
        assert "handshake_approval_expired_or_clock" in output["problems"]
        assert "real_config_authorization_rejected" in output["problems"]
        assert all(output[name] is False for name in _FLAGS)
        assert output["transport_closed"] is not close_failure
        assert output["lease_released"] is not close_failure
    if close_failure:
        assert r.adapter in _RETAINED and dual_clock.lease._fd is not None
    dual_clock.move(0)
    with pytest.raises(ObservationError, match="authorization_terminal"):
        r.adapter._activation.check_authorization()
    with pytest.raises(ObservationError, match="socket_reuse"):
        r.adapter._activation.open_socket()
    with pytest.raises(ObservationError, match="reused"):
        r.adapter.test_receipt._claim(
            r.adapter._config,
            r.adapter.generation,
            dual_clock.ns,
            purpose=g.PURPOSE,
            purpose_scope_sha256=dual_clock.scope.digest(),
        )
    assert calls == stopped_at


@pytest.mark.parametrize("seconds", [11, 65, 119])
def test_two_phase_review_does_not_consume_acquisition(real_run, monkeypatch, seconds):
    actual_datetime = datetime
    actual_monotonic = time.monotonic_ns
    delta = timedelta(seconds=seconds)
    # Deterministically begin review in the past and return to current real clocks
    # on final approval; the SDK/bridge retain their ordinary acquisition clocks.
    past = SimpleNamespace(
        now=lambda tz: actual_datetime.now(tz) - delta,
        fromisoformat=actual_datetime.fromisoformat,
    )
    monkeypatch.setattr(g, "datetime", past)
    monkeypatch.setattr(sys.modules[__name__], "datetime", past)
    monkeypatch.setattr(g, "monotonic_ns", lambda: actual_monotonic() - seconds * 10**9)
    deadlines = []

    def review(secret, deadline, adapters):
        assert not adapters and not real_run.construction
        lease = runtime_lease.LocalClientLease(real_run.claims.client_id)
        lease.close()  # Review did not reserve or create a stale runtime lease.
        deadlines.append(deadline)
        if not secret:
            monkeypatch.setattr(g, "datetime", actual_datetime)
            monkeypatch.setattr(sys.modules[__name__], "datetime", actual_datetime)
            monkeypatch.setattr(g, "monotonic_ns", actual_monotonic)

    real_run.state.terminal_hook = review
    r = real_run.run(
        change={
            "observed_at": real_run.claims.observed_at - delta,
            "tws_started_at": real_run.claims.tws_started_at - delta,
        }
    )
    assert r.error is None and r.public["acquisition_complete"]
    assert deadlines[0] == deadlines[1]
    intent = json.loads((r.directory / "intent.json").read_bytes())
    approval = json.loads((r.directory / "approval.json").read_bytes())
    scope = approval["acquisition_intent"]["scope"]
    assert intent["expires_ns"] - intent["issued_ns"] == 120 * 10**9
    assert scope["expires_ns"] - scope["issued_ns"] == 10 * 10**9
    assert scope["issued_ns"] >= approval["approved_ns"] >= intent["issued_ns"] + seconds * 10**9
    assert approval["review_intent"] == intent
    assert scope["review_intent_sha256"] == g._digest(intent)
    assert scope["deployment_sha256"] == r.deployment.digest()
    assert scope["approval_id"] == intent["approval_id"]
    assert (
        approval["acquisition_intent"]["operator_claims_A"]["observed_at"]
        == approval["approved_at"]
    )
    assert intent["operator_claims_A"]["observed_at"] < approval["approved_at"]
    assert (
        approval["acquisition_intent"]["local_observations_B"]["observed_at"]
        >= approval["approved_at"]
    )
    assert all(r.public[name] is False for name in _FLAGS)


@pytest.mark.parametrize(
    "ns,utc_us",
    [
        (120_000_000_000, 120_000_000),
        (120_000_000_001, 120_000_000),
        (119_999_999_999, 120_000_000),
        (-1, 0),
        (0, -1),
        (10_000_000_000, 10_250_001),
        (10_250_001_000, 10_000_000),
    ],
)
def test_review_clock_strict_expiry_and_drift(monkeypatch, ns, utc_us):
    utc = datetime.now(UTC)
    start = 1_000_000_000
    monkeypatch.setattr(g, "monotonic_ns", lambda: start + ns)
    monkeypatch.setattr(
        g, "datetime", SimpleNamespace(now=lambda tz: utc + timedelta(microseconds=utc_us))
    )
    with pytest.raises(ObservationError, match="approval_missing_or_expired"):
        g._review_clock(start, utc)


@pytest.mark.parametrize("phase", ["account", "phrase", "fresh_probe"])
def test_approval_expiry_never_constructs_adapter_or_reissues(real_run, monkeypatch, phase):
    def expire():
        monkeypatch.setattr(g, "monotonic_ns", lambda: time.monotonic_ns() + 120_000_000_000)

    def terminal(secret, deadline, adapters):
        assert not adapters
        if (phase == "account" and secret) or (phase == "phrase" and not secret):
            expire()

    calls = []

    def observe(claims, observed):
        calls.append(observed)
        if phase == "fresh_probe" and len(calls) == 2:
            expire()
        return observed

    real_run.state.terminal_hook = terminal
    real_run.state.local_hook = observe
    r = real_run.run()
    assert isinstance(r.error, ObservationError) and r.adapter is None
    assert not real_run.construction and not r.peer.frames
    assert r.deployment.deployment_id in g._CONSUMED_DEPLOYMENTS
    assert not (r.directory / "approval.json").exists()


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
                **({"revoked": True} if case == "revoked" else {"reviewer": "another-reviewer"}),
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


def test_artifact_fingerprint_covers_gate_shared_code_launcher_and_lock(tmp_path, monkeypatch):
    root = tmp_path / "fictional-artifact"
    files = [
        "src/alphaforge/ibkr/config_readback_gate.py",
        "src/alphaforge/ibkr/wire.py",
        "tools/ibkr_config_once.py",
        "tools/ibkr_handshake_once.py",
        "pyproject.toml",
        "uv.lock",
    ]
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fictional source")
    monkeypatch.setattr(g, "__file__", str(root / files[0]))
    original = g._artifact_digest()
    for name in files:
        path = root / name
        path.write_text("changed fictional source")
        assert g._artifact_digest() != original
        path.write_text("fictional source")
    path = root / "src/extra.py"
    path.write_text("unexpected import")
    assert g._artifact_digest() != original
    path.unlink()
    path.symlink_to(root / "uv.lock")
    with pytest.raises(ObservationError, match="artifact_path"):
        g._artifact_digest()


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "DU7654321"),
        ("client_id", 6),
        ("session", "another-session"),
        ("tws_pid", 424243),
        ("port", 7496),
        ("tws_build", "another-build"),
    ],
)
def test_accepted_deployment_pins_original_connection_claims(real_run, monkeypatch, field, value):
    def change(issuer, deployment):
        identity = g._claims_identity(replace(real_run.claims, **{field: value}))
        monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", replace(deployment, claims_sha256=identity))

    real_run.state.deployment_hook = change
    r = real_run.run()
    assert isinstance(r.error, ObservationError) and r.adapter is None
    assert not real_run.construction


def test_approval_phrase_and_persisted_attempt_cannot_be_replayed(real_run):
    first = real_run.run()
    assert first.error is None and first.public["acquisition_complete"]
    intent = json.loads((first.directory / "intent.json").read_bytes())
    phrase = (
        f"REAFFIRM ALL CLAIMS AND APPROVE ONE REAL PAPER CONFIG READBACK {intent['attempt_id']} "
        f"{g._digest(intent)}"
    )
    second = real_run.run(approval_phrase=phrase)
    assert isinstance(second.error, ObservationError) and second.adapter is None
    assert len(real_run.construction) == 1
    # Restarting Python cannot reuse a surviving per-attempt directory.
    with pytest.raises(FileExistsError):
        PrivateEvidence(first.directory.parent, first.directory.name)


def test_original_review_tamper_before_final_approval_blocks(real_run):
    def tamper(name, value, write, evidence, directory):
        result = write(name, value)
        if name == "intent.json":
            (directory / name).write_text("{}")
        return result

    r = real_run.run(write_hook=tamper)
    assert isinstance(r.error, ObservationError) and r.adapter is None
    assert not real_run.construction


@pytest.fixture
def network_checkpoint(real_run, monkeypatch):
    """Arm after timeout/probe work, before the final check for a fake action."""
    state = SimpleNamespace(pending=None, calls=[], probes=0, inject=None, injected=False)
    verify_local = g._RealActivation.verify_local
    verify_evidence = g._verify_persisted

    def local(activation):
        verify_local(activation)
        state.probes += 1
        if state.probes == 1:
            state.pending = "construct"

    def evidence(store, name, value):
        result = verify_evidence(store, name, value)
        if name == "intent.json" and state.inject and not state.injected:
            state.inject()
        return result

    def start(adapter, approval, scope, lease):
        state.adapter, state.scope, state.lease = adapter, scope, lease
        construct = g._socket_type

        def constructor(*args):
            state.calls.append("construct")
            state.pending = None
            peer = construct(*args)
            peer.short = 65536
            timeout, connect, send = peer.settimeout, peer.connect, peer.send

            def settimeout(value):
                timeout(value)
                if peer.endpoint is None:
                    state.pending = "connect"
                else:
                    records = adapter._port.trace.records
                    if records and records[-1].direction == "write_begin":
                        state.pending = records[-1].operation

            def connected(endpoint):
                state.calls.append("connect")
                state.pending = None
                return connect(endpoint)

            def sent(data):
                state.calls.append(state.pending)
                state.pending = None
                return send(data)

            peer.settimeout, peer.connect, peer.send = settimeout, connected, sent
            return peer

        monkeypatch.setattr(g, "_socket_type", constructor)
        return approval, scope

    monkeypatch.setattr(g._RealActivation, "verify_local", local)
    monkeypatch.setattr(g, "_verify_persisted", evidence)
    real_run.state.start_hook = start
    return state


@pytest.mark.parametrize(
    "event", ["construct", "connect", "api_hello", "startApi", "reqConfigProtoBuf"]
)
@pytest.mark.parametrize("change", ["revoke", "expire"])
def test_r1_aud01_evidence_race_never_executes_next_action(
    real_run, network_checkpoint, monkeypatch, event, change
):
    state = network_checkpoint
    if change == "expire":
        real_run.state.deployment_hook = lambda issuer, deployment: monkeypatch.setattr(
            g,
            "_ACCEPTED_DEPLOYMENT",
            replace(deployment, expires_at=datetime.now(UTC) + timedelta(seconds=1)),
        )

    def invalidate():
        if state.pending != event:
            return
        state.injected = True
        state.before = list(state.calls)
        current = g._ACCEPTED_DEPLOYMENT
        if change == "revoke":
            with g._DEPLOYMENT_LOCK:
                monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", replace(current, revoked=True))
        else:
            assert state.scope.issued_at < current.expires_at < state.scope.expires_at
            monkeypatch.setattr(g, "datetime", SimpleNamespace(now=lambda tz: current.expires_at))

    state.inject = invalidate
    r = real_run.run()
    assert state.injected and state.calls == state.before
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.adapter._activation._failed and r.adapter.test_receipt._used
    assert all(r.public[name] is False for name in _FLAGS)
    for _ in range(2):
        with pytest.raises(ObservationError, match="authorization_terminal"):
            r.adapter._activation.check_authorization()
    with pytest.raises(ObservationError, match="reused"):
        r.adapter.test_receipt._claim(
            r.adapter._config,
            r.adapter.generation,
            time.monotonic_ns(),
            purpose=g.PURPOSE,
            purpose_scope_sha256=r.adapter.test_scope.digest(),
        )
    assert state.calls == state.before


@pytest.mark.parametrize(
    "change", ["revoke", "deployment_expiry", "acquisition_expiry", "monotonic_expiry"]
)
def test_r1_aud01_final_lease_work_cannot_leave_stale_authorization(
    real_run, network_checkpoint, monkeypatch, change
):
    state = network_checkpoint
    original = readback._ConfigBoundary._check_binding
    if change in {"revoke", "deployment_expiry"}:
        real_run.state.deployment_hook = lambda issuer, deployment: monkeypatch.setattr(
            g,
            "_ACCEPTED_DEPLOYMENT",
            replace(deployment, expires_at=datetime.now(UTC) + timedelta(seconds=1)),
        )

    def final_binding(boundary):
        original(boundary)  # Includes the last lease filesystem checks.
        if state.pending != "construct" or state.injected:
            return
        state.injected = True
        current = g._ACCEPTED_DEPLOYMENT
        if change == "revoke":
            monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", replace(current, revoked=True))
        elif change == "monotonic_expiry":
            monkeypatch.setattr(g, "monotonic_ns", lambda: state.scope.expires_ns)
        else:
            utc = current.expires_at if change == "deployment_expiry" else state.scope.expires_at
            monkeypatch.setattr(g, "datetime", SimpleNamespace(now=lambda tz: utc))

    monkeypatch.setattr(readback._ConfigBoundary, "_check_binding", final_binding)
    r = real_run.run()
    assert state.injected and not state.calls and not real_run.construction
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.adapter._activation._failed

    if change == "acquisition_expiry":
        assert "config_utc_expired_or_clock" in r.public["problems"]
    if change == "monotonic_expiry":
        assert "handshake_approval_expired_or_clock" in r.public["problems"]


@pytest.mark.parametrize("case", ["read_failure", "artifact_changed"])
def test_r1_aud01_evidence_failure_or_artifact_change_stops_next_action(
    real_run, network_checkpoint, monkeypatch, case
):
    state = network_checkpoint

    def inject():
        if state.pending != "reqConfigProtoBuf":
            return
        state.injected = True
        state.before = list(state.calls)
        if case == "read_failure":
            raise OSError("Fictional evidence read failure")
        monkeypatch.setattr(g, "_artifact_digest", lambda: "0" * 64)

    state.inject = inject
    r = real_run.run()
    assert state.injected and state.calls == state.before
    assert r.error is None and not r.public["acquisition_complete"]
    assert [code for code, _ in r.peer.frames] == ["hello", 271]


def test_r1_aud01_cooperating_revocation_can_complete_during_evidence_read(
    real_run, network_checkpoint
):
    from threading import Event, Thread

    state = network_checkpoint
    applied = Event()

    def revoke():
        with g._DEPLOYMENT_LOCK:
            g._ACCEPTED_DEPLOYMENT = replace(g._ACCEPTED_DEPLOYMENT, revoked=True)
            applied.set()

    def inject():
        if state.pending != "construct":
            return
        state.injected = True
        worker = Thread(target=revoke)
        worker.start()
        worker.join(timeout=1)
        assert not worker.is_alive() and applied.is_set()

    state.inject = inject
    r = real_run.run()
    assert state.injected and applied.is_set() and not state.calls
    assert r.error is None and not r.public["acquisition_complete"]


def test_r1_aud01_local_revocation_serializes_with_in_progress_syscall(real_run, monkeypatch):
    from threading import Event, Thread

    entered, attempted, applied = Event(), Event(), Event()
    results = []
    workers = []
    original_check = g._RealActivation.check_authorization

    def revoke():
        acquired = g._DEPLOYMENT_LOCK.acquire(blocking=False)
        results.append(acquired)
        if acquired:
            g._DEPLOYMENT_LOCK.release()
        attempted.set()
        with g._DEPLOYMENT_LOCK:
            g._ACCEPTED_DEPLOYMENT = replace(g._ACCEPTED_DEPLOYMENT, revoked=True)
            applied.set()

    def check(activation):
        if entered.is_set():
            assert applied.wait(1)  # Outside the guard: let queued revocation complete.
        return original_check(activation)

    def start(adapter, approval, scope, lease):
        constructor = g._socket_type

        def construct(*args):
            peer = constructor(*args)
            connect = peer.connect

            def connected(endpoint):
                entered.set()
                worker = Thread(target=revoke)
                workers.append(worker)
                worker.start()
                assert attempted.wait(1)
                assert results == [False] and not applied.is_set()
                return connect(endpoint)  # Already executing; no cancellation claim.

            peer.connect = connected
            return peer

        monkeypatch.setattr(g, "_socket_type", construct)
        return approval, scope

    monkeypatch.setattr(g._RealActivation, "check_authorization", check)
    real_run.state.start_hook = start
    r = real_run.run()
    for worker in workers:
        worker.join(timeout=1)
        assert not worker.is_alive()
    assert entered.is_set() and applied.is_set() and results == [False]
    assert r.error is None and not r.public["acquisition_complete"]
    assert r.peer.endpoint == ("127.0.0.1", 7497) and not r.peer.frames
    assert r.public["transport_closed"] and r.public["lease_released"]


@pytest.mark.parametrize("change", ["revoke", "expire"])
@pytest.mark.parametrize("close_failure", [False, True])
def test_r1_aud01_partial_send_preserves_uncertainty_and_stops_continuation(
    real_run, monkeypatch, change, close_failure
):
    calls = []
    real_run.state.deployment_hook = lambda issuer, deployment: monkeypatch.setattr(
        g,
        "_ACCEPTED_DEPLOYMENT",
        replace(deployment, expires_at=datetime.now(UTC) + timedelta(seconds=1)),
    )

    def start(adapter):
        peer = real_run.construction[-1]
        send = peer.send

        def partial(data):
            calls.append(len(data))
            written = send(data[:2])  # Bytes may already have left before invalidation.
            current = g._ACCEPTED_DEPLOYMENT
            if change == "revoke":
                with g._DEPLOYMENT_LOCK:
                    monkeypatch.setattr(g, "_ACCEPTED_DEPLOYMENT", replace(current, revoked=True))
            else:
                monkeypatch.setattr(
                    g, "datetime", SimpleNamespace(now=lambda tz: current.expires_at)
                )
            return written

        peer.send = partial

    real_run.state.after_start = start
    r = real_run.run(close_failure=close_failure)
    assert r.error is None and not r.public["acquisition_complete"]
    assert len(calls) == 1 and len(r.peer.received) == 2
    assert [code for code, _ in r.peer.frames] == ["hello", 271]
    receipt = r.adapter._port.connection.writes["reqConfigProtoBuf"]
    assert receipt.completed_record is None
    assert r.public["transport_closed"] is not close_failure
    assert r.public["lease_released"] is not close_failure
    assert (r.adapter in _RETAINED) is close_failure


def test_r1_aud01_busy_revoker_denies_without_wait_or_retry(real_run, network_checkpoint):
    from threading import Event, Thread

    state = network_checkpoint
    held, release = Event(), Event()
    workers = []

    def hold():
        with g._DEPLOYMENT_LOCK:
            held.set()
            release.wait(2)

    def inject():
        if state.pending != "construct":
            return
        state.injected = True
        worker = Thread(target=hold)
        workers.append(worker)
        worker.start()
        assert held.wait(1)

    state.inject = inject
    try:
        r = real_run.run()
        assert state.injected and held.is_set() and not release.is_set()
        assert r.error is None and not r.public["acquisition_complete"]
        assert "real_config_deployment_busy" in r.public["problems"]
        assert not state.calls and not real_run.construction
    finally:
        release.set()
        for worker in workers:
            worker.join(timeout=1)
            assert not worker.is_alive()
