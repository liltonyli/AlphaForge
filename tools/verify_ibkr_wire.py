"""Opt-in official 1052.1 wire assertions under OS and Python network denial.

Stages unchanged source using the audited source manifest. No SDK installation,
real sockets, DNS, TWS, credentials or account access. See the wire V1 document.
"""

import argparse
import hashlib
import importlib.metadata
import io
import json
import logging
import shutil
import socket
import sys
import tempfile
import time
import unittest
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from threading import Condition


def deny_socket(event: str, args: tuple[object, ...]) -> None:
    if event.startswith("socket."):
        raise PermissionError("Wire verification forbids real socket operations")


class FakeSocket:
    """Scripted peer, not a socket subclass; full outbound bytes drive replies.

    Independent frame parsing checks the wire, rather than trusting operation
    names supplied by the adapter. No server or listening socket is created.
    """

    def __init__(
        self,
        version=200,
        *,
        account="DU1234567",
        reply=None,
        short=7,
        handshake=None,
        preloaded=b"",
        fragment=17,
    ):
        self.version, self.account, self.reply = version, account, reply
        self.short, self.fragment = short, fragment
        self.handshake = handshake
        self.preloaded = preloaded
        self.received = bytearray()
        self.inbound = bytearray()
        self.frames = []
        self.condition = Condition()
        self.closed = False
        self.timeout = 0.05
        self.endpoint = None
        self.fail_close = False

    @staticmethod
    def framed(body):
        return len(body).to_bytes(4, "big") + body

    def classic(self, code, *fields):
        payload = b"".join(str(field).encode() + b"\0" for field in fields)
        code = code.to_bytes(4, "big") if self.version >= 201 else str(code).encode() + b"\0"
        return self.framed(code + payload)

    def settimeout(self, timeout):
        assert 0 < timeout <= 2.0
        self.timeout = timeout

    def connect(self, endpoint):
        self.endpoint = endpoint

    def push(self, data):
        with self.condition:
            self.inbound.extend(data)
            self.condition.notify_all()

    def send(self, data):
        if self.short == 0:
            return 0
        with self.condition:
            n = min(self.short, len(data))
            self.received.extend(data[:n])
            if not self.frames:
                if len(self.received) < 8:
                    return n
                assert self.received[:4] == b"API\0"
                size = int.from_bytes(self.received[4:8], "big")
                if len(self.received) < size + 8:
                    return n
                hello = bytes(self.received[: size + 8])
                assert hello == b"API\0" + self.framed(b"v100..226")
                del self.received[: size + 8]
                self.frames.append(("hello", hello))
                body = (
                    self.handshake
                    if self.handshake is not None
                    else (str(self.version).encode() + b"\0Synthetic UTC\0")
                )
                self.push(self.framed(body) + self.preloaded)
            while len(self.received) >= 4:
                size = int.from_bytes(self.received[:4], "big")
                if len(self.received) < size + 4:
                    break
                frame = bytes(self.received[4 : size + 4])
                del self.received[: size + 4]
                if self.version >= 201:
                    code, payload = int.from_bytes(frame[:4], "big"), frame[4:]
                else:
                    code, payload = frame.split(b"\0", 1)
                    code = int(code)
                self.frames.append((code, payload))
                response = self.reply(self, code) if self.reply else self.default_reply(code)
                if response:
                    self.push(response)
            return n

    def default_reply(self, code):
        if code in {71, 271}:
            return self.classic(9, 1, 300) + self.classic(15, 1, self.account)
        if code in {62, 262}:
            return self.classic(
                63, 1, 41, self.account, "NetLiquidation", "2000.125", "USD"
            ) + self.classic(64, 1, 41)
        if code in {61, 261}:
            return self.classic(
                61,
                3,
                self.account,
                756733,
                "SPY",
                "STK",
                "",
                0,
                "",
                "",
                "SMART",
                "USD",
                "SPY",
                "SPY",
                "1.25",
                "410.125",
            ) + self.classic(62, 1)
        if code in {16, 216}:
            return self.classic(53, 1)  # Explicitly synthetic empty API-order set.
        assert code in {63, 64, 263, 264}, f"Forbidden outbound ID {code}"
        return b""

    def open_order(self):
        """Independent server-200 STK/LMT fixture; zeros are synthetic values.

        Field groups follow the inspected classic OpenOrder protocol, rather
        than generating a fixture by running the implementation under test.
        """
        assert self.version == 200
        groups = [
            [12],  # Order ID; container-capable server has no version field.
            [756733, "SPY", "STK", "", 0, "", "", "SMART", "USD", "SPY", "SPY"],
            ["BUY", "3", "LMT", 410.125, 0, "DAY", "", self.account, "O", 0, "", 5, 998877],
            [0, 0, 0, "", ""],  # Outside RTH, hidden, discretionary, after, shares allocation.
            ["", "", "", "", ""],  # FA group/method/percentage, model, good-till.
            ["", 0, "", 0, "", -1, 0],  # Rule80A, offset, settling, short sale, auction.
            [0, 0, 0, 0, 0, 0],  # Box, stock range, display.
            [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],  # Block through trigger method.
            [0, 0, "", 0, 0, 0],  # Volatility; no delta-neutral order.
            [0, 0, 0, 0],  # Trail and basis points.
            ["", 0, 0, 0],  # Combo description/counts, smart routing count.
            [0, 0, 0, "", 0, "", "", 0, 0, "", 0],  # Scale, hedge, clearing, algo, solicited.
            [0, "Submitted"],  # whatIf=false, order state.
            ["", "", "", "", "", "", "", "", ""],  # Before/change/after margin strings.
            [0, 0, 0, "USD"],  # Fees and currency.
            ["USD", 0, 0, 0, 0, 0, 0, 0, 0, 0, "3", "", 0],  # Outside RTH preview; no allocations.
            [""],  # Warning.
            [0, 0, 0],  # Randomize size/price, conditions count.
            ["", 0, 0, 0, 0, 0, 0, 0],  # Adjusted order fields.
            ["", "", "", 0],  # Soft-dollar tier and cash quantity.
            [0, 0, 0, 0, 0, 0, 0],  # Hedge/OMS/discretionary/price algo/duration/ATS/parent.
            [0, 0, 0, 0, 0],  # Peg-best/peg-mid attributes.
            ["", 0, "", 0, "", 0, "", 0],  # Customer through CME, submitter, imbalance.
        ]
        return self.classic(5, *(value for group in groups for value in group))

    def recv(self, size):
        with self.condition:
            if not self.inbound and not self.closed:
                self.condition.wait(timeout=min(self.timeout, 0.01))
            if self.closed:
                return b""
            if not self.inbound:
                raise TimeoutError("Synthetic peer idle")
            n = min(size, self.fragment, len(self.inbound))
            result = bytes(self.inbound[:n])
            del self.inbound[:n]
            return result

    def close(self):
        with self.condition:
            if self.fail_close:
                raise OSError("Synthetic close failure")
            self.closed = True
            self.condition.notify_all()

    def fileno(self):
        return -1 if self.closed else 123456


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    parser.add_argument(
        "--handshake-only",
        action="store_true",
        help="Run handshake-only assertions using the same verified SDK stage",
    )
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
    with tempfile.TemporaryDirectory(prefix="alphaforge-wire-sdk-", dir="/tmp") as temporary:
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
        from ibapi import comm, server_versions
        from ibapi.client import EClient
        from ibapi.decoder import Decoder
        from ibapi.protobuf.AccountSummary_pb2 import AccountSummary
        from ibapi.protobuf.ConfigResponse_pb2 import ConfigResponse
        from ibapi.reader import EReader
        from ibapi.server_versions import MIN_SERVER_VER_CONFIG
        from ibapi.wrapper import EWrapper

        from alphaforge.ibkr import runtime_lease
        from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
        from alphaforge.ibkr.observations import ObservationError, replay
        from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter, SDKBindings
        from alphaforge.ibkr.wire_transport import WireTrace, _controlled_activation

        runtime_lease.LEASE_ROOT = root / "private-leases"
        config = CollectorConfig(
            PaperEndpoint("127.0.0.1", 7497, "paper_tws"), "DU1234567", 5, 41, (5,)
        )
        sdk = SDKBindings(
            EClient,
            EWrapper,
            EReader,
            Decoder,
            comm,
            server_versions.MIN_CLIENT_VER,
            server_versions.MAX_CLIENT_VER,
        )

        if args.handshake_only:
            from verify_ibkr_handshake import check_handshake

            return check_handshake(sdk, config)

        class WireSDK(unittest.TestCase):
            def make(self, peer=None, *, cfg=config, clock=None, start=True):
                peer = peer or FakeSocket()
                adapter = PaperReadOnlyWireAdapter(
                    cfg, sdk=sdk, **({"clock": clock} if clock else {})
                )
                self.addCleanup(adapter.close)
                if start:
                    adapter._start_with_activation(_controlled_activation(cfg, lambda: peer))
                return adapter, peer

            def until(self, adapter, predicate=lambda report: report.finished):
                end = time.monotonic() + 3
                while time.monotonic() < end:
                    report = adapter.pump()
                    if predicate(report):
                        return report
                    time.sleep(0.001)
                self.fail(f"Controlled wire did not reach expected state: {adapter.poll()}")

            def test_source_environment_and_no_real_socket(self):
                self.assertEqual(sys.version_info[:3], (3, 12, 16))
                self.assertEqual(ibapi.__version__, "1052.1")
                self.assertEqual(google.protobuf.__version__, "7.36.2")
                self.assertEqual(importlib.metadata.version("protobuf"), "7.36.2")
                self.assertEqual(Path(ibapi.__file__).resolve().parent, root / "ibapi")
                self.assertEqual(manifest(root), hashes)
                for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
                    with self.assertRaises(PermissionError):
                        socket.socket(family, socket.SOCK_STREAM)

            def test_actual_connect_fragmented_classic_dispatch_ingress_cleanup(self):
                adapter, peer = self.make()
                report = self.until(adapter)
                self.assertEqual(report.status, "COMPLETE", report)
                self.assertEqual(report.server_version, 200)
                self.assertEqual(peer.endpoint, ("127.0.0.1", 7497))
                self.assertEqual(
                    [item[0] for item in peer.frames], ["hello", 71, 62, 63, 61, 64, 16]
                )
                self.assertEqual(peer.frames[1][1], b"2\x005\x00\x00")
                self.assertEqual(peer.frames[2][1], b"1\x0041\x00All\x00NetLiquidation\x00")
                self.assertTrue(
                    all(d.outcome == "written_to_transport" for d in report.dispatches[:-1])
                )
                self.assertEqual(report.dispatches[-1].outcome, "transport_closed")
                raw = adapter._collector._bridge.observation()
                self.assertEqual(
                    [c.name for c in raw.captures],
                    [
                        "connectAck",
                        "nextValidId",
                        "managedAccounts",
                        "accountSummary",
                        "accountSummaryEnd",
                        "position",
                        "positionEnd",
                        "openOrderEnd",
                        "connectionClosed",
                    ],
                )
                prefix = raw.events[:-1]
                self.assertEqual(replay(raw.policy, prefix).positions[0].position, Decimal("1.25"))
                self.assertTrue(peer.closed and adapter._port.closed)
                self.assertIsNone(adapter._lease._fd)
                self.assertEqual(report.evidence_kind, "controlled_fake_wire")
                self.assertFalse(
                    report.execution_authorized
                    or report.paper_verified
                    or report.readonly_verified
                    or report.session_open
                )
                self.assertNotIn(config.account, repr(report) + json.dumps(asdict(report)))

            def test_raw_integer_id_classic_frames(self):
                adapter, _ = self.make(FakeSocket(201))
                self.assertEqual(self.until(adapter).status, "COMPLETE")

            def test_debug_logging_cannot_export_raw_fields_or_modify_sdk_globals(self):
                decoder_decode = Decoder.processPositionDataMsg.__globals__["decode"]
                sdk_connection = EClient.connect.__globals__["Connection"]
                logger = logging.getLogger("ibapi")
                previous_level = logger.level
                output = io.StringIO()
                handler = logging.StreamHandler(output)
                logger.addHandler(handler)
                logger.setLevel(logging.DEBUG)
                try:

                    def reply(peer, code):
                        if code == 16:
                            return (
                                peer.open_order()
                                + peer.classic(
                                    3, 12, "Submitted", "0", "3", 0, 998877, 0, 0, 5, "", 0
                                )
                                + peer.classic(53, 1)
                            )
                        return peer.default_reply(code)

                    adapter, _ = self.make(FakeSocket(reply=reply))
                    self.assertEqual(self.until(adapter).status, "COMPLETE")
                    self.assertNotIn(config.account, output.getvalue())
                    self.assertNotIn("2000.125", output.getvalue())
                    self.assertNotIn("998877", output.getvalue())
                    self.assertIs(
                        Decoder.processPositionDataMsg.__globals__["decode"], decoder_decode
                    )
                    self.assertIs(EClient.connect.__globals__["Connection"], sdk_connection)
                finally:
                    logger.removeHandler(handler)
                    logger.setLevel(previous_level)

            def test_native_open_order_with_and_without_status(self):
                for with_status in (True, False):

                    def reply(peer, code, with_status=with_status):
                        if code == 16:
                            status = (
                                peer.classic(
                                    3, 12, "Submitted", "0", "3", 0, 998877, 0, 0, 5, "", 0
                                )
                                if with_status
                                else b""
                            )
                            return peer.open_order() + status + peer.classic(53, 1)
                        return peer.default_reply(code)

                    adapter, _ = self.make(FakeSocket(reply=reply))
                    report = self.until(adapter)
                    self.assertEqual(
                        report.status, "COMPLETE" if with_status else "INCOMPLETE", report
                    )
                    raw = adapter._collector._bridge.observation()
                    self.assertIn("openOrder", [capture.name for capture in raw.captures])
                    if with_status:
                        self.assertEqual(
                            replay(raw.policy, raw.events[:-1]).orders[0].permId, 998877
                        )
                    else:
                        self.assertIn("reducer:incomplete_orders", raw.problems)
                        self.assertNotIn("orderStatus", [capture.name for capture in raw.captures])

            def test_actual_modern_protobuf_outbound(self):
                adapter, peer = self.make(FakeSocket(226))
                report = self.until(adapter)
                self.assertEqual(report.status, "COMPLETE", report)
                self.assertEqual(
                    [item[0] for item in peer.frames], ["hello", 271, 262, 263, 261, 264, 216]
                )
                self.assertTrue(all(frame.encoding == "protobuf" for frame in adapter._port.frames))

            def test_native_duplicate_and_out_of_order_markers(self):
                def duplicates(peer, code):
                    response = peer.default_reply(code)
                    return peer.classic(9, 1, 300) + response if code == 71 else response

                adapter, _ = self.make(FakeSocket(reply=duplicates))
                report = self.until(adapter)
                self.assertEqual(report.status, "COMPLETE", report)
                self.assertEqual(
                    sum(d.operation == "reqAccountSummary" for d in report.dispatches), 1
                )

                def reversed_summary(peer, code):
                    if code == 62:
                        return peer.classic(64, 1, 41) + peer.classic(
                            63, 1, 41, config.account, "NetLiquidation", "2000", "USD"
                        )
                    return peer.default_reply(code)

                adapter, _ = self.make(FakeSocket(reply=reversed_summary))
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")

            def test_native_invalid_financial_numbers_remain_original(self):
                for value in ("NaN", "Infinity", "", "not-a-number"):

                    def reply(peer, code, value=value):
                        if code == 62:
                            return peer.classic(
                                63, 1, 41, config.account, "NetLiquidation", value, "USD"
                            )
                        return peer.default_reply(code)

                    adapter, _ = self.make(FakeSocket(reply=reply))
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    captures = adapter._collector._bridge.observation().captures
                    self.assertIn("accountSummary", [capture.name for capture in captures])
                    self.assertIsNone(report.initial_snapshot)

            def test_conflicting_native_order_identity(self):
                def reply(peer, code):
                    if code == 16:
                        return (
                            peer.open_order()
                            + peer.classic(3, 12, "Submitted", "0", "3", 0, 112233, 0, 0, 5, "", 0)
                            + peer.classic(53, 1)
                        )
                    return peer.default_reply(code)

                adapter, _ = self.make(FakeSocket(reply=reply))
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                raw = adapter._collector._bridge.observation()
                self.assertIn("orderStatus", [capture.name for capture in raw.captures])

            def test_native_late_subscription_update_after_cancel(self):
                def reply(peer, code):
                    if code == 63:
                        return peer.classic(
                            63, 1, 41, config.account, "NetLiquidation", "2001", "USD"
                        )
                    return peer.default_reply(code)

                adapter, peer = self.make(FakeSocket(reply=reply))
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                self.assertIn(63, [item[0] for item in peer.frames])
                raw = adapter._collector._bridge.observation()
                self.assertEqual(sum(c.name == "accountSummary" for c in raw.captures), 2)

            def test_pending_bytes_at_complete_cannot_be_discarded(self):
                def reply(peer, code):
                    if code == 16:
                        return peer.classic(53, 1) + peer.classic(15, 1, "DU7654321")
                    return peer.default_reply(code)

                adapter, _ = self.make(FakeSocket(reply=reply, fragment=4096))
                report = self.until(adapter)
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertIn("wire_pending_ingress_at_close", report.problems)
                self.assertIsNone(report.initial_snapshot)
                self.assertTrue(any(b"DU7654321" in r.data for r in adapter._port.trace.records))

            def test_unrecognized_native_account_callback_is_retained(self):
                def reply(peer, code):
                    if code == 62:
                        return peer.classic(6, 2, "NetLiquidation", "2000", "USD", "DU7654321")
                    return peer.default_reply(code)

                adapter, _ = self.make(FakeSocket(reply=reply))
                report = self.until(adapter)
                self.assertEqual(report.status, "INCOMPLETE")
                raw = adapter._collector._bridge.observation()
                self.assertIn("updateAccountValue", [c.name for c in raw.captures])
                self.assertTrue(any(b"DU7654321" in c.source for c in raw.captures))

            def test_lost_lease_cannot_transmit_or_publish(self):
                adapter, peer = self.make(FakeSocket(reply=lambda peer, code: b""))
                lease_path = runtime_lease.LEASE_ROOT / "client-5.lock"
                lease_path.rename(runtime_lease.LEASE_ROOT / "old.lock")
                lease_path.touch(mode=0o600)
                report = self.until(adapter)
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertTrue(peer.closed)
                self.assertEqual(len(peer.frames), 2)

            def test_connection_deadline_and_peer_disconnect(self):
                clock = [100]

                class SlowConnect(FakeSocket):
                    def connect(self, endpoint):
                        super().connect(endpoint)
                        clock[0] += 2_000_000_000

                adapter, peer = self.make(SlowConnect(), clock=lambda: clock[0])
                self.assertEqual(adapter.poll().status, "INCOMPLETE")
                self.assertTrue(peer.closed)
                self.assertEqual(peer.frames, [])

                class Disconnect(FakeSocket):
                    def default_reply(self, code):
                        if code == 62:
                            self.close()
                            return b""
                        return super().default_reply(code)

                adapter, peer = self.make(Disconnect())
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                self.assertTrue(peer.closed)

            def test_wrong_live_and_additional_account(self):
                for account in ("DU7654321", "U1234567", "DU1234567,DU7654321"):
                    with self.subTest(account=account):
                        adapter, peer = self.make(FakeSocket(account=account))
                        report = self.until(adapter)
                        self.assertEqual(report.status, "INCOMPLETE")
                        self.assertNotIn(62, [item[0] for item in peer.frames])
                        self.assertTrue(peer.closed)

            def test_handshake_shape_and_version_rejected(self):
                for body in (b"99\0UTC\0", b"227\0UTC\0", b"bad\0UTC\0", b"200\0", b"200\0\0"):
                    with self.subTest(body=body):
                        adapter, peer = self.make(FakeSocket(handshake=body))
                        self.assertEqual(adapter.poll().status, "INCOMPLETE")
                        self.assertTrue(peer.closed)
                        self.assertEqual(len(peer.frames), 1)
                        self.assertIsNone(adapter._lease._fd)

            def test_duplicate_client_id_lease(self):
                adapter, peer = self.make(FakeSocket(reply=lambda peer, code: b""))
                second, _ = self.make(start=False)
                with self.assertRaises(ValueError):
                    second._start_with_activation(_controlled_activation(config, FakeSocket))
                self.assertFalse(peer.closed)
                adapter.close()

            def test_forbidden_methods_and_wrong_outbound_message(self):
                for name in (
                    "connect",
                    "run",
                    "placeOrder",
                    "cancelOrder",
                    "reqGlobalCancel",
                    "reqOpenOrders",
                    "reqAutoOpenOrders",
                    "reqConfigProtoBuf",
                    "updateConfigProtoBuf",
                    "startApi",
                    "sendMsg",
                ):
                    with self.subTest(name=name):
                        adapter, peer = self.make(FakeSocket(reply=lambda peer, code: b""))
                        before = tuple(peer.frames)
                        with self.assertRaises(ObservationError):
                            getattr(adapter._port._client, name)(3, "synthetic")
                        self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                        self.assertEqual(tuple(peer.frames), before)
                adapter, peer = self.make(FakeSocket(reply=lambda peer, code: b""))
                adapter._port._active = "reqAccountSummary"
                with self.assertRaises(ObservationError):
                    adapter._port._client.sendMsg(3, "forbidden")
                adapter._port._active = None
                self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                self.assertNotIn(3, [item[0] for item in peer.frames])

            def test_request_window_uses_acquisition_not_decoder_order(self):
                peer = FakeSocket(fragment=4096)
                peer.preloaded = peer.classic(
                    63, 1, 41, config.account, "NetLiquidation", "2000", "USD"
                )
                adapter, _ = self.make(peer)
                report = self.until(adapter)
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertIn("callback_without_acquired_request_window", report.problems)
                self.assertTrue(
                    any(b"NetLiquidation" in r.data for r in adapter._port.trace.records)
                )

            def test_missing_and_wrong_request_end_markers(self):
                for marker in (b"", FakeSocket().classic(64, 1, 42)):

                    def reply(peer, code, marker=marker):
                        if code == 62:
                            return (
                                peer.classic(
                                    63, 1, 41, config.account, "NetLiquidation", "2000", "USD"
                                )
                                + marker
                            )
                        return peer.default_reply(code)

                    clock = [100]
                    adapter, peer = self.make(FakeSocket(reply=reply), clock=lambda c=clock: c[0])
                    self.until(
                        adapter,
                        lambda r: any(d.operation == "reqAccountSummary" for d in r.dispatches),
                    )
                    # No marker can authorize positions. Expire the bounded window.
                    clock[0] += config.limits.timeout_ns
                    report = self.until(adapter)
                    self.assertEqual(report.status, "INCOMPLETE")
                    self.assertNotIn(61, [item[0] for item in peer.frames])

            def test_real_protobuf_dual_dispatch_completes_with_native_end(self):
                def reply(peer, code):
                    if code == 262:
                        proto = AccountSummary(
                            reqId=41,
                            account=config.account,
                            tag="NetLiquidation",
                            value="2000",
                            currency="USD",
                        )
                        return comm.make_msg_proto(
                            263, proto.SerializeToString(deterministic=True)
                        ) + peer.classic(64, 1, 41)
                    return peer.default_reply(code)

                adapter, _ = self.make(FakeSocket(226, reply=reply))
                report = self.until(adapter)
                self.assertEqual(report.status, "COMPLETE")
                names = [c.name for c in adapter._collector._bridge.observation().captures]
                self.assertIn("accountSummaryProtoBuf", names)
                self.assertIn("accountSummary", names)
                self.assertIsNotNone(report.initial_snapshot)

            def test_config_presence_is_not_paper_authentication(self):
                self.assertEqual(MIN_SERVER_VER_CONFIG, 219)
                response = ConfigResponse(reqId=42)
                self.assertFalse(response.HasField("api"))
                response.api.settings.SetInParent()
                self.assertFalse(response.api.settings.HasField("readOnlyApi"))
                for value in (False, True):
                    response.api.settings.readOnlyApi = value
                    restored = ConfigResponse.FromString(response.SerializeToString())
                    self.assertTrue(restored.api.settings.HasField("readOnlyApi"))
                    self.assertEqual(restored.api.settings.readOnlyApi, value)
                adapter, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
                adapter.receive(adapter.generation, "configResponseProtoBuf", response)
                self.assertEqual(adapter.poll().status, "INCOMPLETE")
                self.assertFalse(adapter.poll().readonly_verified or adapter.poll().paper_verified)

            def test_timeout_cleanup_and_delayed_callback(self):
                clock = [100]
                adapter, peer = self.make(
                    FakeSocket(reply=lambda peer, code: b""), clock=lambda: clock[0]
                )
                clock[0] += config.limits.timeout_ns
                report = self.until(adapter)
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertTrue(peer.closed)
                adapter.receive(adapter.generation, "managedAccounts", config.account)
                self.assertIn("callback_after_finish", adapter.poll().problems)

            def test_reader_deadline_fences_without_pump_supervision(self):
                clock = [100]
                adapter, peer = self.make(
                    FakeSocket(reply=lambda peer, code: b""), clock=lambda: clock[0]
                )
                clock[0] += config.limits.timeout_ns
                end = time.monotonic() + 1
                while not peer.closed and time.monotonic() < end:
                    time.sleep(0.001)
                self.assertTrue(peer.closed)
                self.assertEqual(adapter.poll().status, "INCOMPLETE")
                self.assertIn("wire_deadline", adapter.poll().problems)

            def test_decoder_interruption_fences_and_reraises(self):
                adapter, peer = self.make()

                def interrupt(packet):
                    raise KeyboardInterrupt("Synthetic decoder interruption")

                adapter._port.decode = interrupt
                end = time.monotonic() + 1
                while not adapter._port.queue.pending() and time.monotonic() < end:
                    time.sleep(0.001)
                self.assertTrue(adapter._port.queue.pending())
                with self.assertRaises(KeyboardInterrupt):
                    adapter.pump()
                self.assertTrue(peer.closed)
                self.assertEqual(adapter.poll().status, "INCOMPLETE")

            def test_generation_and_direct_ingress_cannot_claim_wire_evidence(self):
                adapter, _ = self.make(FakeSocket(reply=lambda peer, code: b""))
                adapter.receive(adapter.generation + 1, "managedAccounts", config.account)
                report = adapter.poll()
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertIn("callback_without_wire_packet", report.problems)
                self.assertEqual(
                    adapter._collector._bridge.observation().captures[-2].generation,
                    adapter.generation + 1,
                )

            def test_no_callback_decoder_drop_is_incomplete(self):
                def reply(peer, code):
                    return peer.classic(9, 1) if code == 71 else b""

                adapter, _ = self.make(FakeSocket(reply=reply))
                report = self.until(adapter)
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertIn("sdk_packet_decode_failed_or_no_callback", report.problems)

            def test_deterministic_replay_source_unchanged_and_redaction(self):
                digests, events = [], []
                for _ in range(2):
                    adapter, peer = self.make(clock=lambda: 100)
                    report = self.until(adapter)
                    self.assertEqual(report.status, "COMPLETE")
                    # Independent acquisitions may interleave reader/writer
                    # differently. Replay preserves the actual trace order;
                    # only equal wire/callback streams must match across runs.
                    trace = WireTrace(lambda: 100, max_records=2048, max_bytes=1_048_576)
                    for record in adapter._port.trace.records:
                        trace.add(
                            record.direction,
                            record.operation,
                            record.data,
                            written=record.written_bytes,
                            complete=record.complete,
                        )
                    self.assertEqual(trace.digest(), report.wire_sha256)
                    digests.append(
                        hashlib.sha256(
                            b"".join(r.data for r in trace.records if r.direction == "outbound")
                        ).hexdigest()
                    )
                    events.append(
                        tuple(c.source for c in adapter._collector._bridge.observation().captures)
                    )
                    raw = adapter._collector._bridge.observation()
                    self.assertEqual(
                        replay(raw.policy, raw.events[:-1]), replay(raw.policy, raw.events[:-1])
                    )
                    peer.account = "U7654321"
                    self.assertEqual(report, adapter.poll())
                self.assertEqual(digests[0], digests[1])
                self.assertEqual(events[0], events[1])

            def test_zero_partial_write_and_physical_close_failure(self):
                adapter, peer = self.make(FakeSocket(short=0))
                self.assertEqual(adapter.poll().status, "INCOMPLETE")
                self.assertTrue(peer.closed)
                self.assertTrue(any(not r.complete for r in adapter._port.trace.records))
                adapter, peer = self.make(FakeSocket(reply=lambda peer, code: b""))
                peer.fail_close = True
                with self.assertRaises(ObservationError):
                    adapter.close()
                self.assertIsNotNone(adapter._lease._fd)  # Cannot relinquish an active descriptor.
                self.assertFalse(adapter._port.closed)
                peer.fail_close = False
                adapter._port.close()
                adapter._lease.close()

            def test_subscription_late_update_and_native_error(self):
                for code in (62, 61):

                    def reply(peer, operation, code=code):
                        if operation == code:
                            return peer.default_reply(operation) + peer.classic(
                                4, 2, -1, 1100, "Synthetic", ""
                            )
                        return peer.default_reply(operation)

                    adapter, _ = self.make(FakeSocket(reply=reply))
                    self.assertEqual(self.until(adapter).status, "INCOMPLETE")
                    self.assertIn(
                        "error", [c.name for c in adapter._collector._bridge.observation().captures]
                    )

        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(WireSDK)
        )
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
