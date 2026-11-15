"""Fictional readback tests; SDK cases require the opt-in pinned verification tool."""

import hashlib
import json
import os
import socket
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from alphaforge.ibkr import config_readback as a
from alphaforge.ibkr import execution_evidence as e
from alphaforge.ibkr import runtime_lease
from alphaforge.ibkr.activation_gate import _RETAINED
from alphaforge.ibkr.activation_io import PrivateEvidence
from alphaforge.ibkr.callback_bridge import Limits
from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
from alphaforge.ibkr.handshake import _APPROVAL_SEAL, OperatorPreflight, _HandshakeApproval
from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.sdk_boundary import MESSAGE_IDS, SIGNATURES, OfflineSDKBoundary
from alphaforge.ibkr.sdk_source import SETUP_HASH, SOURCE_HASH
from alphaforge.ibkr.wire_transport import _SEAL, _Activation, _controlled_activation, _scope
from alphaforge.paper.financial_admission import AdmissionOutcome as O


@pytest.fixture
def cfg():
    return CollectorConfig(
        PaperEndpoint("127.0.0.1", 7497, "paper_tws"),
        "DU1234567",
        5,
        41,
        (5,),
        limits=Limits(timeout_ns=1_000_000_000),
    )


def preflight(cfg):
    return OperatorPreflight(
        _scope(cfg),
        "a" * 64,
        datetime.now(UTC),
        "fictional-build",
        "OPERATOR_ATTESTED",
        "OPERATOR_ATTESTED",
        True,
        True,
        True,
    )


def binding(cfg, epoch):
    return e.Binding(
        cfg.account,
        "fictional-session",
        cfg.client_id,
        "fictional-owner",
        1,
        epoch,
        "offline-no-database",
        1,
        "readback-v1",
    )


def isolated(report):
    for name in a._FLAGS:
        assert getattr(report, name) is False
        assert report.public()[name] is False
    with pytest.raises(TypeError):
        bool(report)
    assert "DU1234567" not in json.dumps(report.public())
    assert "fictional-build" not in json.dumps(report.public())


def test_default_inert_and_existing_profiles_unchanged(cfg):
    adapter = a.PaperConfigReadbackAdapter(cfg)
    assert adapter.poll().status == "DISABLED"
    isolated(adapter.poll())
    for call in (adapter.connect, adapter.start_offline):
        with pytest.raises(ObservationError):
            call()
    assert "reqConfigProtoBuf" not in SIGNATURES
    assert "reqConfigProtoBuf" not in MESSAGE_IDS
    assert OfflineSDKBoundary._signatures is SIGNATURES
    assert set(a._ConfigBoundary._message_ids) == {"startApi", "reqConfigProtoBuf"}


def test_config_purpose_never_allows_real_factory(cfg):
    with pytest.raises(ObservationError, match="config_real_activation_disabled"):
        _Activation(_SEAL, cfg, "a" * 64, test_factory=None, purpose=a.PURPOSE, generation=1)
    activation = _controlled_activation(cfg, lambda: None, purpose=a.PURPOSE, generation=1)
    activation.claim(cfg, purpose=a.PURPOSE, generation=1)
    activation._factory = None
    with pytest.raises(ObservationError, match="config_real_activation_disabled"):
        activation.open_socket()


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readback_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("Requires tools/verify_ibkr_config_readback.py under OS denial")


