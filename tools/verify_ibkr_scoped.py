"""Pinned official SDK 1052.1 offline adversaries; all identities are fictional.

Run isolated under OS network/credential denial. No real transport is admitted.
"""

import argparse
import hashlib
import json
import socket
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", type=Path, required=True)
    args = parser.parse_args()

    def deny(event, arguments):
        if event.startswith("socket."):
            raise PermissionError("Offline scoped verifier forbids real sockets")

    sys.addaudithook(deny)
    sys.path[:0] = [
        str(Path(__file__).resolve().parents[1] / "src"),
        str(Path(__file__).resolve().parent),
    ]
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr import runtime_lease
    from alphaforge.ibkr.activation_gate import _RETAINED
    from alphaforge.ibkr.activation_io import PrivateEvidence
    from alphaforge.ibkr.bootstrap import PAIRS
    from alphaforge.ibkr.callback_bridge import Limits, _decode
    from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
    from alphaforge.ibkr.handshake import _APPROVAL_SEAL, OperatorPreflight, _HandshakeApproval
    from alphaforge.ibkr.observations import ObservationError
    from alphaforge.ibkr.scoped_acquisition import PaperScopedReadOnlyAdapter, run_scoped_offline
    from alphaforge.ibkr.sdk_source import stage_sdk
    from alphaforge.ibkr.wire_transport import _controlled_activation, _scope

    with tempfile.TemporaryDirectory(prefix="alphaforge-scoped-checks-", dir="/tmp") as tmp:
        runtime_lease.LEASE_ROOT = Path(tmp) / "leases"
        with stage_sdk(args.sdk_source) as sdk:
            import google.protobuf
            import ibapi
            from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
            from ibapi.protobuf.AccountSummaryEnd_pb2 import AccountSummaryEnd
            from ibapi.protobuf.ManagedAccounts_pb2 import ManagedAccounts
            from ibapi.protobuf.NextValidId_pb2 import NextValidId
            from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
            from ibapi.protobuf.OpenOrdersEnd_pb2 import OpenOrdersEnd
            from ibapi.protobuf.OrderStatus_pb2 import OrderStatus
            from ibapi.protobuf.Position_pb2 import Position
            from ibapi.protobuf.PositionEnd_pb2 import PositionEnd

            config = CollectorConfig(
                PaperEndpoint("127.0.0.1", 7497, "paper_tws"),
                "DUR1234567",
                5,
                41,
                (5,),
                limits=Limits(timeout_ns=1_000_000_000),
            )

            def preflight(cfg=config):
                return OperatorPreflight(
                    _scope(cfg),
                    hashlib.sha256(b"Synthetic operator evidence").hexdigest(),
                    datetime.now(UTC),
                    "Synthetic TWS build",
                    "OPERATOR_ATTESTED",
                    "OPERATOR_ATTESTED",
                    True,
                    True,
                    True,
                )

            def messages():
                position = Position(account=config.account, position="1.25", avgCost=410.125)
                for key, value in {
                    "conId": 756733,
                    "symbol": "SPY",
                    "secType": "STK",
                    "currency": "USD",
                    "exchange": "SMART",
                    "primaryExch": "",
                }.items():
                    setattr(position.contract, key, value)
                order = OpenOrder(orderId=12)
                order.contract.CopyFrom(position.contract)
                for key, value in {
                    "orderId": 12,
                    "clientId": 5,
                    "permId": 998877,
                    "account": config.account,
                    "totalQuantity": "3",
                    "parentId": 0,
                }.items():
                    setattr(order.order, key, value)
                order.orderState.status = "Submitted"
                status = OrderStatus(
                    orderId=12,
                    status="Submitted",
                    filled="0",
                    remaining="3",
                    avgFillPrice=0,
                    permId=998877,
                    parentId=0,
                    lastFillPrice=0,
                    clientId=5,
                    whyHeld="",
                    mktCapPrice=0,
                )
                return {
                    271: [
                        (209, NextValidId(orderId=300)),
                        (215, ManagedAccounts(accountsList=config.account)),
                    ],
                    262: [
                        (
                            263,
                            AccountSummary(
                                reqId=41,
                                account=config.account,
                                tag="NetLiquidation",
                                value="2000",
                                currency="USD",
                            ),
                        ),
                        (264, AccountSummaryEnd(reqId=41)),
                    ],
                    261: [(261, position), (262, PositionEnd())],
                    216: [(205, order), (203, status), (253, OpenOrdersEnd())],
                    263: [],
                    264: [],
                }

            def peer_for(items=None):
                items = messages() if items is None else items

                def reply(peer, code):
                    return b"".join(
                        sdk.comm.make_msg_proto(mid, msg.SerializeToString())
                        for mid, msg in items[code]
                    )

                return FakeSocket(226, account=config.account, reply=reply)

            class Terminal:
                def __init__(self, *, account=config.account, approve=True):
                    self.account, self.approve = account, approve

                def read(self, prompt, *, secret, deadline_ns):
                    if secret:
                        return self.account
                    return (
                        prompt.split("Type exactly:\n", 1)[1].split("\n", 1)[0]
                        if self.approve
                        else "DENY"
                    )

            class ScopedSDK(unittest.TestCase):
                def make(self, peer=None, *, cfg=config, start=True, hook=None):
                    clock = [100]
                    peer = peer_for() if peer is None else peer
                    adapter = PaperScopedReadOnlyAdapter(cfg, sdk=sdk, clock=lambda: clock[0])
                    lease = runtime_lease.LocalClientLease(cfg.client_id)
                    self.addCleanup(lease.close)
                    self.addCleanup(adapter.close)
                    approval = _HandshakeApproval(
                        _APPROVAL_SEAL,
                        config=cfg,
                        generation=adapter.generation,
                        preflight=preflight(cfg),
                        operator_approved=True,
                        activation=_controlled_activation(
                            cfg, lambda: peer, generation=adapter.generation
                        ),
                        issued_ns=100,
                        expires_ns=100 + cfg.limits.timeout_ns,
                        lease_epoch=lease.epoch,
                        purpose="snapshot",
                    )
                    if hook:
                        receive = adapter.receive
                        adapter.receive = lambda generation, name, *args, **kwargs: hook(
                            adapter, receive, generation, name, args, kwargs
                        )
                    if start:
                        adapter._start_with_approval(approval, reserved_lease=lease)
                    return adapter, peer, clock, approval, lease

                def until(self, adapter, predicate=lambda r: r.finished):
                    end = time.monotonic() + 2
                    while time.monotonic() < end:
                        report = adapter.pump()
                        if predicate(report):
                            return report
                        time.sleep(0.001)
                    self.fail("Offline run did not reach expected state")

                def test_pinned_sdk_and_socket_denial(self):
                    self.assertEqual(ibapi.__version__, "1052.1")
                    self.assertEqual(google.protobuf.__version__, "7.36.2")
                    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                        with self.assertRaises(PermissionError):
                            socket.socket(family, socket.SOCK_STREAM)

                def test_classic_and_complete_protobuf_snapshot(self):
                    for peer in (FakeSocket(200, account=config.account), peer_for()):
                        adapter, peer, _, _, lease = self.make(peer)
                        report = self.until(adapter)
                        self.assertEqual(report.status, "COMPLETE", report.problems)
                        self.assertEqual(report.problems, ())
                        self.assertEqual(
                            [d.operation for d in report.dispatches],
                            [
                                "startApi",
                                "reqAccountSummary",
                                "cancelAccountSummary",
                                "reqPositions",
                                "cancelPositions",
                                "reqAllOpenOrders",
                                "disconnect",
                            ],
                        )
                        self.assertTrue(peer.closed)
                        self.assertIsNone(lease._fd)
                        self.assertFalse(
                            report.execution_authorized
                            or report.paper_verified
                            or report.readonly_verified
                        )
                        if peer.version == 226:
                            raw = adapter._collector._bridge.observation()
                            pairs = [c for c in raw.captures if c.name in PAIRS]
                            self.assertEqual(len(pairs), 9)
                            self.assertEqual(len(raw.events), 10)  # Includes actual SDK close.
                            for proto in pairs:
                                classic = raw.captures[proto.sequence]
                                self.assertEqual(proto.packet_id, classic.packet_id)
                                self.assertEqual(classic.name, PAIRS[proto.name][1])
                                self.assertTrue(_decode(proto.source)[0][0].data is not None)

                def test_each_projected_field_requires_native_presence(self):
                    paths = {
                        262: (0, ("reqId", "account", "tag", "value", "currency")),
                        261: (
                            0,
                            (
                                "account",
                                "position",
                                "avgCost",
                                "contract",
                                "contract.conId",
                                "contract.symbol",
                                "contract.secType",
                                "contract.currency",
                                "contract.exchange",
                                "contract.primaryExch",
                            ),
                        ),
                        216: (
                            0,
                            (
                                "orderId",
                                "order",
                                "orderState",
                                "order.account",
                                "order.clientId",
                                "order.permId",
                                "order.totalQuantity",
                                "order.parentId",
                                "orderState.status",
                            ),
                        ),
                    }
                    for operation, (index, fields) in paths.items():
                        for path in fields:
                            with self.subTest(path=path, operation=operation):
                                items = messages()
                                source = items[operation][index][1]
                                segments = path.split(".")
                                for part in segments[:-1]:
                                    source = getattr(source, part)
                                source.ClearField(segments[-1])
                                adapter, _, _, _, _ = self.make(peer_for(items))
                                report = self.until(adapter)
                                self.assertEqual(report.status, "INCOMPLETE")
                                self.assertIn("bootstrap_missing_field", report.current.problems)

                def test_status_fields_and_summary_end_require_presence(self):
                    for field in (
                        "orderId",
                        "status",
                        "filled",
                        "remaining",
                        "avgFillPrice",
                        "permId",
                        "parentId",
                        "lastFillPrice",
                        "clientId",
                        "whyHeld",
                        "mktCapPrice",
                        "reqId",
                    ):
                        items = messages()
                        source = items[262][1][1] if field == "reqId" else items[216][1][1]
                        source.ClearField(field)
                        adapter, _, _, _, _ = self.make(peer_for(items))
                        self.assertEqual(self.until(adapter).status, "INCOMPLETE")

                def test_numeric_source_representation_cannot_hide_negative_zero(self):
                    for target in ("position", "orderStatus"):
                        items = messages()
                        if target == "position":
                            items[261][0][1].position = "-0"
                        else:
                            items[216][1][1].avgFillPrice = -0.0

                        def hook(adapter, receive, generation, name, args, kwargs, target=target):
                            if name == target:
                                args = list(args)
                                args[2 if target == "position" else 4] = (
                                    Decimal("0") if target == "position" else 0.0
                                )
                            receive(generation, name, *args, **kwargs)

                        adapter, _, _, _, _ = self.make(peer_for(items), hook=hook)
                        report = self.until(adapter)
                        self.assertEqual(report.status, "INCOMPLETE")
                        self.assertIn("bootstrap_representation_conflict", report.current.problems)

                def test_mutable_sdk_sources_do_not_rewrite_retained_evidence(self):
                    sources = []

                    def hook(adapter, receive, generation, name, args, kwargs):
                        receive(generation, name, *args, **kwargs)
                        if name.endswith("ProtoBuf"):
                            sources.append(args[0])

                    adapter, _, _, _, _ = self.make(hook=hook)
                    self.assertEqual(self.until(adapter).status, "COMPLETE")
                    before = adapter._collector._bridge.observation()
                    for source in sources:
                        source.Clear()
                    self.assertEqual(before, adapter._collector._bridge.observation())

                def test_conflict_missing_duplicate_halves_reject(self):
                    for target in (
                        "accountSummary",
                        "accountSummaryEnd",
                        "position",
                        "positionEnd",
                        "openOrder",
                        "orderStatus",
                        "openOrderEnd",
                        "accountSummaryProtoBuf",
                        "accountSummaryEndProtoBuf",
                        "positionProtoBuf",
                        "positionEndProtoBuf",
                        "openOrderProtoBuf",
                        "orderStatusProtoBuf",
                        "openOrdersEndProtoBuf",
                    ):
                        for action in ("drop", "duplicate", "conflict"):
                            if action == "conflict" and target.endswith("End"):
                                continue

                            def hook(
                                adapter,
                                receive,
                                generation,
                                name,
                                args,
                                kwargs,
                                target=target,
                                action=action,
                            ):
                                if name == target:
                                    if action == "drop":
                                        return
                                    if action == "conflict":
                                        args = ("DU7654321", *args[1:])
                                receive(generation, name, *args, **kwargs)
                                if name == target and action == "duplicate":
                                    receive(generation, name, *args, **kwargs)

                            adapter, _, _, _, _ = self.make(hook=hook)
                            self.assertEqual(
                                self.until(adapter).status, "INCOMPLETE", (target, action)
                            )

                def test_packet_tail_failure_and_reentrant_poll_cannot_dispatch(self):
                    for trigger, forbidden in (
                        ("managedAccounts", 262),
                        ("accountSummaryEnd", 261),
                        ("positionEnd", 216),
                    ):

                        def hook(adapter, receive, generation, name, args, kwargs, trigger=trigger):
                            before = len(adapter._dispatches)
                            receive(generation, name, *args, **kwargs)
                            adapter.poll()
                            self.assertEqual(before, len(adapter._dispatches))
                            if name == trigger:
                                raise ValueError("Synthetic packet tail failure")

                        adapter, peer, _, _, _ = self.make(hook=hook)
                        report = self.until(adapter)
                        self.assertEqual(report.status, "INCOMPLETE")
                        self.assertNotIn(forbidden, [code for code, _ in peer.frames])

                def test_activation_is_exact_single_use_scope_and_epoch(self):
                    for change in ("generation", "account", "scope", "epoch", "expired"):
                        adapter, peer, clock, approval, lease = self.make(start=False)
                        if change == "generation":
                            approval._generation += 1
                        elif change == "account":
                            adapter._config = replace(config, account="DU7654321")
                        elif change == "scope":
                            adapter._config = replace(config, summary_req_id=42)
                        elif change == "epoch":
                            approval._expected_epoch = "foreign"
                        else:
                            clock[0] = approval._expires
                        with self.assertRaises(ObservationError):
                            adapter._start_with_approval(approval, reserved_lease=lease)
                        with self.assertRaises(ObservationError):
                            adapter._start_with_approval(approval, reserved_lease=lease)
                        self.assertEqual(peer.frames, [])
                        lease.close()

                def test_exact_request_arguments_and_forbidden_sdk_methods(self):
                    adapter, peer, _, _, _ = self.make(FakeSocket(reply=lambda p, c: b""))
                    before = tuple(peer.frames)
                    with self.assertRaises(ObservationError):
                        adapter._port.invoke("reqAccountSummary", (42, "All", "NetLiquidation"))
                    self.assertEqual(tuple(peer.frames), before)
                    for name in (
                        "placeOrder",
                        "cancelOrder",
                        "reqGlobalCancel",
                        "reqAutoOpenOrders",
                        "reqConfigProtoBuf",
                        "updateConfigProtoBuf",
                        "reqMktData",
                    ):
                        with self.assertRaises(ObservationError):
                            getattr(adapter._port._client, name)()

                def test_timeout_cancels_subscription_and_fences(self):
                    items = messages()
                    items[262] = items[262][:1]  # No summary end marker.
                    adapter, peer, clock, approval, _ = self.make(peer_for(items))
                    self.until(adapter, lambda r: r.current.capture_count >= 7)
                    clock[0] = approval._expires
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    # The autonomous reader may already have fenced at expiry.
                    # Cancellation must be attempted, or its uncertainty explicit.
                    if 263 not in [code for code, _ in peer.frames]:
                        self.assertIn("subscription_cleanup_failed", report.problems)
                    self.assertNotIn(261, [code for code, _ in peer.frames])
                    self.assertTrue(peer.closed)

                def test_shutdown_evidence_loss_and_missing_native_close_block_complete(self):
                    adapter, _, _, _, _ = self.make(cfg=replace(config, max_events=19))
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertIn("snapshot_evidence_incomplete", report.problems)
                    self.assertIsNone(report.initial_snapshot)

                    def drop_close(adapter, receive, generation, name, args, kwargs):
                        if name != "connectionClosed":
                            receive(generation, name, *args, **kwargs)

                    adapter, _, _, _, _ = self.make(hook=drop_close)
                    self.assertIn("native_close_missing", self.until(adapter).problems)

                def test_lost_lease_and_disconnect_fail_closed(self):
                    for change in ("lease", "disconnect"):
                        peer = FakeSocket(account=config.account, reply=lambda p, c: b"")
                        adapter, peer, _, _, lease = self.make(peer)
                        if change == "lease":
                            lease.close()
                        else:
                            peer.close()
                        report = self.until(adapter)
                        self.assertEqual(report.status, "INCOMPLETE")
                        self.assertTrue(peer.closed)
                        self.assertEqual([c for c, _ in peer.frames], ["hello", 71])

                def test_cleanup_expiry_never_sends_late_cancel(self):
                    items = messages()
                    items[262] = items[262][:1]
                    adapter, peer, clock, approval, _ = self.make(peer_for(items))
                    self.until(adapter, lambda r: r.current.capture_count >= 7)
                    clock[0] = approval._expires + 250_000_000
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertIn("subscription_cleanup_failed", report.problems)
                    self.assertNotIn(263, [code for code, _ in peer.frames])
                    self.assertTrue(peer.closed)

                def test_failed_physical_close_retains_lease(self):
                    adapter, peer, _, _, lease = self.make()
                    peer.fail_close = True
                    self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                    self.assertIsNotNone(lease._fd)
                    self.assertFalse(adapter._port.closed)
                    self.assertEqual(adapter.poll().status, "INCOMPLETE")
                    peer.fail_close = False  # Test-only teardown of a fictional peer.
                    adapter._port.close()

                def test_evidence_bounds_unknown_fields_and_foreign_account(self):
                    for change in ("bound", "unknown", "foreign", "nonfinite"):
                        items = messages()
                        cfg = config
                        if change == "bound":
                            cfg = replace(config, max_events=7)
                        elif change == "unknown":
                            mid, msg = items[262][0]
                            items[262][0] = (
                                mid,
                                AccountSummary.FromString(
                                    msg.SerializeToString() + b"\xf8\x07\x01"
                                ),
                            )
                        elif change == "foreign":
                            items[262][0][1].account = "DU7654321"
                        else:
                            items[262][0][1].value = "NaN"
                        adapter, _, _, _, _ = self.make(peer_for(items), cfg=cfg)
                        self.assertEqual(self.until(adapter).status, "INCOMPLETE")

                def test_preacquired_data_has_no_request_provenance(self):
                    peer = FakeSocket(200, account=config.account, fragment=4096)
                    peer.preloaded = peer.classic(
                        63, 1, 41, config.account, "NetLiquidation", "2000", "USD"
                    )
                    adapter, _, _, _, _ = self.make(peer)
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertIn("callback_without_acquired_request_window", report.problems)

                def test_operator_gate_private_evidence_and_redacted_result(self):
                    evidence_root = Path(tmp) / "evidence"
                    evidence_root.mkdir(mode=0o700, exist_ok=True)
                    attempt = "a" * 32
                    evidence = PrivateEvidence(evidence_root, attempt)
                    self.addCleanup(evidence.close)
                    peer = peer_for()
                    result = run_scoped_offline(
                        config,
                        preflight(),
                        sdk,
                        Terminal(),
                        evidence,
                        attempt,
                        socket_factory=lambda: peer,
                    )
                    self.assertEqual(result["status"], "SCOPED_SNAPSHOT_COMPLETE")
                    self.assertNotIn(config.account, json.dumps(result))
                    self.assertFalse(result["financial_complete"] or result["execution_authorized"])
                    self.assertEqual(result["paper_identity"], "UNKNOWN")
                    folder = evidence_root / attempt
                    self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
                    raw = json.loads((folder / "raw.json").read_text())
                    self.assertEqual(len(raw["callbacks"]), 20)
                    for path in folder.iterdir():
                        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

                def test_gate_denial_and_evidence_failure_never_return_success(self):
                    class Evidence:
                        def __init__(self, fail=None):
                            self.fail = fail

                        def write(self, name, value):
                            if name == self.fail:
                                raise OSError("Synthetic evidence unavailable")

                    for account, approve, fail in (
                        ("DU7654321", True, None),
                        (config.account, False, None),
                        (config.account, True, "approval.json"),
                        (config.account, True, "raw.json"),
                        (config.account, True, "result.json"),
                    ):
                        peer = peer_for()
                        with self.assertRaises((ObservationError, OSError)):
                            run_scoped_offline(
                                config,
                                preflight(),
                                sdk,
                                Terminal(account=account, approve=approve),
                                Evidence(fail),
                                "b" * 32,
                                socket_factory=lambda peer=peer: peer,
                            )
                        if fail not in {"raw.json", "result.json"}:
                            self.assertEqual(peer.frames, [])
                        self.assertFalse(_RETAINED)

            result = unittest.TextTestRunner(verbosity=2).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(ScopedSDK)
            )
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
