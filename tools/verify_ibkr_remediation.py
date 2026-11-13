"""Official 1052.1 adversaries for the H1/H2 audit counterexamples. Fake I/O only."""

import argparse
import json
import socket
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import current_thread, main_thread
from types import SimpleNamespace
from unittest.mock import patch


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", type=Path, required=True)
    parser.add_argument("--reproduce-rejected", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "src"), str(root / "tools")]

    def deny(event, arguments):
        if event.startswith("socket."):
            raise PermissionError("Offline remediation verifier denies sockets")

    sys.addaudithook(deny)
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr import runtime_lease, scoped_acquisition, wire_transport
    from alphaforge.ibkr.activation_gate import _RETAINED
    from alphaforge.ibkr.activation_io import PrivateEvidence
    from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
    from alphaforge.ibkr.handshake import _APPROVAL_SEAL, _HandshakeApproval
    from alphaforge.ibkr.observations import ObservationError
    from alphaforge.ibkr.scoped_acquisition import (
        OPERATION,
        PaperScopedReadOnlyAdapter,
        _parse_scoped,
        _run_from_preflight,
    )
    from alphaforge.ibkr.sdk_source import stage_sdk
    from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter
    from alphaforge.ibkr.wire_transport import _controlled_activation

    with tempfile.TemporaryDirectory(prefix="alphaforge-remediation-sdk-", dir="/tmp") as tmp:
        runtime_lease.LEASE_ROOT = Path(tmp) / "leases"
        with stage_sdk(args.sdk_source) as sdk:
            config = CollectorConfig(
                PaperEndpoint("127.0.0.1", 7497, "paper_tws"), "DU1234567", 5, 41, (5,)
            )

            def preflight_data(**changes):
                data = {
                    "operation": OPERATION,
                    "host": "127.0.0.1",
                    "port": 7497,
                    "profile": "paper_tws",
                    "account": config.account,
                    "client_id": 5,
                    "timeout_ns": 1_000_000_000,
                    "observed_at_utc": datetime.now(UTC).isoformat(),
                    "tws_build": "Synthetic TWS build",
                    "paper_session": "OPERATOR_ATTESTED",
                    "readonly_api": "OPERATOR_ATTESTED",
                    "automatic_binding_disabled": True,
                    "client_id_checked": True,
                    "summary_req_id": 41,
                    "order_client_ids": [5],
                    "required_summary": [["NetLiquidation", "USD"]],
                }
                return json.dumps(data | changes).encode()

            class Terminal:
                def __init__(self, account=config.account, phrase=None):
                    self.account, self.phrase = account, phrase

                def read(self, prompt, *, secret, deadline_ns):
                    if secret:
                        return self.account
                    return (
                        self.phrase
                        if self.phrase is not None
                        else (prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0])
                    )

            class Evidence:
                def __init__(self, fail=None):
                    self.names, self.fail = [], fail

                def write(self, name, value):
                    if name == self.fail:
                        raise OSError("Synthetic evidence failure")
                    self.names.append(name)

            class RemediationSDK(unittest.TestCase):
                def make(self, peer):
                    adapter = PaperReadOnlyWireAdapter(config, sdk=sdk)
                    peer.adapter = adapter
                    self.addCleanup(adapter.close)
                    adapter._start_with_activation(_controlled_activation(config, lambda: peer))
                    return adapter

                def until(self, adapter):
                    end = time.monotonic() + 2
                    while time.monotonic() < end:
                        report = adapter.pump()
                        if report.finished:
                            return report
                        time.sleep(0.001)
                    self.fail("Fake acquisition failed to finish")

                def test_h1_classic_position_with_trailing_fields(self):
                    def reply(peer, code):
                        data = peer.default_reply(code)
                        if code == 61:
                            size = int.from_bytes(data[:4], "big")
                            return (
                                peer.framed(data[4 : 4 + size] + b"UNEXPECTED\0") + data[4 + size :]
                            )
                        return data

                    adapter = self.make(FakeSocket(reply=reply))
                    report = self.until(adapter)
                    self.assertEqual(
                        report.status, "COMPLETE" if args.reproduce_rejected else "INCOMPLETE"
                    )
                    self.assertTrue(
                        any(b"UNEXPECTED\0" in r.data for r in adapter._port.trace.records)
                    )
                    if not args.reproduce_rejected:
                        self.assertNotIn(
                            "reqAllOpenOrders", [d.operation for d in report.dispatches]
                        )

                def test_h2_ingress_between_write_begin_and_completion(self):
                    class EarlyPeer(FakeSocket):
                        early = False

                        def default_reply(self, code):
                            if code == 62:
                                self.early = True
                            return super().default_reply(code)

                        def recv(self, size):
                            with self.condition:
                                while self.early and current_thread() is not main_thread():
                                    self.condition.wait(timeout=0.01)
                                return super().recv(size)

                        def send(self, data):
                            n = super().send(data)
                            if self.early:
                                # Reentrant fake transport models an acquired response
                                # before the final send returns. The native SDK decoder
                                # still owns subsequent callback dispatch from the queue.
                                port = self.adapter._port
                                for _ in range(2):
                                    framed = port.connection.recvMsg()
                                    port.queue.put(framed[4:])
                                with self.condition:
                                    self.early = False
                                    self.condition.notify_all()
                            return n

                    peer = EarlyPeer()
                    adapter = self.make(peer)
                    report = self.until(adapter)
                    records = adapter._port.trace.records
                    begin = next(
                        r.sequence
                        for r in records
                        if r.operation == "reqAccountSummary" and r.direction == "write_begin"
                    )
                    complete = next(
                        r.sequence
                        for r in records
                        if r.operation == "reqAccountSummary" and r.direction == "outbound"
                    )
                    early = [
                        r
                        for r in records
                        if r.direction == "inbound" and begin < r.sequence < complete
                    ]
                    self.assertTrue(early)
                    self.assertEqual(
                        report.status, "COMPLETE" if args.reproduce_rejected else "INCOMPLETE"
                    )
                    if not args.reproduce_rejected:
                        self.assertIn("callback_without_acquired_request_window", report.problems)
                        self.assertNotIn("reqPositions", [d.operation for d in report.dispatches])

                @unittest.skipIf(args.reproduce_rejected, "Post-remediation regression")
                def test_all_supported_classic_shapes_reject_extra_and_missing_fields(self):
                    for target in (9, 15, 63, 64, 61, 62, 5, 3, 53, 4):
                        for mutation in ("extra", "missing"):

                            def reply(peer, code, target=target, mutation=mutation):
                                data = peer.default_reply(code)
                                if code == 16:
                                    data = (
                                        peer.open_order()
                                        + peer.classic(
                                            3, 12, "Submitted", "0", "3", 0, 998877, 0, 0, 5, "", 0
                                        )
                                        + peer.classic(53, 1)
                                    )
                                if code == 71 and target == 4:
                                    data += peer.classic(4, 2, -1, 2104, "Synthetic", "")
                                result = bytearray()
                                while data:
                                    size = int.from_bytes(data[:4], "big")
                                    body, data = data[4 : 4 + size], data[4 + size :]
                                    if int(body.split(b"\0", 1)[0]) == target:
                                        body = (
                                            body + b"TRAILING\0"
                                            if mutation == "extra"
                                            else body.rsplit(b"\0", 2)[0] + b"\0"
                                        )
                                    result.extend(peer.framed(body))
                                return bytes(result)

                            with self.subTest(target=target, mutation=mutation):
                                adapter = self.make(FakeSocket(reply=reply))
                                report = self.until(adapter)
                                self.assertEqual(report.status, "INCOMPLETE")
                                self.assertIsNone(report.initial_snapshot)

                @unittest.skipIf(args.reproduce_rejected, "Post-remediation regression")
                def test_post_approval_scope_client_and_message_escalation_is_latched(self):
                    for change in ("request", "client", "message_id"):
                        cfg, preflight = _parse_scoped(preflight_data())
                        adapter = PaperScopedReadOnlyAdapter(cfg, sdk=sdk)
                        peer = FakeSocket(reply=lambda peer, code: b"")
                        lease = runtime_lease.LocalClientLease(cfg.client_id)
                        issued = time.monotonic_ns()
                        approval = _HandshakeApproval(
                            _APPROVAL_SEAL,
                            config=cfg,
                            generation=adapter.generation,
                            preflight=preflight,
                            operator_approved=True,
                            activation=_controlled_activation(
                                cfg, lambda peer=peer: peer, generation=adapter.generation
                            ),
                            issued_ns=issued,
                            expires_ns=issued + cfg.limits.timeout_ns,
                            lease_epoch=lease.epoch,
                            purpose="snapshot",
                        )
                        try:
                            adapter._start_with_approval(approval, reserved_lease=lease)
                            port = adapter._port
                            with self.assertRaises(ObservationError):
                                if change == "request":
                                    port.config = replace(cfg, summary_req_id=42)
                                    port.invoke("reqAccountSummary", (42, "All", "NetLiquidation"))
                                elif change == "client":
                                    port._client.clientId = 9
                                    port.invoke("reqAccountSummary", (41, "All", "NetLiquidation"))
                                else:
                                    port._active = "reqAccountSummary"
                                    port._client.sendMsg(3, "Forbidden synthetic packet")
                            self.assertTrue(port.violated)
                            self.assertEqual([c for c, _ in peer.frames], ["hello", 71])
                        finally:
                            adapter.close()
                            lease.close()

                @unittest.skipIf(args.reproduce_rejected, "Post-remediation regression")
                def test_production_issuer_with_real_activation_and_fake_socket_constructor(self):
                    folder = Path(tmp) / "private"
                    folder.mkdir(mode=0o700)
                    evidence = PrivateEvidence(folder, "a" * 32)
                    self.addCleanup(evidence.close)
                    calls = []
                    peer = FakeSocket()

                    def constructor(family, kind):
                        self.assertEqual((family, kind), (socket.AF_INET, socket.SOCK_STREAM))
                        self.assertTrue((folder / ("a" * 32) / "intent.json").exists())
                        self.assertTrue((folder / ("a" * 32) / "approval.json").exists())
                        calls.append("constructed")
                        return peer

                    proxy = SimpleNamespace(
                        socket=constructor, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM
                    )
                    with patch.object(wire_transport, "socket", proxy):
                        result = _run_from_preflight(
                            preflight_data(), sdk, Terminal(), evidence, "a" * 32
                        )
                    self.assertEqual(calls, ["constructed"])
                    self.assertEqual(result["status"], "SCOPED_SNAPSHOT_COMPLETE")
                    self.assertEqual(result["evidence_kind"], "unverified_wire")
                    self.assertTrue(result["transport_closed"] and result["lease_released"])
                    self.assertFalse(result["financial_complete"] or result["execution_authorized"])
                    self.assertEqual(result["paper_identity"], "UNKNOWN")
                    self.assertNotIn(config.account, json.dumps(result))
                    for path in (folder / ("a" * 32)).iterdir():
                        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                    self.assertEqual(
                        [code for code, _ in peer.frames], ["hello", 71, 62, 63, 61, 64, 16]
                    )

                @unittest.skipIf(args.reproduce_rejected, "Post-remediation regression")
                def test_preflight_scope_and_confirmation_bypasses_never_create_socket(self):
                    for changes in (
                        {"operation": "ibkr_paper_handshake_only"},
                        {"client_id": 0},
                        {"account": "U1234567"},
                        {"port": 7496},
                        {"readonly_api": "UNKNOWN"},
                        {"required_summary": [["Unapproved", "USD"]]},
                        {"required_summary": [["NetLiquidation", "USD"]] * 9},
                        {"order_client_ids": list(range(9))},
                        {"approved": True},
                        {"timeout_ns": 10_000_000_001},
                        {"observed_at_utc": (datetime.now(UTC) - timedelta(minutes=6)).isoformat()},
                    ):
                        with self.assertRaises(ObservationError):
                            _run_from_preflight(
                                preflight_data(**changes), sdk, Terminal(), Evidence(), "b" * 32
                            )
                    for terminal in (
                        Terminal(account="DU7654321"),
                        Terminal(phrase="OBSERVED"),
                        Terminal(phrase="MATCH"),
                        Terminal(phrase="APPROVE ONE PAPER HANDSHAKE"),
                    ):
                        with self.assertRaises(ObservationError):
                            _run_from_preflight(
                                preflight_data(), sdk, terminal, Evidence(), "c" * 32
                            )
                    self.assertFalse(_RETAINED)

                @unittest.skipIf(args.reproduce_rejected, "Post-remediation regression")
                def test_expired_fresh_terminal_approval_never_creates_socket(self):
                    clock = [100]
                    evidence = Evidence()

                    class SlowTerminal(Terminal):
                        def read(self, prompt, *, secret, deadline_ns):
                            result = super().read(prompt, secret=secret, deadline_ns=deadline_ns)
                            if not secret:
                                clock[0] += 120_000_000_000
                            return result

                    with patch.object(scoped_acquisition, "monotonic_ns", lambda: clock[0]):
                        with self.assertRaises(ObservationError):
                            _run_from_preflight(
                                preflight_data(), sdk, SlowTerminal(), evidence, "f" * 32
                            )
                    self.assertEqual(evidence.names, ["intent.json"])

                @unittest.skipIf(args.reproduce_rejected, "Post-remediation regression")
                def test_production_evidence_failure_and_failed_physical_close(self):
                    for failure in (
                        "intent.json",
                        "approval.json",
                        "raw.json",
                        "result.json",
                        None,
                    ):
                        peer, calls = FakeSocket(), []
                        evidence = Evidence(failure)
                        peer.fail_close = failure is None

                        def constructor(*args, evidence=evidence, calls=calls, peer=peer):
                            self.assertIn("approval.json", evidence.names)
                            calls.append(1)
                            return peer

                        proxy = SimpleNamespace(
                            socket=constructor,
                            AF_INET=socket.AF_INET,
                            SOCK_STREAM=socket.SOCK_STREAM,
                        )
                        with patch.object(wire_transport, "socket", proxy):
                            if failure is None:
                                result = _run_from_preflight(
                                    preflight_data(), sdk, Terminal(), evidence, "d" * 32
                                )
                                self.assertEqual(result["status"], "INCOMPLETE")
                                self.assertFalse(
                                    result["transport_closed"] or result["lease_released"]
                                )
                                self.assertEqual(len(_RETAINED), 1)
                                with self.assertRaises(ObservationError):
                                    _run_from_preflight(
                                        preflight_data(), sdk, Terminal(), Evidence(), "e" * 32
                                    )
                                retained = _RETAINED.pop()
                                peer.fail_close = False
                                retained._port.close()
                                retained._lease.close()
                            else:
                                with self.assertRaises(OSError):
                                    _run_from_preflight(
                                        preflight_data(), sdk, Terminal(), evidence, "d" * 32
                                    )
                        if failure in {"intent.json", "approval.json"}:
                            self.assertEqual(calls, [])
                        else:
                            self.assertTrue(peer.closed)

            result = unittest.TextTestRunner(verbosity=2).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(RemediationSDK)
            )
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