@pytest.fixture
def harness(sdk, request, cfg, tmp_path, monkeypatch):
    FakeSocket = request.getfixturevalue("readback_fake_socket")
    monkeypatch.setattr(runtime_lease, "LEASE_ROOT", tmp_path / "leases")
    assert not _RETAINED
    from ibapi.protobuf.ConfigResponse_pb2 import ConfigResponse
    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
    from ibapi.protobuf.NextValidId_pb2 import NextValidId

    runs = []

    def response(value=False, req_id=41):
        msg = ConfigResponse(reqId=req_id)
        if value is not None:
            msg.api.settings.maintainAndResubmitOrdersOnReconnect = value
        return msg.SerializeToString(deterministic=True)

    def make(
        *,
        value=False,
        req_id=41,
        payloads=None,
        version=226,
        expected=226,
        account=None,
        start=True,
        timeout=None,
        preloaded=b"",
        hook=None,
    ):
        config = cfg if timeout is None else replace(cfg, limits=Limits(timeout_ns=timeout))
        raw = [response(value, req_id)] if payloads is None else payloads

        def reply(peer, code):
            if code == 271:
                msgs = [
                    (209, NextValidId(orderId=300)),
                    (215, ManagedAccounts(accountsList=account or config.account)),
                ]
                return b"".join(
                    sdk.comm.make_msg_proto(mid, m.SerializeToString()) for mid, m in msgs
                )
            assert code == 308
            assert (
                peer.frames[-1][1] == b"\x08\x29"
            )  # Independent exact optional reqId=41 encoding.
            return b"".join(sdk.comm.make_msg_proto(310, p) for p in raw)

        peer = FakeSocket(version, account=config.account, reply=reply, preloaded=preloaded)
        offset = [0]

        def clock():
            return time.monotonic_ns() + offset[0]

        adapter = a.PaperConfigReadbackAdapter(config, sdk=sdk, clock=clock)
        lease = runtime_lease.LocalClientLease(config.client_id)
        now, utc = clock(), datetime.now(UTC)
        scope = a.ReadbackScope(
            1,
            a.PURPOSE,
            "a" * 32,
            "b" * 32,
            _scope(config),
            binding(config, lease.epoch),
            "fictional-instance",
            "fictional-build",
            adapter.generation,
            expected,
            41,
            hashlib.sha256(a._request_bytes(sdk, 41)).hexdigest(),
            "config-generation-1",
            "1052.1",
            SOURCE_HASH,
            SETUP_HASH,
            str(tmp_path / ("a" * 32)),
            now,
            now + config.limits.timeout_ns,
            utc,
            utc + timedelta(microseconds=config.limits.timeout_ns // 1000),
        )
        receipt = _HandshakeApproval(
            _APPROVAL_SEAL,
            config=config,
            generation=adapter.generation,
            preflight=preflight(config),
            operator_approved=True,
            activation=_controlled_activation(
                config, lambda: peer, purpose=a.PURPOSE, generation=adapter.generation
            ),
            issued_ns=scope.issued_ns,
            expires_ns=scope.expires_ns,
            lease_epoch=lease.epoch,
            purpose=a.PURPOSE,
            purpose_scope_sha256=scope.digest(),
        )
        run = SimpleNamespace(
            adapter=adapter, peer=peer, lease=lease, scope=scope, receipt=receipt, offset=offset
        )
        runs.append(run)
        if hook:
            hook(run)
        if start:
            adapter._start_with_approval(receipt, scope=scope, reserved_lease=lease)
        return run

    yield SimpleNamespace(make=make, response=response, sdk=sdk, cfg=cfg, FakeSocket=FakeSocket)
    # Fictional fault injection only: restore peer closure so tests leave no workers.
    for r in runs:
        r.peer.fail_close = False
        if r.adapter._port is not None:
            r.peer.close()
            try:
                r.adapter._port.close()
            except Exception:
                pass
        r.lease.close()
    _RETAINED.clear()


def until(run, predicate=lambda r: r.finished):
    end = time.monotonic() + 2
    while time.monotonic() < end:
        report = run.adapter.pump()
        isolated(report)
        if predicate(report):
            return report
        time.sleep(0.001)
    pytest.fail("Bounded fictional run did not finish")


@pytest.mark.parametrize(
    "value,outcome,observation,complete",
    [
        (False, O.CONSISTENT_UNVERIFIED, "EXPLICIT_FALSE", True),
        (True, O.BLOCKED, "EXPLICIT_TRUE_NEGATIVE", True),
        (None, O.INDETERMINATE, "UNKNOWN", False),
    ],
)
def test_actual_sdk_field_presence_and_cleanup(harness, value, outcome, observation, complete):
    r = harness.make(value=value)
    report = until(r)
    assert report.validation.outcome is outcome
    assert report.observation == observation
    assert report.acquisition_complete is complete
    assert report.transport_closed and report.lease_released and report.reader_stopped
    assert report.native_close_seen
    assert not report.problems
    assert [code for code, _ in r.peer.frames] == ["hello", 271, 308]
    assert r.peer.endpoint == ("127.0.0.1", 7497)
    writes = r.adapter._port.connection.writes
    assert writes["reqConfigProtoBuf"].completed_record is not None
    assert r.adapter._records[0].capture.message_id == 310
    assert r.adapter._records[0].payload == harness.response(value)


@pytest.mark.parametrize("version", range(219, 227))
def test_supported_versions(harness, version):
    r = harness.make(version=version, expected=version)
    assert until(r).acquisition_complete


@pytest.mark.parametrize("version", [200, 218, 227])
def test_unsupported_versions_never_send_config(harness, version):
    r = harness.make(version=version)
    assert not until(r).acquisition_complete
    assert 308 not in [code for code, _ in r.peer.frames]


def test_negotiated_version_must_equal_approved(harness):
    r = harness.make(version=225, expected=226)
    assert not until(r).acquisition_complete
    assert 308 not in [code for code, _ in r.peer.frames]


@pytest.mark.parametrize(
    "kind",
    [
        "wrong_id",
        "identical_duplicate",
        "contradiction",
        "unknown",
        "malformed",
        "missing_id",
        "duplicate_scalar",
        "wrong_wire_type",
    ],
)
def test_reject_bad_native_responses(harness, kind):
    valid = harness.response()
    payloads = {
        "wrong_id": [harness.response(req_id=42)],
        "identical_duplicate": [valid, valid],
        "contradiction": [valid, harness.response(True)],
        "unknown": [valid + b"\xa0\x06\x01"],
        "malformed": [b"\xff"],
        "missing_id": [valid[2:]],
        "duplicate_scalar": [valid + b"\x08\x29"],
        "wrong_wire_type": [b"\x0a\x01\x29" + valid[2:]],
    }[kind]
    r = harness.make(payloads=payloads)
    report = until(r)
    assert not report.acquisition_complete
    assert report.observation == "UNKNOWN"


def test_tampered_original_callback_bytes(harness):
    r = harness.make()
    original = r.adapter._assess

    def tamper():
        r.adapter._records[0] = replace(r.adapter._records[0], payload=harness.response(True))
        original()

    r.adapter._assess = tamper
    assert not until(r).acquisition_complete


@pytest.mark.parametrize(
    "field,value",
    [
        ("generation", 999),
        ("purpose", "snapshot"),
        ("server_version", 218),
        ("request_id", 42),
        ("tws_instance", "other"),
        ("tws_build", "other"),
        ("configuration_version", "other"),
        ("approval_id", "c" * 32),
        ("attempt_id", "c" * 32),
        ("request_sha256", "0" * 64),
        ("sdk_version", "1051"),
        ("sdk_source_sha256", "0" * 64),
        ("evidence_directory", "/tmp/other"),
    ],
)
def test_exact_scope_mutations_consume_and_reject(harness, field, value):
    r = harness.make(start=False)
    changed = replace(r.scope, **{field: value})
    with pytest.raises((ObservationError, ValueError)):
        r.adapter._start_with_approval(r.receipt, scope=changed, reserved_lease=r.lease)
    assert r.receipt._used
    with pytest.raises(ObservationError, match="reused"):
        r.adapter._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)
    assert not r.peer.frames


