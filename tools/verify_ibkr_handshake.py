"""Official-SDK assertions, invoked by verify_ibkr_wire.py --handshake-only.

Reuses its verified source staging, scrubbed environment, Python socket audit
denial and documented OS network/credential denial. Every identity is fictional.
"""

import hashlib
import json
import socket
import sys
import time
import unittest
from dataclasses import asdict
from datetime import UTC, datetime

from verify_ibkr_wire import FakeSocket


class CountedPeer(FakeSocket):
    """Independent call counts, compared with the adapter's acquisition trace."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connect_calls = self.close_calls = 0

    def connect(self, endpoint):
        self.connect_calls += 1
        super().connect(endpoint)

    def close(self):
        self.close_calls += 1
        super().close()


def check_handshake(sdk, config) -> int:
    import google.protobuf
    import ibapi
    from ibapi.protobuf.ConfigResponse_pb2 import ConfigResponse
    from ibapi.protobuf.ErrorMessage_pb2 import ErrorMessage
    from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
    from ibapi.protobuf.NextValidId_pb2 import NextValidId
    from ibapi.server_versions import MIN_SERVER_VER_CONFIG

    from alphaforge.ibkr import runtime_lease
    from alphaforge.ibkr.handshake import (
        OperatorPreflight,
        PaperHandshakeOnlyAdapter,
        _controlled_handshake_approval,
    )
    from alphaforge.ibkr.observations import ObservationError, replay
    from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter
    from alphaforge.ibkr.wire_transport import _controlled_activation, _scope

    class HandshakeSDK(unittest.TestCase):
        def make(self, peer=None, *, start=True, clock=None):
            peer = peer or FakeSocket()
            adapter = PaperHandshakeOnlyAdapter(
                config, sdk=sdk, **({"clock": clock} if clock else {})
            )
            self.addCleanup(adapter.close)
            evidence = OperatorPreflight(
                _scope(config),
                hashlib.sha256(b"Synthetic operator evidence").hexdigest(),
                datetime.now(UTC),
                "Synthetic TWS build",
                "OPERATOR_ATTESTED",
                "OPERATOR_ATTESTED",
                True,
                True,
                True,
            )
            approval = _controlled_handshake_approval(
                adapter,
                evidence,
                operator_approved=True,
                socket_factory=lambda: peer,
            )
            if start:
                adapter._start_with_approval(approval)
            return adapter, peer, approval

        def until(self, adapter, predicate=lambda report: report.wire.finished):
            end = time.monotonic() + 2
            while time.monotonic() < end:
                report = adapter.pump()
                if predicate(report):
                    return report
                time.sleep(0.001)
            self.fail(f"Handshake did not reach expected state: {adapter.poll()}")

        def test_verified_runtime_and_socket_denial(self):
            self.assertEqual(sys.version_info[:3], (3, 12, 16))
            self.assertEqual(ibapi.__version__, "1052.1")
            self.assertEqual(google.protobuf.__version__, "7.36.2")
            for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                with self.assertRaises(PermissionError):
                    socket.socket(family, socket.SOCK_STREAM)

        def test_native_progression_is_handshake_only_and_never_financial_complete(self):
            adapter, peer, approval = self.make(CountedPeer(), clock=lambda: 100)
            report = self.until(adapter)
            self.assertEqual(report.status, "OBSERVED", report)
            self.assertEqual([code for code, _ in peer.frames], ["hello", 71])
            self.assertEqual(report.connect_attempts, 1)
            self.assertEqual(report.connect_attempts, peer.connect_calls)
            self.assertEqual(report.connect_returns, 1)
            self.assertEqual(report.close_attempts, report.close_confirmations)
            self.assertEqual(report.close_attempts, peer.close_calls)
            self.assertGreaterEqual(report.close_confirmations, 1)
            self.assertEqual(report.close_failures, 0)
            self.assertTrue(
                report.transport_closed and report.lease_released and report.native_close_seen
            )
            self.assertEqual(report.lease_epoch, approval._epoch)
            self.assertEqual(report.wire.status, "INCOMPLETE")
            self.assertEqual(report.snapshot_status, "INCOMPLETE")
            self.assertIsNone(report.wire.initial_snapshot)
            self.assertEqual(report.paper_identity, "UNKNOWN")
            self.assertEqual(report.readonly_api, "UNKNOWN")
            self.assertFalse(
                report.execution_authorized
                or report.wire.paper_verified
                or report.wire.readonly_verified
            )
            self.assertEqual(
                [d.operation for d in report.wire.dispatches], ["startApi", "disconnect"]
            )
            self.assertEqual(
                [r.operation for r in report.wire.current.requests], ["connect", "disconnect"]
            )
            raw = adapter._collector._bridge.observation()
            self.assertEqual(
                [c.name for c in raw.captures],
                ["connectAck", "nextValidId", "managedAccounts", "connectionClosed"],
            )
            self.assertTrue(replay(raw.policy, raw.events[:-1], complete=False).managed)
            with self.assertRaises(ObservationError, msg="Handshake cannot be a full snapshot"):
                replay(raw.policy, raw.events[:-1])
            self.assertNotIn(config.account, repr(report) + json.dumps(asdict(report)))

        def test_actual_negotiated_raw_id_and_protobuf_start_api_encoding(self):
            for version in (200, 201, 213, 226):
                with self.subTest(version=version):
                    adapter, peer, _ = self.make(FakeSocket(version))
                    report = self.until(adapter)
                    self.assertEqual(report.status, "OBSERVED", report)
                    self.assertEqual(report.wire.server_version, version)
                    self.assertEqual(
                        [code for code, _ in peer.frames], ["hello", 271 if version >= 213 else 71]
                    )
                    self.assertEqual(
                        adapter._port.frames[0].encoding,
                        "protobuf" if version >= 213 else "classic",
                    )

        def test_managed_accounts_before_next_id_and_duplicate_next_id(self):
            def reply(peer, code):
                return (
                    peer.classic(15, 1, config.account) + peer.classic(9, 1, 300)
                    if code == 71
                    else b""
                )

            adapter, peer, _ = self.make(FakeSocket(reply=reply))
            self.assertEqual(self.until(adapter).status, "OBSERVED")
            self.assertEqual(len(peer.frames), 2)

            def duplicate(peer, code):
                return peer.classic(9, 1, 300) + peer.default_reply(code)

            adapter, _, _ = self.make(FakeSocket(reply=duplicate))
            self.assertEqual(self.until(adapter).status, "OBSERVED")

        def test_wrong_live_additional_and_empty_accounts(self):
            for account in ("DU7654321", "U1234567", "DU1234567,DU7654321", ""):
                with self.subTest(account=account):
                    adapter, peer, _ = self.make(FakeSocket(account=account))
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertTrue(peer.closed and report.lease_released)
                    self.assertEqual([code for code, _ in peer.frames], ["hello", 71])

        def test_invalid_and_missing_next_id(self):
            for invalid in (-1, "not-an-int", "missing"):
                clock = [100]

                def reply(peer, code, invalid=invalid):
                    return (
                        b"" if invalid == "missing" else peer.classic(9, 1, invalid)
                    ) + peer.classic(15, 1, config.account)

                adapter, peer, _ = self.make(FakeSocket(reply=reply), clock=lambda c=clock: c[0])
                self.until(adapter, lambda r: r.wire.finished or r.wire.current.capture_count >= 2)
                if invalid == "missing":
                    clock[0] += config.limits.timeout_ns
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                self.assertEqual(len(peer.frames), 2)

        def test_supported_protobuf_pair_alone_cannot_complete_handshake(self):
            for code, message, callback in (
                (209, NextValidId(orderId=300), "nextValidIdProtoBuf"),
                (215, ManagedAccounts(accountsList=config.account), "managedAccountsProtoBuf"),
                (
                    204,
                    ErrorMessage(id=-1, errorTime=1, errorCode=2104, errorMsg="Synthetic"),
                    "errorProtoBuf",
                ),
            ):

                def reply(peer, operation, code=code, message=message):
                    return sdk.comm.make_msg_proto(
                        code, message.SerializeToString(deterministic=True)
                    )

                clock = [100]
                adapter, peer, _ = self.make(
                    FakeSocket(226, reply=reply), clock=lambda c=clock: c[0]
                )
                self.until(adapter, lambda r: r.wire.current.capture_count >= 3)
                self.assertEqual(adapter.poll().status, "PENDING")
                clock[0] += config.limits.timeout_ns
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                captures = adapter._collector._bridge.observation().captures
                self.assertIn(callback, [capture.name for capture in captures])
                self.assertTrue(
                    any(message.SerializeToString().hex().encode() in c.source for c in captures)
                )
                self.assertEqual([item[0] for item in peer.frames], ["hello", 271])

        def test_unsolicited_supported_and_unknown_callbacks_do_not_authorize_queries(self):
            for wire in (
                FakeSocket().classic(63, 1, 41, config.account, "NetLiquidation", "2000", "USD"),
                FakeSocket().classic(6, 2, "NetLiquidation", "2000", "USD", config.account),
            ):
                adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code, wire=wire: wire))
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                self.assertTrue(
                    any(
                        config.account.encode() in c.source
                        for c in adapter._collector._bridge.observation().captures
                    )
                )
                self.assertEqual(len(peer.frames), 2)

        def test_all_application_queries_and_order_methods_denied(self):
            operations = (
                "reqAccountSummary",
                "reqPositions",
                "reqAllOpenOrders",
                "reqMktData",
                "reqConfigProtoBuf",
                "updateConfigProtoBuf",
                "reqOpenOrders",
                "reqAutoOpenOrders",
                "reqGlobalCancel",
                "placeOrder",
                "cancelOrder",
                "calculateImpliedVolatility",
                "connect",
                "run",
            )
            for name in operations:
                adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
                with self.assertRaises(ObservationError):
                    getattr(adapter._port._client, name)(None)
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                self.assertEqual(len(peer.frames), 2)

        def test_coordinator_operation_and_byte_gate_independently_deny_query(self):
            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            with self.assertRaises(ObservationError):
                adapter._call("reqPositions")
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertEqual(len(peer.frames), 2)
            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            with self.assertRaises(ObservationError):
                adapter._port.invoke("reqPositions")
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertEqual(len(peer.frames), 2)
            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            adapter._port._active = "reqPositions"
            with self.assertRaises(ObservationError):
                adapter._port._client.sendMsg(61, "1\0")
            adapter._port._active = None
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertEqual(len(peer.frames), 2)

        def test_generation_and_old_approval_cannot_rebind(self):
            first, _, approval = self.make(start=False)
            second, _, _ = self.make(start=False)
            with self.assertRaises(ObservationError):
                second._start_with_approval(approval)
            self.assertIsNone(second._lease)
            with self.assertRaises(ObservationError):
                first._start_with_approval(approval)
            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            adapter.receive(adapter.generation + 1, "managedAccounts", config.account)
            self.assertEqual(adapter.poll().status, "INCOMPLETE")
            self.assertTrue(peer.closed)

        def test_handshake_capability_cannot_activate_full_snapshot_adapter(self):
            first, peer, approval = self.make(start=False)
            full = PaperReadOnlyWireAdapter(config, sdk=sdk)
            self.addCleanup(full.close)
            with self.assertRaises(ObservationError):
                full._start_with_activation(approval._activation)
            self.assertEqual(peer.frames, [])
            first._start_with_approval(approval)
            self.assertEqual(self.until(first).status, "OBSERVED")
            self.assertEqual(len(peer.frames), 2)

        def test_lease_contention_and_epoch_binding(self):
            adapter, _, approval = self.make(FakeSocket(reply=lambda peer, code: b""))
            self.assertEqual(approval._epoch, adapter._lease.epoch)
            second, peer, receipt = self.make(start=False)
            with self.assertRaises(ValueError):
                second._start_with_approval(receipt)
            self.assertEqual(peer.frames, [])
            self.assertTrue(receipt._used)
            adapter.close()
            with self.assertRaises(ObservationError):
                second._start_with_approval(receipt)

        def test_stale_lease_epoch_cannot_produce_observed_handshake(self):
            adapter, peer, approval = self.make(FakeSocket(reply=lambda peer, code: b""))
            approval._epoch = "synthetic-stale-epoch"
            peer.push(peer.classic(9, 1, 300) + peer.classic(15, 1, config.account))
            report = self.until(adapter)
            self.assertEqual(report.status, "INCOMPLETE")
            self.assertIn("handshake_approval_invalid", report.wire.problems)
            self.assertTrue(peer.closed)
            self.assertEqual(len(peer.frames), 2)

        def test_whatif_and_second_start_cannot_transmit(self):
            from ibapi.contract import Contract
            from ibapi.order import Order

            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            order = Order()
            order.whatIf = True
            with self.assertRaises(ObservationError):
                adapter._port._client.placeOrder(12, Contract(), order)
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertEqual(len(peer.frames), 2)
            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            with self.assertRaises(ObservationError):
                adapter._port.invoke("startApi")
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertEqual(len(peer.frames), 2)

        def test_failed_connect_attempt_and_close_evidence(self):
            class FailingPeer(CountedPeer):
                def connect(self, endpoint):
                    super().connect(endpoint)
                    raise OSError("Synthetic connection refused")

            adapter, peer, _ = self.make(FailingPeer())
            report = adapter.poll()
            self.assertEqual(report.status, "INCOMPLETE")
            self.assertEqual(report.connect_attempts, peer.connect_calls)
            self.assertEqual(report.connect_attempts, 1)
            self.assertEqual(report.connect_returns, 0)
            self.assertEqual(report.close_attempts, peer.close_calls)
            self.assertEqual(report.close_attempts, report.close_confirmations)
            self.assertTrue(peer.closed and report.lease_released)
            self.assertEqual(peer.frames, [])

        def test_failed_physical_close_retains_lease_and_records_failure(self):
            adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
            peer.fail_close = True
            with self.assertRaises(ObservationError):
                adapter.close()
            report = adapter.poll()
            self.assertEqual(report.status, "INCOMPLETE")
            self.assertFalse(report.transport_closed or report.lease_released)
            self.assertGreaterEqual(report.close_failures, 1)
            with self.assertRaises(ValueError):
                runtime_lease.LocalClientLease(config.client_id)
            peer.fail_close = False
            adapter._port.close()  # Controlled-test cleanup, no new connection.
            adapter._lease.close()

        def test_lifecycle_clock_failure_cannot_prevent_physical_fence(self):
            clock = [100]
            adapter, peer, _ = self.make(
                FakeSocket(reply=lambda peer, code: b""), clock=lambda: clock[0]
            )
            clock[0] = -1
            adapter.close()
            self.assertTrue(peer.closed)
            clock[0] = 100
            report = adapter.poll()
            self.assertEqual(report.status, "INCOMPLETE")
            self.assertIn("wire_lifecycle_evidence_failed", report.wire.problems)
            self.assertTrue(report.lease_released)

        def test_timeout_peer_disconnect_truncation_and_bad_version(self):
            clock = [100]
            adapter, peer, _ = self.make(
                FakeSocket(reply=lambda peer, code: b""), clock=lambda: clock[0]
            )
            clock[0] += config.limits.timeout_ns
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertTrue(peer.closed)
            for version in (99, 227):
                adapter, peer, _ = self.make(FakeSocket(version))
                self.assertEqual(adapter.poll().status, "INCOMPLETE")
                self.assertTrue(peer.closed)
                self.assertEqual([item[0] for item in peer.frames], ["hello"])

            class Truncated(FakeSocket):
                def recv(self, size):
                    if not self.inbound:
                        return b""
                    result = bytes(self.inbound[:-1])
                    self.inbound.clear()
                    return result

            adapter, peer, _ = self.make(Truncated())
            self.assertEqual(adapter.poll().status, "INCOMPLETE")
            self.assertTrue(peer.closed)

            class Disconnected(FakeSocket):
                def default_reply(self, code):
                    self.close()
                    return b""

            adapter, peer, _ = self.make(Disconnected())
            self.assertEqual(self.until(adapter).status, "INCOMPLETE")
            self.assertTrue(peer.closed)

        def test_single_use_no_reconnect_and_late_evidence_invalidates(self):
            adapter, peer, approval = self.make(clock=lambda: 100)
            original = self.until(adapter)
            self.assertEqual(original.status, "OBSERVED")
            with self.assertRaises(ObservationError):
                adapter._start_with_approval(approval)
            with self.assertRaises(ObservationError):
                adapter._start_with_activation(_controlled_activation(config, FakeSocket))
            adapter.receive(adapter.generation, "managedAccounts", "DU7654321")
            report = adapter.poll()
            self.assertEqual(report.status, "INCOMPLETE")
            self.assertEqual(report.handshake_evidence_sha256, original.handshake_evidence_sha256)
            self.assertEqual(report.connect_attempts, 1)
            self.assertEqual(len(peer.frames), 2)

        def test_config_presence_never_upgrades_verification_or_issues_query(self):
            self.assertEqual(MIN_SERVER_VER_CONFIG, 219)
            for value in (None, False, True):
                message = ConfigResponse(reqId=42)
                message.api.settings.SetInParent()
                if value is not None:
                    message.api.settings.readOnlyApi = value
                self.assertEqual(message.api.settings.HasField("readOnlyApi"), value is not None)
                adapter, peer, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
                adapter.receive(adapter.generation, "configResponseProtoBuf", message)
                report = adapter.poll()
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertEqual(report.readonly_api, "UNKNOWN")
                self.assertEqual(report.paper_identity, "UNKNOWN")
                self.assertEqual(len(peer.frames), 2)

    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(HandshakeSDK)
    )
    return 0 if result.wasSuccessful() else 1
