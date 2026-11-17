"""Synthetic R1-OPS-01 adversaries; run native cases under effective OS denial."""

import json
import runpy
import socket
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_ibkr_activation_gate import manifest
from test_ibkr_runtime import CONFIG
from test_ibkr_scoped_activation import data

from alphaforge.ibkr import activation_gate as handshake
from alphaforge.ibkr import config_readback_gate as r1
from alphaforge.ibkr import runtime_lease
from alphaforge.ibkr import scoped_acquisition as snapshot
from alphaforge.ibkr import wire_transport as transport
from alphaforge.ibkr.activation_io import PrivateEvidence
from alphaforge.ibkr.observations import ObservationError
from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter


@pytest.fixture
def no_network(monkeypatch):
    calls = []

    def forbidden(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("Legacy code attempted a real socket/DNS operation")

    class ForbiddenSocket(socket.socket):
        def __new__(cls, *args, **kwargs):
            return forbidden(*args, **kwargs)

    monkeypatch.setattr(socket, "socket", ForbiddenSocket)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(r1, "_socket_type", forbidden)
    yield calls
    assert calls == []


@pytest.mark.parametrize("purpose,generation", [("snapshot", None), ("handshake_only", 1)])
@pytest.mark.parametrize("factory", [None, False, "fake"])
def test_direct_legacy_activation_denies_and_consumes_attempt(
    purpose, generation, factory, no_network
):
    activation = transport._Activation(
        transport._SEAL,
        CONFIG,
        "a" * 64,
        test_factory=factory,
        purpose=purpose,
        generation=generation,
    )
    with pytest.raises(ObservationError, match="wire_activation_not_claimed"):
        activation.open_socket()
    activation.claim(CONFIG, purpose=purpose, generation=generation)
    with pytest.raises(ObservationError, match="legacy_real_activation_disabled"):
        activation.open_socket()
    assert activation._opened
    # Even substituting a valid fake factory after failure cannot revive the attempt.
    activation._factory = lambda: pytest.fail("A denied activation retried")
    with pytest.raises(ObservationError, match="wire_activation_socket_reuse"):
        activation.open_socket()
    with pytest.raises(ObservationError, match="wire_activation_scope_or_reuse"):
        activation.claim(CONFIG, purpose=purpose, generation=generation)


@pytest.mark.parametrize("purpose,generation", [("snapshot", None), ("handshake_only", 1)])
def test_controlled_factory_failure_has_no_retry_or_production_fallback(
    purpose, generation, no_network
):
    calls = []

    def failing():
        calls.append(1)
        raise OSError("Synthetic fake transport failure")

    activation = transport._controlled_activation(
        CONFIG, failing, purpose=purpose, generation=generation
    )
    activation.claim(CONFIG, purpose=purpose, generation=generation)
    with pytest.raises(OSError, match="Synthetic"):
        activation.open_socket()
    with pytest.raises(ObservationError, match="socket_reuse"):
        activation.open_socket()
    assert calls == [1]


def test_r1_default_remains_disabled_before_external_access(monkeypatch, capsys, no_network):
    assert r1._APPROVED_ISSUER is None and r1._ACCEPTED_DEPLOYMENT is None
    assert r1._RealActivation.open_socket is not transport._Activation.open_socket

    def forbidden(*args, **kwargs):
        pytest.fail("R1 default reached external input or a legacy fallback")

    for name in ("OperatorTerminal", "read_preflight", "stage_sdk", "_observe_local"):
        monkeypatch.setattr(r1, name, forbidden)
    monkeypatch.setattr(handshake, "main", forbidden)
    monkeypatch.setattr(snapshot, "main", forbidden)
    monkeypatch.setenv("ALPHAFORGE_ENABLE_REAL_CONFIG", "1")
    assert r1.main(["--enable-real", "--approved"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "BLOCKED"
    assert all(result[name] is False for name in r1._FLAGS)


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readback_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("Requires verify_ibkr_legacy_deactivation.py under OS denial")


class FictionalTerminal:
    def read(self, prompt: str, *, secret: bool, deadline_ns: int) -> str:
        return "DU1234567" if secret else prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0]

    def close(self) -> None:
        pass


@pytest.fixture
def legacy_run(sdk, request, tmp_path, monkeypatch, no_network):
    monkeypatch.setattr(runtime_lease, "LEASE_ROOT", tmp_path / "leases")
    fake = request.getfixturevalue("readback_fake_socket")
    peer = fake(200)
    attempts = []
    original = transport._Activation.open_socket

    def opening(self):
        attempts.append(self)
        return original(self)

    monkeypatch.setattr(transport._Activation, "open_socket", opening)
    monkeypatch.setattr(handshake, "OperatorTerminal", FictionalTerminal)

    @contextmanager
    def stage(path):
        yield sdk

    monkeypatch.setattr(handshake, "stage_sdk", stage)
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    yield SimpleNamespace(sdk=sdk, peer=peer, attempts=attempts, root=root)
    assert not handshake._RETAINED
    peer.close()


@pytest.mark.parametrize("profile", ["handshake", "snapshot"])
@pytest.mark.parametrize("entry", ["main", "script", "runner", "direct_gate"])
def test_all_legacy_entrypoints_deny_without_factory(
    legacy_run, profile, entry, monkeypatch, capsys
):
    run = legacy_run
    module = handshake if profile == "handshake" else snapshot
    payload = manifest() if profile == "handshake" else data()
    monkeypatch.setattr(handshake, "read_preflight", lambda path: payload)
    argv = [
        "--preflight",
        "fictional",
        "--sdk-source",
        "fictional",
        "--evidence-dir",
        str(run.root),
    ]
    if entry in {"main", "script"}:
        if entry == "main":
            assert module.main(argv) == 1
        else:
            path = (
                Path(__file__).parents[1]
                / "tools"
                / f"ibkr_{'handshake' if profile == 'handshake' else 'scoped'}_once.py"
            )
            monkeypatch.setattr(sys, "argv", [str(path), *argv])
            with pytest.raises(SystemExit) as exc:
                runpy.run_path(str(path), run_name="__main__")
            assert exc.value.code == 1
        result = json.loads(capsys.readouterr().out)
    else:
        with closing(PrivateEvidence(run.root, "a" * 32)) as evidence:
            if profile == "handshake":
                result = handshake._run_gate(
                    payload, run.sdk, FictionalTerminal(), evidence, "a" * 32
                )
            elif entry == "runner":
                result = snapshot._run_from_preflight(
                    payload, run.sdk, FictionalTerminal(), evidence, "a" * 32
                )
            else:
                cfg, preflight = snapshot._parse_scoped(payload)
                result = snapshot._run_scoped_gate(
                    cfg, preflight, run.sdk, FictionalTerminal(), evidence, "a" * 32
                )
    assert result["status"] == "INCOMPLETE"
    assert result["execution_authorized"] is False and result["financial_complete"] is False
    assert result["transport_closed"] and result["lease_released"]
    assert len(run.attempts) == 1 and run.attempts[0]._opened
    assert run.attempts[0]._factory is None
    assert run.peer.endpoint is None and run.peer.frames == []
    raw = json.loads(next(run.root.glob("*/raw.json")).read_bytes())
    assert raw["wire"] == []  # No hello, config, order, cancel or other send.
    assert r1._APPROVED_ISSUER is None and r1._ACCEPTED_DEPLOYMENT is None


@pytest.mark.parametrize("profile", ["handshake", "snapshot"])
def test_explicit_fake_factory_preserves_offline_wire_permissions(legacy_run, profile):
    run = legacy_run
    with closing(PrivateEvidence(run.root, "b" * 32)) as evidence:
        if profile == "handshake":
            result = handshake._run_gate(
                manifest(),
                run.sdk,
                FictionalTerminal(),
                evidence,
                "b" * 32,
                _test_socket_factory=lambda: run.peer,
            )
            expected = ["hello", 71]
            assert result["status"] == "OBSERVED"
        else:
            cfg, preflight = snapshot._parse_scoped(data())
            result = snapshot.run_scoped_offline(
                cfg,
                preflight,
                run.sdk,
                FictionalTerminal(),
                evidence,
                "b" * 32,
                socket_factory=lambda: run.peer,
            )
            expected = ["hello", 71, 62, 63, 61, 64, 16]
            assert result["status"] == "SCOPED_SNAPSHOT_COMPLETE"
    assert [code for code, _ in run.peer.frames] == expected
    assert result["execution_authorized"] is False and result["financial_complete"] is False
    assert result["transport_closed"] and result["lease_released"]
    assert len(run.attempts) == 1


def test_direct_wire_adapter_cannot_bypass_gate(legacy_run):
    run = legacy_run
    adapter = PaperReadOnlyWireAdapter(CONFIG, sdk=run.sdk)
    activation = transport._Activation(transport._SEAL, CONFIG, "a" * 64, test_factory=None)
    try:
        adapter._start_with_activation(activation)
        assert adapter.poll().status == "INCOMPLETE"
        assert adapter.poll().finished
        assert adapter._port.trace.records == []
        with pytest.raises(ObservationError, match="wire_activation_required"):
            adapter._start_with_activation(activation)
    finally:
        adapter.close()
    assert len(run.attempts) == 1
    assert run.peer.endpoint is None and run.peer.frames == []