@pytest.mark.parametrize(
    "field,value",
    [
        ("account", "DU7654321"),
        ("client_id", 6),
        ("session", "other"),
        ("owner", "other"),
        ("lease_epoch", "other"),
    ],
)
def test_binding_mutations_rejected(harness, field, value):
    r = harness.make(start=False)
    changed = replace(r.scope, binding=replace(r.scope.binding, **{field: value}))
    with pytest.raises(ObservationError):
        r.adapter._start_with_approval(r.receipt, scope=changed, reserved_lease=r.lease)
    assert not r.peer.frames


@pytest.mark.parametrize("purpose", ["handshake_only", "snapshot"])
def test_cross_purpose_approvals_rejected(harness, purpose):
    r = harness.make(start=False)
    r.receipt._purpose = purpose
    with pytest.raises(ObservationError, match="purpose"):
        r.adapter._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)
    assert not r.peer.frames


def test_replay_and_expiry_equality(harness):
    r = harness.make(start=False)
    r.offset[0] = r.scope.expires_ns - time.monotonic_ns()
    with pytest.raises(ObservationError, match="expired"):
        r.adapter._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)
    r.offset[0] = 0
    with pytest.raises(ObservationError, match="reused"):
        r.adapter._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)
    assert not r.peer.frames


def test_approval_cannot_move_to_new_connection_generation(harness):
    r = harness.make(start=False)
    other = a.PaperConfigReadbackAdapter(harness.cfg, sdk=harness.sdk)
    with pytest.raises(ObservationError, match="owner"):
        other._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)
    assert not r.peer.frames


def test_wrong_managed_account_no_request(harness):
    r = harness.make(account="DU7654321")
    assert not until(r).acquisition_complete
    assert 308 not in [code for code, _ in r.peer.frames]


