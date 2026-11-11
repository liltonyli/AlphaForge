"""Assertions against a copied official SDK, with OS-enforced isolation."""

import ast
import importlib
import importlib.metadata
import json
import os
import pkgutil
import socket
import sys
import unittest
from pathlib import Path

ROOT = Path(sys.prefix).parent


def deny_socket(event: str, args: tuple[object, ...]) -> None:
    if event.startswith("socket."):
        raise PermissionError("Offline SDK validation forbids socket access")


sys.addaudithook(deny_socket)


class SDKValidation(unittest.TestCase):
    def test_isolation(self) -> None:
        self.assertFalse(
            any(
                k
                for k in os.environ
                if any(x in k.upper() for x in ("TOKEN", "SECRET", "PASSWORD", "API_KEY"))
            )
        )
        for path in [
            "/Users/tonyli/.aws/credentials",
            "/Users/tonyli/.ssh/id_rsa",
            "/Users/tonyli/Desktop/AlphaForge/AlphaForge/.env",
        ]:
            with self.assertRaises((PermissionError, FileNotFoundError)):
                open(path, "rb")
        with self.assertRaises(PermissionError):
            open("/Users/tonyli/Applications/TWS API 1052.01/source/pythonclient/setup.py", "rb")
        for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
            with self.assertRaises(PermissionError):
                socket.socket(family, socket.SOCK_STREAM)

    def test_identity_and_dependency(self) -> None:
        import google.protobuf
        import ibapi

        self.assertEqual(sys.version_info[:3], (3, 12, 16))
        self.assertEqual(ibapi.__version__, "1052.1")
        self.assertEqual(
            Path(ibapi.__file__).resolve().parent, ROOT / "venv/lib/python3.12/site-packages/ibapi"
        )
        self.assertEqual(google.protobuf.__version__, "7.36.2")
        self.assertEqual(importlib.metadata.version("protobuf"), "7.36.2")
        setup = ast.parse((ROOT / "sdk_setup.py").read_text())
        call = next(
            n
            for n in ast.walk(setup)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "setup"
        )
        kw = {n.arg: n.value for n in call.keywords}
        self.assertEqual(ast.literal_eval(kw["name"]), "ibapi")
        self.assertEqual(ast.literal_eval(kw["install_requires"]), ["protobuf==7.36.2"])
        self.assertEqual(ast.literal_eval(kw["author"]), "Interactive Brokers LLC")

    def test_disconnected_client(self) -> None:
        from ibapi.client import EClient
        from ibapi.wrapper import EWrapper

        wrapper = EWrapper()
        client = EClient(wrapper)
        self.assertIs(client.wrapper, wrapper)
        self.assertFalse(client.isConnected())
        self.assertIsNone(client.conn)

    def test_all_protobuf_imports(self) -> None:
        import ibapi.protobuf

        names = sorted(
            m.name for m in pkgutil.iter_modules(ibapi.protobuf.__path__) if m.name.endswith("_pb2")
        )
        self.assertEqual(len(names), 200)
        for name in names:
            with self.subTest(module=name):
                module = importlib.import_module("ibapi.protobuf." + name)
                self.assertTrue(module.DESCRIPTOR.message_types_by_name)

    def test_nonempty_callback_protobuf_roundtrips(self) -> None:
        names = [
            "ManagedAccounts",
            "AccountSummary",
            "AccountSummaryEnd",
            "OpenOrder",
            "OrderStatus",
            "OpenOrdersEnd",
            "Position",
            "PositionEnd",
            "ErrorMessage",
        ]
        exercised = {}
        for name in names:
            module = importlib.import_module("ibapi.protobuf." + name + "_pb2")
            cls = getattr(module, name)
            message = cls()
            values = {}
            for field in message.DESCRIPTOR.fields:
                if field.is_repeated or field.type == field.TYPE_MESSAGE:
                    continue
                value = {
                    field.TYPE_STRING: "SYNTHETIC-" + field.name,
                    field.TYPE_BOOL: True,
                    field.TYPE_DOUBLE: 12.5,
                    field.TYPE_FLOAT: 12.5,
                    field.TYPE_BYTES: b"synthetic",
                }.get(field.type, 123)
                setattr(message, field.name, value)
                values[field.name] = value
            if not values:
                self.assertEqual(len(message.DESCRIPTOR.fields), 0)
                self.assertEqual(message.SerializeToString(), b"")
                continue
            wire = message.SerializeToString(deterministic=True)
            self.assertTrue(wire)
            restored = cls.FromString(wire)
            self.assertEqual(restored, message)
            for key, value in values.items():
                self.assertTrue(restored.HasField(key))
                self.assertEqual(getattr(restored, key), value)
            exercised[name] = values
        self.assertEqual(set(exercised), set(names) - {"OpenOrdersEnd", "PositionEnd"})
        print("ROUNDTRIP_FIELDS=" + json.dumps(exercised, sort_keys=True))

    def test_nested_order_and_position_roundtrips(self) -> None:
        from ibapi.protobuf.OpenOrder_pb2 import OpenOrder
        from ibapi.protobuf.Position_pb2 import Position

        message = OpenOrder(orderId=12)
        message.contract.conId = 756733
        message.contract.symbol = "SPY"
        message.contract.secType = "STK"
        message.contract.currency = "USD"
        message.order.account = "DUSYNTHETIC"
        message.order.clientId = 5
        message.order.permId = 998877
        message.order.totalQuantity = "3.125"
        message.orderState.status = "Submitted"
        restored = OpenOrder.FromString(message.SerializeToString(deterministic=True))
        self.assertEqual(restored, message)
        self.assertEqual(restored.contract.conId, 756733)
        self.assertEqual(restored.order.account, "DUSYNTHETIC")
        self.assertEqual(restored.order.totalQuantity, "3.125")
        self.assertEqual(restored.order.clientId, 5)
        self.assertEqual(restored.order.permId, 998877)
        self.assertEqual(restored.orderState.status, "Submitted")
        position = Position(account="DUSYNTHETIC", position="-1.25", avgCost=410.125)
        position.contract.CopyFrom(message.contract)
        self.assertEqual(Position.FromString(position.SerializeToString()), position)

    def test_incompatibility_detection(self) -> None:
        from google.protobuf import runtime_version as rv

        with self.assertRaises(rv.VersionError):
            rv.ValidateProtobufRuntimeVersion(
                rv.Domain.PUBLIC, 99, 0, 0, "", "synthetic_incompatible.proto"
            )
        module = importlib.import_module("ibapi.protobuf.AccountSummary_pb2")
        from google.protobuf.message import DecodeError

        with self.assertRaises(DecodeError):
            module.AccountSummary.FromString(b"\xff")


if __name__ == "__main__":
    unittest.main(verbosity=2)
