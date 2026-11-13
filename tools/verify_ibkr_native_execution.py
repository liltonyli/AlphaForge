"""Pinned SDK 1052.1 native evidence against fictional FakeSocket ingress only.

Run with isolated Python, --sdk-source pointing to the official pythonclient.
No requests, outgoing bytes, real sockets, credentials or private evidence.
"""

import argparse
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-source", required=True, type=Path)
    parser.add_argument("--reproduce-rejected", action="store_true")
    parser.add_argument("--reproduce-f1", action="store_true")
    parser.add_argument("--f1-only", action="store_true")
    parser.add_argument("--f1-synthetic-journals", type=Path)
    parser.add_argument("--f23-only", action="store_true")
    parser.add_argument("--reproduce-f23", action="store_true")
    parser.add_argument("--f23-synthetic-journals", type=Path)
    args = parser.parse_args()

    def deny(event, arguments):
        if event.startswith("socket."):
            raise PermissionError("Native evidence verification forbids real sockets")

    sys.addaudithook(deny)
    sys.path[:0] = [
        str(Path(__file__).resolve().parents[1] / "src"),
        str(Path(__file__).resolve().parent),
    ]
    from verify_ibkr_wire import FakeSocket

    from alphaforge.ibkr import observations as o
    from alphaforge.ibkr.callback_bridge import CallbackBridge
    from alphaforge.ibkr.sdk_source import stage_sdk
    from alphaforge.ibkr.wire import _WireBoundary

    with stage_sdk(args.sdk_source) as sdk:
        from ibapi.protobuf.CommissionAndFeesReport_pb2 import CommissionAndFeesReport
        from ibapi.protobuf.ExecutionDetails_pb2 import ExecutionDetails
        from ibapi.protobuf.ExecutionDetailsEnd_pb2 import ExecutionDetailsEnd

        identity = o.NativeOrderIdentity("DU1234567", 5, 12, 998877, 756733, "SPY")
        policy = o.Policy(identity.account, 7, 41, (5,), native_orders=(identity,))

        def execution_message():
            message = ExecutionDetails(reqId=-1)
            for key, value in {
                "conId": 756733,
                "symbol": "SPY",
                "secType": "STK",
                "currency": "USD",
                "exchange": "SMART",
            }.items():
                setattr(message.contract, key, value)
            for key, value in {
                "orderId": 12,
                "clientId": 5,
                "permId": 998877,
                "execId": "fictional.fill.01",
                "time": "20260102 15:00:00 US/Eastern",
                "acctNumber": identity.account,
                "exchange": "NYSE",
                "side": "BOT",
                "shares": "1.000",
                "price": 99.125,
                "cumQty": "1.000",
                "avgPrice": 99.125,
                "orderRef": "fictional-intent",
                "isLiquidation": False,
                "evRule": "",
                "evMultiplier": 0.0,
                "modelCode": "",
                "lastLiquidity": 1,
                "isPriceRevisionPending": False,
                "submitter": "",
            }.items():
                setattr(message.execution, key, value)
            return message

        def fee_message():
            return CommissionAndFeesReport(
                execId="fictional.fill.01", commissionAndFees=0.12, currency="USD"
            )

        class NativeSDK(unittest.TestCase):
            def f1_binding(self, directory):
                from datetime import UTC, datetime, timedelta
                from decimal import Decimal

                from alphaforge.backtesting.models import OrderRequest, Side
                from alphaforge.ibkr.execution_evidence import Binding
                from alphaforge.ibkr.native_persistence import NativeJournalBinding
                from alphaforge.paper.fake_models import PreparedOrder, Reservation, Transmission
                from alphaforge.paper.models import OrderIntent

                at = datetime(2026, 1, 2, 20, tzinfo=UTC)
                intent = OrderIntent(OrderRequest("SPY", Side.BUY, 2), Decimal(100), Decimal(1))
                return NativeJournalBinding(
                    1,
                    str(directory / "native.sqlite3"),
                    Binding(
                        identity.account,
                        "fictional-session",
                        5,
                        "owner",
                        1,
                        "lease",
                        "database",
                        0,
                        "p1",
                    ),
                    PreparedOrder("local-1", "client-1", "key-1", intent, at),
                    identity,
                    Reservation(Decimal(200), 0, Decimal(1)),
                    Transmission.POTENTIALLY_SENT,
                    at,
                    at,
                    timedelta(seconds=30),
                )

            def test_f1_eight_raw_callback_counterexamples(self):
                import hashlib
                from datetime import timedelta
                from tempfile import TemporaryDirectory

                from alphaforge.ibkr.callback_bridge import NativeObservation, _decode, _encode
                from alphaforge.ibkr.execution_evidence import Provenance, SourceKind
                from alphaforge.ibkr.native_persistence import (
                    NativeEvidenceJournal,
                    NativeReceipt,
                    native_source_sha256,
                )
                from alphaforge.paper.storage import StorageError

                cases = (
                    ("orderId", 11, 1, b"13"),
                    ("conId", 11, 2, b"756734"),
                    ("account", 11, 15, b"DU7654321"),
                    ("permId", 11, 20, b"998878"),
                    ("clientId", 11, 21, b"6"),
                    ("execId", 11, 13, b"fictional.other.01"),
                    ("commission", 59, 2, b"0.25"),
                    ("end", 55, 1, b"42"),
                )
                for name, code, index, value in cases:
                    with self.subTest(case=name), TemporaryDirectory() as temporary:
                        directory = Path(temporary).resolve()
                        if args.f1_synthetic_journals is not None:
                            directory = args.f1_synthetic_journals.resolve() / name
                            if args.reproduce_f1:
                                directory.mkdir(mode=0o700)
                        binding = self.f1_binding(directory)
                        at = binding.acquisition_started_at
                        if not args.reproduce_f1 and args.f1_synthetic_journals is not None:
                            before = hashlib.sha256(Path(binding.path).read_bytes()).hexdigest()
                            with self.assertRaises(StorageError):
                                NativeEvidenceJournal.open(
                                    binding, policy, wrapper_type=sdk.wrapper
                                )
                            self.assertEqual(
                                hashlib.sha256(Path(binding.path).read_bytes()).hexdigest(), before
                            )
                            print(f"F1 legacy {name}: REJECTED without rewriting", flush=True)
                            continue
                        system = self.make()
                        self.feed(system, 11, self.classic())
                        self.feed(system, 59, b"1\0fictional.fill.01\x000.12\0USD\x000\x000\x000\0")
                        self.feed(system, 55, b"1\x0041\0")
                        original = system[0].native_observation().observation
                        captures = list(original.captures)
                        for i, capture in enumerate(captures):
                            if capture.name == "nativeClassicFields" and capture.message_id == code:
                                (version, tokens), kwargs = _decode(capture.source)
                                changed = list(tokens)
                                changed[index] = value
                                captures[i] = replace(
                                    capture,
                                    source=_encode(((version, tuple(changed)), kwargs), 65536),
                                )
                        native = NativeObservation(replace(original, captures=tuple(captures)))
                        entry = NativeReceipt(
                            1,
                            Provenance(
                                1,
                                "fictional-f1",
                                SourceKind.SYNTHETIC,
                                binding.owner,
                                "fictional",
                                native_source_sha256(native),
                                "1052.1",
                                at,
                                at,
                                at + timedelta(seconds=20),
                            ),
                            native,
                            True,
                            at,
                            at,
                        )
                        expected = "CONSISTENT_UNVERIFIED" if args.reproduce_f1 else "QUARANTINED"
                        with NativeEvidenceJournal.create(
                            binding, policy, wrapper_type=sdk.wrapper
                        ) as journal:
                            result = journal.record(entry, evaluated_at=at)
                            self.assertEqual(result.status, expected)
                            self.assertEqual(result.native.observation.captures, tuple(captures))
                            self.assertFalse(result.execution_authorized)
                        with NativeEvidenceJournal.open(
                            binding, policy, wrapper_type=sdk.wrapper
                        ) as journal:
                            result = journal.report(evaluated_at=at)
                            self.assertEqual(result.status, expected)
                            self.assertEqual(result.native.observation.captures, tuple(captures))
                        print(f"F1 append/reopen {name}: {expected}", flush=True)

            def expected_remediation_status(self):
                return "CONSISTENT_UNVERIFIED" if args.reproduce_rejected else "QUARANTINED"

            def test_f2_f3_audit_counterexamples(self):
                import json
                from datetime import timedelta
                from decimal import Decimal
                from tempfile import TemporaryDirectory

                from ibapi.const import UNSET_DECIMAL

                from alphaforge.ibkr.callback_bridge import NativeObservation, _encode, _fields
                from alphaforge.ibkr.execution_evidence import Provenance, SourceKind
                from alphaforge.ibkr.native_persistence import (
                    NativeEvidenceJournal,
                    NativeReceipt,
                    native_source_sha256,
                )
                from alphaforge.paper.storage import StorageError

                def mutate(node, field, value, duplicate=False):
                    if type(node) is not list:
                        return False
                    if node and node[0] == "object":
                        for i, pair in enumerate(node[1:], 1):
                            if pair[0] == field:
                                if duplicate:
                                    node.insert(i, [field, ["str", value]])
                                else:
                                    pair[1] = ["bool", value]
                                return True
                    return any(
                        mutate(child, field, value, duplicate)
                        for child in node
                        if type(child) is list
                    )

                for case in ("duplicate_account", "invalid_boolean", "unset_substitute"):
                    if args.f23_synthetic_journals is not None:
                        # Registration of the three explicitly retained fictional
                        # journals created before production edits, never inferred
                        # from their contents or historical private Broker files.
                        binding = self.f1_binding(args.f23_synthetic_journals.resolve() / case)
                        at = binding.acquisition_started_at
                        binding = replace(
                            binding,
                            owner=replace(
                                binding.owner, lease_epoch="lease-1", database="database-1"
                            ),
                            prepared=replace(
                                binding.prepared,
                                order_id="intent-1",
                                prepared_at=at - timedelta(seconds=2),
                            ),
                            acquisition_started_at=at - timedelta(seconds=1),
                            history_from=at - timedelta(seconds=2),
                        )
                        before = Path(binding.path).read_bytes()
                        with self.assertRaises(StorageError):
                            NativeEvidenceJournal.open(binding, policy, wrapper_type=sdk.wrapper)
                        self.assertEqual(Path(binding.path).read_bytes(), before)
                        print(f"F2/F3 legacy {case}: REJECTED unchanged", flush=True)
                        continue
                    for protobuf in (False,) if case == "unset_substitute" else (False, True):
                        with (
                            self.subTest(case=case, protobuf=protobuf),
                            TemporaryDirectory() as temporary,
                        ):
                            binding = self.f1_binding(Path(temporary).resolve())
                            at = binding.acquisition_started_at
                            system = self.make()
                            self.feed(
                                system,
                                211 if protobuf else 11,
                                execution_message() if protobuf else self.classic(),
                            )
                            self.feed(
                                system,
                                259 if protobuf else 59,
                                fee_message()
                                if protobuf
                                else b"1\0fictional.fill.01\x000.12\0USD\x000\x000\x000\0",
                            )
                            if case == "unset_substitute":
                                self.feed(
                                    system,
                                    3,
                                    b"12\0Submitted\x002147483647\x002.000\x000\x00998877\x000\x000\x005\0\x000\0",
                                )
                            original = system[0].native_observation().observation
                            captures = list(original.captures)
                            if case == "unset_substitute":
                                fields = _fields("orderStatus", captures[-1].source, native=True)
                                self.assertIs(type(fields["filled"]), Decimal)
                                self.assertEqual(
                                    fields["filled"].as_tuple(), UNSET_DECIMAL.as_tuple()
                                )
                                self.assertNotEqual(fields["filled"], Decimal("2147483647"))
                                fields["filled"] = Decimal("2147483647")
                                captures[-1] = replace(
                                    captures[-1], source=_encode(((), fields), 65536)
                                )
                            else:
                                index = next(
                                    i for i, c in enumerate(captures) if c.name == "execDetails"
                                )
                                node = json.loads(captures[index].source)
                                self.assertTrue(
                                    mutate(
                                        node,
                                        "acctNumber"
                                        if case == "duplicate_account"
                                        else "pendingPriceRevision",
                                        "DU7654321"
                                        if case == "duplicate_account"
                                        else "not-a-bool",
                                        case == "duplicate_account",
                                    )
                                )
                                captures[index] = replace(
                                    captures[index],
                                    source=json.dumps(node, separators=(",", ":")).encode(),
                                )
                            native = NativeObservation(
                                replace(original, captures=tuple(captures), problems=())
                            )
                            entry = NativeReceipt(
                                1,
                                Provenance(
                                    1,
                                    "fictional-f23",
                                    SourceKind.SYNTHETIC,
                                    binding.owner,
                                    "fictional",
                                    native_source_sha256(native),
                                    "1052.1",
                                    at,
                                    at,
                                    at + timedelta(seconds=20),
                                ),
                                native,
                                True,
                                at,
                                at,
                            )
                            expected = (
                                "CONSISTENT_UNVERIFIED" if args.reproduce_f23 else "QUARANTINED"
                            )
                            with NativeEvidenceJournal.create(
                                binding, policy, wrapper_type=sdk.wrapper
                            ) as journal:
                                report = journal.record(entry, evaluated_at=at)
                                self.assertEqual(report.status, expected)
                                self.assertEqual(
                                    report.native.observation.captures, tuple(captures)
                                )
                                self.assertFalse(report.execution_authorized)
                                if not args.reproduce_f23:
                                    self.assertIn(
                                        "source_encoding_invalid"
                                        if case != "unset_substitute"
                                        else "native_classic_correspondence",
                                        report.native.observation.problems,
                                    )
                            with NativeEvidenceJournal.open(
                                binding, policy, wrapper_type=sdk.wrapper
                            ) as journal:
                                self.assertEqual(journal.report(evaluated_at=at).status, expected)
                            print(
                                f"F2/F3 {case} protobuf={protobuf}: append/reopen {expected}",
                                flush=True,
                            )

            def test_f3_all_native_decimal_slots_match_official_unset_semantics(self):
                from decimal import Decimal

                from ibapi.const import UNSET_DECIMAL

                from alphaforge.ibkr.bootstrap import validate_native_classic_callback
                from alphaforge.ibkr.callback_bridge import _encode, _fields

                sentinel_tokens = (
                    b"2147483647",
                    b"9223372036854775807",
                    b"1.7976931348623157E308",
                    b"-9223372036854775808",
                )
                for code, index, field in (
                    (3, 2, "filled"),
                    (3, 3, "remaining"),
                    (11, 18, "shares"),
                    (11, 23, "cumQty"),
                ):
                    for token in (*sentinel_tokens, b"", b"0", b"0.000", b"2147483647.0"):
                        with self.subTest(message=code, index=index, token=token):
                            tokens = (
                                self.classic()
                                if code == 11
                                else (
                                    b"12\0Submitted\x000\x002.000\x000\x00998877"
                                    b"\x000\x000\x005\0\x000\0"
                                )
                            ).split(b"\0")[:-1]
                            tokens[index] = token
                            system = self.make()
                            self.feed(system, code, b"\0".join(tokens) + b"\0")
                            original = system[0].native_observation().observation
                            callback = original.captures[-1]
                            fields = _fields(callback.name, callback.source, native=True)
                            actual = (
                                fields[field] if code == 3 else vars(fields["execution"])[field]
                            )
                            self.assertIs(type(actual), Decimal)
                            expected = (
                                UNSET_DECIMAL
                                if token in (*sentinel_tokens, b"")
                                else Decimal(token.decode())
                            )
                            self.assertEqual(actual.as_tuple(), expected.as_tuple())
                            if token == b"":
                                with self.assertRaises(o.ObservationError):
                                    validate_native_classic_callback(
                                        code, tuple(tokens), 226, callback.name, fields
                                    )
                                self.assertEqual(
                                    system[0].native_observation().status, "QUARANTINED"
                                )
                                continue
                            validate_native_classic_callback(
                                code, tuple(tokens), 226, callback.name, fields
                            )
                            if token in sentinel_tokens and code == 11:
                                # Correspondence never makes an unset execution
                                # quantity usable by the financial Reducer.
                                self.assertEqual(
                                    system[0].native_observation().status, "QUARANTINED"
                                )
                            if token in sentinel_tokens:
                                for substitute in (Decimal(token.decode()), int(UNSET_DECIMAL)):
                                    changed = _fields(callback.name, callback.source, native=True)
                                    container = changed if code == 3 else vars(changed["execution"])
                                    container[field] = substitute
                                    with self.assertRaisesRegex(
                                        o.ObservationError, "native_classic_correspondence"
                                    ):
                                        validate_native_classic_callback(
                                            code, tuple(tokens), 226, callback.name, changed
                                        )
                                    captures = (
                                        *original.captures[:-1],
                                        replace(callback, source=_encode(((), changed), 65536)),
                                    )
                                    self.assertEqual(
                                        self.f1_replay(original, captures).status, "QUARANTINED"
                                    )

            def f1_replay(self, original, captures):
                from alphaforge.ibkr.callback_bridge import DEFAULT_LIMITS, replay_native_captures

                return replay_native_captures(
                    policy,
                    client_id=5,
                    limits=DEFAULT_LIMITS,
                    started_ns=original.started_ns,
                    observed_ns=original.observed_ns,
                    captures=tuple(captures),
                    problems=(),
                    wrapper_type=sdk.wrapper,
                )

            def test_f1_complete_classic_correspondence_against_official_decoder(self):
                from decimal import Decimal

                from alphaforge.ibkr.bootstrap import validate_native_classic_callback
                from alphaforge.ibkr.callback_bridge import _decode, _encode, _fields

                seeds = (
                    (
                        3,
                        b"12\0Submitted\x000.000\x002.000\x000\x00998877\x000\x000\x005\0\x000\0",
                        {0, 5, 6, 8},
                        {2, 3, 4, 7, 10},
                        set(),
                    ),
                    (11, self.classic(), {0, 1, 2, 20, 21, 22, 29}, {6, 18, 19, 23, 24, 27}, {30}),
                    (55, b"1\x0041\0", {0, 1}, set(), set()),
                    (
                        59,
                        b"1\0fictional.fill.01\x000.12\0USD\x000\x000\x000\0",
                        {0, 6},
                        {2, 4, 5},
                        set(),
                    ),
                )
                for code, payload, integers, numbers, booleans in seeds:
                    system = self.make()
                    self.feed(system, code, payload)
                    original = system[0].native_observation().observation
                    self.assertEqual(original.problems, ())
                    self.assertEqual(
                        self.f1_replay(original, original.captures).observation, original
                    )
                    raw_index = next(
                        i
                        for i, c in enumerate(original.captures)
                        if c.name == "nativeClassicFields"
                    )
                    raw, callback = original.captures[raw_index : raw_index + 2]
                    (version, tokens), kwargs = _decode(raw.source)
                    for index, token in enumerate(tokens):
                        with self.subTest(message_id=code, field=index):
                            # Independently change every wire field, including metadata
                            # ignored by the Reducer. Do not manufacture callback values.
                            replacement = (
                                (b"0" if token == b"1" else b"1")
                                if index in booleans
                                else (b"3" if token == b"2" else b"2")
                                if index in integers
                                else (b"4.125" if token == b"3.125" else b"3.125")
                                if index in numbers
                                else token + b"X"
                            )
                            changed = list(tokens)
                            changed[index] = replacement
                            captures = list(original.captures)
                            captures[raw_index] = replace(
                                raw, source=_encode(((version, tuple(changed)), kwargs), 65536)
                            )
                            result = self.f1_replay(original, captures)
                            self.assertEqual(result.status, "QUARANTINED")
                            self.assertIn(
                                "native_classic_correspondence", result.observation.problems
                            )
                            self.assertEqual(result.observation.captures, tuple(captures))
                            if not (code in {55, 59} and index == 0):
                                # Independent oracle: the unchanged official SDK
                                # decodes the modified raw fields too. When both
                                # forms correspond, this check must pass even if
                                # the separate Reducer rejects the native scope.
                                other = self.make()
                                self.feed(other, code, b"\0".join(changed) + b"\0")
                                decoded = other[0].native_observation().observation.captures[-1]
                                validate_native_classic_callback(
                                    code,
                                    tuple(changed),
                                    version,
                                    decoded.name,
                                    _fields(decoded.name, decoded.source, native=True),
                                )

                    # Type/value correspondence also covers all retained members and
                    # SDK constructor fields, rather than only projected financial IDs.
                    fields = _fields(callback.name, callback.source, native=True)
                    targets = []
                    for key, value in fields.items():
                        if hasattr(value, "__dict__"):
                            targets.extend((key, member) for member in vars(value))
                        else:
                            targets.append((key, None))
                    for key, member in targets:
                        with self.subTest(message_id=code, callback_field=(key, member)):
                            changed = _fields(callback.name, callback.source, native=True)
                            container = changed if member is None else vars(changed[key])
                            target = key if member is None else member
                            value = container[target]
                            container[target] = str(value) if type(value) is not str else 0
                            captures = list(original.captures)
                            captures[raw_index + 1] = replace(
                                callback, source=_encode(((), changed), 65536)
                            )
                            self.assertEqual(
                                self.f1_replay(original, captures).status, "QUARANTINED"
                            )
                    if code == 11:
                        # Equal numerical value with a different Decimal exponent is
                        # not the representation decoded by SDK utils.decode.
                        changed = _fields(callback.name, callback.source, native=True)
                        changed["execution"].shares = Decimal("1.0")
                        captures = list(original.captures)
                        captures[raw_index + 1] = replace(
                            callback, source=_encode(((), changed), 65536)
                        )
                        self.assertEqual(self.f1_replay(original, captures).status, "QUARANTINED")

            def test_f1_protobuf_pair_replay_cardinality_and_order(self):
                for code, source in (
                    (211, execution_message()),
                    (259, fee_message()),
                    (255, ExecutionDetailsEnd(reqId=41)),
                ):
                    system = self.make()
                    self.feed(system, code, source)
                    original = system[0].native_observation().observation
                    self.assertEqual(
                        self.f1_replay(original, original.captures).observation, original
                    )
                    for variant in (
                        original.captures[:-1],
                        original.captures[:-2] + original.captures[-1:],
                        original.captures + original.captures[-1:],
                        original.captures[:-2] + original.captures[-2:][::-1],
                    ):
                        with self.subTest(message_id=code, variant_size=len(variant)):
                            captures = tuple(
                                replace(c, sequence=i) for i, c in enumerate(variant, 1)
                            )
                            self.assertEqual(
                                self.f1_replay(original, captures).status, "QUARANTINED"
                            )

            def make(self, native_policy=policy):
                bridge = CallbackBridge(native_policy, client_id=5, clock=lambda: 100)
                bridge._enable_bootstrap(sdk.wrapper, snapshot=True)
                wrapper = bridge.wrapper(sdk.wrapper)
                # Reuse the reviewed quiet SDK decoder and complete-consumption
                # wrappers, without constructing EClient or any socket boundary.
                decoder = _WireBoundary._decoder_factory(SimpleNamespace(sdk=sdk), wrapper, 226)
                wrapper.connectAck()
                wrapper.managedAccounts(identity.account)
                return bridge, wrapper, decoder

            def feed(self, system, code, source):
                bridge, _, decoder = system
                payload = source.SerializeToString(deterministic=True) if code > 200 else source
                original = FakeSocket.framed(code.to_bytes(4, "big") + payload)
                peer = FakeSocket(fragment=7)
                peer.push(original)
                acquired = bytearray()
                while len(acquired) < len(original):
                    acquired.extend(peer.recv(len(original) - len(acquired)))
                self.assertEqual(bytes(acquired), original)
                self.assertEqual(peer.frames, [])
                self.assertEqual(peer.received, bytearray())
                self.assertIsNone(peer.endpoint)
                body = acquired[4:]
                self.assertEqual(int.from_bytes(body[:4], "big"), code)
                bridge._begin_packet(code)
                validated = False
                try:
                    if code > 200:
                        decoder.processProtoBuf(bytes(body[4:]), code - 200)
                    else:
                        o.require(bytes(body[4:]).endswith(b"\0"), "wire_field_termination")
                        fields = sdk.comm.read_fields(bytes(body[4:]))
                        handler = decoder.msgId2handleInfo[code]
                        if handler.wrapperMeth is not None:
                            o.require(
                                len(fields) == len(handler.wrapperParams),
                                "wire_classic_field_count",
                            )
                        decoder.interpret(fields, code)
                    validated = True
                finally:
                    bridge._end_packet(validated=validated)

            def classic(self):
                fields = (
                    -1,
                    12,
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
                    "fictional.fill.01",
                    "20260102 15:00:00 US/Eastern",
                    identity.account,
                    "NYSE",
                    "BOT",
                    "1.000",
                    99.125,
                    998877,
                    5,
                    0,
                    "1.000",
                    99.125,
                    "fictional-intent",
                    "",
                    0,
                    "",
                    1,
                    0,
                    "",
                )
                return b"".join(str(x).encode() + b"\0" for x in fields)

            def test_classic_consumption_fee_and_native_enum_capture(self):
                system = self.make()
                self.feed(system, 11, self.classic())
                report = system[0].native_observation()
                self.assertEqual(report.status, "INCOMPLETE")
                self.assertIsNone(report.fee_for("fictional.fill.01"))
                self.feed(system, 59, b"1\0fictional.fill.01\x000.12\0USD\x000\x000\x000\0")
                self.assertEqual(system[0].native_observation().status, "CONSISTENT_UNVERIFIED")
                self.assertIn(b"OptionExerciseType", report.observation.captures[-1].source)

            def test_classic_trailing_and_truncated_packets_quarantine(self):
                for payload in (
                    self.classic() + b"unexpected\0",
                    self.classic() + b"unterminated",
                    self.classic().rsplit(b"\0", 3)[0] + b"\0",
                ):
                    with self.subTest(payload_length=len(payload)):
                        system = self.make()
                        with self.assertRaises((o.ObservationError, StopIteration, TypeError)):
                            self.feed(system, 11, payload)
                        self.assertEqual(system[0].native_observation().status, "QUARANTINED")

            def test_protobuf_dual_dispatch_folds_once_and_preserves_presence(self):
                system = self.make()
                self.feed(system, 211, execution_message())
                self.feed(system, 259, fee_message())
                self.feed(system, 255, ExecutionDetailsEnd(reqId=41))
                self.feed(system, 211, execution_message())
                self.feed(system, 259, fee_message())
                result = system[0].native_observation()
                self.assertEqual(
                    result.status, "CONSISTENT_UNVERIFIED", result.observation.problems
                )
                self.assertEqual(len(result.observation.snapshot.executions), 1)
                self.assertEqual(len(result.observation.snapshot.commissions), 1)
                self.assertEqual(result.observation.snapshot.execution_ends, (41,))
                semantic_ends = [
                    e for e in result.observation.events if type(e.callback) is o.NativeExecutionEnd
                ]
                self.assertEqual(len(semantic_ends), 1)
                native_ends = [
                    c
                    for c in result.observation.captures
                    if c.name in {"executionDetailsEndProtoBuf", "execDetailsEnd"}
                ]
                self.assertEqual(len(native_ends), 2)
                self.assertEqual(native_ends[0].packet_id, native_ends[1].packet_id)
                self.assertEqual(len(result.observation.captures), 12)
                self.assertFalse(result.execution_authorized)
                self.assertFalse(result.stream_complete)

            def test_missing_required_execution_presence_cannot_use_sdk_defaults(self):
                for parent, keys in (
                    ("", ("reqId", "contract", "execution")),
                    ("contract", ("conId", "symbol", "secType", "currency", "exchange")),
                    (
                        "execution",
                        tuple(
                            f.name
                            for f in execution_message().execution.DESCRIPTOR.fields
                            if f.name != "optExerciseOrLapseType"
                        ),
                    ),
                ):
                    for key in keys:
                        with self.subTest(parent=parent, field=key):
                            message = execution_message()
                            getattr(message, parent).ClearField(
                                key
                            ) if parent else message.ClearField(key)
                            system = self.make()
                            self.feed(system, 211, message)
                            self.assertEqual(system[0].native_observation().status, "QUARANTINED")

            def test_missing_commission_amount_never_becomes_zero(self):
                for key in ("execId", "commissionAndFees", "currency"):
                    with self.subTest(field=key):
                        system = self.make()
                        self.feed(system, 211, execution_message())
                        message = fee_message()
                        message.ClearField(key)
                        self.feed(system, 259, message)
                        self.assertEqual(system[0].native_observation().status, "QUARANTINED")
                        self.assertIsNone(
                            system[0].native_observation().fee_for("fictional.fill.01")
                        )

            def test_fee_before_fill_and_explicit_zero(self):
                system = self.make()
                fee = fee_message()
                fee.commissionAndFees = 0.0
                self.feed(system, 259, fee)
                self.assertEqual(system[0].native_observation().status, "INCOMPLETE")
                self.feed(system, 211, execution_message())
                self.assertEqual(
                    system[0].native_observation().status,
                    "CONSISTENT_UNVERIFIED",
                    system[0].native_observation().observation.problems,
                )
                self.assertEqual(
                    system[0].native_observation().fee_for("fictional.fill.01").commissionAndFees,
                    0.0,
                )

            def test_unknown_protobuf_and_missing_end_presence(self):
                for message, code in ((execution_message(), 211), (fee_message(), 259)):
                    message.MergeFromString(b"\x98\x06\x01")
                    system = self.make()
                    self.feed(system, code, message)
                    self.assertEqual(system[0].native_observation().status, "QUARANTINED")
                system = self.make()
                self.feed(system, 255, ExecutionDetailsEnd())
                self.assertEqual(system[0].native_observation().status, "QUARANTINED")

            def test_correction_identity_conflict_and_unsupported_fields(self):
                for key, value in (
                    ("execId", "fictional.fill.02"),
                    ("permId", 1),
                    ("modelCode", "model"),
                    ("isPriceRevisionPending", True),
                ):
                    system = self.make()
                    message = execution_message()
                    setattr(message.execution, key, value)
                    self.feed(system, 211, message)
                    self.assertEqual(system[0].native_observation().status, "QUARANTINED")

            def test_classic_protobuf_disagreement(self):
                system = self.make()
                bridge, wrapper, _ = system
                receive = wrapper.execDetails

                def conflict(reqId, contract, execution):
                    execution.price = 1.0
                    receive(reqId, contract, execution)

                wrapper.execDetails = conflict
                self.feed(system, 211, execution_message())
                self.assertEqual(bridge.native_observation().status, "QUARANTINED")

            def test_readonly_default_still_rejects_native_callbacks(self):
                readonly = CallbackBridge(
                    replace(policy, native_orders=()), client_id=5, clock=lambda: 100
                )
                wrapper = readonly.wrapper(sdk.wrapper)
                wrapper.execDetailsEnd(41)
                self.assertIn("unsupported_callback", readonly.observation().problems)

            def test_explicit_zero_order_id_and_int64_perm_id_are_not_missing(self):
                bound = replace(identity, orderId=0, permId=2**40)
                system = self.make(replace(policy, native_orders=(bound,)))
                message = execution_message()
                message.execution.orderId = 0
                message.execution.permId = 2**40
                self.feed(system, 211, message)
                self.feed(system, 259, fee_message())
                self.assertEqual(system[0].native_observation().status, "CONSISTENT_UNVERIFIED")

            def test_h1_empty_classic_commission_counterexample(self):
                system = self.make()
                self.feed(system, 11, self.classic())
                payload = b"\0".join(
                    (b"1", b"fictional.fill.01", b"", b"USD", b"0", b"0", b"0", b"")
                )
                self.feed(system, 59, payload)
                result = system[0].native_observation()
                self.assertEqual(result.status, self.expected_remediation_status())
                if args.reproduce_rejected:
                    self.assertEqual(result.fee_for("fictional.fill.01").commissionAndFees, 0.0)

            def test_h1_empty_classic_order_id_counterexample(self):
                system = self.make(replace(policy, native_orders=(replace(identity, orderId=0),)))
                parts = self.classic().split(b"\0")
                parts[1] = b""
                self.feed(system, 11, b"\0".join(parts))
                self.feed(system, 259, fee_message())
                self.assertEqual(
                    system[0].native_observation().status, self.expected_remediation_status()
                )

            def test_m1_query_details_after_end_counterexample(self):
                system = self.make(replace(policy, reqId=71))
                self.feed(system, 255, ExecutionDetailsEnd(reqId=71))
                message = execution_message()
                message.reqId = 71
                self.feed(system, 211, message)
                self.feed(system, 259, fee_message())
                self.assertEqual(
                    system[0].native_observation().status, self.expected_remediation_status()
                )

            def test_h1_all_numeric_positions_require_presence_before_sdk_defaults(self):
                if args.reproduce_rejected:
                    self.skipTest("new strict regression, not the rejected-candidate reproduction")
                cases = (
                    (11, self.classic(), (0, 1, 2, 6, 18, 19, 20, 21, 22, 23, 24, 27, 29, 30)),
                    (59, b"1\0fictional.fill.01\x000.12\0USD\x000\x000\x000\0", (0, 2, 4, 5, 6)),
                    (55, b"1\x0041\0", (0, 1)),
                    (
                        3,
                        b"12\0Submitted\x000\x001\x000\x00998877\x000\x000\x005\0\x000\0",
                        (0, 2, 3, 4, 5, 6, 7, 8, 10),
                    ),
                )
                from alphaforge.ibkr.callback_bridge import _decode

                for code, payload, numeric in cases:
                    for index in numeric:
                        with self.subTest(code=code, field=index):
                            parts = payload.split(b"\0")
                            parts[index] = b""
                            original = b"\0".join(parts)
                            system = self.make()
                            try:
                                self.feed(system, code, original)
                            except ValueError:
                                # Signature-dispatched End uses int('') and
                                # rejects directly; utils.decode users default.
                                self.assertEqual(code, 55)
                            result = system[0].native_observation()
                            self.assertEqual(result.status, "QUARANTINED")
                            self.assertIn(
                                "native_classic_missing_field", result.observation.problems
                            )
                            raw = next(
                                c
                                for c in result.observation.captures
                                if c.name == "nativeClassicFields"
                            )
                            captured_fields = _decode(raw.source)[0][1]
                            self.assertEqual(b"\0".join(captured_fields) + b"\0", original)

            def test_h1_unsupported_or_removed_numeric_fields_and_callback_retention(self):
                if args.reproduce_rejected:
                    self.skipTest("new strict regression")
                from alphaforge.ibkr.callback_bridge import _decode

                for amount in (b"", b"1e-999", b"1e999", b"NaN", b" "):
                    with self.subTest(amount=amount):
                        system = self.make()
                        self.feed(system, 11, self.classic())
                        payload = b"\0".join(
                            (b"1", b"fictional.fill.01", amount, b"USD", b"0", b"0", b"0", b"")
                        )
                        try:
                            self.feed(system, 59, payload)
                        except ValueError:
                            pass  # Original SDK can reject some representations itself.
                        result = system[0].native_observation()
                        self.assertEqual(result.status, "QUARANTINED")
                        raw = [
                            c
                            for c in result.observation.captures
                            if c.name == "nativeClassicFields"
                        ][-1]
                        self.assertEqual(_decode(raw.source)[0][1][2], amount)
                        if amount in {b"", b"1e-999"}:
                            callback = result.observation.captures[-1]
                            self.assertEqual(callback.name, "commissionAndFeesReport")
                            self.assertEqual(_decode(callback.source)[0][0].commissionAndFees, 0.0)
                system = self.make()
                with self.assertRaises((TypeError, o.ObservationError)):
                    self.feed(system, 59, b"1\0fictional.fill.01\x000.12\0USD\x000\x000\0")
                self.assertEqual(system[0].native_observation().status, "QUARANTINED")

            def test_m1_delayed_fees_and_asynchronous_details_after_end_are_valid(self):
                system = self.make(replace(policy, reqId=71))
                message = execution_message()
                message.reqId = 71
                self.feed(system, 211, message)
                self.feed(system, 255, ExecutionDetailsEnd(reqId=71))
                message.execution.execId = "fictional.async.01"
                message.reqId = -1
                self.feed(system, 211, message)
                self.feed(system, 259, fee_message())
                delayed = fee_message()
                delayed.execId = "fictional.async.01"
                self.feed(system, 259, delayed)
                result = system[0].native_observation()
                self.assertEqual(result.status, "CONSISTENT_UNVERIFIED")
                self.assertEqual(len(result.observation.snapshot.executions), 2)
                self.assertFalse(result.execution_authorized)

            def test_m1_classic_end_and_cross_request_identity(self):
                if args.reproduce_rejected:
                    self.skipTest("new strict regression")
                for req in (71, 72):
                    with self.subTest(req=req):
                        system = self.make(replace(policy, reqId=71))
                        self.feed(system, 55, b"1\x0071\0")
                        parts = self.classic().split(b"\0")
                        parts[0] = str(req).encode()
                        self.feed(system, 11, b"\0".join(parts))
                        self.feed(system, 259, fee_message())
                        self.assertEqual(system[0].native_observation().status, "QUARANTINED")

            def test_m1_independent_duplicate_end_packets_quarantine(self):
                if args.reproduce_rejected:
                    self.skipTest("single-end contract regression, not original H1 reproduction")
                for first, second in ((55, 55), (255, 255), (55, 255), (255, 55)):
                    with self.subTest(first=first, second=second):
                        system = self.make(replace(policy, reqId=71))
                        message = execution_message()
                        message.reqId = 71
                        self.feed(system, 211, message)
                        self.feed(system, 259, fee_message())
                        for code in (first, second):
                            source = ExecutionDetailsEnd(reqId=71) if code == 255 else b"1\x0071\0"
                            self.feed(system, code, source)
                        result = system[0].native_observation()
                        self.assertEqual(result.status, "QUARANTINED")
                        self.assertIn(
                            "reducer:native_duplicate_execution_end", result.observation.problems
                        )
                        ends = [
                            c for c in result.observation.captures if c.name == "execDetailsEnd"
                        ]
                        self.assertEqual(len(ends), 2)
                        self.assertNotEqual(ends[0].packet_id, ends[1].packet_id)
                        self.assertEqual([c.message_id for c in ends], [first, second])

            def test_m1_duplicate_end_then_details_does_not_reopen(self):
                if args.reproduce_rejected:
                    self.skipTest("single-end contract regression")
                system = self.make(replace(policy, reqId=71))
                self.feed(system, 211, execution_message())
                self.feed(system, 259, fee_message())
                self.feed(system, 255, ExecutionDetailsEnd(reqId=71))
                self.feed(system, 55, b"1\x0071\0")
                later = execution_message()
                later.reqId = 71
                self.feed(system, 211, later)
                result = system[0].native_observation()
                self.assertEqual(result.status, "QUARANTINED")
                self.assertIn("reducer:native_duplicate_execution_end", result.observation.problems)
                details = [c for c in result.observation.captures if c.name == "execDetails"]
                self.assertEqual(len(details), 2)
                self.assertIsNone(result.fee_for("fictional.fill.01"))

            def test_m1_cross_request_end_and_stale_generation(self):
                for code in (55, 255):
                    with self.subTest(code=code):
                        system = self.make(replace(policy, reqId=71))
                        self.feed(system, 211, execution_message())
                        self.feed(system, 259, fee_message())
                        self.feed(system, 255, ExecutionDetailsEnd(reqId=71))
                        source = ExecutionDetailsEnd(reqId=72) if code == 255 else b"1\x0072\0"
                        self.feed(system, code, source)
                        result = system[0].native_observation()
                        self.assertEqual(result.status, "QUARANTINED")
                        self.assertIn("reducer:native_request_binding", result.observation.problems)
                system = self.make(replace(policy, reqId=71))
                bridge, wrapper, _ = system
                wrapper.execDetailsEnd = lambda reqId: bridge.receive(6, "execDetailsEnd", reqId)
                self.feed(system, 55, b"1\x0071\0")
                result = bridge.native_observation()
                self.assertEqual(result.status, "QUARANTINED")
                self.assertIn("stale_generation", result.observation.problems)

            def test_h1_classic_and_protobuf_explicit_zero_agree(self):
                bound = replace(identity, orderId=0)
                system = self.make(replace(policy, native_orders=(bound,)))
                parts = self.classic().split(b"\0")
                parts[1] = b"0"
                self.feed(system, 11, b"\0".join(parts))
                self.feed(system, 59, b"1\0fictional.fill.01\x000\0USD\x000\x000\x000\0")
                message = execution_message()
                message.execution.orderId = 0
                self.feed(system, 211, message)
                zero = fee_message()
                zero.commissionAndFees = 0.0
                self.feed(system, 259, zero)
                result = system[0].native_observation()
                self.assertEqual(result.status, "CONSISTENT_UNVERIFIED")
                self.assertEqual(len(result.observation.snapshot.commissions), 1)

            def test_persistence_replays_official_native_sources_without_decoder_or_requests(self):
                from datetime import UTC, datetime, timedelta
                from decimal import Decimal
                from tempfile import TemporaryDirectory

                from alphaforge.backtesting.models import OrderRequest, Side
                from alphaforge.ibkr.execution_evidence import Binding, Provenance, SourceKind
                from alphaforge.ibkr.native_persistence import (
                    NativeEvidenceJournal,
                    NativeJournalBinding,
                    NativeReceipt,
                    native_source_sha256,
                )
                from alphaforge.paper.fake_models import PreparedOrder, Reservation, Transmission
                from alphaforge.paper.models import OrderIntent
                from alphaforge.paper.storage import StorageError

                at = datetime(2026, 1, 2, 20, tzinfo=UTC)
                for protobuf in (False, True):
                    with self.subTest(protobuf=protobuf), TemporaryDirectory() as directory:
                        root = Path(directory).resolve()
                        root.chmod(0o700)
                        owner = Binding(
                            identity.account,
                            "fictional-session",
                            5,
                            "owner",
                            1,
                            "lease",
                            "database",
                            0,
                            "p1",
                        )
                        intent = OrderIntent(
                            OrderRequest("SPY", Side.BUY, 2), Decimal(100), Decimal(1)
                        )
                        binding = NativeJournalBinding(
                            1,
                            str(root / "native.sqlite3"),
                            owner,
                            PreparedOrder("local-1", "client-1", "key-1", intent, at),
                            identity,
                            Reservation(Decimal(200), 0, Decimal(1)),
                            Transmission.POTENTIALLY_SENT,
                            at,
                            at,
                            timedelta(seconds=30),
                        )
                        system = self.make()
                        self.feed(
                            system,
                            211 if protobuf else 11,
                            execution_message() if protobuf else self.classic(),
                        )
                        self.feed(
                            system,
                            255 if protobuf else 55,
                            ExecutionDetailsEnd(reqId=41) if protobuf else b"1\x0041\0",
                        )

                        def entry(number, system=system, owner=owner):
                            native = system[0].native_observation()
                            return NativeReceipt(
                                1,
                                Provenance(
                                    1,
                                    f"evidence-{number}",
                                    SourceKind.SYNTHETIC,
                                    owner,
                                    "fictional",
                                    native_source_sha256(native),
                                    "1052.1",
                                    at,
                                    at,
                                    at + timedelta(seconds=20),
                                ),
                                native,
                                True,
                                at,
                                at,
                            )

                        with NativeEvidenceJournal.create(
                            binding, policy, wrapper_type=sdk.wrapper
                        ) as journal:
                            before = journal.record(entry(1), evaluated_at=at)
                            self.assertEqual(before.status, "INCOMPLETE")
                            self.assertIsNone(before.native.fee_for("fictional.fill.01"))
                        with NativeEvidenceJournal.open(
                            binding, policy, wrapper_type=sdk.wrapper
                        ) as journal:
                            self.assertEqual(
                                journal.report(evaluated_at=at).native.observation,
                                before.native.observation,
                            )
                            self.feed(
                                system,
                                259 if protobuf else 59,
                                fee_message()
                                if protobuf
                                else b"1\0fictional.fill.01\x000.12\0USD\x000\x000\x000\0",
                            )
                            self.feed(
                                system,
                                211 if protobuf else 11,
                                execution_message() if protobuf else self.classic(),
                            )
                            after = journal.record(entry(2), evaluated_at=at)
                            self.assertEqual(after.status, "CONSISTENT_UNVERIFIED")
                            self.assertEqual(len(after.native.observation.snapshot.executions), 1)
                            self.assertEqual(len(after.native.observation.snapshot.commissions), 1)
                            self.assertEqual(
                                after.native.observation.captures,
                                system[0].native_observation().observation.captures,
                            )
                            self.assertEqual(after.reservation_claim, binding.reservation)
                            self.assertFalse(after.execution_authorized)
                            self.assertTrue(after.execution_fenced)
                        with NativeEvidenceJournal.open(
                            binding, policy, wrapper_type=sdk.wrapper
                        ) as journal:
                            self.assertEqual(
                                journal.report(evaluated_at=at).native.observation,
                                after.native.observation,
                            )
                        if protobuf:
                            with self.assertRaises(StorageError):
                                NativeEvidenceJournal.open(binding, policy)

        suite = (
            unittest.defaultTestLoader.loadTestsFromName(
                "test_f2_f3_audit_counterexamples", NativeSDK
            )
            if args.f23_only
            else unittest.defaultTestLoader.loadTestsFromName(
                "test_f1_eight_raw_callback_counterexamples", NativeSDK
            )
            if args.f1_only
            else unittest.defaultTestLoader.loadTestsFromTestCase(NativeSDK)
        )
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