def test_missing_response_times_out_once(harness):
    r = harness.make(payloads=[])
    until(r, lambda report, r=r: r.adapter._request_sent)
    r.offset[0] += 1_000_000_001
    report = until(r)
    assert not report.acquisition_complete
    assert [code for code, _ in r.peer.frames].count(308) == 1
    with pytest.raises(ObservationError):
        r.adapter._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)


def test_partial_write_is_not_retried(harness):
    r = harness.make(payloads=[])
    original = r.peer.send
    calls = [0]

    def partial(data):
        if len(r.peer.frames) >= 2:
            calls[0] += 1
            return 0 if calls[0] > 1 else original(data[:2])
        return original(data)

    r.peer.send = partial
    report = until(r)
    assert not report.acquisition_complete
    assert calls[0] == 2
    write = r.adapter._port.connection.writes.get("reqConfigProtoBuf")
    assert write is not None and write.completed_record is None
    assert not r.peer.frames[-1][0] == 308


def test_physical_close_failure_retains_lease(harness):
    r = harness.make()
    r.peer.fail_close = True
    report = until(r)
    assert not report.acquisition_complete
    assert not report.transport_closed and not report.lease_released
    assert r.lease._fd is not None
    with pytest.raises((ObservationError, OSError, ValueError)):
        runtime_lease.LocalClientLease(harness.cfg.client_id)


def test_unresolved_worker_retains_lease(harness):
    r = harness.make()
    until(r, lambda report, r=r: r.adapter._request_sent)
    original = r.adapter._port.reader

    class Worker:
        def join(self, timeout):
            assert timeout <= 0.2
            original.join(timeout)

        def is_alive(self):
            return True

    r.adapter._port.reader = Worker()
    report = until(r)
    assert not report.acquisition_complete
    assert not report.lease_released
    r.adapter._port.reader = original


@pytest.mark.parametrize(
    "operation",
    [
        "reqAccountSummary",
        "reqPositions",
        "reqAllOpenOrders",
        "reqMktData",
        "updateConfigProtoBuf",
        "placeOrder",
        "cancelOrder",
        "disconnect",
    ],
)
def test_forbidden_operations_poison_attempt(harness, operation):
    r = harness.make(payloads=[])
    before = list(r.peer.frames)
    with pytest.raises(ObservationError):
        r.adapter._port.invoke(operation)
    assert r.peer.frames == before
    assert not until(r).acquisition_complete


def test_sdk_direct_method_and_wrong_bytes_denied(harness):
    r = harness.make(payloads=[])
    with pytest.raises(ObservationError):
        r.adapter._port._client.reqConfigProtoBuf(a._request(harness.sdk, 41))
    assert not until(r).acquisition_complete


def test_late_callback_invalidates_observation(harness):
    r = harness.make()
    assert until(r).acquisition_complete
    with pytest.raises(ObservationError):
        r.adapter.receive(r.adapter.generation, a.ce.CALLBACK, object())
    assert not r.adapter.poll().acquisition_complete


def test_restart_reconnect_configuration_change_revokes(harness):
    for change in ("generation", "session", "configuration_version"):
        r = harness.make(payloads=[])
        until(r, lambda report, r=r: r.adapter._request_sent)
        scope = r.adapter._port.scope
        if change == "session":
            scope = replace(scope, binding=replace(scope.binding, session="new-session"))
        else:
            scope = replace(scope, **{change: 999 if change == "generation" else "new-config"})
        r.adapter._port.scope = scope
        assert not until(r).acquisition_complete


def test_unsolicited_config_before_request_rejects(harness):
    r = harness.make(preloaded=harness.sdk.comm.make_msg_proto(310, harness.response()))
    assert not until(r).acquisition_complete
    assert 308 not in [code for code, _ in r.peer.frames]


def test_os_and_python_network_denial(sdk):
    with pytest.raises(PermissionError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)


