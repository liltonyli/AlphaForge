"""Full synthetic cash acquisition with pinned official SDK and denied sockets."""

import importlib
import json
import socket

import pytest

import alphaforge.ibkr.cash_readonly as cash
from alphaforge.ibkr.activation_io import OperatorTerminal, PrivateEvidence
from alphaforge.ibkr.paper_buy_financial import TAGS

ACCOUNT = "DU0000001"  # Fictional test identity, never a real account.


@pytest.fixture
def sdk(request):
    try:
        return request.getfixturevalue("pinned_readiness_sdk")
    except pytest.FixtureLookupError:
        pytest.skip("requires pinned SDK verifier with network denial")


def frame(sdk, name, code, **fields):
    cls = getattr(importlib.import_module("ibapi.protobuf." + name + "_pb2"), name)
    return sdk.comm.make_msg_proto(code, cls(**fields).SerializeToString())


def summary(sdk, mode):
    tags = [t for t in TAGS if mode != "missing" or t != "SettledCash"]
    if mode == "duplicate":
        tags += ["SettledCash"]
    values = b"".join(
        frame(
            sdk,
            "AccountSummary",
            263,
            reqId=9999 if mode == "request" else 9001,
            account="DU0000002" if mode == "cash_account" else ACCOUNT,
            tag=t,
            value="-1" if mode == "negative" else "1234.50",
            currency="EUR" if mode == "currency" else "USD",
        )
        for t in tags
    )
    if mode != "no_end":
        values += frame(sdk, "AccountSummaryEnd", 264, reqId=9001)
    return values


