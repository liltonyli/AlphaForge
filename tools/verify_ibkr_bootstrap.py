"""Official 1052.1 bootstrap compatibility assertions against controlled fake I/O.

Run with -I in the documented OS network/credential-denied sandbox. All account
numbers, messages and approvals here are fictional; private broker files are
never read or used as fixtures. No real socket/server or launcher is activated.
"""

import argparse
import socket
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", type=Path, required=True)
    args = parser.parse_args()

    def deny(event, arguments):
        if event.startswith("socket."):
            raise PermissionError("Offline bootstrap verifier forbids real sockets")

    sys.addaudithook(deny)
    sys.path[:0] = [
        str(Path(__file__).resolve().parents[1] / "src"),
        str(Path(__file__).resolve().parent),
    ]
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr import observations as obs
    from alphaforge.ibkr import runtime_lease
    from alphaforge.ibkr.activation_gate import _account_match
    from alphaforge.ibkr.callback_bridge import Limits, _decode
    from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
    from alphaforge.ibkr.handshake import (
        OperatorPreflight,
        PaperHandshakeOnlyAdapter,
        _controlled_handshake_approval,
    )
    from alphaforge.ibkr.sdk_source import stage_sdk
    from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter
    from alphaforge.ibkr.wire_transport import _scope

    with tempfile.TemporaryDirectory(prefix="alphaforge-bootstrap-checks-", dir="/tmp") as tmp:
        runtime_lease.LEASE_ROOT = Path(tmp) / "leases"
        with stage_sdk(args.sdk_source) as sdk:
            import google.protobuf
            import ibapi
            from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
            from ibapi.protobuf.ErrorMessage_pb2 import ErrorMessage
            from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
            from ibapi.protobuf.NextValidId_pb2 import NextValidId

            config = CollectorConfig(
                PaperEndpoint("127.0.0.1", 7497, "paper_tws"),
                "DUR1234567",
                5,
                41,
                (5,),
                limits=Limits(timeout_ns=1_000_000_000),
            )

            def messages(account=config.account):
                return [
                    (209, NextValidId(orderId=300)),
                    (215, ManagedAccounts(accountsList=account)),
                    (
                        204,
                        ErrorMessage(
                            id=-1, errorTime=1, errorCode=2104, errorMsg="Synthetic ready"
                        ),
                    ),
                    (
                        204,
                        ErrorMessage(
                            id=-1, errorTime=2, errorCode=2106, errorMsg="Synthetic ready"
                        ),
                    ),
                ]

            def encode(items):
                return b"".join(
                    sdk.comm.make_msg_proto(code, message.SerializeToString())
                    for code, message in items
                )

            class BootstrapSDK(unittest.TestCase):
                def make(self, items=None, *, cfg=config, hook=None, suffix=b"", fail_close=False):
                    items = messages(cfg.account) if items is None else items
                    payload = encode(items) + suffix
                    clock = [100]
                    peer = FakeSocket(
                        226,
                        reply=lambda peer, code: payload if code == 271 else None,
                        fragment=4096,
                    )
                    peer.fail_close = fail_close
                    adapter = PaperHandshakeOnlyAdapter(cfg, sdk=sdk, clock=lambda: clock[0])
                    if hook:
                        receive = adapter.receive
                        adapter.receive = lambda generation, name, *a, **k: hook(
                            receive, generation, name, a, k
                        )
                    evidence = OperatorPreflight(
                        _scope(cfg),
                        "a" * 64,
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
                    adapter._start_with_approval(approval)

                    def cleanup():
                        peer.fail_close = False
                        if adapter._port and not adapter._port.closed:
                            adapter._port.close()
                        adapter.close()
                        if adapter._lease:
                            adapter._lease.close()

                    self.addCleanup(cleanup)
                    # Deterministic acquisition barrier for this scripted batch;
                    # production has no sleep/quiet-period acceptance guarantee.
                    until = time.monotonic() + 1
                    while time.monotonic() < until:
                        count = adapter._port.queue.residual()["queued_packets"]
                        if count >= min(len(items), 64) or adapter._port.violated:
                            break
                        time.sleep(0.001)
                    self.assertTrue(count >= min(len(items), 64) or adapter._port.violated)
                    return adapter, peer, clock, approval

                def finish(self, adapter):
                    end = time.monotonic() + 1
                    while time.monotonic() < end:
                        report = adapter.pump()
                        if report.wire.finished:
                            self.assertEqual(
                                [c for c, _ in adapter._port.connection._socket.frames],
                                ["hello", 271],
                            )
                            return report
                        time.sleep(0.001)
                    self.fail("Synthetic handshake did not finish within test bound")

                def rejected(self, adapter, problem=None):
                    report = self.finish(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertFalse(report.execution_authorized)
                    if problem:
                        all_problems = set(report.wire.problems) | set(report.wire.current.problems)
                        self.assertIn(problem, all_problems)
                    return report

                def test_verified_environment_and_no_real_socket(self):
                    self.assertEqual(sys.version_info[:3], (3, 12, 16))
                    self.assertEqual(ibapi.__version__, "1052.1")
                    self.assertEqual(google.protobuf.__version__, "7.36.2")
                    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                        with self.assertRaises(PermissionError):
                            socket.socket(family, socket.SOCK_STREAM)

                def test_native_dual_bootstrap_and_all_queued_notices_complete(self):
                    for pin in ("DU1234567", "DUR1234567"):
                        for order in ((0, 1, 2, 3), (0, 2, 3, 1), (1, 0, 2, 3)):
                            with self.subTest(pin=pin, order=order):
                                items = messages(pin)
                                adapter, peer, _, _ = self.make(
                                    [items[i] for i in order], cfg=replace(config, account=pin)
                                )
                                report = self.finish(adapter)
                                self.assertEqual(
                                    report.status,
                                    "OBSERVED",
                                    (report.wire.problems, report.wire.current.problems),
                                )
                                self.assertEqual(report.wire.problems, ())
                                self.assertEqual(_account_match(adapter), "MATCH")
                                self.assertTrue(report.transport_closed and report.lease_released)
                                self.assertEqual(report.close_attempts, report.close_confirmations)
                                self.assertEqual(report.close_failures, 0)
                                self.assertEqual(report.paper_identity, "UNKNOWN")
                                self.assertEqual(report.readonly_api, "UNKNOWN")
                                self.assertFalse(report.execution_authorized)
                                self.assertEqual(report.snapshot_status, "INCOMPLETE")
                                raw = adapter._collector._bridge.observation()
                                self.assertEqual(len(raw.captures), 10)
                                self.assertEqual([c.name for c in raw.captures[:1]], ["connectAck"])
                                self.assertEqual(raw.captures[-1].name, "connectionClosed")
                                self.assertEqual(
                                    len(raw.events), 5
                                )  # One event per semantic callback.
                                self.assertEqual(
                                    len(obs.replay(raw.policy, raw.events, complete=False).errors),
                                    2,
                                )
                                self.assertFalse(adapter._port.queue.pending())
                                self.assertFalse(adapter._port.connection.has_buffered_bytes)
                                for offset in range(1, 9, 2):
                                    proto, classic = raw.captures[offset : offset + 2]
                                    self.assertEqual(proto.packet_id, classic.packet_id)
                                    self.assertEqual(proto.message_id, classic.message_id)
                                    self.assertLess(classic.sequence, raw.captures[-1].sequence)

                def test_pair_conflicts_cannot_be_normalized(self):
                    for target, value in (
                        ("nextValidId", 301),
                        ("managedAccounts", "DU7654321"),
                        ("error", 0),
                    ):

                        def hook(
                            receive, generation, name, args, kwargs, target=target, value=value
                        ):
                            if name == target:
                                args = (value, *args[1:])
                            receive(generation, name, *args, **kwargs)

                        adapter, _, _, _ = self.make(hook=hook)
                        self.rejected(adapter, "bootstrap_representation_conflict")

                def test_foreign_additional_and_malformed_accounts(self):
                    for pin in ("DU1234567", "DUR1234567"):
                        for account in (
                            "U1234567",
                            "DU7654321",
                            "DUR7654321",
                            "DURusername",
                            pin + ",DU7654321",
                            pin + " ",
                        ):
                            adapter, _, _, _ = self.make(
                                messages(account), cfg=replace(config, account=pin)
                            )
                            self.rejected(adapter)
                            self.assertEqual(_account_match(adapter), "MISMATCH")

                def test_same_digits_other_prefix_is_foreign(self):
                    for pin, other in (("DU1234567", "DUR1234567"), ("DUR1234567", "DU1234567")):
                        adapter, _, _, _ = self.make(
                            messages(other), cfg=replace(config, account=pin)
                        )
                        self.rejected(adapter)

                def test_every_required_field_needs_presence(self):
                    for index, field in (
                        (0, "orderId"),
                        (1, "accountsList"),
                        (2, "id"),
                        (2, "errorTime"),
                        (2, "errorCode"),
                        (2, "errorMsg"),
                    ):
                        items = messages()
                        items[index][1].ClearField(field)
                        adapter, _, _, _ = self.make(items)
                        self.rejected(adapter, "bootstrap_missing_field")

                def test_invalid_native_values_fail_existing_validation(self):
                    for index, field, value in (
                        (0, "orderId", -1),
                        (0, "orderId", 2147483647),
                        (2, "errorTime", -1),
                        (2, "errorMsg", ""),
                    ):
                        items = messages()
                        setattr(items[index][1], field, value)
                        adapter, _, _, _ = self.make(items)
                        self.rejected(adapter)

                def test_error_notifications_keep_existing_fatal_policy(self):
                    for change in (
                        {"errorCode": 1100},
                        {"id": 0},
                        {"advancedOrderRejectJson": "Synthetic rejection"},
                    ):
                        items = messages()
                        for key, value in change.items():
                            setattr(items[2][1], key, value)
                        adapter, _, _, _ = self.make(items)
                        self.rejected(adapter)

                def test_wrong_generated_type_is_retained_and_rejected(self):
                    def hook(receive, generation, name, args, kwargs):
                        if name == "nextValidIdProtoBuf":
                            args = (ManagedAccounts(accountsList=config.account),)
                        receive(generation, name, *args, **kwargs)

                    adapter, _, _, _ = self.make(hook=hook)
                    self.rejected(adapter, "bootstrap_message_type")
                    self.assertTrue(adapter._collector._bridge.observation().captures[1].source)

                def test_missing_proto_or_classic_is_incomplete(self):
                    for dropped in ("nextValidIdProtoBuf", "nextValidId", "managedAccounts"):

                        def hook(receive, generation, name, args, kwargs, dropped=dropped):
                            if name != dropped:
                                receive(generation, name, *args, **kwargs)

                        adapter, _, _, _ = self.make(hook=hook)
                        self.rejected(adapter)

                def test_duplicate_half_and_changed_next_id_are_incomplete(self):
                    def hook(receive, generation, name, args, kwargs):
                        receive(generation, name, *args, **kwargs)
                        if name == "nextValidId":
                            receive(generation, name, *args, **kwargs)

                    adapter, _, _, _ = self.make(hook=hook)
                    self.rejected(adapter, "bootstrap_unpaired_callback")
                    items = messages()
                    items.insert(1, (209, NextValidId(orderId=301)))
                    adapter, _, _, _ = self.make(items)
                    self.rejected(adapter, "bootstrap_next_id_conflict")
                    # A separate acquired message with the same ID is legitimate
                    # duplicate evidence, not a second semantic transition.
                    items = messages()
                    items.insert(1, (209, NextValidId(orderId=300)))
                    adapter, _, _, _ = self.make(items)
                    self.assertEqual(self.finish(adapter).status, "OBSERVED")
                    raw = adapter._collector._bridge.observation()
                    self.assertEqual(len(raw.captures), 12)
                    self.assertEqual(len(raw.events), 5)

                def test_stale_generation_and_callback_without_packet_fail(self):
                    def hook(receive, generation, name, args, kwargs):
                        receive(
                            generation + 1 if name == "nextValidIdProtoBuf" else generation,
                            name,
                            *args,
                            **kwargs,
                        )

                    adapter, _, _, _ = self.make(hook=hook)
                    self.rejected(adapter, "stale_generation")
                    adapter, _, _, _ = self.make([])
                    adapter.receive(
                        adapter.generation, "nextValidIdProtoBuf", NextValidId(orderId=300)
                    )
                    self.rejected(adapter, "bootstrap_packet_mismatch")

                def test_unknown_message_and_unknown_protobuf_field_fail(self):
                    adapter, _, _, _ = self.make([(263, AccountSummary(reqId=41))])
                    self.rejected(adapter, "unsupported_callback")
                    items = messages()
                    items[0] = (
                        209,
                        NextValidId.FromString(items[0][1].SerializeToString() + b"\x78\x01"),
                    )
                    adapter, _, _, _ = self.make(items)
                    self.rejected(adapter, "bootstrap_unknown_fields")

                def test_missing_handshake_callback_expires_without_retry(self):
                    adapter, peer, clock, approval = self.make(messages()[0:1])
                    self.assertEqual(adapter.pump().status, "PENDING")
                    clock[0] = approval._expires
                    self.rejected(adapter)
                    self.assertEqual([code for code, _ in peer.frames], ["hello", 271])

                def test_partial_ingress_prevents_observed_until_deadline(self):
                    adapter, _, clock, approval = self.make(suffix=b"\0\0\0")
                    self.assertEqual(adapter.pump().status, "PENDING")
                    self.assertTrue(adapter._port.connection.has_buffered_bytes)
                    clock[0] = approval._expires
                    self.rejected(adapter)

                def test_ingress_racing_with_physical_close_stays_incomplete(self):
                    adapter, peer, _, _ = self.make()
                    close = peer.close

                    def late():
                        adapter._port.connection._buffer.extend(b"\0")
                        close()

                    peer.close = late
                    self.rejected(adapter, "wire_pending_ingress_at_close")

                def test_failed_physical_close_retains_lease(self):
                    adapter, _, _, _ = self.make(fail_close=True)
                    with self.assertRaisesRegex(obs.ObservationError, "sdk_port_not_fenced"):
                        adapter.pump()
                    report = adapter.poll()
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertIn("wire_socket_close_failed", report.wire.problems)
                    self.assertFalse(report.transport_closed or report.lease_released)
                    with self.assertRaises(ValueError):
                        runtime_lease.LocalClientLease(config.client_id)

                def test_queue_backpressure_deadline_and_shutdown_evidence_loss_fail(self):
                    items = messages() + [messages()[2]] * 61
                    adapter, _, clock, approval = self.make(items)
                    queue = adapter._port.queue
                    until = time.monotonic() + 1
                    while not queue.residual()["waiting_packets"] and time.monotonic() < until:
                        time.sleep(0.001)
                    self.assertEqual(queue.residual()["queued_packets"], 64)
                    self.assertEqual(queue.residual()["waiting_packets"], 1)
                    self.assertFalse(adapter._port.violated)
                    clock[0] = approval._expires
                    queue.wake()
                    self.rejected(adapter)
                    self.assertTrue(queue.pending())
                    self.assertIn(
                        queue.residual()["rejection_reason"], {"wire_deadline", "wire_queue_closed"}
                    )
                    adapter, _, _, _ = self.make(cfg=replace(config, max_events=9))
                    self.rejected(adapter)

                def test_original_objects_can_mutate_without_changing_evidence(self):
                    sources = []

                    def hook(receive, generation, name, args, kwargs):
                        if name.endswith("ProtoBuf"):
                            sources.append(args[0])
                        receive(generation, name, *args, **kwargs)

                    adapter, _, _, _ = self.make(hook=hook)
                    self.assertEqual(self.finish(adapter).status, "OBSERVED")
                    before = adapter._collector._bridge.observation()
                    for source in sources:
                        source.Clear()
                    after = adapter._collector._bridge.observation()
                    self.assertEqual(before, after)
                    self.assertEqual(
                        _decode(before.captures[1].source)[0][0].data,
                        NextValidId(orderId=300).SerializeToString(),
                    )

                def test_forbidden_sdk_operations_cannot_dispatch_or_authorize(self):
                    for method in (
                        "reqAccountSummary",
                        "reqPositions",
                        "reqAllOpenOrders",
                        "reqConfigProtoBuf",
                        "reqMktData",
                        "placeOrder",
                        "cancelOrder",
                        "reqAutoOpenOrders",
                    ):
                        adapter, peer, _, _ = self.make()
                        with self.assertRaises(obs.ObservationError):
                            getattr(adapter._port._client, method)()
                        self.rejected(adapter)
                        self.assertEqual([code for code, _ in peer.frames], ["hello", 271])
                    # The snapshot adapter has no bootstrap opt-in.
                    full = PaperReadOnlyWireAdapter(config, sdk=sdk)
                    self.assertFalse(full._collector._bridge._bootstrap_types)

            result = unittest.TextTestRunner(verbosity=2).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(BootstrapSDK)
            )
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