def test_durable_offline_gate_and_exclusive_attempt(harness, tmp_path):
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    attempt = "c" * 32
    evidence = PrivateEvidence(root, attempt)
    r = harness.make(start=False)
    # Only use this fictional peer; release the test helper's unused lease first.
    r.lease.close()

    class Terminal:
        def read(self, prompt, *, secret, deadline_ns):
            if secret:
                return harness.cfg.account
            return prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0]

    try:
        result = a.run_config_readback_offline(
            harness.cfg,
            preflight(harness.cfg),
            harness.sdk,
            Terminal(),
            evidence,
            attempt,
            evidence_directory=root / attempt,
            binding=binding(harness.cfg, "not-authority"),
            tws_instance="fictional-instance",
            server_version=226,
            request_id=41,
            configuration_version="v1",
            approval_id="d" * 32,
            socket_factory=lambda: r.peer,
        )
    finally:
        evidence.close()
    assert result["acquisition_complete"]
    assert all(result[name] is False for name in a._FLAGS)
    assert {p.name for p in (root / attempt).iterdir()} == {
        "intent.json",
        "approval.json",
        "raw.json",
        "result.json",
    }
    for p in (root / attempt).iterdir():
        assert p.stat().st_mode & 0o777 == 0o600
    intent = json.loads((root / attempt / "intent.json").read_text())
    approval = json.loads((root / attempt / "approval.json").read_text())
    assert intent["scope_sha256"] == approval["scope_sha256"]
    assert intent["binding"]["lease_epoch"] != "not-authority"
    with pytest.raises(FileExistsError):
        PrivateEvidence(root, attempt)


def test_os_private_file_denial(sdk):
    # A fictional canary, never a credential or private Broker record.
    path = os.environ["ALPHAFORGE_DENIED_CANARY"]
    with pytest.raises(PermissionError):
        Path(path).read_bytes()


@pytest.mark.parametrize("change", ["client", "lease", "backward_clock", "utc_divergence"])
def test_live_claim_or_clock_changes_stop_attempt(harness, change):
    r = harness.make(payloads=[])
    until(r, lambda report: r.adapter._request_sent)
    if change == "client":
        r.adapter._port._client.clientId = 6
    elif change == "lease":
        r.lease.epoch = "conflicting-owner"
    elif change == "backward_clock":
        r.offset[0] = -2_000_000_000
    else:
        r.offset[0] = 400_000_000  # Still within TTL; UTC/monotonic divergence denies.
    report = until(r)
    assert not report.acquisition_complete
    assert [code for code, _ in r.peer.frames].count(308) == 1


def test_connect_budget_no_greater_than_two_seconds(harness):
    r = harness.make(start=False, timeout=5_000_000_000)
    connect = r.peer.connect

    def delayed(endpoint):
        connect(endpoint)
        r.offset[0] += 2_000_000_001

    r.peer.connect = delayed
    try:
        r.adapter._start_with_approval(r.receipt, scope=r.scope, reserved_lease=r.lease)
    except ObservationError:
        pass
    assert not until(r).acquisition_complete
    assert 308 not in [code for code, _ in r.peer.frames]
    assert r.peer.timeout <= 2


def test_partial_ingress_and_reader_failure_never_accept(harness):
    r = harness.make(payloads=[harness.response()[:-1]])
    assert not until(r).acquisition_complete
    r = harness.make(payloads=[])
    until(r, lambda report: r.adapter._request_sent)
    r.adapter._port.fail("fictional_reader_failure")
    r.peer.fail_close = True
    report = until(r)
    assert not report.acquisition_complete and not report.lease_released


def test_repeated_request_and_raw_message_gate(harness):
    r = harness.make(payloads=[])
    until(r, lambda report: r.adapter._request_sent)
    before = list(r.peer.frames)
    with pytest.raises(ObservationError):
        r.adapter._port.invoke("reqConfigProtoBuf", (a._request(harness.sdk, 41),))
    assert r.peer.frames == before
    assert not until(r).acquisition_complete
    r = harness.make(payloads=[])
    port = r.adapter._port
    port._active = "reqConfigProtoBuf"
    with pytest.raises(ObservationError):
        port._capture(308, b"\x08\x2a", True)
    port._active = None
    assert not until(r).acquisition_complete


def test_both_directions_of_cross_purpose_handoff(harness):
    from alphaforge.ibkr.handshake import PaperHandshakeOnlyAdapter
    from alphaforge.ibkr.scoped_acquisition import PaperScopedReadOnlyAdapter

    for adapter_type in (PaperHandshakeOnlyAdapter, PaperScopedReadOnlyAdapter):
        r = harness.make(start=False)
        other = adapter_type(harness.cfg, sdk=harness.sdk)
        # Even a matching generation cannot convert config scope into old authority.
        r.receipt._generation = other.generation
        with pytest.raises(ObservationError):
            other._start_with_approval(r.receipt, reserved_lease=r.lease)
        assert not r.peer.frames
        r.lease.close()
    r = harness.make(start=False)
    old = _HandshakeApproval(
        _APPROVAL_SEAL,
        config=harness.cfg,
        generation=r.adapter.generation,
        preflight=preflight(harness.cfg),
        operator_approved=True,
        activation=_controlled_activation(
            harness.cfg, lambda: r.peer, purpose="handshake_only", generation=r.adapter.generation
        ),
        issued_ns=r.scope.issued_ns,
        expires_ns=r.scope.expires_ns,
        lease_epoch=r.lease.epoch,
    )
    with pytest.raises(ObservationError, match="purpose"):
        r.adapter._start_with_approval(old, scope=r.scope, reserved_lease=r.lease)
    assert old._used and not r.peer.frames


