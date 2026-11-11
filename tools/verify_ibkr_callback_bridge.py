"""Offline, opt-in official-source staging and callback compatibility assertions.

Run with the locked Python 3.12 runtime and PYTHONPATH=src. This deliberately
does not install or build the SDK or change any project dependency. Only the
explicit vendor source directory is read; no account, credential, or TWS access.
"""

import argparse
import hashlib
import importlib.metadata
import inspect
import json
import shutil
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

SOURCE_HASH = "247f7add3b71f03bdc740a5b301f16e0a0879f698185f657edabc595f5f88fee"
SETUP_HASH = "ef55192032fa02225870cbc335cb91c10cf7ed037537d976a9a1164e69a267a4"


def deny_socket(event: str, args: tuple[object, ...]) -> None:
    if event.startswith("socket."):
        raise PermissionError("Offline callback compatibility forbids sockets")


def manifest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "ibapi").rglob("*.py"))
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", type=Path, required=True)
    args = parser.parse_args()
    sys.addaudithook(deny_socket)
    hashes = manifest(args.sdk_source)
    evidence = (json.dumps(hashes, sort_keys=True, indent=2) + "\n").encode()
    if len(hashes) != 235 or hashlib.sha256(evidence).hexdigest() != SOURCE_HASH:
        raise RuntimeError("Official source differs from the independently validated source")
    if hashlib.sha256((args.sdk_source / "setup.py").read_bytes()).hexdigest() != SETUP_HASH:
        raise RuntimeError("Official setup.py differs from the validated package declaration")

    with tempfile.TemporaryDirectory(prefix="alphaforge-ibkr-sdk-") as temporary:
        stage = Path(temporary)
        for relative in hashes:
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(args.sdk_source / relative, target)
        if manifest(stage) != hashes:
            raise RuntimeError("Staged source integrity failure")
        sys.path.insert(0, str(stage))

        import google.protobuf
        import ibapi
        from ibapi.contract import Contract
        from ibapi.decoder import Decoder
        from ibapi.order import Order
        from ibapi.order_state import OrderState
        from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
        from ibapi.wrapper import EWrapper

        from alphaforge.ibkr.callback_bridge import FIELDS, CallbackBridge
        from alphaforge.ibkr.observations import Policy, replay

        class Compatibility(unittest.TestCase):
            def make(self):
                policy = Policy("DU1234567", 7, 41, (5,))
                bridge = CallbackBridge(policy, client_id=5, clock=lambda: 100)
                return policy, bridge, bridge.wrapper(EWrapper)

            def test_source_and_runtime(self):
                self.assertEqual(sys.version_info[:3], (3, 12, 16))
                self.assertEqual(ibapi.__version__, "1052.1")
                self.assertEqual(Path(ibapi.__file__).parent, stage / "ibapi")
                self.assertEqual(google.protobuf.__version__, "7.36.2")
                self.assertEqual(importlib.metadata.version("protobuf"), "7.36.2")
                self.assertEqual(manifest(stage), hashes)

            def test_all_official_callback_signatures_and_interception(self):
                _, bridge, wrapper = self.make()
                for name, fields in FIELDS.items():
                    self.assertEqual(
                        tuple(inspect.signature(getattr(EWrapper, name)).parameters),
                        ("self", *fields),
                    )
                methods = inspect.getmembers(EWrapper, inspect.isfunction)
                for name, method in methods:
                    if not name.startswith("_"):
                        self.assertIn(name, type(wrapper).__dict__)
                        self.assertEqual(
                            inspect.signature(getattr(type(wrapper), name)),
                            inspect.signature(method),
                        )
                wrapper.updateAccountValue("CashBalance", "2000", "USD", "U1234567")
                report = bridge.observation()
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertIn("unsupported_callback", report.problems)
                self.assertIn(b"U1234567", report.captures[0].source)

            def test_actual_sdk_objects_form_complete_synthetic_snapshot(self):
                policy, bridge, wrapper = self.make()
                contract, order, state = Contract(), Order(), OrderState()
                contract.conId, contract.symbol = 756733, "SPY"
                contract.secType, contract.currency = "STK", "USD"
                contract.exchange, contract.primaryExchange = "SMART", "ARCA"
                order.orderId, order.clientId, order.permId = 12, 5, 998877
                order.account, order.totalQuantity, order.parentId = policy.account, Decimal("3"), 0
                state.status = "Submitted"
                wrapper.connectAck()
                wrapper.nextValidId(300)
                wrapper.managedAccounts(policy.account)
                wrapper.accountSummary(41, policy.account, "NetLiquidation", "2000.125", "USD")
                wrapper.openOrder(12, contract, order, state)
                wrapper.orderStatus(
                    12, "Submitted", Decimal("0"), Decimal("3"), 0.0, 998877, 0, 0.0, 5, "", 0.0
                )
                wrapper.position(policy.account, contract, Decimal("1.25"), 410.125)
                wrapper.accountSummaryEnd(41)
                wrapper.openOrderEnd()
                wrapper.positionEnd()
                report = bridge.observation()
                self.assertEqual(report.problems, ())
                self.assertEqual(report.status, "COMPLETE")
                self.assertEqual(report.snapshot, replay(policy, report.events))
                self.assertIn(b"softDollarTier", report.captures[4].source)
                self.assertEqual(report.snapshot.orders[0].permId, 998877)

            def test_real_decoder_dual_dispatch_preserves_wire_presence_and_blocks_completion(self):
                _, bridge, wrapper = self.make()
                message = AccountSummary(
                    reqId=41,
                    account="DU1234567",
                    tag="NetLiquidation",
                    value="2000",
                    currency="USD",
                )
                wire = message.SerializeToString(deterministic=True)
                Decoder(wrapper, 0).processAccountSummaryMsgProtoBuf(wire)
                report = bridge.observation()
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertEqual(
                    [c.name for c in report.captures], ["accountSummaryProtoBuf", "accountSummary"]
                )
                self.assertIn(wire.hex().encode(), report.captures[0].source)
                self.assertIn("unsupported_callback", report.problems)
                self.assertEqual(report.events[0].callback.reqId, 41)
                self.assertEqual(report.events[0].callback.account, "DU1234567")

            def test_os_socket_audit_and_no_client_import(self):
                import socket

                self.assertNotIn("ibapi.client", sys.modules)
                for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                    with self.assertRaises(PermissionError):
                        socket.socket(family, socket.SOCK_STREAM)

        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Compatibility)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
