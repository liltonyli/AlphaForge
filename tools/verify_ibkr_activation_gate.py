"""Offline gate verification with the production SDK provisioner and fake peer.

Run with -I inside the documented network/credential-denied macOS sandbox.
No real Socket, DNS, credential or TWS access is permitted by this process.
"""

import argparse
import hashlib
import json
import os
import socket
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path


def deny_socket(event, args):
    if event.startswith("socket."):
        raise PermissionError("Offline activation gate verifier forbids real sockets")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    args = parser.parse_args()
    sys.addaudithook(deny_socket)
    sys.path[:0] = [
        str(Path(__file__).resolve().parents[1] / "src"),
        str(Path(__file__).resolve().parent),
    ]
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr import activation_gate as gate
    from alphaforge.ibkr import runtime_lease
    from alphaforge.ibkr.activation_io import PrivateEvidence
    from alphaforge.ibkr.observations import ObservationError
    from alphaforge.ibkr.sdk_source import stage_sdk

    with tempfile.TemporaryDirectory(prefix="alphaforge-gate-checks-", dir="/tmp") as temporary:
        root = Path(temporary).resolve()
        runtime_lease.LEASE_ROOT = root / "leases"

        def manifest(**changes):
            return json.dumps(
                {
                    **dict(
                        operation=gate.OPERATION,
                        host="127.0.0.1",
                        port=7497,
                        profile="paper_tws",
                        account="DU1234567",
                        client_id=5,
                        timeout_ns=100_000_000,
                        observed_at_utc=datetime.now(UTC).isoformat(),
                        tws_build="Synthetic TWS build",
                        paper_session="OPERATOR_ATTESTED",
                        readonly_api="OPERATOR_ATTESTED",
                        automatic_binding_disabled=True,
                        client_id_checked=True,
                    ),
                    **changes,
                }
            ).encode()

        class Console:
            def __init__(self, answer="approve", pin="DU1234567"):
                self.answer, self.pin = answer, pin
                self.prompts, self.phrases = [], []

            def read(self, prompt, *, secret, deadline_ns):
                self.prompts.append(prompt)
                # Lease must be held even while awaiting operator approval.
                try:
                    runtime_lease.LocalClientLease(5)
                except ValueError:
                    pass
                else:
                    raise AssertionError("clientId was not reserved before approval")
                if secret:
                    return self.pin
                phrase = prompt.split("Type exactly:\n")[1].split("\n>")[0]
                self.phrases.append(phrase)
                return phrase if self.answer == "approve" else self.answer

        with stage_sdk(args.sdk_source) as sdk:

            class GateSDK(unittest.TestCase):
                def run_gate(self, peer=None, console=None, data=None):
                    peer, console = peer or FakeSocket(), console or Console()
                    attempt = os.urandom(16).hex()
                    evidence = PrivateEvidence(root, attempt)
                    self.addCleanup(evidence.close)
                    result = gate._run_gate(
                        data or manifest(),
                        sdk,
                        console,
                        evidence,
                        attempt,
                        _test_socket_factory=lambda: peer,
                    )
                    self.assertTrue(all(code in {"hello", 71, 271} for code, _ in peer.frames))
                    return result, peer, root / attempt, console

                def test_verified_production_provisioner_and_socket_denial(self):
                    self.assertEqual(sdk.client.__module__, "ibapi.client")
                    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                        with self.assertRaises(PermissionError):
                            socket.socket(family, socket.SOCK_STREAM)

                def test_valid_gate_private_evidence_and_no_queries(self):
                    result, peer, directory, console = self.run_gate()
                    self.assertEqual(result["status"], "OBSERVED", result)
                    self.assertEqual(result["account_match"], "MATCH")
                    self.assertEqual(result["connect_attempts"], 1)
                    self.assertTrue(result["transport_closed"] and result["lease_released"])
                    self.assertEqual(result["paper_identity"], "UNKNOWN")
                    self.assertEqual(result["readonly_api"], "UNKNOWN")
                    self.assertFalse(result["financial_complete"] or result["execution_authorized"])
                    self.assertNotIn("DU1234567", json.dumps(result) + repr(console.prompts))
                    raw = json.loads((directory / "raw.json").read_bytes())
                    self.assertIn(b"DU1234567".hex(), json.dumps(raw))
                    self.assertEqual((directory / "raw.json").stat().st_mode & 0o777, 0o600)
                    intent = json.loads((directory / "intent.json").read_bytes())
                    approval = json.loads((directory / "approval.json").read_bytes())
                    self.assertEqual(intent["lease_epoch"], result["lease_epoch"])
                    self.assertEqual(approval["generation"], result["generation"])
                    self.assertEqual(
                        approval["scope_sha256"],
                        hashlib.sha256(json.dumps(intent, sort_keys=True).encode()).hexdigest(),
                    )
                    self.assertEqual(len(peer.frames), 2)

                def test_dur_pin_retained_without_permission_elevation(self):
                    pin = "DUR1234567"  # Fictional account number, never a username.
                    result, peer, directory, console = self.run_gate(
                        FakeSocket(account=pin), Console(pin=pin), manifest(account=pin)
                    )
                    self.assertEqual(result["status"], "OBSERVED", result)
                    self.assertEqual(result["account_match"], "MATCH")
                    self.assertEqual(result["paper_identity"], "UNKNOWN")
                    self.assertEqual(result["readonly_api"], "UNKNOWN")
                    self.assertFalse(result["financial_complete"] or result["execution_authorized"])
                    self.assertEqual(result["connect_attempts"], 1)
                    self.assertTrue(result["transport_closed"] and result["lease_released"])
                    self.assertEqual([code for code, _ in peer.frames], ["hello", 71])
                    self.assertNotIn(pin, json.dumps(result) + repr(console.prompts))
                    self.assertEqual(
                        json.loads((directory / "intent.json").read_bytes())["config"]["account"],
                        pin,
                    )
                    self.assertIn(pin.encode().hex(), (directory / "raw.json").read_text())

                def test_dur_pin_rejects_foreign_native_and_operator_identity(self):
                    for pin, foreign in (
                        ("DU1234567", "DUR1234567"),
                        ("DUR1234567", "DU1234567"),
                        ("DUR1234567", "DUR7654321"),
                        ("DUR1234567", "U1234567"),
                        ("DUR1234567", "DURusername"),
                        ("DUR1234567", "DUR1234567 "),
                        ("DUR1234567", "DUR1234567,DU1234567"),
                    ):
                        with self.subTest(pin=pin, foreign=foreign):
                            peer = FakeSocket(account=pin)
                            with self.assertRaisesRegex(
                                ObservationError, "operator_account_mismatch"
                            ):
                                self.run_gate(peer, Console(pin=foreign), manifest(account=pin))
                            self.assertIsNone(peer.endpoint)
                            self.assertEqual(peer.frames, [])
                            result, _, directory, _ = self.run_gate(
                                FakeSocket(account=foreign), Console(pin=pin), manifest(account=pin)
                            )
                            self.assertEqual(result["status"], "INCOMPLETE")
                            self.assertEqual(result["account_match"], "MISMATCH")
                            self.assertTrue(result["transport_closed"] and result["lease_released"])
                            self.assertFalse(result["execution_authorized"])
                            self.assertIn(
                                foreign.encode().hex(), (directory / "raw.json").read_text()
                            )

                def test_missing_boolean_or_replayed_human_approval_does_not_connect(self):
                    result, _, _, old = self.run_gate()
                    self.assertEqual(result["status"], "OBSERVED")
                    for answer in ("", "yes", True, old.phrases[0]):
                        peer = FakeSocket()
                        with self.assertRaises(ObservationError):
                            self.run_gate(peer, Console(answer=answer))
                        self.assertIsNone(peer.endpoint)

                def test_expired_human_response_does_not_connect(self):
                    original_clock = gate.monotonic_ns

                    class Expired(Console):
                        def read(self, prompt, **kwargs):
                            result = super().read(prompt, **kwargs)
                            if not kwargs["secret"]:
                                gate.monotonic_ns = lambda: kwargs["deadline_ns"] + 1
                            return result

                    peer = FakeSocket()
                    try:
                        with self.assertRaisesRegex(ObservationError, "operator_approval_expired"):
                            self.run_gate(peer, Expired())
                    finally:
                        gate.monotonic_ns = original_clock
                    self.assertIsNone(peer.endpoint)

                def test_forbidden_methods_during_actual_gate_cannot_dispatch(self):
                    original = gate.PaperHandshakeOnlyAdapter
                    reference = []

                    def construct(*args, **kwargs):
                        adapter = original(*args, **kwargs)
                        reference.append(adapter)
                        return adapter

                    try:
                        gate.PaperHandshakeOnlyAdapter = construct
                        for name in (
                            "reqAccountSummary",
                            "reqPositions",
                            "reqAllOpenOrders",
                            "reqConfigProtoBuf",
                            "reqMktData",
                            "placeOrder",
                            "cancelOrder",
                            "reqAutoOpenOrders",
                        ):

                            def reply(peer, code, name=name):
                                with self.assertRaises(ObservationError):
                                    getattr(reference[-1]._port._client, name)(None)
                                return peer.default_reply(code)

                            result, peer, _, _ = self.run_gate(FakeSocket(reply=reply))
                            self.assertEqual(result["status"], "INCOMPLETE")
                            self.assertEqual([code for code, _ in peer.frames], ["hello", 71])
                    finally:
                        gate.PaperHandshakeOnlyAdapter = original

                def test_wrong_operator_pin_wrong_native_and_additional_accounts(self):
                    with self.assertRaises(ObservationError):
                        self.run_gate(console=Console(pin="DU7654321"))
                    for account in ("DU7654321", "U1234567", "DU1234567,DU7654321"):
                        result, _, directory, _ = self.run_gate(FakeSocket(account=account))
                        self.assertEqual(result["status"], "INCOMPLETE")
                        self.assertEqual(result["account_match"], "MISMATCH")
                        self.assertTrue((directory / "raw.json").exists())

                def test_wrong_endpoint_and_client_conflict(self):
                    for changes in ({"host": "192.0.2.1"}, {"port": 7496}, {"client_id": 0}):
                        peer = FakeSocket()
                        with self.assertRaises(ObservationError):
                            self.run_gate(peer, data=manifest(**changes))
                        self.assertIsNone(peer.endpoint)
                    lease = runtime_lease.LocalClientLease(5)
                    try:
                        with self.assertRaises(ValueError):
                            self.run_gate()
                    finally:
                        lease.close()

                def test_protobuf_bootstrap_through_operator_gate_stays_read_only(self):
                    from ibapi.protobuf.ErrorMessage_pb2 import ErrorMessage
                    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
                    from ibapi.protobuf.NextValidId_pb2 import NextValidId

                    def reply(peer, code):
                        self.assertEqual(code, 271)
                        return b"".join(
                            sdk.comm.make_msg_proto(message_id, message.SerializeToString())
                            for message_id, message in (
                                (209, NextValidId(orderId=300)),
                                (
                                    204,
                                    ErrorMessage(
                                        id=-1,
                                        errorTime=1,
                                        errorCode=2104,
                                        errorMsg="Synthetic ready",
                                    ),
                                ),
                                (
                                    204,
                                    ErrorMessage(
                                        id=-1,
                                        errorTime=2,
                                        errorCode=2106,
                                        errorMsg="Synthetic ready",
                                    ),
                                ),
                                (215, ManagedAccounts(accountsList="DUR1234567")),
                            )
                        )

                    result, peer, directory, _ = self.run_gate(
                        FakeSocket(226, reply=reply, fragment=4096),
                        Console(pin="DUR1234567"),
                        manifest(account="DUR1234567"),
                    )
                    self.assertEqual(result["status"], "OBSERVED", result)
                    self.assertEqual(result["callback_count"], 10)
                    self.assertEqual(result["account_match"], "MATCH")
                    self.assertEqual(result["problems"], ())
                    self.assertEqual([code for code, _ in peer.frames], ["hello", 271])
                    self.assertTrue(result["transport_closed"] and result["lease_released"])
                    self.assertEqual(result["paper_identity"], "UNKNOWN")
                    self.assertEqual(result["readonly_api"], "UNKNOWN")
                    self.assertFalse(result["financial_complete"] or result["execution_authorized"])
                    raw = json.loads((directory / "raw.json").read_bytes())
                    self.assertEqual(raw["callbacks"][-1]["name"], "connectionClosed")

                def test_protobuf_next_id_alone_cannot_complete_handshake(self):
                    from ibapi.protobuf.NextValidId_pb2 import NextValidId

                    def reply(peer, code):
                        return sdk.comm.make_msg_proto(
                            209, NextValidId(orderId=300).SerializeToString()
                        )

                    result, peer, directory, _ = self.run_gate(FakeSocket(226, reply=reply))
                    self.assertEqual(result["status"], "INCOMPLETE")
                    self.assertEqual([code for code, _ in peer.frames], ["hello", 271])
                    self.assertIn("nextValidIdProtoBuf", (directory / "raw.json").read_text())

                def test_timeout_incomplete_disconnect_and_no_reconnect(self):
                    result, peer, _, _ = self.run_gate(FakeSocket(reply=lambda peer, code: b""))
                    self.assertEqual(result["status"], "INCOMPLETE")
                    self.assertEqual(result["connect_attempts"], 1)
                    self.assertTrue(peer.closed)

                    class Disconnect(FakeSocket):
                        def default_reply(self, code):
                            self.close()
                            return b""

                    result, peer, _, _ = self.run_gate(Disconnect())
                    self.assertEqual(result["status"], "INCOMPLETE")
                    self.assertTrue(peer.closed)

                def test_close_failure_persists_raw_evidence_and_retains_lease(self):
                    peer = FakeSocket()
                    peer.fail_close = True
                    try:
                        result, _, directory, _ = self.run_gate(peer)
                        self.assertEqual(result["status"], "INCOMPLETE")
                        self.assertFalse(result["lease_released"] or result["transport_closed"])
                        self.assertTrue((directory / "raw.json").exists())
                        self.assertEqual(len(gate._RETAINED), 1)
                        with self.assertRaises(ValueError):
                            runtime_lease.LocalClientLease(5)
                        with self.assertRaises(ObservationError):
                            self.run_gate()
                    finally:
                        peer.fail_close = False
                        for adapter in gate._RETAINED:
                            adapter._port.close()
                            adapter._lease.close()
                        gate._RETAINED.clear()

            result = unittest.TextTestRunner(verbosity=2).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(GateSDK)
            )
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