@pytest.mark.parametrize("deny_kind", ["account", "phrase", "expired", "write_failed"])
def test_gate_failures_persist_no_success_or_socket(harness, tmp_path, deny_kind):
    root = tmp_path / "denied"
    root.mkdir(mode=0o700)
    attempt = "e" * 32
    evidence = PrivateEvidence(root, attempt)
    calls = []

    class Terminal:
        def read(self, prompt, *, secret, deadline_ns):
            if deny_kind == "expired":
                raise ObservationError("fictional_operator_timeout")
            if secret:
                return "wrong" if deny_kind == "account" else harness.cfg.account
            return (
                "DENY"
                if deny_kind == "phrase"
                else prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0]
            )

    original = evidence.write

    def write(name, value):
        if name == "approval.json" and deny_kind == "write_failed":
            raise OSError("fictional durable approval failure")
        original(name, value)

    evidence.write = write
    try:
        result = a.run_config_readback_offline(
            harness.cfg,
            preflight(harness.cfg),
            harness.sdk,
            Terminal(),
            evidence,
            attempt,
            evidence_directory=root / attempt,
            binding=binding(harness.cfg, "placeholder"),
            tws_instance="fictional-instance",
            server_version=226,
            request_id=41,
            configuration_version="v1",
            approval_id="f" * 32,
            socket_factory=lambda: calls.append("FORBIDDEN"),
        )
    finally:
        evidence.close()
    assert not result["acquisition_complete"] and result["lease_released"]
    assert all(result[name] is False for name in a._FLAGS)
    assert not calls
    assert (root / attempt / "raw.json").exists()
    assert (root / attempt / "result.json").exists()


def test_actual_pinned_sdk_native_configuration_contract(sdk):
    from ibapi.message import IN, OUT
    from ibapi.server_versions import MIN_SERVER_VER_CONFIG

    assert OUT.REQ_CONFIG == 108
    assert IN.CONFIG_RESPONSE == 110
    assert MIN_SERVER_VER_CONFIG == 219
    req = a._request(sdk, 41)
    assert req.HasField("reqId")
    assert set(req.DESCRIPTOR.fields_by_name) == {"reqId"}
    assert req.DESCRIPTOR.fields_by_name["reqId"].has_presence
    assert req.SerializeToString(deterministic=True) == b"\x08\x29"
    assert a._request_bytes(sdk, 41) == b"\x00\x00\x00\x06\x00\x00\x01\x34\x08\x29"


@pytest.mark.parametrize("kind", ["none", "oversize", "bad_time", "extended_expiry"])
def test_malformed_scope_is_bounded_consumed_and_never_sends(harness, kind):
    r = harness.make(start=False)
    changed = {
        "none": None,
        "oversize": replace(r.scope, tws_instance="x" * 10000),
        "bad_time": replace(r.scope, issued_at="invalid"),
        "extended_expiry": replace(r.scope, expires_ns=r.scope.expires_ns + 1),
    }[kind]
    with pytest.raises((ObservationError, ValueError, TypeError)):
        r.adapter._start_with_approval(r.receipt, scope=changed, reserved_lease=r.lease)
    assert r.receipt._used and not r.peer.frames


def test_wrong_generation_close_callback_cannot_complete(harness):
    r = harness.make()
    receive = r.adapter.receive

    def stale(generation, name, *args, **kwargs):
        return receive(
            generation + 1 if name == "connectionClosed" else generation, name, *args, **kwargs
        )

    r.adapter.receive = stale
    report = until(r)
    assert not report.acquisition_complete
    assert not report.native_close_seen