@pytest.fixture
def run(sdk, request, tmp_path, monkeypatch):
    import alphaforge.ibkr.runtime_lease as leases

    monkeypatch.setattr(leases, "LEASE_ROOT", tmp_path / "leases")
    monkeypatch.setattr(cash, "SUMMARY_SECONDS", 0.1)
    fake_type = request.getfixturevalue("readiness_fake_socket")
    attempts = []

    def perform(
        mode="complete",
        mutate=None,
        *,
        account_updates=False,
        updates_reply=None,
        deployment_sha256="b" * 64,
    ):
        directory = tmp_path / str(len(attempts))
        directory.mkdir(mode=0o700)
        evidence = PrivateEvidence(directory, "a" * 32)
        config = cash.CashConfig(ACCOUNT, 70001, account_updates=account_updates)
        observed = {}
        original_init = cash._CashBoundary.__init__

        def initialize(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            observed["boundary"] = self
            if mode == "construction":
                raise ValueError("synthetic constructor failure before transport")

        monkeypatch.setattr(cash._CashBoundary, "__init__", initialize)

        def reply(peer, code):
            if code == 271:
                return frame(sdk, "NextValidId", 209, orderId=300) + frame(
                    sdk,
                    "ManagedAccounts",
                    215,
                    accountsList="U0000001" if mode == "identity" else ACCOUNT,
                )
            if code == 206:
                return updates_reply(peer, observed)
            if code == 262:
                if mode == "lease":
                    observed["boundary"].lease.epoch = "changed"
                if mode == "generation":
                    observed["boundary"].generation = "changed"
                if mode == "partial_write":
                    peer.short = 0
                if mode == "disconnect":
                    peer.close()
                    return b""
                if mode == "truncated":
                    return summary(sdk, mode)[:-2]
                if mode == "out_of_scope":
                    return frame(sdk, "PositionEnd", 262)
                if mode in {"info", "error"}:
                    return frame(
                        sdk,
                        "ErrorMessage",
                        204,
                        id=-1,
                        errorCode=2104 if mode == "info" else 999,
                        errorMsg="synthetic-private-error",
                    ) + summary(sdk, mode)
                return summary(sdk, mode)
            if code == 263:
                if mode == "late_half":
                    return b"\0\0\0\x20partial"
                if mode == "reader":
                    observed["reader_alive"] = observed["boundary"].reader.is_alive
                    observed["boundary"].reader.is_alive = lambda: True
                if mode == "cancel_failure":
                    raise OSError("synthetic private cancel failure")
                if mode == "late":
                    return summary(sdk, mode)
                return b""
            raise AssertionError(f"forbidden outgoing message {code}")

        peer = fake_type(
            version=226,
            reply=reply,
            fragment=7 if mode == "fragment" else 4096,
            short=7 if mode == "fragment" else 65536,
        )
        if mode == "preloaded":
            peer.preloaded = summary(sdk, mode)
        peer.fail_close = mode == "close_failure"
        original_close = peer.close
        close_calls = 0

        def close():
            nonlocal close_calls
            close_calls += 1
            if mode == "close_once" and close_calls == 1:
                raise OSError("synthetic first close failure")
            return original_close()

        peer.close = close
        attempts.append(peer)
        opened = []

        def open_socket(self):
            self.check()
            assert not self.opened
            self.opened = True
            opened.append(True)
            return peer

        monkeypatch.setattr(cash._CashActivation, "open_socket", open_socket)
        terminal = OperatorTerminal.__new__(OperatorTerminal)

        def read(self, prompt, **kwargs):
            assert kwargs["secret"] is True
            if mode == "denied":
                return "NO"
            if mode == "consent_timeout":
                raise ValueError("operator_approval_expired")
            if mode == "consent_interrupt":
                raise KeyboardInterrupt()
            return prompt.split("Type exactly and press Enter: ")[1].strip()

        monkeypatch.setattr(OperatorTerminal, "read", read)

        def check_source():
            boundary = observed.get("boundary")
            if (
                boundary
                and mode == "source"
                and boundary._active in {"reqAccountSummary", "reqAccountUpdates"}
            ):
                raise ValueError("synthetic source mismatch")

        original_send = peer.send
        send_count = 0

        def send(data):
            nonlocal send_count
            boundary = observed.get("boundary")
            target = "cancelAccountSummary" if mode == "partial_cancel" else "reqAccountSummary"
            if mode in {"partial_summary", "partial_cancel"} and boundary._active == target:
                send_count += 1
                if send_count > 1:
                    raise OSError("synthetic partial write failure")
                peer.short = 7
            return original_send(data)

        peer.send = send
        original_pump = cash._pump

        def pump(boundary, capture):
            if (
                mode == "acquisition_interrupt"
                and {"reqAccountSummary", "reqAccountUpdates"} & boundary._invoked
            ):
                raise KeyboardInterrupt()
            return original_pump(boundary, capture)

        monkeypatch.setattr(cash, "_pump", pump)
        real_clock = cash.monotonic_ns

        def clock():
            boundary = observed.get("boundary")
            shifted = mode == "clock" and boundary and boundary._active == "reqAccountSummary"
            return real_clock() + (31_000_000_000 if shifted else 0)

        monkeypatch.setattr(cash, "monotonic_ns", clock)
        if mutate:
            mutate(observed, peer)
        try:
            result = cash.run_once(
                config,
                sdk,
                evidence=evidence,
                terminal=terminal,
                source_sha256="a" * 64,
                deployment_sha256=deployment_sha256,
                source_check=check_source,
            )
            saved = json.loads((directory / ("a" * 32) / "result.json").read_text())
            assert result == saved
            raw_path = directory / ("a" * 32) / "raw.json"
            if raw_path.exists():
                raw = json.loads(raw_path.read_text())
                assert cash.digest(raw) == result["raw_sha256"]
                assert raw["wire"]
                observed["raw"] = raw
            if "boundary" in observed:
                observed["lease_released"] = observed["boundary"].lease._fd is None
            return result, peer, opened, observed
        finally:
            evidence.close()
            # Test-only cleanup after deliberately injected failures.
            if "boundary" in observed:
                boundary = observed["boundary"]
                peer.fail_close = False
                peer.close()
                if boundary.reader:
                    if "reader_alive" in observed:
                        boundary.reader.is_alive = observed["reader_alive"]
                    boundary.reader.join(timeout=1)
                boundary.lease.close()
            monkeypatch.setattr(cash._CashBoundary, "__init__", original_init)
            monkeypatch.setattr(cash, "_pump", original_pump)
            monkeypatch.setattr(cash, "monotonic_ns", real_clock)

    return perform


def test_socket_denial_is_real(sdk):
    with pytest.raises(PermissionError):
        socket.socket()


@pytest.mark.parametrize(
    "mode",
    [
        "complete",
        "fragment",
        "info",
        "missing",
        "duplicate",
        "currency",
        "negative",
        "request",
        "cash_account",
        "late",
    ],
)
def test_complete_acquisition_and_offline_cash_projection(run, mode):
    result, peer, opened, _ = run(mode)
    assert result["status"] == "DIAGNOSTIC_READY", result
    assert result["collection"] == "COMPLETED"
    assert result["cleanup_complete"] and result["cancel_write_completed"]
    assert result["receipt_freshness"] == "CURRENT_RECEIPT_ONLY"
    assert result["fields"] == (
        "OBSERVED_ONLY" if mode in {"complete", "fragment", "info"} else "INCOMPLETE_OR_CONFLICT"
    )
    assert opened == [True]
    assert [code for code, _ in peer.frames] == ["hello", 271, 262, 263]
    from ibapi.protobuf.AccountSummaryRequest_pb2 import AccountSummaryRequest
    from ibapi.protobuf.CancelAccountSummary_pb2 import CancelAccountSummary

    request = AccountSummaryRequest.FromString(peer.frames[2][1])
    cancel = CancelAccountSummary.FromString(peer.frames[3][1])
    assert request.reqId == cancel.reqId == 9001
    assert request.group == "All" and request.tags == ",".join(TAGS)
    assert not result["execution_authorized"] and not result["funding_admitted"]
    if mode == "missing":
        assert result["diagnostic"]["missing_tags"] == ["SettledCash"]
    assert result["upstream_cause"] == "UPSTREAM_INDETERMINATE"


@pytest.mark.parametrize("mode", ["denied", "consent_timeout", "consent_interrupt"])
def test_fresh_consent_failure_never_constructs_transport(run, mode):
    result, peer, opened, observed = run(mode)
    assert result["status"] == "NOT_COMPLETED"
    assert not opened and not peer.frames and not observed
    assert not result["cleanup_complete"] and not result["cancel_write_completed"]


@pytest.mark.parametrize(
    "mode",
    [
        "identity",
        "lease",
        "generation",
        "source",
        "partial_write",
        "disconnect",
        "truncated",
        "out_of_scope",
        "error",
        "preloaded",
        "cancel_failure",
        "close_failure",
        "no_end",
        "late_half",
        "reader",
        "partial_summary",
        "partial_cancel",
        "clock",
        "acquisition_interrupt",
        "close_once",
    ],
)
def test_faults_preserve_evidence_and_never_reconnect(run, mode):
    result, peer, opened, _ = run(mode)
    assert result["status"] == "NOT_COMPLETED", result
    assert opened == [True]
    assert result["problems"]
    assert not result["execution_authorized"]
    assert all(code in {"hello", 271, 262, 263} for code, _ in peer.frames)
    assert sum(code == 262 for code, _ in peer.frames) <= 1
    assert sum(code == 263 for code, _ in peer.frames) <= 1
    assert "synthetic private" not in json.dumps(result)


def test_boundary_rejects_other_requests_even_after_success(run):
    result, _, _, observed = run()
    boundary = observed["boundary"]
    assert result["status"] == "DIAGNOSTIC_READY"
    for operation in (
        "placeOrder",
        "reqPositions",
        "reqAllOpenOrders",
        "reqMktData",
        "reqAccountUpdates",
        "reqAccountSummary",
    ):
        with pytest.raises(ValueError):
            boundary.invoke(operation)


@pytest.mark.parametrize(
    "mode",
    [
        "complete",
        "missing",
        "explicit_sdk",
        "denied",
        "timeout",
        "interrupt",
        "account_interrupt",
        "source",
        "dependency",
        "alias",
        "updates_complete",
        "updates_denied",
    ],
)
def test_actual_launcher_in_new_isolated_process(sdk, tmp_path, mode):
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    # The SDK verifier has integrity-staged these exact official sources. The
    # subprocess restages from the original manifest-pinned installation.
    sdk_source = Path.home() / "Applications/TWS API 1052.01/source/pythonclient"
    child = subprocess.run(
        [
            sys.executable,
            "-I",
            str(root / "tests/ibkr_cash_cli_harness.py"),
            "--sdk-source",
            str(sdk_source),
            "--sandbox-root",
            str(tmp_path),
            "--mode",
            mode,
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    expected = 0 if mode in {"complete", "missing", "explicit_sdk", "updates_complete"} else 1
    assert child.returncode == expected, child.stderr
    assert "Traceback" not in child.stderr, child.stderr
    assert ACCOUNT not in child.stdout and "1234.50" not in child.stdout
    if child.stdout:
        data = json.loads(child.stdout)
        assert data["execution_authorized"] is False
        if mode in {"complete", "missing", "explicit_sdk", "updates_complete"}:
            assert data["socket_fenced"] and data["reader_joined"] and data["native_close_seen"]
            assert data["residual_ingress"]["queued_packets"] == 0
            assert data["residual_ingress"]["waiting_packets"] == 0
            assert data["residual_ingress"]["buffered_bytes"] == 0


@pytest.mark.parametrize("mode", ["close_failure", "close_once", "reader", "late_half"])
def test_unproven_transport_retains_lease(run, mode):
    result, _, _, observed = run(mode)
    assert not result["transport_fenced"] and not result["cleanup_complete"]
    assert not observed["lease_released"]


def test_cancel_failure_cannot_report_complete_cleanup(run):
    result, _, _, _ = run("cancel_failure")
    assert not result["cancel_write_completed"]
    assert not result["cleanup_complete"]


def test_constructor_failure_has_no_transport_to_abandon(run):
    result, peer, opened, observed = run("construction")
    assert result["status"] == "NOT_COMPLETED"
    assert not peer.frames and not opened
    assert observed["boundary"].connection is None
    assert observed["lease_released"]


def test_pending_queue_after_close_is_never_clean(run, monkeypatch):
    from alphaforge.ibkr.wire_transport import Packet

    close = cash._CashBoundary.close

    def leave_pending(self):
        close(self)
        self.queue._packets.append(Packet(b"synthetic-only", 1, 1))

    monkeypatch.setattr(cash._CashBoundary, "close", leave_pending)
    result, _, _, observed = run()
    assert not result["cleanup_complete"] and not result["transport_fenced"]
    assert not observed["lease_released"]
    assert result["status"] == "NOT_COMPLETED"


@pytest.mark.parametrize(
    "forbidden",
    [
        "placeOrder",
        "reqAutoOpenOrders",
        "reqPositions",
        "reqAllOpenOrders",
        "reqAccountUpdates",
        "reqMktData",
        "reqExecutions",
        "reqManagedAccts",
    ],
)
def test_sdk_methods_are_denied_while_connection_is_open(run, monkeypatch, forbidden):
    invoke = cash._CashBoundary.invoke
    denied = []

    def inject(self, operation, args=()):
        if operation == "reqAccountSummary":
            assert self.connection.isConnected()
            with pytest.raises(ValueError):
                getattr(self._client, forbidden)()
            denied.append(True)
        return invoke(self, operation, args)

    monkeypatch.setattr(cash._CashBoundary, "invoke", inject)
    result, peer, opened, _ = run()
    assert denied == [True] and opened == [True]
    assert result["status"] == "NOT_COMPLETED"
    assert [code for code, _ in peer.frames] == ["hello", 271]
