"""Opt-in, network-denied assertions against staged official SDK 1052.1.

Use the documented macOS Seatbelt launch. This exercises real EClient encoders
and decoder callbacks in memory; it never invokes connect, run, or a broker.
"""

import argparse
import hashlib
import importlib.metadata
import json
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path


def deny_socket(event: str, args: tuple[object, ...]) -> None:
    if event.startswith("socket."):
        raise PermissionError("Offline SDK runtime verification forbids socket operations")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    args = parser.parse_args()
    sys.addaudithook(deny_socket)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from verify_ibkr_callback_bridge import SETUP_HASH, SOURCE_HASH, manifest

    hashes = manifest(args.sdk_source)
    encoded = (json.dumps(hashes, sort_keys=True, indent=2) + "\n").encode()
    if len(hashes) != 235 or hashlib.sha256(encoded).hexdigest() != SOURCE_HASH:
        raise RuntimeError("Official SDK source hash mismatch")
    if hashlib.sha256((args.sdk_source / "setup.py").read_bytes()).hexdigest() != SETUP_HASH:
        raise RuntimeError("Official SDK setup hash mismatch")
    with tempfile.TemporaryDirectory(
        prefix="alphaforge-ibkr-runtime-sdk-", dir="/tmp"
    ) as temporary:
        root = Path(temporary).resolve()
        for relative in hashes:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.sdk_source / relative, target)
        if manifest(root) != hashes:
            raise RuntimeError("Staged SDK integrity failure")
        sys.path[:0] = [str(root), str(Path(__file__).resolve().parents[1] / "src")]

        import google.protobuf
        import ibapi
        from ibapi.client import EClient
        from ibapi.contract import Contract
        from ibapi.decoder import Decoder
        from ibapi.order import Order
        from ibapi.order_state import OrderState
        from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
        from ibapi.protobuf.ConfigResponse_pb2 import ConfigResponse
        from ibapi.server_versions import MIN_SERVER_VER_CONFIG
        from ibapi.wrapper import EWrapper

        from alphaforge.ibkr import runtime_lease
        from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
        from alphaforge.ibkr.observations import ObservationError, replay
        from alphaforge.ibkr.runtime import ReadOnlyRuntimeAdapter

        runtime_lease.LEASE_ROOT = root / "private-test-leases"
        config = CollectorConfig(
            PaperEndpoint("127.0.0.1", 7497, "paper_tws"), "DU1234567", 5, 41, (5,)
        )

        class SDKRuntime(unittest.TestCase):
            def make(self, version=200):
                return ReadOnlyRuntimeAdapter(
                    config,
                    sdk_client_type=EClient,
                    sdk_wrapper_type=EWrapper,
                    server_version=version,
                    clock=lambda: 100,
                )

            def complete(self, adapter):
                wrapper = adapter._wrapper
                wrapper.connectAck()
                wrapper.nextValidId(300)
                wrapper.managedAccounts(config.account)
                wrapper.accountSummary(41, config.account, "NetLiquidation", "2000.125", "USD")
                wrapper.accountSummaryEnd(41)
                contract, order, state = Contract(), Order(), OrderState()
                contract.conId, contract.symbol = 756733, "SPY"
                contract.secType, contract.currency = "STK", "USD"
                contract.exchange, contract.primaryExchange = "SMART", "ARCA"
                wrapper.position(config.account, contract, Decimal("1.25"), 410.125)
                wrapper.positionEnd()
                order.orderId, order.clientId, order.permId = 12, 5, 998877
                order.account, order.totalQuantity, order.parentId = config.account, Decimal("3"), 0
                state.status = "Submitted"
                wrapper.openOrder(12, contract, order, state)
                wrapper.orderStatus(
                    12, "Submitted", Decimal("0"), Decimal("3"), 0.0, 998877, 0, 0.0, 5, "", 0.0
                )
                wrapper.openOrderEnd()

            def test_verified_source_runtime_and_import_location(self):
                self.assertEqual(sys.version_info[:3], (3, 12, 16))
                self.assertEqual(ibapi.__version__, "1052.1")
                self.assertEqual(google.protobuf.__version__, "7.36.2")
                self.assertEqual(importlib.metadata.version("protobuf"), "7.36.2")
                self.assertEqual(Path(ibapi.__file__).resolve().parent, root / "ibapi")
                self.assertEqual(manifest(root), hashes)

            def test_actual_classic_eclient_dispatch_cleanup_and_native_evidence(self):
                with self.make() as adapter:
                    self.complete(adapter)
                    report = adapter.poll()
                    self.assertEqual(
                        report.status,
                        "COMPLETE",
                        (report.problems, report.dispatches, report.current.problems),
                    )
                    self.assertEqual(
                        [f.message_id for f in adapter._port.frames], [71, 62, 63, 61, 64, 16]
                    )
                    self.assertEqual(
                        adapter._port.frames[1].payload, b"1\x0041\x00All\x00NetLiquidation\x00"
                    )
                    self.assertEqual(adapter._port.frames[2].payload, b"1\x0041\x00")
                    self.assertEqual(adapter._port.frames[4].payload, b"1\x00")
                    self.assertIsNone(adapter._port._client.conn)
                    self.assertTrue(adapter._port.closed)
                    self.assertIsNone(adapter._lease._fd)
                    self.assertFalse(report.paper_verified or report.readonly_verified)
                    raw = adapter._collector._bridge.observation()
                    self.assertEqual(replay(raw.policy, raw.events).orders[0].permId, 998877)

            def test_actual_protobuf_outbound_encoders_are_memory_only(self):
                with self.make(214) as adapter:
                    self.complete(adapter)
                    report = adapter.poll()
                    self.assertEqual(report.status, "COMPLETE", report.problems)
                    self.assertEqual(
                        [f.message_id for f in adapter._port.frames], [271, 262, 263, 261, 264, 216]
                    )
                    self.assertTrue(all(f.encoding == "protobuf" for f in adapter._port.frames))
                    self.assertFalse(report.network_enabled)

            def test_real_protobuf_dual_dispatch_remains_incomplete(self):
                with self.make(214) as adapter:
                    wrapper = adapter._wrapper
                    wrapper.connectAck()
                    wrapper.nextValidId(300)
                    wrapper.managedAccounts(config.account)
                    message = AccountSummary(
                        reqId=41,
                        account=config.account,
                        tag="NetLiquidation",
                        value="2000",
                        currency="USD",
                    )
                    wire = message.SerializeToString(deterministic=True)
                    Decoder(wrapper, 214).processAccountSummaryMsgProtoBuf(wire)
                    report = adapter.poll()
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertIsNone(report.initial_snapshot)
                    captures = adapter._collector._bridge.observation().captures
                    self.assertEqual(
                        [c.name for c in captures[-2:]],
                        ["accountSummaryProtoBuf", "accountSummary"],
                    )
                    self.assertIn(wire.hex().encode(), captures[-2].source)
                    self.assertTrue(adapter._port.closed)

            def test_actual_prohibited_methods_and_outbound_frames_are_denied(self):
                for name in (
                    "connect",
                    "run",
                    "placeOrder",
                    "cancelOrder",
                    "reqGlobalCancel",
                    "reqOpenOrders",
                    "reqAutoOpenOrders",
                    "sendMsg",
                    "reqConfigProtoBuf",
                    "updateConfigProtoBuf",
                    "reset",
                    "serverVersion",
                ):
                    with self.make() as adapter:
                        with self.assertRaises(ObservationError):
                            getattr(adapter._port._client, name)(3, "synthetic")
                        self.assertEqual(adapter.poll().status, "INCOMPLETE")
                        self.assertTrue(adapter._port.closed)
                        self.assertFalse(any(f.message_id == 3 for f in adapter._port.frames))

            def test_config_readback_exists_but_is_not_authenticated_or_supported(self):
                self.assertEqual(MIN_SERVER_VER_CONFIG, 219)
                response = ConfigResponse(reqId=42)
                self.assertFalse(response.HasField("api"))
                response.api.settings.SetInParent()
                self.assertFalse(response.api.settings.HasField("readOnlyApi"))
                self.assertFalse(response.api.settings.readOnlyApi)
                response.api.settings.readOnlyApi = True
                self.assertTrue(response.api.settings.HasField("readOnlyApi"))
                restored = ConfigResponse.FromString(response.SerializeToString(deterministic=True))
                self.assertTrue(restored.api.settings.readOnlyApi)
                with self.make() as adapter:
                    adapter.receive(adapter.generation, "configResponseProtoBuf", restored)
                    report = adapter.poll()
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertFalse(report.readonly_verified or report.paper_verified)
                response.api.settings.readOnlyApi = False
                self.assertTrue(response.api.settings.HasField("readOnlyApi"))
                self.assertFalse(response.api.settings.readOnlyApi)

            def test_process_socket_denial_and_no_connect_authorization(self):
                import socket

                for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                    with self.assertRaises(PermissionError):
                        socket.socket(family, socket.SOCK_STREAM)
                with self.assertRaises(ObservationError):
                    self.make().connect()

        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(SDKRuntime)
        )
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