@pytest.fixture
def persisted_run(harness, tmp_path, monkeypatch):
    """New fictional attempts only; reopen files after the runner closes its store."""
    original_adapter = a.PaperConfigReadbackAdapter
    adapters = []
    counter = [0]

    class RecordingAdapter(original_adapter):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            adapters.append(self)

    monkeypatch.setattr(a, "PaperConfigReadbackAdapter", RecordingAdapter)

    def run(*, config=None, write_hook=None):
        config = harness.cfg if config is None else config
        counter[0] += 1
        root = tmp_path / f"evidence-{counter[0]}"
        root.mkdir(mode=0o700)
        attempt = f"{counter[0]:032x}"
        evidence = PrivateEvidence(root, attempt)
        unused = harness.make(start=False)
        unused.lease.close()
        write = evidence.write

        def hooked(name, value):
            if write_hook is not None:
                return write_hook(name, value, write, adapters[-1], root / attempt)
            return write(name, value)

        evidence.write = hooked

        class Terminal:
            def read(self, prompt, *, secret, deadline_ns):
                return (
                    config.account
                    if secret
                    else prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0]
                )

        public = error = None
        try:
            public = a.run_config_readback_offline(
                config,
                preflight(config),
                harness.sdk,
                Terminal(),
                evidence,
                attempt,
                evidence_directory=root / attempt,
                binding=binding(config, "placeholder"),
                tws_instance="fictional-instance",
                server_version=226,
                request_id=41,
                configuration_version="v1",
                approval_id="d" * 32,
                socket_factory=lambda: unused.peer,
            )
        except Exception as exc:
            error = exc
        finally:
            evidence.close()
        return SimpleNamespace(
            public=public,
            error=error,
            adapter=adapters[-1],
            directory=root / attempt,
            peer=unused.peer,
        )

    return run


@pytest.mark.parametrize("case", ["event", "bytes"])
def test_rb01_original_counterexamples_persist_fail_closed(harness, persisted_run, case):
    config = (
        replace(harness.cfg, max_events=6)
        if case == "event"
        else replace(
            harness.cfg,
            limits=Limits(record_bytes=256, total_bytes=400),
        )
    )
    code = (
        "event_bound_evidence_loss"
        if case == "event"
        else "source_bound_or_unsupported_evidence_loss"
    )
    r = persisted_run(config=config)
    assert r.error is None
    raw = json.loads((r.directory / "raw.json").read_text())
    final = json.loads((r.directory / "result.json").read_text())
    assert code in r.adapter._collector._bridge.observation().problems
    assert code in raw["bridge_problems"]
    assert code in raw["cleanup"]["problems"]
    assert final == json.loads(json.dumps(r.public))
    assert final["status"] == "INCOMPLETE" and not final["acquisition_complete"]
    assert final["native_close_seen"] is False
    assert final["transport_closed"] and final["lease_released"] and final["reader_stopped"]
    assert raw["cleanup"]["acquisition_complete"] is False
    assert all(final[name] is False for name in a._FLAGS)
    assert [code for code, _ in r.peer.frames] == ["hello", 271, 308]
    for _ in range(3):
        report = r.adapter.poll()
        isolated(report)
        assert code in report.problems
        assert report.status == "INCOMPLETE" and not report.acquisition_complete
    approval = r.adapter._approval
    with pytest.raises(ObservationError, match="reused"):
        approval._claim(
            config,
            r.adapter.generation,
            r.adapter._clock(),
            purpose=a.PURPOSE,
            purpose_scope_sha256=approval._purpose_scope_sha256,
        )


@pytest.mark.parametrize("when", ["before_close", "during_close", "missing_close"])
def test_rb01_capture_failure_cannot_be_repaired_by_physical_close(harness, when):
    r = harness.make()
    bridge = r.adapter._collector._bridge
    receive = bridge.receive

    def fail(generation, name, *args, **kwargs):
        target = a.ce.CALLBACK if when == "before_close" else "connectionClosed"
        if name == target:
            raise RuntimeError("Fictional Bridge capture failure")
        return receive(generation, name, *args, **kwargs)

    if when == "missing_close":
        r.adapter._wrapper.connectionClosed = lambda: None
    else:
        bridge.receive = fail
    report = until(r)
    assert report.status == "INCOMPLETE" and not report.acquisition_complete
    assert report.transport_closed and report.lease_released and report.reader_stopped
    # A failure while a packet is inflight also makes native-close provenance uncertain.
    assert report.native_close_seen is False
    assert [code for code, _ in r.peer.frames].count(308) == 1
    assert (
        "config_callback_rejected" in report.problems or "native_close_missing" in report.problems
    )


