"""Official 1052.1 adversaries for the H1/H2 audit counterexamples. Fake I/O only."""

import argparse
import sys
import tempfile
import time
import unittest
from pathlib import Path
from threading import current_thread, main_thread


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

    from alphaforge.ibkr import runtime_lease
    from alphaforge.ibkr.collector import CollectorConfig, PaperEndpoint
    from alphaforge.ibkr.sdk_source import stage_sdk
    from alphaforge.ibkr.wire import PaperReadOnlyWireAdapter
    from alphaforge.ibkr.wire_transport import _controlled_activation

    with tempfile.TemporaryDirectory(prefix="alphaforge-remediation-sdk-", dir="/tmp") as tmp:
        runtime_lease.LEASE_ROOT = Path(tmp) / "leases"
        with stage_sdk(args.sdk_source) as sdk:
            config = CollectorConfig(
                PaperEndpoint("127.0.0.1", 7497, "paper_tws"), "DU1234567", 5, 41, (5,)
            )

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
                                peer.framed(data[4 : 4 + size] + b"UNEXPECTED\x00")
                                + data[4 + size :]
                            )
                        return data

                    adapter = self.make(FakeSocket(reply=reply))
                    report = self.until(adapter)
                    self.assertEqual(
                        report.status, "COMPLETE" if args.reproduce_rejected else "INCOMPLETE"
                    )
                    self.assertTrue(
                        any(b"UNEXPECTED\x00" in r.data for r in adapter._port.trace.records)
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
                                    body, data = (data[4 : 4 + size], data[4 + size :])
                                    if int(body.split(b"\x00", 1)[0]) == target:
                                        body = (
                                            body + b"TRAILING\x00"
                                            if mutation == "extra"
                                            else body.rsplit(b"\x00", 2)[0] + b"\x00"
                                        )
                                    result.extend(peer.framed(body))
                                return bytes(result)

                            with self.subTest(target=target, mutation=mutation):
                                adapter = self.make(FakeSocket(reply=reply))
                                report = self.until(adapter)
                                self.assertEqual(report.status, "INCOMPLETE")
                                self.assertIsNone(report.initial_snapshot)

            result = unittest.TextTestRunner(verbosity=2).run(
                unittest.defaultTestLoader.loadTestsFromTestCase(RemediationSDK)
            )
            return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