def test_rb01_lost_or_corrupt_retained_close_stays_terminal(harness):
    r = harness.make()
    assert until(r).acquisition_complete
    bridge = r.adapter._collector._bridge
    retained = bridge._captures[-1]
    assert retained.name == "connectionClosed"
    bridge._captures[-1] = replace(
        retained, source=b"", problem="source_bound_or_unsupported_evidence_loss"
    )
    report = r.adapter.poll()
    assert not report.acquisition_complete and not report.native_close_seen
    assert "source_bound_or_unsupported_evidence_loss" in report.problems
    bridge._captures[-1] = retained  # Restoring a capture cannot erase the terminal failure.
    for _ in range(3):
        assert r.adapter.poll().status == "INCOMPLETE"


@pytest.mark.parametrize(
    "name,after_write", [("raw.json", False), ("result.json", False), ("result.json", True)]
)
def test_rb01_persistence_failure_has_no_acknowledged_success(persisted_run, name, after_write):
    def fail(filename, value, write, adapter, directory):
        if filename == name:
            assert adapter._native_close_seen and adapter._port.closed
            if after_write:
                write(filename, value)
            raise OSError("Fictional persistence acknowledgement failure")
        return write(filename, value)

    r = persisted_run(write_hook=fail)
    assert isinstance(r.error, OSError) and r.public is None
    assert not (r.directory / "result.json").exists()
    assert (r.directory / "result.unacknowledged.json").exists() is after_write
    for _ in range(3):
        report = r.adapter.poll()
        isolated(report)
        assert not report.acquisition_complete
        assert "config_evidence_persistence_failed" in report.problems
    assert r.adapter._port.closed and r.adapter._lease._fd is None


@pytest.mark.parametrize("name", ["raw.json", "result.json"])
def test_rb01_corrupt_persisted_bytes_reject_and_quarantine(persisted_run, name):
    def corrupt(filename, value, write, adapter, directory):
        write(filename, value)
        if filename == name:
            (directory / filename).write_bytes(b"{}\n")

    r = persisted_run(write_hook=corrupt)
    assert isinstance(r.error, ObservationError) and r.public is None
    assert not (r.directory / "result.json").exists()
    assert not r.adapter.poll().acquisition_complete
    assert "config_evidence_persistence_failed" in r.adapter.poll().problems


@pytest.mark.parametrize("stage", ["raw.json", "result.json"])
def test_rb01_loss_during_result_publication_cannot_leave_success(persisted_run, stage):
    def lose(filename, value, write, adapter, directory):
        write(filename, value)
        if filename == stage:
            adapter._collector._bridge._failures.add("event_bound_evidence_loss")

    r = persisted_run(write_hook=lose)
    if stage == "raw.json":
        assert r.error is None
        final = json.loads((r.directory / "result.json").read_bytes())
        assert not final["acquisition_complete"] and final["status"] == "INCOMPLETE"
        assert "event_bound_evidence_loss" in final["problems"]
        assert final == json.loads(json.dumps(r.public))
    else:
        assert isinstance(r.error, ObservationError) and r.public is None
        assert not (r.directory / "result.json").exists()
        assert (r.directory / "result.unacknowledged.json").exists()
    assert "event_bound_evidence_loss" in r.adapter.poll().problems
    assert not r.adapter.poll().acquisition_complete


def test_rb01_normal_capacity_reopened_result_consistent(persisted_run):
    r = persisted_run()
    assert r.error is None
    final = json.loads((r.directory / "result.json").read_bytes())
    raw = json.loads((r.directory / "raw.json").read_bytes())
    assert final == json.loads(json.dumps(r.public))
    assert final == json.loads(json.dumps(r.adapter.poll().public()))
    assert final["status"] == "OBSERVED" and final["acquisition_complete"]
    assert raw["bridge_problems"] == ["unsupported_callback", "reducer:incomplete_stream"]
    close = [c for c in raw["callbacks"] if c["name"] == "connectionClosed"]
    assert len(close) == 1 and close[0]["problem"] is None and close[0]["source"]
    assert final["native_close_seen"] and final["transport_closed"] and final["lease_released"]
    assert all(final[name] is False for name in a._FLAGS)


def test_rb01_unverifiable_bridge_observation_never_keeps_close_proof(harness):
    r = harness.make()
    assert until(r).acquisition_complete

    def unavailable():
        raise RuntimeError("Fictional observation failure")

    r.adapter._collector._bridge.observation = unavailable
    for _ in range(3):
        report = r.adapter.poll()
        assert not report.acquisition_complete and not report.native_close_seen
        assert "config_bridge_observation_failed" in report.problems
        isolated(report)
